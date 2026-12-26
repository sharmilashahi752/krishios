from rest_framework import serializers

from accounts.permissions import org_ids_for

from .models import LAND_UNITS_HA, Farm, Field, Sensor, SoilTest


class OrgOwnedPrimaryKeyField(serializers.PrimaryKeyRelatedField):
    """A foreign key that only accepts objects from the user's organizations,
    so a record can never point into another tenant."""

    def __init__(self, *args, org_lookup="organization_id", **kwargs):
        self.org_lookup = org_lookup
        super().__init__(*args, **kwargs)

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        if request is None:
            return qs.none()
        return qs.filter(**{f"{self.org_lookup}__in": org_ids_for(request.user)})


class FieldSerializer(serializers.ModelSerializer):
    farm = OrgOwnedPrimaryKeyField(queryset=Farm.objects.all())

    class Meta:
        model = Field
        fields = ["id", "farm", "name", "area_ha", "irrigated", "soil_type"]

    def validate_area_ha(self, v):
        if v <= 0:
            raise serializers.ValidationError("Area must be more than zero.")
        return v


class SoilTestSerializer(serializers.ModelSerializer):
    field = OrgOwnedPrimaryKeyField(queryset=Field.objects.all(), org_lookup="farm__organization_id")
    field_name = serializers.CharField(source="field.name", read_only=True)

    class Meta:
        model = SoilTest
        fields = ["id", "field", "field_name", "date", "lab", "ph", "organic_matter_pct", "nitrogen_pct", "phosphorus_kg_ha",
                  "potash_kg_ha", "dose_crop", "dose_n_kg", "dose_p_kg", "dose_k_kg", "dose_per", "notes"]
        # Wide enough for any soil, narrow enough to catch a number typed in the wrong box.
        extra_kwargs = {
            "ph": {"min_value": 3, "max_value": 11}, "organic_matter_pct": {"min_value": 0, "max_value": 100},
            "nitrogen_pct": {"min_value": 0, "max_value": 10}, "phosphorus_kg_ha": {"min_value": 0, "max_value": 5000},
            "potash_kg_ha": {"min_value": 0, "max_value": 10000},
            **{f"dose_{x}_kg": {"min_value": 0, "max_value": 1000} for x in "npk"},
        }

    def validate_date(self, v):
        from diary.serializers import HappenedMixin

        return HappenedMixin.validate_date(self, v)

    def validate(self, attrs):
        got = {**{f: getattr(self.instance, f, None) for f in self.NUMBERS}, **attrs}
        if all(got.get(f) is None for f in self.NUMBERS):
            raise serializers.ValidationError("Fill in at least one number from the soil test.")
        return attrs

    NUMBERS = ("ph", "organic_matter_pct", "nitrogen_pct", "phosphorus_kg_ha", "potash_kg_ha", "dose_n_kg", "dose_p_kg", "dose_k_kg")


class SensorSerializer(serializers.ModelSerializer):
    field = OrgOwnedPrimaryKeyField(queryset=Field.objects.all(), org_lookup="farm__organization_id")
    field_name = serializers.CharField(source="field.name", read_only=True)

    class Meta:
        model = Sensor
        fields = ["id", "field", "field_name", "name", "dry_raw", "wet_raw", "water_below_pct", "last_raw", "last_pct", "last_temperature_c", "last_at"]
        read_only_fields = ["last_raw", "last_pct", "last_temperature_c", "last_at"]
        extra_kwargs = {"water_below_pct": {"min_value": 1, "max_value": 99}}

    def validate(self, attrs):
        dry, wet = (attrs.get(k, getattr(self.instance, k, None)) for k in ("dry_raw", "wet_raw"))
        if dry is not None and dry == wet:
            raise serializers.ValidationError({"wet_raw": "The reading in wet soil must differ from the one in dry soil."})
        return attrs


class FarmSerializer(serializers.ModelSerializer):
    fields = FieldSerializer(many=True, read_only=True)
    total_area_ha = serializers.FloatField(read_only=True)
    irrigated_area_ha = serializers.SerializerMethodField()
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    my_role = serializers.SerializerMethodField()

    class Meta:
        model = Farm
        fields = [
            "id", "organization", "organization_name", "name", "district", "municipality",
            "preferred_land_unit", "notes", "created_at", "fields", "total_area_ha",
            "irrigated_area_ha", "my_role",
        ]
        read_only_fields = ["id", "created_at"]

    def get_fields(self):
        f = super().get_fields()
        request = self.context.get("request")
        from accounts.models import Organization

        qs = Organization.objects.filter(id__in=org_ids_for(request.user)) if request else Organization.objects.none()
        f["organization"] = serializers.PrimaryKeyRelatedField(queryset=qs)
        return f

    def get_irrigated_area_ha(self, obj):
        return sum(f.area_ha for f in obj.fields.all() if f.irrigated)

    def get_my_role(self, obj):
        request = self.context.get("request")
        return obj.organization.memberships.filter(user=request.user).values_list("role", flat=True).first()


class LandUnitsSerializer(serializers.Serializer):
    units = serializers.DictField(child=serializers.FloatField(), default=LAND_UNITS_HA)
