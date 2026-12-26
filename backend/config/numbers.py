from rest_framework import serializers

MAX = 1_000_000_000


class SaneFloatField(serializers.FloatField):
    """Used for every FloatField of a model. Two numbers near the limit of a float add up to infinity,
    and then no page that shows the sum opens any more."""

    def to_internal_value(self, data):
        v = super().to_internal_value(data)
        if abs(v) > MAX:
            raise serializers.ValidationError("This number is too big.")
        return v
