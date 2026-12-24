from rest_framework import serializers

from .market import headline
from .models import Crop, MarketPrice, TaskTemplate


class TaskTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskTemplate
        fields = ["id", "crop", "title", "day_offset"]


class MarketPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketPrice
        fields = ["id", "crop", "date", "market", "commodity", "min_npr_per_kg", "max_npr_per_kg", "avg_npr_per_kg"]


class CropSerializer(serializers.ModelSerializer):
    net_return_per_ha = serializers.FloatField(read_only=True)
    break_even_price = serializers.SerializerMethodField()
    task_templates = TaskTemplateSerializer(many=True, read_only=True)
    latest_market_price = serializers.SerializerMethodField()

    class Meta:
        model = Crop
        fields = [
            "id", "name", "name_ne", "family", "expected_yield_kg_per_ha", "expected_price_npr_per_kg",
            "cost_npr_per_ha", "water_m3_per_ha", "labour_days_per_ha", "duration_days", "seasons",
            "needs_irrigation", "source", "source_date", "reviewed", "active", "updated_at",
            "net_return_per_ha", "break_even_price", "task_templates", "latest_market_price",
        ]

    def get_break_even_price(self, obj):
        if obj.expected_yield_kg_per_ha > 0:
            return round(obj.cost_npr_per_ha / obj.expected_yield_kg_per_ha, 2)
        return None

    def get_latest_market_price(self, obj):
        """The newest day's average over the varieties, see market.headline."""
        newest = obj.market_prices.first()  # not prefetched: a loaded history has thousands per crop
        if newest is None:
            return None
        rows = list(obj.market_prices.filter(date=newest.date, market=newest.market))
        return {"date": newest.date, "market": newest.market, "avg_npr_per_kg": headline(rows)}

    def validate_seasons(self, value):
        allowed = set(Crop.Season.values)
        if not isinstance(value, list) or not set(value) <= allowed:
            raise serializers.ValidationError(f"Use a list from {sorted(allowed)}.")
        return value
