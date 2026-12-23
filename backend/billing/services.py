"""Plans, limits and usage. Every limit is checked here and only when something is added,
so a business that moves to a smaller plan keeps and can read everything it has."""
import datetime as dt
import math

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from accounts.models import Organization

from .models import Payment, PlanTier, Subscription, Usage

TRIAL_DAYS = 30
TRIAL_TIER = "grower"
FREE = "free"
# One person cannot collect free allowances by opening many businesses.
MAX_FREE_BUSINESSES = 3
PERIOD_DAYS = {Payment.Period.MONTH: 30, Payment.Period.YEAR: 365}

FULL = {
    "max_farms": "Your plan allows {n} farms. Upgrade to add another.",
    "max_members": "Your plan allows {n} people, including open invitations. Upgrade to add another.",
    "max_documents": "Your plan allows {n} private documents. Upgrade to add another.",
    "leaf_photos": "Your business has used its {n} leaf photo checks for this month. Upgrade for more.",
    "ai_questions": "Your business has used its {n} AI questions for this month. Upgrade for more.",
}


class LimitReached(APIException):
    """402 tells the app to offer the plans page."""

    status_code = status.HTTP_402_PAYMENT_REQUIRED
    default_code = "limit_reached"

    def __init__(self, what, limit):
        super().__init__(FULL[what].format(n=limit))


def month(today=None):
    return (today or timezone.localdate()).replace(day=1)


def active(org_id):
    """The subscription, or None when the business is on the free plan."""
    sub = Subscription.objects.filter(organization_id=org_id).select_related("tier").first()
    if sub is None or (sub.ends_on and sub.ends_on < timezone.localdate()):
        return None
    return sub


def tier_of(org_id):
    sub = active(org_id)
    return sub.tier if sub else PlanTier.objects.get(code=FREE)


def start_trial(org):
    return Subscription.objects.create(
        organization=org, tier=PlanTier.objects.get(code=TRIAL_TIER), source=Subscription.Source.TRIAL,
        ends_on=timezone.localdate() + dt.timedelta(days=TRIAL_DAYS))


def counts(org):
    return {
        "max_farms": org.farms.count(),
        "max_members": org.memberships.count() + org.invitations.count(),
        "max_documents": org.documents.count(),
    }


def check_room(org_id, what):
    """Call inside the transaction that adds the farm, person or document. The lock stops two
    people adding the last one at the same moment."""
    org = Organization.objects.select_for_update().get(pk=org_id)
    limit = getattr(tier_of(org_id), what)
    if limit is not None and counts(org)[what] >= limit:
        raise LimitReached(what, limit)


def consume(org_id, kind):
    """Count one use, or return False when the month's allowance is gone. Counted before the
    work is done, so many requests at once cannot slip past; give it back with refund()."""
    limit = getattr(tier_of(org_id), kind)
    row, _ = Usage.objects.get_or_create(organization_id=org_id, month=month(), kind=kind)
    rows = Usage.objects.filter(pk=row.pk)
    if limit is not None:
        rows = rows.filter(count__lt=limit)
    return bool(rows.update(count=F("count") + 1))


def refund(org_id, kind):
    Usage.objects.filter(organization_id=org_id, month=month(), kind=kind, count__gt=0).update(count=F("count") - 1)


def usage(org_id):
    used = dict(Usage.objects.filter(organization_id=org_id, month=month()).values_list("kind", "count"))
    return {k: used.get(k, 0) for k in Usage.Kind.values}


def overview(org):
    sub, tier = active(org.id), tier_of(org.id)
    last = getattr(org, "subscription", None)
    today = timezone.localdate()
    used = {**counts(org), **usage(org.id)}
    return {
        "tier": tier.code, "tier_name": tier.name, "source": sub.source if sub else None,
        "ends_on": sub.ends_on if sub else None,
        "days_left": (sub.ends_on - today).days if sub and sub.ends_on else None,
        "ended": {"tier_name": last.tier.name, "source": last.source, "on": last.ends_on} if last and not sub else None,
        "usage": {k: {"used": v, "limit": getattr(tier, k)} for k, v in used.items()},
    }


def price(tier, period):
    return tier.price_year_npr if period == Payment.Period.YEAR else tier.price_month_npr


@transaction.atomic
def approve(payment, admin):
    """Start or extend the plan. Paid days not used yet are kept: the same plan is extended,
    and another plan gets the days that the unused money buys there."""
    Organization.objects.select_for_update().get(pk=payment.organization_id)
    payment = Payment.objects.select_for_update().select_related("tier").get(pk=payment.pk)
    if payment.status != Payment.Status.PENDING:
        return None
    today = timezone.localdate()
    days = PERIOD_DAYS[payment.period]
    daily = payment.amount_npr / days
    sub, extra = active(payment.organization_id), 0
    if sub and sub.source == Subscription.Source.PAID and sub.ends_on:
        left = (sub.ends_on - today).days + 1
        extra = left if sub.tier_id == payment.tier_id else math.floor(left * sub.daily_npr / daily) if daily else 0
    end = today + dt.timedelta(days=days + extra - 1)
    Subscription.objects.update_or_create(organization_id=payment.organization_id, defaults={
        "tier": payment.tier, "source": Subscription.Source.PAID, "ends_on": end, "daily_npr": daily})
    payment.status, payment.reviewed_by = Payment.Status.APPROVED, admin
    payment.reviewed_at, payment.paid_until = timezone.now(), end
    payment.save()
    return payment
