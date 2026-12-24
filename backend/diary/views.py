import secrets

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import EDITORS, WORKER, audit, require_role, role_in
from advisor.notify import tell_assigned
from config.throttles import PublicThrottle
from farms.models import Farm
from farms.scoping import OrgScopedViewSet

from . import safety
from .models import Activity, CropCycle, Expense, Harvest, InventoryItem, Loan, LoanRepayment, OtherIncome, Sale, StockMovement, Task
from .serializers import (
    ActivitySerializer, CropCycleSerializer, ExpenseSerializer, HarvestSerializer, InventoryItemSerializer,
    LoanRepaymentSerializer, LoanSerializer, OtherIncomeSerializer, SaleSerializer, StockMovementSerializer, TaskSerializer,
    check_sold, stock_after,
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
