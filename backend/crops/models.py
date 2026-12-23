from django.db import models


class Crop(models.Model):
    """Reference coefficients for one crop, maintained by platform admins.

    All values are per hectare for one growing season. They are estimates and
    keep their source and date so the UI can show how old the data is.
    """

    class Season(models.TextChoices):
        WINTER = "winter", "Winter (Oct–Feb)"
        SPRING = "spring", "Spring (Feb–May)"
        SUMMER = "summer", "Summer/Monsoon (Jun–Sep)"

    name = models.CharField(max_length=60, unique=True)
    name_ne = models.CharField("Nepali name", max_length=60, blank=True)
    family = models.CharField(max_length=40, blank=True, help_text="Plant family. Crops of one family share soil diseases, so they are rotated.")
    expected_yield_kg_per_ha = models.FloatField(help_text="Marketable yield")
    expected_price_npr_per_kg = models.FloatField(help_text="Farm-gate estimate, not Kalimati wholesale")
    cost_npr_per_ha = models.FloatField(help_text="Included production cost")
    water_m3_per_ha = models.FloatField()
    labour_days_per_ha = models.FloatField(help_text="Person-days")
    duration_days = models.PositiveIntegerField(default=90)
    seasons = models.JSONField(default=list, help_text='e.g. ["winter", "spring"]')
    needs_irrigation = models.BooleanField(default=True)
    source = models.CharField(max_length=255, blank=True)
    source_date = models.DateField(null=True, blank=True)
    reviewed = models.BooleanField(default=False, help_text="Checked by an expert")
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def net_return_per_ha(self):
        return self.expected_price_npr_per_kg * self.expected_yield_kg_per_ha - self.cost_npr_per_ha


class TaskTemplate(models.Model):
    """Standard tasks created when a plan is approved, e.g. 'Transplant seedlings' on day 25."""

    crop = models.ForeignKey(Crop, on_delete=models.CASCADE, related_name="task_templates")
    title = models.CharField(max_length=120)
    day_offset = models.IntegerField(help_text="Days after the crop cycle starts")

    class Meta:
        ordering = ["crop", "day_offset"]

    def __str__(self):
        return f"{self.crop}: day {self.day_offset} {self.title}"


class MarketPrice(models.Model):
    """Dated price observations (e.g. Kalimati wholesale), kept separate from
    the farm-gate estimate used by the planner."""

    crop = models.ForeignKey(Crop, on_delete=models.CASCADE, related_name="market_prices")
    date = models.DateField()
    market = models.CharField(max_length=80, default="Kalimati (wholesale)")
    commodity = models.CharField(max_length=80, blank=True, help_text="Variety as the market lists it")
    min_npr_per_kg = models.FloatField()
    max_npr_per_kg = models.FloatField()
    avg_npr_per_kg = models.FloatField()
    source = models.CharField(max_length=80, blank=True, help_text="Who collected it, when it was loaded from a file; empty = from the market itself")

    class Meta:
        ordering = ["-date", "commodity"]
        constraints = [models.UniqueConstraint(fields=["crop", "date", "market", "commodity"], name="unique_market_price")]
