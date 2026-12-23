from django.conf import settings
from django.db import models

from crops.models import Crop
from farms.models import Farm


class Plan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        ARCHIVED = "archived", "Archived"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="plans")
    name = models.CharField(max_length=120)
    season = models.CharField(max_length=10, choices=Crop.Season.choices)
    start_date = models.DateField()
    # Limits (all stored in base units)
    land_ha = models.FloatField()
    budget_npr = models.FloatField()
    water_m3 = models.FloatField(null=True, blank=True, help_text="Empty = water is not limiting")
    labour_days = models.FloatField(null=True, blank=True, help_text="Empty = labour is not limiting")
    max_share = models.FloatField(default=1.0, help_text="Max fraction of land for any one crop (0–1)")
    risk_goal = models.CharField(max_length=10, default="profit", choices=[
        ("profit", "Highest expected profit"), ("balanced", "Balanced"), ("safe", "Safer in a bad season")])
    # Result
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    solver_status = models.CharField(max_length=20, blank=True)
    solver_message = models.CharField(max_length=255, blank=True)
    expected_revenue = models.FloatField(default=0)
    expected_cost = models.FloatField(default=0)
    expected_profit = models.FloatField(default=0)
    usage = models.JSONField(default=dict, blank=True)
    risk = models.JSONField(default=dict, blank=True, help_text="Simulated profit spread of the plan when it was made")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.farm} – {self.name}"


class PlanItem(models.Model):
    """One crop in a plan. Assumptions are copied from the crop when the plan is
    made, so later changes to crop data do not silently change old plans."""

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="items")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    price_npr_per_kg = models.FloatField()
    yield_kg_per_ha = models.FloatField()
    cost_npr_per_ha = models.FloatField()
    water_m3_per_ha = models.FloatField()
    labour_days_per_ha = models.FloatField()
    min_area_ha = models.FloatField(default=0)
    max_area_ha = models.FloatField(null=True, blank=True)
    suitable = models.BooleanField(default=True)
    suitability_note = models.CharField(max_length=200, blank=True)
    field_areas = models.JSONField(default=list, blank=True, help_text="From the rotation planner: [[field id, ha]]")
    # Result
    area_ha = models.FloatField(default=0)
    expected_revenue = models.FloatField(default=0)
    expected_cost = models.FloatField(default=0)
    expected_profit = models.FloatField(default=0)

    class Meta:
        ordering = ["-area_ha", "crop__name"]
        constraints = [models.UniqueConstraint(fields=["plan", "crop"], name="unique_plan_crop")]

    @property
    def expected_yield_kg(self):
        return self.yield_kg_per_ha * self.area_ha
