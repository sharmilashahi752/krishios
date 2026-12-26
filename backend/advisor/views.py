import logging
from decimal import Decimal

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.models import Membership
from accounts.permissions import EDITORS, require_role, role_in
from billing import services as billing
from config.exceptions import AIUnavailable
from config.throttles import AIThrottle
from diary.models import CropCycle
from farms.models import Farm
from farms.scoping import OrgScopedViewSet
from farms.serializers import OrgOwnedPrimaryKeyField

from . import brief, push, season, signals
from .models import Brief, Notification, PriceAlert, PushDevice, SeasonReview
from .notify import sync

log = logging.getLogger(__name__)


def _farm(request, farm_id):
    farm = get_object_or_404(Farm.objects.select_related("organization"), id=farm_id,
                             organization__memberships__user=request.user)
    return farm, role_in(request.user, farm.organization_id)


def _brief_data(b):
    return {"content": b.content, "citations": b.citations, "created_at": b.created_at} if b else None


def _lang(value):
    return "ne" if value == "ne" else "en"


@api_view(["GET"])
def farm_advisor(request, farm_id):
    farm, role = _farm(request, farm_id)
    base = signals.collect(farm)
    sync(farm, base)
    b = Brief.objects.filter(farm=farm, date=timezone.localdate(), lang=_lang(request.query_params.get("lang")),
                             for_editors=role in EDITORS).first()
    rows = [{k: v for k, v in s.items() if k not in ("money", "subject")}
            for s in signals.for_member(farm, base, request.user, role)]
    return Response({"signals": rows, "ai": brief.available(), "brief": _brief_data(b)})


@api_view(["POST"])
@throttle_classes([AIThrottle])
def farm_brief(request, farm_id):
    """Write (or write again) today's plan. Uses one AI question of the business."""
    farm, role = _farm(request, farm_id)
    if not brief.available():
        raise ValidationError({"detail": "The AI service is not set up on this server."})
    org, lang = farm.organization_id, _lang(request.data.get("lang"))
    if not billing.consume(org, "ai_questions"):
        raise billing.LimitReached("ai_questions", billing.tier_of(org).ai_questions)
    try:
        rows = signals.for_member(farm, signals.collect(farm), None, role)
        content, citations = brief.write(farm, request.user, role, rows, lang)
    except Exception as e:
        billing.refund(org, "ai_questions")
        if isinstance(e, brief.BriefFailed):
            log.warning("Brief for farm %s failed: %s", farm.id, e)
            raise AIUnavailable from e
        raise
    b, _ = Brief.objects.update_or_create(
        farm=farm, date=timezone.localdate(), lang=lang, for_editors=role in EDITORS,
        defaults={"content": content, "citations": citations})
    return Response(_brief_data(b))


@api_view(["GET", "POST"])
@throttle_classes([AIThrottle])
def season_review(request, cycle_id):
    """GET: the figures of one crop season and the saved text. POST {lang}: write the text, for one AI question."""
    cycle = get_object_or_404(CropCycle.objects.select_related("farm", "crop", "plan_item").prefetch_related("sales"), id=cycle_id,
                              farm__organization__memberships__user=request.user)
    org = cycle.farm.organization_id
    require_role(request.user, org, EDITORS)
    data = season.figures(cycle)
    mark = season.mark(data)
    if request.method == "GET":
        r = SeasonReview.objects.filter(cycle=cycle, lang=_lang(request.query_params.get("lang"))).first()
        return Response({"figures": data, "ai": brief.available(), "review": _review_data(r, mark)})
    if not brief.available():
        raise ValidationError({"detail": "The AI service is not set up on this server."})
    if not data["actual"]["harvest_kg"]:
        raise ValidationError({"detail": "Record the harvest first. Without it there is nothing to review."})
    lang = _lang(request.data.get("lang"))
    if not billing.consume(org, "ai_questions"):
        raise billing.LimitReached("ai_questions", billing.tier_of(org).ai_questions)
    try:
        content, citations, strange = season.write(cycle, data, lang, request.user)
    except Exception as e:
        billing.refund(org, "ai_questions")
        if isinstance(e, brief.BriefFailed):
            log.warning("Review of cycle %s failed: %s", cycle.id, e)
            raise AIUnavailable from e
        raise
    r, _ = SeasonReview.objects.update_or_create(cycle=cycle, lang=lang, defaults={
        "content": content, "citations": citations, "strange_numbers": strange, "figures_mark": mark})
    return Response(_review_data(r, mark))


def _review_data(r, mark):
    return {"content": r.content, "citations": r.citations, "strange_numbers": r.strange_numbers, "old": r.figures_mark != mark, "created_at": r.created_at} if r else None


class NotificationSerializer(serializers.ModelSerializer):
    farm_name = serializers.CharField(source="farm.name", read_only=True, default=None)

    class Meta:
        model = Notification
        fields = ["id", "code", "params", "level", "link", "farm_name", "read_at", "created_at"]


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The signed-in person's own messages. Messages about a business are hidden after they leave
    it, and money messages after they stop being an owner or manager."""

    serializer_class = NotificationSerializer

    def get_queryset(self):
        mine = Membership.objects.filter(user=self.request.user)
        return Notification.objects.filter(user=self.request.user).filter(
            Q(organization__isnull=True)
            | Q(organization__in=mine.filter(role__in=EDITORS).values("organization"))
            | Q(organization__in=mine.values("organization"), editors_only=False)).select_related("farm")

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_queryset()[:50], many=True).data)

    @action(detail=False, methods=["post"])
    def read(self, request):
        """Mark everything read, or one message with {"id": 5}."""
        rows = self.get_queryset().filter(read_at__isnull=True)
        one = request.data.get("id")
        if one is not None:
            rows = rows.filter(id=one if str(one).isdecimal() else 0)
        Notification.objects.filter(id__in=list(rows.values_list("id", flat=True))).update(read_at=timezone.now())
        return Response({"unread": self.get_queryset().filter(read_at__isnull=True).count()})


MAX_DEVICES = 10  # of one person; the oldest goes first


class PushDeviceSerializer(serializers.Serializer):
    endpoint = serializers.URLField(max_length=1000)
    p256dh = serializers.CharField(max_length=100)
    auth = serializers.CharField(max_length=40)
    lang = serializers.CharField(required=False)
    hello = serializers.BooleanField(default=False)

    def validate(self, v):
        try:
            push.encrypt(b"", v["p256dh"], v["auth"])
            ok = push.allowed(v["endpoint"])
        except ValueError:
            ok = False
        if not ok:
            raise ValidationError({"detail": "This browser's alerts are not supported."})
        return v


@api_view(["GET", "POST", "DELETE"])
def push_device(request):
    """The device this browser runs on: the key to sign up with, sign up, stop."""
    if request.method == "GET":
        return Response({"key": push.public_key()})
    if request.method == "DELETE":
        PushDevice.objects.filter(user=request.user, endpoint=str(request.data.get("endpoint", ""))).delete()
        return Response(status=204)
    s = PushDeviceSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    v = s.validated_data
    # A shared phone belongs to whoever is signed in on it now.
    d, _ = PushDevice.objects.update_or_create(endpoint=v["endpoint"], defaults={
        "user": request.user, "p256dh": v["p256dh"], "auth": v["auth"], "lang": _lang(v.get("lang"))})
    keep = PushDevice.objects.filter(user=request.user).order_by("-id").values_list("id", flat=True)[:MAX_DEVICES]
    PushDevice.objects.filter(user=request.user).exclude(id__in=list(keep)).delete()
    sent = push.send(d, push.message(d, "hello")) if v["hello"] else None
    return Response({"sent": sent})


class PriceAlertSerializer(serializers.ModelSerializer):
    farm = OrgOwnedPrimaryKeyField(queryset=Farm.objects.all(), org_lookup="organization_id")
    crop_name = serializers.CharField(source="crop.name", read_only=True)

    class Meta:
        model = PriceAlert
        fields = ["id", "farm", "crop", "crop_name", "below", "price_npr_per_kg"]
        extra_kwargs = {"price_npr_per_kg": {"min_value": Decimal("1")}, "below": {"required": True}}
        validators = [serializers.UniqueTogetherValidator(
            queryset=PriceAlert.objects.all(), fields=["farm", "crop", "below"], message="This crop already has such an alert. Change that one.")]


class PriceAlertViewSet(OrgScopedViewSet):
    queryset = PriceAlert.objects.select_related("farm", "crop")
    serializer_class = PriceAlertSerializer
    filterset_fields = ["farm"]
    read_roles = EDITORS
