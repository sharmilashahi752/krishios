import logging

from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from accounts.permissions import EDITORS, WORKER, IsStaffOrReadOnly, audit, require_role

from advisor.notify import tell_editors
from config.exceptions import AIUnavailable
from billing import services as billing
from config.throttles import AIThrottle
from farms.models import Farm
from farms.scoping import AlreadySent, OrgScopedViewSet

from . import classifier, nearby, second_opinion
from .models import Disease, Inspection
from .serializers import DiseaseSerializer, FeedbackSerializer, InspectionSerializer

log = logging.getLogger(__name__)


class DiseaseViewSet(viewsets.ModelViewSet):
    """Shared disease library. Everyone reads; platform admins edit."""

    queryset = Disease.objects.select_related("crop")
    serializer_class = DiseaseSerializer
    permission_classes = [IsStaffOrReadOnly]
    filterset_fields = ["crop", "is_healthy"]


class InspectionViewSet(OrgScopedViewSet):
    """Upload a leaf photo -> stored privately and classified. Every farm
    member (workers too) can check photos; owners/managers can delete them
    and give feedback on whether the result was right."""

    queryset = Inspection.objects.select_related("crop", "disease__crop", "corrected_disease", "created_by")
    serializer_class = InspectionSerializer
    filterset_fields = ["farm", "cycle", "status", "crop"]
    write_roles = EDITORS | {WORKER}
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "delete"]
    marks_sent_itself = True

    def perform_create(self, serializer):
        org_id = serializer.validated_data["farm"].organization_id
        require_role(self.request.user, org_id, self.write_roles)
        upload = serializer.validated_data["image"]
        data = upload.read()
        upload.seek(0)
        crop = serializer.validated_data.get("crop")
        if not billing.consume(org_id, "leaf_photos"):
            raise billing.LimitReached("leaf_photos", billing.tier_of(org_id).leaf_photos)
        try:
            p = classifier.predict(data, crop.name if crop else None)
        except Exception:
            billing.refund(org_id, "leaf_photos")
            raise
        if p.status in ("no_model", "failed"):  # no answer, no charge
            billing.refund(org_id, "leaf_photos")
        disease = Disease.objects.filter(label=p.label).first() if p.label else None
        quality = {**p.quality, "reasons": p.reasons}
        try:
            with transaction.atomic():  # after the slow model run, so others can save meanwhile
                self.mark_sent()
                obj = serializer.save(created_by=self.request.user, status=p.status, predicted_label=p.label,
                                      confidence=p.confidence, top_k=p.top_k, quality=quality,
                                      model_version=p.model_version, disease=disease,
                                      crop=crop or (disease.crop if disease else None))
                audit(self.request.user, org_id, "create", obj, f"Leaf photo checked: {p.label or p.status}")
                tell_editors(obj)
        except AlreadySent:
            if p.status not in ("no_model", "failed"):
                billing.refund(org_id, "leaf_photos")
            raise

    def perform_destroy(self, instance):
        require_role(self.request.user, instance.farm.organization_id, EDITORS)
        super().perform_destroy(instance)

    @action(detail=True, methods=["get"])
    def image(self, request, pk=None):
        """The photo itself, only for members of the farm's organization."""
        obj = self.get_object()
        return FileResponse(obj.image.open("rb"))

    @action(detail=True, methods=["post"])
    def feedback(self, request, pk=None):
        obj = self.get_object()
        require_role(request.user, obj.farm.organization_id, EDITORS)
        s = FeedbackSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        obj.feedback = s.validated_data["feedback"]
        obj.corrected_disease = s.validated_data.get("corrected_disease")
        if "notes" in s.validated_data:
            obj.notes = s.validated_data["notes"]
        obj.save(update_fields=["feedback", "corrected_disease", "notes"])
        audit(request.user, obj.farm.organization_id, "update", obj, f"Feedback: {obj.feedback or 'cleared'}")
        return Response(InspectionSerializer(obj, context={"request": request}).data)


    @action(detail=True, methods=["post"], url_path="second-opinion", throttle_classes=[AIThrottle])
    def second_opinion(self, request, pk=None):
        """Ask Gemini to look at this photo too. The photo goes to Google, so only a person's
        own press on the button starts it. Uses one AI question of the business."""
        obj = self.get_object()
        org = obj.farm.organization_id
        require_role(request.user, org, self.write_roles)
        if not second_opinion.available():
            raise ValidationError({"detail": "The AI service is not set up on this server."})
        if obj.status == Inspection.Status.FAILED:
            raise ValidationError({"detail": "This photo could not be read. Take another one."})
        if not billing.consume(org, "ai_questions"):
            raise billing.LimitReached("ai_questions", billing.tier_of(org).ai_questions)
        try:
            with obj.image.open("rb") as f:
                obj.second_opinion = second_opinion.ask(f.read(), obj.crop, "ne" if request.data.get("lang") == "ne" else "en")
        except Exception as e:
            billing.refund(org, "ai_questions")
            if isinstance(e, second_opinion.OpinionFailed):
                log.warning("Second opinion for photo %s failed: %s", obj.id, e)
                raise AIUnavailable from e
            raise
        obj.save(update_fields=["second_opinion"])
        audit(request.user, org, "update", obj, f"Second opinion from Gemini: {obj.second_opinion['answer']}")
        return Response(self.get_serializer(obj).data)


@api_view(["GET"])
def model_status(request):
    return Response({**classifier.status(), "second_opinion": second_opinion.available()})


@api_view(["GET"])
def nearby_diseases(request, farm_id):
    farm = get_object_or_404(Farm.objects.select_related("organization"), id=farm_id, organization__memberships__user=request.user)
    return Response({"joined": farm.organization.share_diseases, "district": farm.district, "days": nearby.DAYS,
                     "min_farms": nearby.MIN_BUSINESSES, "rows": nearby.nearby(farm)})
