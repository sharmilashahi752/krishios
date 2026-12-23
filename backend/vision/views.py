from django.db import transaction
from django.http import FileResponse
from rest_framework import viewsets
from rest_framework.decorators import action, api_view
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from accounts.permissions import EDITORS, WORKER, IsStaffOrReadOnly, audit, require_role

from advisor.notify import tell_editors
from billing import services as billing
from farms.scoping import OrgScopedViewSet

from . import classifier
from .models import Disease, Inspection
from .serializers import DiseaseSerializer, FeedbackSerializer, InspectionSerializer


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
        with transaction.atomic():  # after the slow model run, so others can save meanwhile
            obj = serializer.save(created_by=self.request.user, status=p.status, predicted_label=p.label,
                                  confidence=p.confidence, top_k=p.top_k, quality=quality,
                                  model_version=p.model_version, disease=disease,
                                  crop=crop or (disease.crop if disease else None))
            audit(self.request.user, org_id, "create", obj, f"Leaf photo checked: {p.label or p.status}")
            tell_editors(obj)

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


@api_view(["GET"])
def model_status(request):
    return Response(classifier.status())
