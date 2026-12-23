from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from crops.models import Crop
from diary.models import CropCycle
from farms.models import Farm


class Disease(models.Model):
    """Shared reference data: one class the disease model can predict, with guidance.

    `label` must match a class name in ml_models/labels.json (e.g. "Tomato___Early_blight")."""

    crop = models.ForeignKey(Crop, null=True, blank=True, on_delete=models.SET_NULL, related_name="diseases")
    label = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=100)
    name_ne = models.CharField("Nepali name", max_length=100, blank=True)
    is_healthy = models.BooleanField(default=False)
    pathogen = models.CharField(max_length=120, blank=True)
    symptoms = models.TextField(blank=True)
    management = models.TextField(blank=True)
    prevention = models.TextField(blank=True)
    severity = models.CharField(max_length=10, choices=[("low", "Low"), ("medium", "Medium"), ("high", "High")], default="medium")
    source = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["crop__name", "is_healthy", "name"]

    def __str__(self):
        return f"{self.crop.name if self.crop else '?'}: {self.name}"


class Inspection(models.Model):
    """One photo checked by the disease model. Private to the farm's organization."""

    class Status(models.TextChoices):
        CONFIDENT = "confident", "Confident result"
        UNCERTAIN = "uncertain", "Uncertain: inspect further"
        NO_MODEL = "no_model", "Model not installed"
        FAILED = "failed", "Could not read image"

    class Feedback(models.TextChoices):
        NONE = "", "Not reviewed"
        CORRECT = "correct", "Confirmed correct"
        WRONG = "wrong", "Marked wrong"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="inspections")
    cycle = models.ForeignKey(CropCycle, null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections")
    crop = models.ForeignKey(Crop, null=True, blank=True, on_delete=models.SET_NULL)
    image = models.ImageField(upload_to="inspections/%Y/%m/")
    status = models.CharField(max_length=10, choices=Status.choices)
    disease = models.ForeignKey(Disease, null=True, blank=True, on_delete=models.SET_NULL)
    predicted_label = models.CharField(max_length=100, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    top_k = models.JSONField(default=list, blank=True)
    quality = models.JSONField(default=dict, blank=True, help_text="Image checks: size, brightness, sharpness")
    model_version = models.CharField(max_length=60, blank=True)
    notes = models.TextField(blank=True)
    feedback = models.CharField(max_length=8, choices=Feedback.choices, blank=True, default="")
    corrected_disease = models.ForeignKey(Disease, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    second_opinion = models.JSONField(null=True, blank=True, help_text="What Gemini saw, only when someone asked for it")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Inspection {self.pk} ({self.predicted_label or self.status})"


@receiver(post_delete, sender=Inspection)
def delete_file(instance, **kwargs):
    """Also runs when the whole farm or business is deleted, so no private file stays behind."""
    if instance.image:
        transaction.on_commit(lambda: instance.image.storage.delete(instance.image.name))
