import datetime as dt

from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.models import AuditLog, Organization
from accounts.permissions import EDITORS, OWNER, WORKER, audit, org_ids_for, require_role
from advisor.notify import notify

from . import services
from .models import Payment, PlanTier, PlatformSettings, Subscription, Usage
from .serializers import PaymentSerializer, PlanTierSerializer, PlatformSettingsSerializer


SHOWN = 100  # businesses on the admin page at once
QUIET_DAYS = 14


def _org(request, org_id, roles):
    org = get_object_or_404(Organization, id=org_id, id__in=org_ids_for(request.user))
    require_role(request.user, org.id, roles)
    return org


def _staff(request):
    if not request.user.is_staff:
        raise PermissionDenied("Platform admins only.")


def owners(org):
    return [m.user for m in org.memberships.filter(role=OWNER).select_related("user")]


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def tiers(request):
    """The price list, for the public page too."""
    return Response({"trial_days": services.TRIAL_DAYS, "trial_tier": services.TRIAL_TIER,
                     "tiers": PlanTierSerializer(PlanTier.objects.all(), many=True).data})


@api_view(["GET"])
def subscription(request, org_id):
    org = _org(request, org_id, EDITORS)
    data = {**services.overview(org), "history": services.history(org.id)}
    if require_role(request.user, org.id, EDITORS) == OWNER:
        data["pay"] = PlatformSettingsSerializer(PlatformSettings.get()).data
        data["payments"] = PaymentSerializer(org.payments.select_related("tier", "organization")[:50], many=True).data
        data["if_paid"] = {t.code: {p: services.if_paid(org.id, t, services.price(t, p), p)[0] for p in services.PERIOD_DAYS}
                           for t in PlanTier.objects.exclude(code=services.FREE)}
    return Response(data)


@api_view(["GET"])
def allowance(request, org_id):
    """How many AI questions and leaf photos are left this month, for everyone in the business."""
    return Response(services.allowance(_org(request, org_id, EDITORS | {WORKER}).id))


@api_view(["POST"])
@transaction.atomic
def send_payment(request, org_id):
    org = _org(request, org_id, {OWNER})
    Organization.objects.select_for_update().get(pk=org.pk)
    if org.payments.filter(status=Payment.Status.PENDING).exists():
        raise ValidationError({"detail": "A payment is already waiting to be checked."})
    s = PaymentSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    p = s.save(organization=org, organization_name=org.name, requested_by=request.user, amount_npr=services.price(d["tier"], d["period"]))
    audit(request.user, org.id, "create", p, f"Sent payment {p}")
    from django.contrib.auth import get_user_model

    notify(get_user_model().objects.filter(is_staff=True, is_active=True), "payment_sent", key=f"payment:{p.id}:sent",
           params={"org": org.name, "amount": p.amount_npr, "tier": p.tier.name}, link="/admin-panel")
    return Response(PaymentSerializer(p).data, status=201)


@api_view(["DELETE"])
@transaction.atomic
def cancel_payment(request, org_id, payment_id):
    org = _org(request, org_id, {OWNER})
    p = get_object_or_404(org.payments.select_for_update(), id=payment_id)
    if p.status != Payment.Status.PENDING:
        raise ValidationError({"detail": "This payment was already checked."})
    audit(request.user, org.id, "delete", p, f"Cancelled payment {p}")
    p.delete()
    return Response(status=204)


# ------------------------------------------------------------------ platform admin


@api_view(["GET"])
def admin_billing(request):
    """Every business with its plan and use. No farm records or money figures of the farms.
    ?q= part of a name, ?show= ending (within two weeks), ended (in the last 60 days), paid or trial."""
    _staff(request)
    orgs = Organization.objects.select_related("subscription__tier").order_by("-created_at", "-id")
    today = timezone.localdate()
    q, show = request.query_params.get("q", "").strip(), request.query_params.get("show")
    if q:
        orgs = orgs.filter(name__icontains=q)
    if show == "ending":
        orgs = orgs.filter(subscription__ends_on__range=(today, today + dt.timedelta(days=14))).order_by("subscription__ends_on", "id")
    elif show == "ended":
        orgs = orgs.filter(subscription__ends_on__range=(today - dt.timedelta(days=60), today - dt.timedelta(days=1))).order_by("-subscription__ends_on", "id")
    elif show in (Subscription.Source.PAID, Subscription.Source.TRIAL):
        orgs = orgs.filter(subscription__source=show, subscription__ends_on__gte=today)
    rows = [{"id": o.id, "name": o.name, "created_at": o.created_at, **services.overview(o)} for o in orgs[:SHOWN]]
    paying = Subscription.objects.filter(source=Subscription.Source.PAID, ends_on__gte=today)
    since = today - dt.timedelta(days=30)
    approved = Payment.objects.filter(status=Payment.Status.APPROVED, reviewed_at__date__gt=since)
    return Response({
        "paying": paying.count(),
        "on_trial": Subscription.objects.filter(source=Subscription.Source.TRIAL, ends_on__gte=today).count(),
        # What the running paid plans bring in per 30 days, a yearly payment spread over its days.
        "monthly_npr": round(sum(s.daily_npr for s in paying) * 30),
        "received_30_days_npr": sum(p.amount_npr for p in approved),
        "businesses": rows,
        "found": orgs.count(),
        "payments": PaymentSerializer(Payment.objects.select_related("tier", "organization")[:100], many=True).data,
        "tiers": PlanTierSerializer(PlanTier.objects.all(), many=True).data,
        "settings": PlatformSettingsSerializer(PlatformSettings.get()).data,
    })


@api_view(["GET"])
def admin_growth(request):
    """How KrishiOS itself is doing: who joins, who pays, who went quiet. No farm records."""
    _staff(request)
    today = timezone.localdate()
    months = [today.replace(day=1)]
    while len(months) < 12:
        months.append((months[-1] - dt.timedelta(days=1)).replace(day=1))
    rows = {m: {"month": m, "joined": 0, "of_them_paid": 0, "received_npr": 0} for m in months}
    paid = set(Payment.objects.filter(status=Payment.Status.APPROVED, organization__isnull=False).values_list("organization_id", flat=True))
    tried = bought = 0
    for org_id, created in Organization.objects.values_list("id", "created_at"):
        joined = timezone.localdate(created)
        if row := rows.get(joined.replace(day=1)):
            row["joined"] += 1
            row["of_them_paid"] += org_id in paid
        if joined <= today - dt.timedelta(days=services.TRIAL_DAYS):  # the free trial is over
            tried += 1
            bought += org_id in paid
    for when, amount in Payment.objects.filter(status=Payment.Status.APPROVED, reviewed_at__isnull=False).values_list("reviewed_at", "amount_npr"):
        if row := rows.get(timezone.localdate(when).replace(day=1)):
            row["received_npr"] += amount
    active = set(AuditLog.objects.filter(user__is_staff=False, created_at__gte=timezone.now() - dt.timedelta(days=QUIET_DAYS)).values_list("organization_id", flat=True))
    paying = Subscription.objects.filter(source=Subscription.Source.PAID, ends_on__gte=today).select_related("organization")
    quiet = sorted((s for s in paying if s.organization_id not in active), key=lambda s: s.ends_on)
    used = dict(Usage.objects.filter(month=months[0]).order_by().values_list("kind").annotate(n=Sum("count")))
    return Response({
        "months": list(rows.values()), "trials_over": tried, "trials_paid": bought, "quiet_days": QUIET_DAYS,
        "active": len(active), "quiet": [{"id": s.organization_id, "name": s.organization.name, "ends_on": s.ends_on} for s in quiet[:20]],
        "ai_questions": used.get("ai_questions", 0), "leaf_photos": used.get("leaf_photos", 0)})


@api_view(["POST"])
def admin_review_payment(request, payment_id):
    """{"decision": "approve"} or {"decision": "reject", "reason": "..."}"""
    _staff(request)
    p = get_object_or_404(Payment, id=payment_id)
    decision = request.data.get("decision")
    with transaction.atomic():
        if decision == "approve":
            p = services.approve(p, request.user)
        elif decision == "reject":
            reason = str(request.data.get("reason", "")).strip()[:200]
            if not reason:
                raise ValidationError({"reason": "Write why, so the farmer knows what to do."})
            if Payment.objects.filter(id=p.id, status=Payment.Status.PENDING).update(
                    status=Payment.Status.REJECTED, reason=reason, reviewed_by=request.user, reviewed_at=timezone.now()):
                p.refresh_from_db()
            else:
                p = None
        else:
            raise ValidationError({"decision": "Choose approve or reject."})
        if p is None:
            raise ValidationError({"detail": "This payment was already checked."})
        audit(request.user, p.organization_id, "approve" if decision == "approve" else "update", p, f"Payment {p} {p.status}")
        notify(owners(p.organization), f"payment_{p.status}", key=f"payment:{p.id}:{p.status}", organization=p.organization,
               level="green" if decision == "approve" else "red", link=f"/billing/{p.organization_id}",
               params={"tier": p.tier.name, "until": p.paid_until, "reason": p.reason})
    return Response(PaymentSerializer(p).data)


@api_view(["POST"])
@transaction.atomic
def admin_set_plan(request, org_id):
    """Give a business a plan for some days without a payment, or put it on the free plan."""
    _staff(request)
    org = get_object_or_404(Organization.objects.select_for_update(), id=org_id)
    tier = PlanTier.objects.filter(code=request.data.get("tier")).first()
    if tier is None:
        raise ValidationError({"tier": "Choose a plan."})
    if tier.code == services.FREE:
        Subscription.objects.filter(organization=org).delete()
        audit(request.user, org.id, "update", org, "Platform admin moved the business to the Free plan")
    else:
        try:
            days = int(request.data.get("days"))
        except (TypeError, ValueError):
            days = 0
        if not 1 <= days <= 3650:
            raise ValidationError({"days": "Enter 1 to 3650 days."})
        end = timezone.localdate() + dt.timedelta(days=days - 1)
        Subscription.objects.update_or_create(organization=org, defaults={
            "tier": tier, "source": Subscription.Source.GIFT, "ends_on": end, "daily_npr": 0})
        audit(request.user, org.id, "update", org, f"Platform admin gave the {tier.name} plan until {end}")
    return Response(services.overview(Organization.objects.get(id=org.id)))


@api_view(["PATCH"])
def admin_tier(request, tier_id):
    _staff(request)
    tier = get_object_or_404(PlanTier, id=tier_id)
    s = PlanTierSerializer(tier, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    if tier.code == services.FREE and (s.validated_data.get("price_month_npr") or s.validated_data.get("price_year_npr")):
        raise ValidationError({"detail": "The Free plan cannot have a price."})
    s.save()
    return Response(s.data)


@api_view(["PATCH"])
def admin_settings(request):
    _staff(request)
    s = PlatformSettingsSerializer(PlatformSettings.get(), data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save()
    return Response(s.data)
