from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.views import MeView, OrganizationViewSet, RegisterView
from crops.views import CropViewSet, MarketPriceViewSet, TaskTemplateViewSet
from diary.views import (
    ActivityViewSet, CropCycleViewSet, ExpenseViewSet, HarvestViewSet, InventoryItemViewSet, SaleViewSet,
    StockMovementViewSet, TaskViewSet,
)
from farms.views import FarmViewSet, FieldViewSet, land_units
from planner.views import PlanViewSet

router = DefaultRouter()
router.register("organizations", OrganizationViewSet, basename="organization")
router.register("farms", FarmViewSet)
router.register("fields", FieldViewSet)
router.register("crops", CropViewSet)
router.register("task-templates", TaskTemplateViewSet)
router.register("market-prices", MarketPriceViewSet)
router.register("plans", PlanViewSet)
router.register("cycles", CropCycleViewSet)
router.register("tasks", TaskViewSet)
router.register("activities", ActivityViewSet)
router.register("expenses", ExpenseViewSet)
router.register("inventory", InventoryItemViewSet)
router.register("stock-movements", StockMovementViewSet)
router.register("harvests", HarvestViewSet)
router.register("sales", SaleViewSet)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view()),
    path("api/auth/token/", TokenObtainPairView.as_view()),
    path("api/auth/token/refresh/", TokenRefreshView.as_view()),
    path("api/auth/me/", MeView.as_view()),
    path("api/land-units/", land_units),
    path("api/", include(router.urls)),
]
