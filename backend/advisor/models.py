from django.conf import settings
from django.db import models

from accounts.models import Organization
from farms.models import Farm


class Notification(models.Model):
    """One message in one person's bell. The app writes the sentence from `code` and `params`
    in the reader's language."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    organization = models.ForeignKey(Organization, null=True, on_delete=models.CASCADE, related_name="+")
    farm = models.ForeignKey(Farm, null=True, on_delete=models.CASCADE, related_name="+")
    # Set for messages with money in them, so someone made a worker later cannot read old ones.
    editors_only = models.BooleanField(default=False)
    code = models.CharField(max_length=30)
    params = models.JSONField(default=dict)
    level = models.CharField(max_length=5, default="blue")
    link = models.CharField(max_length=120, blank=True)
    key = models.CharField(max_length=160, help_text="The same message is sent to a person once")
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="notify_once")]


class PushDevice(models.Model):
    """A phone or computer that shows alerts while KrishiOS is closed (push.py)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_devices")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=100)
    auth = models.CharField(max_length=40)
    lang = models.CharField(max_length=2, default="en")
    created_at = models.DateTimeField(auto_now_add=True)


class Brief(models.Model):
    """The plan for the day that the AI wrote. One per farm, day, language and audience:
    owners and managers share one with money in it, workers share one without."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="briefs")
    date = models.DateField()
    lang = models.CharField(max_length=2)
    for_editors = models.BooleanField()
    content = models.TextField()
    citations = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["farm", "date", "lang", "for_editors"], name="one_brief_a_day")]


class SeasonReview(models.Model):
    """What the AI wrote about one crop season (season.py). For owners and managers."""

    cycle = models.ForeignKey("diary.CropCycle", on_delete=models.CASCADE, related_name="reviews")
    lang = models.CharField(max_length=2)
    content = models.TextField()
    citations = models.JSONField(default=list)
    strange_numbers = models.JSONField(default=list, help_text="Numbers in the text that are not in the records")
    figures_mark = models.CharField(max_length=64, help_text="Of the figures it was written from")
    created_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cycle", "lang"], name="one_review_a_season")]


class PriceAlert(models.Model):
    """Tell this farm when the Kalimati average of a crop reaches a price (prices.py)."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="price_alerts")
    crop = models.ForeignKey("crops.Crop", on_delete=models.CASCADE, related_name="+")
    below = models.BooleanField(default=False, help_text="Tell when the price falls to this, not when it rises to it")
    price_npr_per_kg = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["crop__name", "below"]
        constraints = [models.UniqueConstraint(fields=["farm", "crop", "below"], name="one_price_alert")]

    def __str__(self):
        return f"{self.crop} {'below' if self.below else 'above'} Rs {self.price_npr_per_kg}"
