from rest_framework import serializers

from .models import Payment, PlanTier, PlatformSettings
from .services import FREE, price


class PlanTierSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanTier
        fields = ["id", "code", "name", "price_month_npr", "price_year_npr", "max_farms", "max_members", "max_documents",
                  "ai_questions", "leaf_photos"]
        read_only_fields = ["id", "code"]


class PaymentSerializer(serializers.ModelSerializer):
    tier = serializers.SlugRelatedField(slug_field="code", queryset=PlanTier.objects.exclude(code=FREE))
    tier_name = serializers.CharField(source="tier.name", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "number", "organization", "organization_name", "tier", "tier_name", "period", "amount_npr", "method",
                  "reference", "status", "reason", "created_at", "reviewed_at", "paid_until"]
        read_only_fields = ["organization", "amount_npr", "status", "reason", "created_at", "reviewed_at", "paid_until"]

    def validate_reference(self, v):
        return " ".join(v.split())

    def validate(self, attrs):
        if price(attrs["tier"], attrs["period"]) <= 0:
            raise serializers.ValidationError("This plan has no price for that period.")
        # Cash has a person's name as its reference, which may well repeat.
        if attrs["method"] != Payment.Method.CASH and Payment.objects.filter(
                method=attrs["method"], reference__iexact=attrs["reference"]).exclude(status=Payment.Status.REJECTED).exists():
            raise serializers.ValidationError({"reference": "This transaction code was already sent."})
        return attrs


class PlatformSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSettings
        fields = ["payment_instructions", "support_contact"]
