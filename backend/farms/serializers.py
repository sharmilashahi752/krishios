from rest_framework import serializers

from accounts.permissions import org_ids_for

from .models import LAND_UNITS_HA, Farm, Field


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
