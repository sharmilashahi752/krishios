from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import EDITORS, audit, require_role
from farms.scoping import OrgScopedViewSet

from . import services
from .models import Plan
from .serializers import ApproveSerializer, PlanInputSerializer, PlanSerializer


class PlanViewSet(OrgScopedViewSet):
    """Crop plans. Create = run the optimizer and save a draft.
    POST /plans/preview/ runs it without saving (for trying scenarios)."""

    queryset = Plan.objects.select_related("farm", "created_by", "approved_by").prefetch_related("items__crop")
    serializer_class = PlanSerializer
    filterset_fields = ["farm", "status", "season"]
    http_method_names = ["get", "post", "patch", "delete"]
    read_roles = EDITORS

    def _solve(self, request):
        s = PlanInputSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        farm = data.pop("farm")
        require_role(request.user, farm.organization_id, EDITORS)
        crop_rows = data.pop("crops")
        items = services.build_inputs(farm, data["season"], crop_rows)
        result = services.run(items, data, services.irrigated_area(farm))
        return farm, data, items, result

    @action(detail=False, methods=["post"])
    def preview(self, request):
        _, _, items, result = self._solve(request)
        return Response(services.result_to_dict(items, result))

    def create(self, request, *args, **kwargs):
        farm, header, items, result = self._solve(request)
        if result.status != "optimal":
            return Response(services.result_to_dict(items, result), status=status.HTTP_400_BAD_REQUEST)
        plan = services.save_plan(farm, request.user, header, items, result)
        audit(request.user, farm.organization_id, "create", plan, f"Plan '{plan.name}', profit NPR {plan.expected_profit:,.0f}")
        return Response(PlanSerializer(plan).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        if instance.status == Plan.Status.APPROVED:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Approved plans cannot be deleted. Archive them instead.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        plan = self.get_object()
        require_role(request.user, plan.farm.organization_id, EDITORS)
        if plan.status != Plan.Status.DRAFT:
            return Response({"detail": "Only draft plans can be approved."}, status=400)
        s = ApproveSerializer(data=request.data, context={"plan": plan})
        s.is_valid(raise_exception=True)
        cycles = services.approve_plan(plan, request.user, s.validated_data.get("fields"))
        audit(request.user, plan.farm.organization_id, "approve", plan, f"Approved, {len(cycles)} crop cycles created")
        plan.refresh_from_db()
        return Response(PlanSerializer(plan).data)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        plan = self.get_object()
        require_role(request.user, plan.farm.organization_id, EDITORS)
        plan.status = Plan.Status.ARCHIVED
        plan.save(update_fields=["status"])
        audit(request.user, plan.farm.organization_id, "update", plan, "Archived")
        return Response(PlanSerializer(plan).data)
