from django.conf import settings
from django.db import models


class Organization(models.Model):
    """A tenant. Each farm business is one organization; its data is private to its members."""

    name = models.CharField(max_length=150)
    share_diseases = models.BooleanField(default=False, help_text="The owner joined the disease warnings of the district (vision/nearby.py)")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Farm owner"
        MANAGER = "manager", "Manager"
        WORKER = "worker", "Worker"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.WORKER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="unique_membership")]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role})"


class Invitation(models.Model):
    """Asks someone who already uses KrishiOS to join another business.

    They become a member only if they accept, so no business can pull a stranger
    in and read that person's name or email. The row is deleted once answered."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="invitations")
    role = models.CharField(max_length=10, choices=Membership.Role.choices, default=Membership.Role.WORKER)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="unique_invitation")]

    def __str__(self):
        return f"{self.user} invited to {self.organization} ({self.role})"


class FirstPassword(models.Model):
    """Marks an account whose password was chosen by a farm owner, not by its user.

    That owner could sign in as this person, so the person must choose their own
    password before joining a second business. Deleted when they do."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="first_password")
    created_at = models.DateTimeField(auto_now_add=True)


class ResetCode(models.Model):
    """A one-time code for someone who forgot their password. Only a hash is stored."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reset_code")
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    wrong_tries = models.PositiveSmallIntegerField(default=0)


class TwoStep(models.Model):
    """Two-step sign-in of one person, see two_step.py. It is on when confirmed_at is set."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_step")
    secret = models.CharField(max_length=200, help_text="Encrypted")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_step = models.BigIntegerField(default=0, help_text="The newest code used, so that no code works twice")
    recovery = models.JSONField(default=list, help_text="Fingerprints of the recovery codes that are left")


class SentOnce(models.Model):
    """The number of a record sent from a phone. With a weak signal the answer can get lost
    after saving; the phone then sends the record again, and it must not be saved twice."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="record_sent_once")]


class Problem(models.Model):
    """An error of the server or of a page, see problems.py. Says nothing about who had it."""

    class Source(models.TextChoices):
        SERVER = "server", "Server"
        PAGE = "page", "Page"

    source = models.CharField(max_length=6, choices=Source.choices)
    place = models.CharField(max_length=200)
    error = models.CharField(max_length=300)
    count = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()
    solved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "place", "error"], name="one_row_per_problem")]


class AuditLog(models.Model):
    """Records important changes (who changed what, and when)."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="audit_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=20)  # create / update / delete / approve
    model = models.CharField(max_length=50)
    object_id = models.CharField(max_length=40)
    summary = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(default=list, blank=True, help_text="For an update: [field, old value, new value]")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
