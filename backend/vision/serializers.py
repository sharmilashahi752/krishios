from rest_framework import serializers

from crops.models import Crop
from diary.serializers import CycleField, FarmField

from .models import Disease, Inspection


MAX_PIXELS = 64_000_000


def check_photo(f):
    if f.size > 8 * 1024 * 1024:
        raise serializers.ValidationError("Photo must be smaller than 8 MB.")
    # A small file can unpack to gigabytes and stop the server. Phones make up to 50 megapixels.
    if f.image.width * f.image.height > MAX_PIXELS:
        raise serializers.ValidationError("This photo has too many pixels. Choose a smaller size in the camera settings.")
    return f


class PhotoSerializer(serializers.Serializer):
    image = serializers.ImageField()
    validate_image = staticmethod(check_photo)


class DiseaseSerializer(serializers.ModelSerializer):
    crop_name = serializers.CharField(source="crop.name", read_only=True, default=None)

    class Meta:
        model = Disease
        fields = ["id", "crop", "crop_name", "label", "name", "name_ne", "is_healthy", "pathogen", "symptoms",
                  "management", "prevention", "severity", "source"]


class InspectionSerializer(serializers.ModelSerializer):
    farm = FarmField()
    cycle = CycleField(required=False, allow_null=True)
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all(), required=False, allow_null=True)
    crop_name = serializers.CharField(source="crop.name", read_only=True, default=None)
    disease_detail = DiseaseSerializer(source="disease", read_only=True)
    corrected_disease_name = serializers.CharField(source="corrected_disease.name", read_only=True, default=None)
    created_by_name = serializers.SerializerMethodField()
    image = serializers.ImageField(write_only=True)
    image_url = serializers.SerializerMethodField()
    reasons = serializers.SerializerMethodField()

    class Meta:
        model = Inspection
        fields = ["id", "farm", "cycle", "crop", "crop_name", "image", "image_url", "status", "disease", "disease_detail",
                  "predicted_label", "confidence", "top_k", "quality", "model_version", "notes", "feedback",
                  "corrected_disease", "corrected_disease_name", "created_by_name", "created_at", "reasons", "second_opinion"]
        read_only_fields = ["status", "disease", "predicted_label", "confidence", "top_k", "quality", "model_version",
                            "feedback", "corrected_disease", "second_opinion"]

    def get_created_by_name(self, o):
        return (o.created_by.first_name or o.created_by.username) if o.created_by else None

    def get_image_url(self, o):
        return f"/inspections/{o.id}/image/"

    def get_reasons(self, o):
        return (o.quality or {}).get("reasons", [])

    validate_image = staticmethod(check_photo)

    def validate(self, attrs):
        cycle = attrs.get("cycle")
        if cycle and cycle.farm_id != attrs["farm"].id:
            raise serializers.ValidationError({"cycle": "This crop cycle is on another farm."})
        if cycle and not attrs.get("crop"):
            attrs["crop"] = cycle.crop
        return attrs


class FeedbackSerializer(serializers.Serializer):
    feedback = serializers.ChoiceField(choices=["correct", "wrong", ""])
    corrected_disease = serializers.PrimaryKeyRelatedField(queryset=Disease.objects.all(), required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)
