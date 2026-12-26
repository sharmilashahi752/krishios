import secrets

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import action, api_view, authentication_classes, parser_classes, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import EDITORS, WORKER, audit, require_role, role_in
from advisor.notify import tell_assigned
from copilot import photo_reader
from config.throttles import AIThrottle, PublicThrottle
from farms.models import Farm
from farms.scoping import OrgScopedViewSet, once

from . import bill, forecast, notebook, orders, safety, wages
from .models import (
    Activity, CropCycle, Expense, Harvest, InventoryItem, Labourer, Loan, LoanRepayment, Order, OtherIncome, Sale, StockMovement, Task,
    WorkDay,
)
from .serializers import (
    ActivitySerializer, BillSerializer, CropCycleSerializer, ExpenseSerializer, HarvestSerializer, InventoryItemSerializer,
    LabourerSerializer, LoanRepaymentSerializer, LoanSerializer, OrderSerializer, OtherIncomeSerializer, SaleSerializer, StockMovementSerializer, TaskSerializer,
    WorkDaySerializer, WorkSerializer, MAX_IMPORT, check_sold, stock_after,
)

ALL = EDITORS | {WORKER}


class RecordedByMixin:
    def extra_save_kwargs(self):
        return {"recorded_by": self.request.user}


class OwnRecordsMixin:
    """Workers may change or delete only the records they made themselves."""

    def _check_own(self, obj):
        if role_in(self.request.user, self.org_id_of(obj)) == WORKER and obj.recorded_by_id != self.request.user.id:
            raise PermissionDenied("You can only change records you made yourself.")

    def perform_update(self, serializer):
        self._check_own(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._check_own(instance)
        super().perform_destroy(instance)


class CropCycleViewSet(OrgScopedViewSet):
    queryset = CropCycle.objects.select_related("crop", "field", "plan_item", "farm")
    serializer_class = CropCycleSerializer
    filterset_fields = ["farm", "status", "crop"]

    def perform_destroy(self, instance):
        # Deleting the cycle would silently delete its harvests and sales too.
        if instance.harvests.exists() or instance.sales.exists():
            raise ValidationError("This crop cycle has harvests or sales, and they would be lost. "
                                  "Set its status to Closed, or delete those records first.")
        super().perform_destroy(instance)


class TaskViewSet(OrgScopedViewSet):
    """Workers can see tasks and update the status/notes of tasks that are
    theirs or unassigned. Owners and managers can do everything."""

    queryset = Task.objects.select_related("assigned_to", "cycle__crop")
    serializer_class = TaskSerializer
    filterset_fields = ["farm", "status", "cycle", "assigned_to"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("mine") == "1":
            qs = qs.filter(Q(assigned_to=self.request.user) | Q(assigned_to__isnull=True))
        if self.request.query_params.get("open") == "1":
            qs = qs.exclude(status=Task.Status.DONE)
        return qs

    def perform_update(self, serializer):
        task = serializer.instance
        role = role_in(self.request.user, task.farm.organization_id)
        if role == WORKER:
            if set(serializer.validated_data) - {"status", "notes"}:
                raise PermissionDenied("Workers can only change a task's status and notes.")
            if task.assigned_to_id not in (None, self.request.user.id):
                raise PermissionDenied("This task is assigned to someone else.")
            self.write_roles = ALL
        status = serializer.validated_data.get("status")
        if status == Task.Status.DONE and task.status != Task.Status.DONE:
            serializer.validated_data["completed_at"] = timezone.now()
        elif status and status != Task.Status.DONE:
            serializer.validated_data["completed_at"] = None
        before = task.assigned_to_id
        super().perform_update(serializer)
        if serializer.instance.assigned_to_id != before:
            tell_assigned(serializer.instance, self.request.user)

    def perform_create(self, serializer):
        super().perform_create(serializer)
        tell_assigned(serializer.instance, self.request.user)


class ActivityViewSet(OwnRecordsMixin, RecordedByMixin, OrgScopedViewSet):
    """Everyone on the farm can log activities; people edit only their own
    unless they are an owner or manager."""

    queryset = Activity.objects.select_related("recorded_by", "cycle__crop")
    serializer_class = ActivitySerializer
    filterset_fields = ["farm", "cycle", "task", "date"]
    write_roles = ALL


class ExpenseViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = Expense.objects.select_related("cycle__crop")
    serializer_class = ExpenseSerializer
    filterset_fields = ["farm", "cycle", "category"]
    read_roles = EDITORS


class InventoryItemViewSet(OrgScopedViewSet):
    queryset = InventoryItem.objects.prefetch_related("movements")
    serializer_class = InventoryItemSerializer
    filterset_fields = ["farm", "category"]


class StockMovementViewSet(OrgScopedViewSet):
    queryset = StockMovement.objects.select_related("item__farm", "expense")
    serializer_class = StockMovementSerializer
    filterset_fields = ["item", "item__farm", "kind", "cycle"]
    org_lookup = "item__farm__organization_id"

    def perform_destroy(self, instance):
        if instance.expense_id:
            raise ValidationError("This purchase is also in Expenses. Delete the expense first, then this record.")
        left = stock_after(instance.item, without=instance)
        if left < -1e-9 and left < instance.item.quantity:
            raise ValidationError("Part of this stock is already used, so this record cannot be deleted.")
        super().perform_destroy(instance)


class HarvestViewSet(OwnRecordsMixin, RecordedByMixin, OrgScopedViewSet):
    """Workers may record harvests (it is daily field work) and correct their own."""

    queryset = Harvest.objects.select_related("cycle__crop", "recorded_by")
    serializer_class = HarvestSerializer
    filterset_fields = ["cycle", "cycle__farm"]
    org_lookup = "cycle__farm__organization_id"
    write_roles = ALL

    def perform_destroy(self, instance):
        left = sum(h.quantity_kg for h in instance.cycle.harvests.all()) - instance.quantity_kg
        check_sold(instance.cycle, left)
        super().perform_destroy(instance)

    @action(detail=True, methods=["get", "post", "delete"])
    def share(self, request, pk=None):
        """The page for buyers: look at it first, make its link, or take the link away."""
        h = self.get_object()
        org = self.org_id_of(h)
        require_role(request.user, org, EDITORS)
        if request.method == "POST" and not h.public_token:
            h.public_token = secrets.token_urlsafe(12)
            h.save(update_fields=["public_token"])
            audit(request.user, org, "update", h, "Made a page for buyers")
        elif request.method == "DELETE" and h.public_token:
            h.public_token = None
            h.save(update_fields=["public_token"])
            audit(request.user, org, "update", h, "Removed the page for buyers")
        return Response({"token": h.public_token, "page": safety.buyer_page(h), "without_crop": safety.without_crop(h)})


class SaleViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = Sale.objects.select_related("cycle__crop")
    serializer_class = SaleSerializer
    filterset_fields = ["cycle", "cycle__farm"]
    org_lookup = "cycle__farm__organization_id"
    read_roles = EDITORS


class LoanViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = Loan.objects.prefetch_related("repayments")
    serializer_class = LoanSerializer
    filterset_fields = ["farm"]
    read_roles = EDITORS


class LoanRepaymentViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = LoanRepayment.objects.select_related("loan")
    serializer_class = LoanRepaymentSerializer
    filterset_fields = ["loan", "loan__farm"]
    org_lookup = "loan__farm__organization_id"
    read_roles = EDITORS


class OtherIncomeViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = OtherIncome.objects.all()
    serializer_class = OtherIncomeSerializer
    filterset_fields = ["farm", "kind"]
    read_roles = EDITORS


class OrderViewSet(RecordedByMixin, OrgScopedViewSet):
    queryset = Order.objects.select_related("crop", "farm")
    serializer_class = OrderSerializer
    filterset_fields = ["farm", "closed"]
    read_roles = EDITORS

    def get_queryset(self):
        return orders.with_delivered(super().get_queryset())

    def perform_destroy(self, instance):
        if instance.sales.exists():
            raise ValidationError("Part of this order is already delivered. Close it instead.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    @once
    @transaction.atomic
    def deliver(self, request, pk=None):
        """{cycle, date, quantity_kg, price_npr_per_kg, paid_npr}: a sale to this buyer, checked like any other sale."""
        order = self.get_object()
        require_role(request.user, order.farm.organization_id, EDITORS)
        if order.closed:
            raise ValidationError({"detail": "This order is closed."})
        s = SaleSerializer(data={**{k: request.data.get(k) for k in ("cycle", "date", "quantity_kg", "price_npr_per_kg", "paid_npr")},
                                 "buyer": order.buyer}, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        cycle = s.validated_data["cycle"]
        if cycle.farm_id != order.farm_id or cycle.crop_id != order.crop_id:
            raise ValidationError({"cycle": "Choose a crop cycle of the crop that was ordered."})
        sale = s.save(recorded_by=request.user, order=order)
        audit(request.user, order.farm.organization_id, "create", sale, f"Delivery for the order of {order.buyer}: {sale}")
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def order_stock(request, farm_id):
    return Response(orders.enough(_editors_farm(request, farm_id)))


class LabourerViewSet(OrgScopedViewSet):
    queryset = Labourer.objects.prefetch_related("work_days__expense")
    serializer_class = LabourerSerializer
    filterset_fields = ["farm"]
    read_roles = EDITORS

    def perform_destroy(self, instance):
        if instance.work_days.exists():
            raise ValidationError("This person has recorded work. Switch them off instead, so that the costs stay.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    @once
    def pay(self, request, pk=None):
        person = self.get_object()
        org = self.org_id_of(person)
        require_role(request.user, org, EDITORS)
        amount = serializers.DecimalField(max_digits=10, decimal_places=2).run_validation(request.data.get("amount_npr"))
        with transaction.atomic():
            wages.pay(person, amount)
            audit(request.user, org, "update", person, f"Paid Rs {amount:,.2f} to {person.name}")
        return Response(self.get_serializer(self.get_queryset().get(pk=person.pk)).data)


class WorkDayViewSet(OrgScopedViewSet):
    """Made with farms/<id>/work/, for several people at once."""

    queryset = WorkDay.objects.select_related("labourer__farm", "expense__cycle__crop")
    serializer_class = WorkDaySerializer
    filterset_fields = ["labourer", "labourer__farm"]
    org_lookup = "labourer__farm__organization_id"
    read_roles = EDITORS
    http_method_names = ["get", "delete", "head", "options"]

    def perform_destroy(self, instance):
        if instance.expense.paid_npr:
            raise ValidationError("Part of this day is already paid, so it cannot be deleted.")
        expense = instance.expense
        super().perform_destroy(instance)
        expense.delete()


IMPORTS = {"expenses": ExpenseSerializer, "harvests": HarvestSerializer, "sales": SaleSerializer}


def _editors_farm(request, farm_id):
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    require_role(request.user, farm.organization_id, EDITORS)
    return farm


@api_view(["POST"])
@parser_classes([MultiPartParser])
@throttle_classes([AIThrottle])
def read_bill(request, farm_id):
    """Reads a photo of a bill. Saves nothing: the person checks the lines first, then save_bill."""
    farm = _editors_farm(request, farm_id)
    return Response(photo_reader.from_request(request, farm.organization_id, lambda photo: bill.known(farm, bill.read(photo))))


@api_view(["POST"])
@parser_classes([MultiPartParser])
@throttle_classes([AIThrottle])
def read_notebook(request, farm_id):
    """Reads a photo of a notebook page. Saves nothing: the checked lines come back through import_records."""
    farm = _editors_farm(request, farm_id)
    return Response(photo_reader.from_request(request, farm.organization_id, lambda photo: notebook.known(farm, notebook.read(photo))))


@api_view(["POST"])
@once
def save_bill(request, farm_id):
    farm = _editors_farm(request, farm_id)
    s = BillSerializer(data=request.data, context={"farm": farm})
    s.is_valid(raise_exception=True)
    v = s.validated_data
    with transaction.atomic():
        made = bill.save(farm, request.user, v["date"], v["supplier"], v.get("cycle"), v["rows"], v.get("paid_npr"))
        for e in made:
            audit(request.user, farm.organization_id, "create", e, f"From a bill: {e}")
    return Response(ExpenseSerializer(made, many=True, context={"request": request}).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@once
@transaction.atomic
def import_records(request, farm_id, kind):
    """The rows of a file, as the person checked them. All are saved or none. "line" is the row in the file."""
    farm = _editors_farm(request, farm_id)
    if kind not in IMPORTS:
        raise NotFound()
    rows = request.data.get("rows") if isinstance(request.data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_IMPORT or not all(isinstance(r, dict) for r in rows):
        raise ValidationError({"detail": f"Send between 1 and {MAX_IMPORT} rows."})
    for i, r in enumerate(rows, 1):
        name = f"row {r['line'] if isinstance(r.get('line'), int) else i}"
        s = IMPORTS[kind](data={**r, "farm": farm.id}, context={"request": request})
        if not s.is_valid():
            raise ValidationError({name: s.errors})
        cycle = s.validated_data.get("cycle")
        if cycle and cycle.farm_id != farm.id:
            raise ValidationError({name: {"cycle": "This crop cycle is on another farm."}})
        record = s.save(recorded_by=request.user)
        audit(request.user, farm.organization_id, "create", record, f"From a file: {record}")
    return Response({"saved": len(rows)}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@once
def record_work(request, farm_id):
    farm = _editors_farm(request, farm_id)
    s = WorkSerializer(data=request.data, context={"farm": farm})
    s.is_valid(raise_exception=True)
    v = s.validated_data
    with transaction.atomic():
        days = wages.record(farm, request.user, v["date"], v.get("cycle"), v["rows"], v["paid"])
        for d in days:
            audit(request.user, farm.organization_id, "create", d, str(d))
    return Response(WorkDaySerializer(days, many=True).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def harvest_forecast(request, farm_id):
    """Kilograms only, so workers may see it."""
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    return Response(forecast.forecast(farm))


@api_view(["GET"])
def waiting_days(request, farm_id):
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    return Response(safety.still_waiting(farm))


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PublicThrottle])
def public_harvest(request, token):
    """For a buyer who scanned the code: no sign-in."""
    h = get_object_or_404(Harvest.objects.select_related("cycle__farm", "cycle__crop"), public_token=token)
    return Response(safety.buyer_page(h))
