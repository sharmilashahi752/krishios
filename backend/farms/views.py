from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import action, api_view, parser_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from accounts.permissions import EDITORS, OWNER, audit, require_role, role_in
from billing.services import check_room
from config.throttles import AIThrottle

from . import sensors
from .models import LAND_UNITS_HA, Farm, Field, Sensor, SoilTest
from .scoping import OrgScopedViewSet
from .serializers import FarmSerializer, FieldSerializer, SensorSerializer, SoilTestSerializer


class FarmViewSet(OrgScopedViewSet):
    queryset = Farm.objects.select_related("organization").prefetch_related("fields")
    serializer_class = FarmSerializer
    org_lookup = "organization_id"
    filterset_fields = ["organization"]

    def org_id_from_data(self, validated):
        return validated["organization"].id

    @transaction.atomic
    def perform_create(self, serializer):
        org_id = self.org_id_from_data(serializer.validated_data)
        require_role(self.request.user, org_id, self.write_roles)
        check_room(org_id, "max_farms")
        super().perform_create(serializer)

    def perform_update(self, serializer):
        # Otherwise a manager could move the whole farm into a business of their own.
        org = serializer.validated_data.get("organization")
        if org and org.id != serializer.instance.organization_id:
            raise ValidationError("Records cannot be moved to another organization.")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        """Deleting a farm deletes every record on it, so only the owner may."""
        require_role(self.request.user, instance.organization_id, {OWNER})
        super().perform_destroy(instance)

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        from diary.reports import farm_summary

        farm = self.get_object()
        data = farm_summary(farm)
        role = role_in(request.user, farm.organization_id)
        data["my_role"] = role
        data.update(_dashboard_extras(farm, request.user, role))
        return Response(data)

    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        """Planned vs actual profit. ?plan=<id> limits it to one plan."""
        from diary.reports import farm_report

        farm = self.get_object()
        require_role(request.user, farm.organization_id, EDITORS)
        plan = request.query_params.get("plan")
        return Response(farm_report(farm, int(plan) if plan and plan.isdigit() else None))

    @action(detail=True, methods=["get"])
    def money(self, request, pk=None):
        """Money owed both ways (credit sales and credit purchases) and cash so far."""
        from diary.reports import money_owed

        farm = self.get_object()
        require_role(request.user, farm.organization_id, EDITORS)
        return Response(money_owed(farm))

    @action(detail=True, methods=["get"])
    def statement(self, request, pk=None):
        """Income and costs between ?from= and ?to=, by default this Nepali fiscal year."""
        from django.utils import timezone
        from rest_framework.fields import DateField

        from diary.statement import fiscal_years, statement

        farm = self.get_object()
        require_role(request.user, farm.organization_id, EDITORS)
        years = fiscal_years()
        first, last = years[0][1:] if years else (timezone.localdate().replace(month=1, day=1), timezone.localdate())
        q = request.query_params
        if q.get("from") or q.get("to"):
            first, last = (DateField().run_validation(q.get(k)) for k in ("from", "to"))
            if last < first:
                raise ValidationError({"detail": "The end date cannot be before the start date."})
        return Response(statement(farm, first, last))


class FieldViewSet(OrgScopedViewSet):
    queryset = Field.objects.select_related("farm")
    serializer_class = FieldSerializer
    filterset_fields = ["farm"]


@api_view(["POST"])
@parser_classes([MultiPartParser])
@throttle_classes([AIThrottle])
def read_soil_report(request, farm_id):
    """Reads a photo of a laboratory's report. Saves nothing: the person checks the form first."""
    from copilot import photo_reader

    from . import soil_report

    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    require_role(request.user, farm.organization_id, EDITORS)
    return Response(photo_reader.from_request(request, farm.organization_id, soil_report.read))


class SoilTestViewSet(OrgScopedViewSet):
    queryset = SoilTest.objects.select_related("field__farm")
    serializer_class = SoilTestSerializer
    org_lookup = "field__farm__organization_id"
    filterset_fields = ["field", "field__farm"]


class SensorViewSet(OrgScopedViewSet):
    queryset = Sensor.objects.select_related("field__farm")
    serializer_class = SensorSerializer
    org_lookup = "field__farm__organization_id"
    filterset_fields = ["field", "field__farm"]

    def perform_create(self, serializer):
        if Sensor.objects.filter(field__farm=serializer.validated_data["field"].farm_id).count() >= sensors.MAX_SENSORS:
            raise ValidationError({"detail": f"A farm can have {sensors.MAX_SENSORS} sensors."})
        super().perform_create(serializer)

    def perform_update(self, serializer):
        """New dry and wet readings also count for the last value, so the page is right at once."""
        with transaction.atomic():
            super().perform_update(serializer)
            s = serializer.instance
            if s.last_raw is not None and {"dry_raw", "wet_raw"} & set(serializer.validated_data):
                s.last_pct = sensors.percent(s, s.last_raw)
                s.save(update_fields=["last_pct"])

    @action(detail=True, methods=["post"])
    def key(self, request, pk=None):
        """Makes a new key and shows it once. The old key stops working."""
        s = self.get_object()
        require_role(request.user, self.org_id_of(s), EDITORS)
        key = sensors.new_key(s)
        audit(request.user, self.org_id_of(s), "update", s, f"New key for the sensor {s}")
        return Response({"key": key})

    @action(detail=True, methods=["get"])
    def readings(self, request, pk=None):
        return Response(sensors.chart(self.get_object()))


@api_view(["GET"])
def land_units(request):
    """Conversion factors from local land units to hectares."""
    return Response(LAND_UNITS_HA)


def _dashboard_extras(farm, user, role):
    """Extra dashboard numbers: today's work, disease alerts, and money for owners/managers."""
    from django.db.models import Sum
    from django.utils import timezone

    from diary.models import CropCycle, Expense, Sale, Task
    from planner.models import Plan
    from vision.models import Inspection

    today = timezone.localdate()
    tasks = Task.objects.filter(farm=farm).exclude(status=Task.Status.DONE).select_related("assigned_to", "cycle__crop")
    if role == "worker":
        from django.db.models import Q

        tasks = tasks.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    focus = tasks.filter(due_date__lte=today).order_by("due_date")[:8]
    insp = Inspection.objects.filter(farm=farm).select_related("disease", "crop")[:5]
    out = {
        "today": today,
        "focus_tasks": [{"id": t.id, "title": t.title, "due_date": t.due_date, "status": t.status,
                         "overdue": bool(t.due_date and t.due_date < today),
                         "crop": t.cycle.crop.name if t.cycle else None,
                         "assigned_to": (t.assigned_to.first_name or t.assigned_to.username) if t.assigned_to else None}
                        for t in focus],
        "recent_inspections": [{"id": i.id, "status": i.status, "crop": i.crop.name if i.crop else None,
                                "result": i.disease.name if i.disease else (i.predicted_label or ""),
                                "healthy": bool(i.disease and i.disease.is_healthy),
                                "confidence": i.confidence, "created_at": i.created_at} for i in insp],
        "disease_alerts": Inspection.objects.filter(
            farm=farm, created_at__date__gte=today - timezone.timedelta(days=14), disease__is_healthy=False,
            status="confident").exclude(feedback="wrong").count(),
        "crops_growing": [{"id": c.id, "crop": c.crop.name, "status": c.status, "area_ha": c.area_ha,
                           "start_date": c.start_date, "expected_end_date": c.expected_end_date}
                          for c in CropCycle.objects.filter(farm=farm).exclude(status="closed").select_related("crop")],
    }
    if role in EDITORS:
        spent = float(Expense.objects.filter(farm=farm).aggregate(s=Sum("amount_npr"))["s"] or 0)
        revenue = sum(s.amount_npr for s in Sale.objects.filter(cycle__farm=farm))
        plan = Plan.objects.filter(farm=farm, status=Plan.Status.APPROVED).order_by("-start_date").first()
        owed_to_you = sum(s.due_npr for s in Sale.objects.filter(cycle__farm=farm, paid_npr__isnull=False))
        you_owe = sum(e.due_npr for e in Expense.objects.filter(farm=farm, paid_npr__isnull=False))
        from diary.loans import finance_summary

        f = finance_summary(farm)
        out["money"] = {"spent": spent, "revenue": revenue,
                        "profit": revenue + f["other_income"] - spent - f["interest_so_far"],
                        "other_income": f["other_income"], "interest": f["interest_so_far"],
                        "loans_owed": f["owed_now"], "loans_overdue": f["overdue"],
                        "owed_to_you": owed_to_you, "you_owe": you_owe}
        if plan:
            from planner.finance import budget_tracking

            b = budget_tracking(plan)
            out["season"] = {"plan": plan.id, "name": plan.name, "budget": plan.budget_npr,
                             "expected_profit": plan.expected_profit, "expected_revenue": plan.expected_revenue,
                             "spent": b["spent_on_crops"] + b["spent_farm_wide"], "remaining": b["remaining_budget"]}
    return out
