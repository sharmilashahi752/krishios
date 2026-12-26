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


class SoilTest(models.Model):
    """The numbers a soil laboratory gave for one field, copied as they are. KrishiOS does not
    judge them: no official Nepali chart for low, medium and high was found."""

    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name="soil_tests")
    date = models.DateField()
    lab = models.CharField(max_length=120, blank=True)
    ph = models.FloatField(null=True, blank=True)
    organic_matter_pct = models.FloatField(null=True, blank=True)
    nitrogen_pct = models.FloatField(null=True, blank=True)
    phosphorus_kg_ha = models.FloatField(null=True, blank=True)
    potash_kg_ha = models.FloatField(null=True, blank=True)
    # The dose the laboratory or a technician advised, for one unit of land.
    dose_crop = models.CharField(max_length=60, blank=True)
    dose_n_kg = models.FloatField(null=True, blank=True)
    dose_p_kg = models.FloatField(null=True, blank=True)
    dose_k_kg = models.FloatField(null=True, blank=True)
    dose_per = models.CharField(max_length=10, choices=[(u, u) for u in LAND_UNITS_HA], default="ha")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.field.name}: soil test"


class Sensor(models.Model):
    """A soil moisture sensor in a field (sensors.py). The last values are kept here too, so no page has to search the readings."""

    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name="sensors")
    name = models.CharField(max_length=60)
    key_hash = models.CharField(max_length=64, unique=True, null=True, editable=False)
    dry_raw = models.FloatField(null=True, blank=True, help_text="What the board reads in dry soil")
    wet_raw = models.FloatField(null=True, blank=True, help_text="What the board reads just after watering")
    water_below_pct = models.FloatField(null=True, blank=True, help_text="The farmer's own limit")
    last_raw = models.FloatField(null=True, editable=False)
    last_pct = models.FloatField(null=True, editable=False)
    last_temperature_c = models.FloatField(null=True, editable=False)
    dry_since = models.DateTimeField(null=True, blank=True, editable=False, help_text="Start of this dry spell; each spell is told")
    last_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        ordering = ["field__name", "name", "id"]

    def __str__(self):
        return f"{self.name} ({self.field.name})"


class SensorReading(models.Model):
    sensor = models.ForeignKey(Sensor, on_delete=models.CASCADE, related_name="readings")
    at = models.DateTimeField()
    moisture_pct = models.FloatField(null=True)
    temperature_c = models.FloatField(null=True)

    class Meta:
        ordering = ["-at"]
        indexes = [models.Index(fields=["sensor", "-at"])]

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M}"
