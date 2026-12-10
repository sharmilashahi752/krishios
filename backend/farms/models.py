from django.db import models

from accounts.models import Organization

# Nepali land units, in hectares (1 ropani = 508.72 m², 1 bigha = 6,772.63 m²,
# 1 kattha = 338.63 m², 1 aana = 31.80 m²).
LAND_UNITS_HA = {
    "ha": 1.0,
    "ropani": 0.050872,
    "aana": 0.0031795,
    "bigha": 0.677263,
    "kattha": 0.0338632,
}


class Farm(models.Model):
    class LandUnit(models.TextChoices):
        HECTARE = "ha", "Hectare"
        ROPANI = "ropani", "Ropani"
        BIGHA = "bigha", "Bigha"
        KATTHA = "kattha", "Kattha"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="farms")
    name = models.CharField(max_length=150)
    district = models.CharField(max_length=80, blank=True)
    municipality = models.CharField(max_length=120, blank=True)
    preferred_land_unit = models.CharField(max_length=10, choices=LandUnit.choices, default=LandUnit.ROPANI)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def total_area_ha(self):
        return sum(f.area_ha for f in self.fields.all())


class Field(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="fields")
    name = models.CharField(max_length=100)
    area_ha = models.FloatField(help_text="Stored in hectares; the UI converts local units.")
    irrigated = models.BooleanField(default=True)
    soil_type = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.farm} / {self.name}"
