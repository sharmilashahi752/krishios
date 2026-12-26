from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        from django.db.models import FloatField
        from rest_framework.serializers import ModelSerializer

        from config.numbers import SaneFloatField

        ModelSerializer.serializer_field_mapping[FloatField] = SaneFloatField
