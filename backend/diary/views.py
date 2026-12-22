from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from accounts.permissions import EDITORS, WORKER, role_in
from farms.scoping import OrgScopedViewSet

from .models import Activity, CropCycle, Expense, Harvest, InventoryItem, Loan, LoanRepayment, OtherIncome, Sale, StockMovement, Task
from .serializers import (
    ActivitySerializer, CropCycleSerializer, ExpenseSerializer, HarvestSerializer, InventoryItemSerializer,
    LoanRepaymentSerializer, LoanSerializer, OtherIncomeSerializer, SaleSerializer, StockMovementSerializer, TaskSerializer,
)

ALL = EDITORS | {WORKER}


class RecordedByMixin:
    def extra_save_kwargs(self):
        return {"recorded_by": self.request.user}


class CropCycleViewSet(OrgScopedViewSet):
    queryset = CropCycle.objects.select_related("crop", "field", "plan_item")
    serializer_class = CropCycleSerializer
    filterset_fields = ["farm", "status", "crop"]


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
        super().perform_update(serializer)


class ActivityViewSet(RecordedByMixin, OrgScopedViewSet):
    """Everyone on the farm can log activities; people edit only their own
    unless they are an owner or manager."""

    queryset = Activity.objects.select_related("recorded_by", "cycle__crop")
    serializer_class = ActivitySerializer
    filterset_fields = ["farm", "cycle", "task", "date"]
    write_roles = ALL

    def _check_own(self, obj):
        role = role_in(self.request.user, obj.farm.organization_id)
        if role == WORKER and obj.recorded_by_id != self.request.user.id:
            raise PermissionDenied("You can only change activities you recorded.")

    def perform_update(self, serializer):
        self._check_own(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._check_own(instance)
        super().perform_destroy(instance)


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
    queryset = StockMovement.objects.select_related("item")
    serializer_class = StockMovementSerializer
    filterset_fields = ["item", "item__farm", "kind", "cycle"]
    org_lookup = "item__farm__organization_id"


class HarvestViewSet(RecordedByMixin, OrgScopedViewSet):
    """Workers may record harvests (it is daily field work)."""

    queryset = Harvest.objects.select_related("cycle__crop", "recorded_by")
    serializer_class = HarvestSerializer
    filterset_fields = ["cycle", "cycle__farm"]
    org_lookup = "cycle__farm__organization_id"
    write_roles = ALL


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
