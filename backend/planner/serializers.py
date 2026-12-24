from rest_framework import serializers

from crops.models import Crop
from farms.models import Farm, Field
from farms.serializers import OrgOwnedPrimaryKeyField

from .models import Plan, PlanItem


class CropChoiceSerializer(serializers.Serializer):
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all())
    include = serializers.BooleanField(required=False, default=True)
    price_npr_per_kg = serializers.FloatField(required=False, allow_null=True, min_value=0)
    yield_kg_per_ha = serializers.FloatField(required=False, allow_null=True, min_value=0)
    cost_npr_per_ha = serializers.FloatField(required=False, allow_null=True, min_value=0)
    min_area_ha = serializers.FloatField(required=False, allow_null=True, min_value=0)
    max_area_ha = serializers.FloatField(required=False, allow_null=True, min_value=0)


class PlanInputSerializer(serializers.Serializer):
    farm = OrgOwnedPrimaryKeyField(queryset=Farm.objects.all())
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    season = serializers.ChoiceField(choices=Crop.Season.choices)
    start_date = serializers.DateField()
    land_ha = serializers.FloatField(min_value=0.0001)
    budget_npr = serializers.FloatField(min_value=0)
    water_m3 = serializers.FloatField(required=False, allow_null=True, min_value=0)
    labour_days = serializers.FloatField(required=False, allow_null=True, min_value=0)
    max_share = serializers.FloatField(required=False, default=1.0, min_value=0.05, max_value=1.0)
    risk_goal = serializers.ChoiceField(choices=["profit", "balanced", "safe"], required=False, default="profit")
    crops = CropChoiceSerializer(many=True, required=False)

    def validate(self, attrs):
        if not attrs.get("crops"):
            attrs["crops"] = [{"crop": c} for c in Crop.objects.filter(active=True)]
        ids = [c["crop"].id for c in attrs["crops"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"crops": "Each crop can appear only once."})
        if not attrs.get("name"):
            attrs["name"] = f"{attrs['season'].title()} plan {attrs['start_date']:%Y-%m-%d}"
        return attrs


class RotationInputSerializer(serializers.Serializer):
    farm = OrgOwnedPrimaryKeyField(queryset=Farm.objects.all())
    seasons_ahead = serializers.ChoiceField(choices=[3, 6], required=False, default=3)
    rest = serializers.ChoiceField(choices=[1, 2], required=False, default=2)
    budget_npr = serializers.FloatField(min_value=0)
    labour_days = serializers.FloatField(required=False, allow_null=True, min_value=0)
    max_share = serializers.FloatField(required=False, default=1.0, min_value=0.05, max_value=1.0)
    use_own = serializers.BooleanField(required=False, default=False)
    use_months = serializers.BooleanField(required=False, default=False)
    save = serializers.BooleanField(required=False, default=False)


class PlanItemSerializer(serializers.ModelSerializer):
    crop_name = serializers.CharField(source="crop.name", read_only=True)
    expected_yield_kg = serializers.FloatField(read_only=True)
    break_even_price = serializers.SerializerMethodField()
    net_return_per_ha = serializers.SerializerMethodField()

    class Meta:
        model = PlanItem
        exclude = ["plan"]

    def get_break_even_price(self, obj):
        return obj.cost_npr_per_ha / obj.yield_kg_per_ha if obj.yield_kg_per_ha > 0 else None

    def get_net_return_per_ha(self, obj):
        return obj.price_npr_per_kg * obj.yield_kg_per_ha - obj.cost_npr_per_ha


class PlanSerializer(serializers.ModelSerializer):
    items = PlanItemSerializer(many=True, read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default=None)
    approved_by_name = serializers.CharField(source="approved_by.username", read_only=True, default=None)

    class Meta:
        model = Plan
        fields = "__all__"
        read_only_fields = [f.name for f in Plan._meta.fields if f.name not in ("name",)]


class ApproveSerializer(serializers.Serializer):
    """Optional: which field each crop goes on, as {crop_id: field_id}."""

    fields = serializers.DictField(child=serializers.IntegerField(), required=False)

    def validate_fields(self, value):
        plan = self.context["plan"]
        out = {}
        for crop_id, field_id in value.items():
            field = Field.objects.filter(id=field_id, farm=plan.farm).first()
            if field is None:
                raise serializers.ValidationError(f"Field {field_id} is not on this farm.")
            out[int(crop_id)] = field
        return out
