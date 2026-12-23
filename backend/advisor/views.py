import logging

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action, api_view, throttle_classes
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from accounts.models import Membership
from accounts.permissions import EDITORS, role_in
from billing import services as billing
from config.throttles import AIThrottle
from farms.models import Farm

from . import brief, signals
from .models import Brief, Notification
from .notify import sync

log = logging.getLogger(__name__)


class AIUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "The AI service did not answer. Your allowance was not used. Try again in a few minutes."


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
