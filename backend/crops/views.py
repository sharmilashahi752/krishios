from rest_framework import viewsets

from accounts.permissions import IsStaffOrReadOnly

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
