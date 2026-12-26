from decimal import Decimal

from rest_framework import serializers

from farms.models import Farm
from farms.serializers import OrgOwnedPrimaryKeyField

from .models import PriceAlert


class PriceAlertSerializer(serializers.ModelSerializer):
    farm = OrgOwnedPrimaryKeyField(queryset=Farm.objects.all(), org_lookup="organization_id")
    crop_name = serializers.CharField(source="crop.name", read_only=True)

    class Meta:
        model = PriceAlert
        fields = ["id", "farm", "crop", "crop_name", "below", "price_npr_per_kg"]
        extra_kwargs = {"price_npr_per_kg": {"min_value": Decimal("1")}, "below": {"required": True}}
        validators = [serializers.UniqueTogetherValidator(
            queryset=PriceAlert.objects.all(), fields=["farm", "crop", "below"], message="This crop already has such an alert. Change that one.")]
