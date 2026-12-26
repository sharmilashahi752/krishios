from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.models import Membership
from accounts.permissions import EDITORS, require_role
from diary.loans import finance_summary
from diary.models import CropCycle, Expense, Sale, Task
from diary.reports import farm_summary
from farms.models import Farm

from .services import farm_analytics, own_figures


@api_view(["GET"])
def farm_analytics_view(request, farm_id):
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    require_role(request.user, farm.organization_id, EDITORS)
    return Response(farm_analytics(farm))


@api_view(["GET"])
def own_figures_view(request, farm_id):
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    require_role(request.user, farm.organization_id, EDITORS)
    return Response(own_figures(farm))


def money_due(farm):
    return {"owed_to_you": sum(s.due_npr for s in Sale.objects.filter(cycle__farm=farm, paid_npr__isnull=False)),
            "you_owe": sum(e.due_npr for e in Expense.objects.filter(farm=farm, paid_npr__isnull=False)),
            "loans_owed": finance_summary(farm)["owed_now"]}


@api_view(["GET"])
def dashboard(request):
    """Every farm the user can see, with headline numbers. Money only for owners/managers."""
    memberships = {m.organization_id: m.role for m in Membership.objects.filter(user=request.user)}
    farms = Farm.objects.filter(organization_id__in=memberships).select_related("organization").prefetch_related("fields")
    rows = []
    for f in farms:
        role = memberships[f.organization_id]
        s = farm_summary(f)
        row = {"id": f.id, "name": f.name, "organization": f.organization.name, "organization_id": f.organization_id, "role": role,
               "district": f.district, "area_ha": f.total_area_ha, **s}
        if role in EDITORS:
            due = money_due(f)
            spent = float(Expense.objects.filter(farm=f).aggregate(s=Sum("amount_npr"))["s"] or 0)
            revenue = sum(x.amount_npr for x in Sale.objects.filter(cycle__farm=f))
            f_ = finance_summary(f)  # same profit as the farm's own dashboard
            row.update(spent=spent, revenue=revenue, **due,
                       profit=revenue + f_["other_income"] - spent - f_["interest_so_far"])
        rows.append(row)
    my_tasks = Task.objects.filter(farm__in=farms, assigned_to=request.user).exclude(status=Task.Status.DONE)
    return Response({
        "farms": rows,
        "my_open_tasks": my_tasks.count(),
        "active_cycles": CropCycle.objects.filter(farm__in=farms).exclude(status=CropCycle.Status.CLOSED).count(),
    })
