from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.permissions import EDITORS, IsStaffOrReadOnly, role_in
from farms.models import Farm

from .market import farm_market
from .models import Crop, MarketPrice, TaskTemplate
from .serializers import CropSerializer, MarketPriceSerializer, TaskTemplateSerializer


class CropViewSet(viewsets.ModelViewSet):
    """Everyone signed in can read crop data; only platform admins change it."""

    queryset = Crop.objects.prefetch_related("task_templates", "market_prices")
    serializer_class = CropSerializer
    permission_classes = [IsStaffOrReadOnly]
    filterset_fields = ["active"]


class TaskTemplateViewSet(viewsets.ModelViewSet):
    queryset = TaskTemplate.objects.all()
    serializer_class = TaskTemplateSerializer
    permission_classes = [IsStaffOrReadOnly]
    filterset_fields = ["crop"]


class MarketPriceViewSet(viewsets.ModelViewSet):
    queryset = MarketPrice.objects.all()
    serializer_class = MarketPriceSerializer
    permission_classes = [IsStaffOrReadOnly]
    filterset_fields = ["crop"]


@api_view(["GET"])
def farm_market_view(request, farm_id):
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    return Response(farm_market(farm, with_money=role_in(request.user, farm.organization_id) in EDITORS))
