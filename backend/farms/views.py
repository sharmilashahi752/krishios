from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from accounts.permissions import EDITORS, role_in

from .models import LAND_UNITS_HA, Farm, Field
from .scoping import OrgScopedViewSet
from .serializers import FarmSerializer, FieldSerializer


class FarmViewSet(OrgScopedViewSet):
    queryset = Farm.objects.select_related("organization").prefetch_related("fields")
    serializer_class = FarmSerializer
    org_lookup = "organization_id"
    filterset_fields = ["organization"]

    def org_id_from_data(self, validated):
        return validated["organization"].id

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        from diary.reports import farm_summary

        farm = self.get_object()
        data = farm_summary(farm)
        data["my_role"] = role_in(request.user, farm.organization_id)
        return Response(data)

    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        """Planned vs actual profit. ?plan=<id> limits it to one plan."""
        from accounts.permissions import require_role
        from diary.reports import farm_report

        farm = self.get_object()
        require_role(request.user, farm.organization_id, EDITORS)
        plan = request.query_params.get("plan")
        return Response(farm_report(farm, int(plan) if plan and plan.isdigit() else None))


class FieldViewSet(OrgScopedViewSet):
    queryset = Field.objects.select_related("farm")
    serializer_class = FieldSerializer
    filterset_fields = ["farm"]


@api_view(["GET"])
def land_units(request):
    """Conversion factors from local land units to hectares."""
    return Response(LAND_UNITS_HA)
