from django.conf import settings
from django.db import models

from accounts.models import Organization


class PlanTier(models.Model):
    """What a farm business can subscribe to. Platform admins change prices and limits
    in the app. An empty limit means unlimited. (Crop plans are planner.Plan.)"""

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=40)
    position = models.PositiveSmallIntegerField(default=0)
    price_month_npr = models.PositiveIntegerField(default=0)
    price_year_npr = models.PositiveIntegerField(default=0)
    max_farms = models.PositiveIntegerField(null=True, blank=True)
    max_members = models.PositiveIntegerField(null=True, blank=True)
    max_documents = models.PositiveIntegerField(null=True, blank=True)
    ai_questions = models.PositiveIntegerField(null=True, blank=True, help_text="Per calendar month")
    leaf_photos = models.PositiveIntegerField(null=True, blank=True, help_text="Per calendar month")

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class Subscription(models.Model):
    """The plan a business is on. When it ends the business is on the free plan again;
    nothing is deleted and nobody is locked out, only adding beyond the free limits stops."""

    class Source(models.TextChoices):
        TRIAL = "trial", "Free trial"
        PAID = "paid", "Paid"
        GIFT = "gift", "Given by KrishiOS"

    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="subscription")
    tier = models.ForeignKey(PlanTier, on_delete=models.PROTECT, related_name="subscriptions")
    source = models.CharField(max_length=6, choices=Source.choices)
    ends_on = models.DateField(null=True, blank=True, help_text="Last day. Empty means no end.")
    daily_npr = models.FloatField(default=0, help_text="Price per day paid, to carry unused days to another plan")
    updated_at = models.DateTimeField(auto_now=True)


class Usage(models.Model):
    """How many metered things a business used in one month."""

    class Kind(models.TextChoices):
        AI = "ai_questions", "AI questions"
        PHOTO = "leaf_photos", "Leaf photos"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="usage")
    month = models.DateField(help_text="First day of the month")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "month", "kind"], name="unique_usage_per_month")]


class Payment(models.Model):
    """A payment the owner says they made. KrishiOS does not take money itself: a platform
    admin checks the reference in the bank or wallet account, then approves it here."""

    class Method(models.TextChoices):
        ESEWA = "esewa", "eSewa"
        KHALTI = "khalti", "Khalti"
        BANK = "bank", "Bank transfer"
        CASH = "cash", "Cash"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for check"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class Period(models.TextChoices):
        MONTH = "month", "Month"
        YEAR = "year", "Year"

    # KrishiOS must keep its own record of money received, also after a business deletes itself.
    organization = models.ForeignKey(Organization, null=True, on_delete=models.SET_NULL, related_name="payments")
    organization_name = models.CharField(max_length=150)
    tier = models.ForeignKey(PlanTier, on_delete=models.PROTECT, related_name="+")
    period = models.CharField(max_length=5, choices=Period.choices)
    amount_npr = models.PositiveIntegerField(help_text="The price when the payment was sent in")
    method = models.CharField(max_length=6, choices=Method.choices)
    reference = models.CharField(max_length=80, help_text="Transaction code, or who took the cash")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=200, blank=True, help_text="Why it was rejected")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    paid_until = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["organization"], condition=models.Q(status="pending"),
                                               name="one_pending_payment")]

    @property
    def number(self):
        return f"KO-{self.pk:05d}"

    def __str__(self):
        return f"{self.number} {self.tier} Rs {self.amount_npr:,}"


class PlatformSettings(models.Model):
    """One row. How farmers pay is typed in by the platform admin, never in the code."""

    payment_instructions = models.TextField(blank=True)
    support_contact = models.CharField(max_length=200, blank=True)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]
