import math

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import EDITORS, audit, require_role
from crops.swings import swings
from farms.scoping import OrgScopedViewSet

from . import services
from .models import Plan
from .serializers import ApproveSerializer, PlanInputSerializer, PlanSerializer, RotationInputSerializer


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
    def options(self, request):
        """The same limits solved three ways: highest profit, balanced and safer."""
        s = PlanInputSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        farm = data.pop("farm")
        require_role(request.user, farm.organization_id, EDITORS)
        items = services.build_inputs(farm, data["season"], data.pop("crops"))
        results = services.options(items, data, services.irrigated_area(farm))
        return Response({goal: services.result_to_dict(items, r) for goal, r in results.items()})

    @action(detail=False, methods=["post"])
    def rotation(self, request):
        """Several seasons planned together, field by field. {"save": true} also stores them as drafts."""
        s = RotationInputSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        farm, save = data.pop("farm"), data.pop("save")
        require_role(request.user, farm.organization_id, EDITORS)
        if not any(f.area_ha > 0 for f in farm.fields.all()):
            return Response({"detail": "Add your fields first. Rotation is planned field by field."}, status=400)
        out, plans = services.rotation_plan(farm, user=request.user if save else None, **data)
        if out is None:
            return Response({"detail": "KrishiOS could not work out a rotation in time. Try 3 seasons."}, status=400)
        for plan in plans:
            audit(request.user, farm.organization_id, "create", plan, f"Plan '{plan.name}' from the rotation planner")
        return Response({**out, "plans": [p.id for p in plans]}, status=status.HTTP_201_CREATED if plans else 200)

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
        if not plan.items.filter(area_ha__gt=1e-6).exists():
            return Response({"detail": "This plan plants nothing, so there is nothing to approve."}, status=400)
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

    # --- Krishi Finance ----------------------------------------------------
    @action(detail=True, methods=["get"])
    def finance(self, request, pk=None):
        """Investment, break-even, sensitivity and budget tracking for a plan."""
        from . import finance

        plan = self.get_object()
        return Response(finance.overview(plan))

    @action(detail=True, methods=["post"])
    def simulate(self, request, pk=None):
        """What-if scenario plus a Monte Carlo risk simulation.

        Body (all optional, fractions): price_change, yield_change, cost_change,
        price_volatility, yield_volatility, cost_volatility, runs."""
        from . import finance

        plan = self.get_object()
        lines = finance.plan_lines(plan)

        def f(name, default, lo, hi):
            try:
                v = float(request.data.get(name, default))
                if not math.isfinite(v):
                    v = default
            except (TypeError, ValueError):
                v = default
            return min(max(v, lo), hi)

        price = f("price_change", 0, -0.9, 2)
        yld = f("yield_change", 0, -1, 2)
        cost = f("cost_change", 0, -0.9, 2)
        return Response({
            "scenario": finance.scenario(lines, price, yld, cost),
            "monte_carlo": finance.monte_carlo(
                lines, runs=int(f("runs", 5000, 200, 20000)),
                price_vol=f("price_volatility", 0.2, 0, 1), yield_vol=f("yield_volatility", 0.15, 0, 1),
                cost_vol=f("cost_volatility", 0.08, 0, 1), price=price, yld=yld, cost=cost, measured=swings(),
            ),
        })
