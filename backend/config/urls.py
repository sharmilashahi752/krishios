from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts import problems
from accounts.views import (
    ChangePasswordView, InvitationViewSet, LoginView, LogoutView, MeView, OrganizationViewSet, RefreshView, RegisterView, ResetPasswordView, TwoStepView,
    admin_reset_code, admin_two_step_off,
)
from crops.views import CropViewSet, MarketPriceViewSet, TaskTemplateViewSet, farm_market_view, price_seasons_view
from diary.views import (
    ActivityViewSet, CropCycleViewSet, ExpenseViewSet, HarvestViewSet, InventoryItemViewSet, LoanRepaymentViewSet,
    LoanViewSet, OtherIncomeViewSet, SaleViewSet, StockMovementViewSet, TaskViewSet,
    LabourerViewSet, OrderViewSet, WorkDayViewSet, harvest_forecast, import_records, order_stock, public_harvest, read_bill, read_notebook, record_work, save_bill, waiting_days,
)
from farms.views import FarmViewSet, FieldViewSet, SensorViewSet, SoilTestViewSet, land_units, read_soil_report
from farms.sensors import receive as receive_reading
from planner.views import PlanViewSet
from analytics.views import dashboard, farm_analytics_view, own_figures_view
from copilot.views import ConversationViewSet, KnowledgeDocumentViewSet, copilot_status, knowledge_search
from vision.views import DiseaseViewSet, InspectionViewSet, model_status, nearby_diseases
from weather.views import districts, farm_weather_view
from accounts.views import platform_stats
from advisor.views import NotificationViewSet, PriceAlertViewSet, farm_advisor, farm_brief, push_device, season_review
from billing import views as billing
from config.health import health

router = DefaultRouter()
router.register("organizations", OrganizationViewSet, basename="organization")
router.register("invitations", InvitationViewSet, basename="invitation")
router.register("farms", FarmViewSet)
router.register("fields", FieldViewSet)
router.register("soil-tests", SoilTestViewSet)
router.register("sensors", SensorViewSet)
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
router.register("orders", OrderViewSet)
router.register("labourers", LabourerViewSet)
router.register("work-days", WorkDayViewSet)
router.register("harvests", HarvestViewSet)
router.register("sales", SaleViewSet)
router.register("loans", LoanViewSet)
router.register("loan-repayments", LoanRepaymentViewSet)
router.register("other-income", OtherIncomeViewSet)
router.register("diseases", DiseaseViewSet)
router.register("inspections", InspectionViewSet)
router.register("knowledge", KnowledgeDocumentViewSet, basename="knowledge")
router.register("conversations", ConversationViewSet, basename="conversation")
router.register("price-alerts", PriceAlertViewSet)
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view()),
    path("api/auth/token/", LoginView.as_view()),
    path("api/auth/token/refresh/", RefreshView.as_view()),
    path("api/auth/logout/", LogoutView.as_view()),
    path("api/auth/me/", MeView.as_view()),
    path("api/auth/password/", ChangePasswordView.as_view()),
    path("api/auth/two-step/", TwoStepView.as_view()),
    path("api/auth/reset-password/", ResetPasswordView.as_view()),
    path("api/land-units/", land_units),
    path("api/dashboard/", dashboard),
    path("api/farms/<int:farm_id>/analytics/", farm_analytics_view),
    path("api/farms/<int:farm_id>/own-figures/", own_figures_view),
    path("api/farms/<int:farm_id>/weather/", farm_weather_view),
    path("api/farms/<int:farm_id>/market/", farm_market_view),
    path("api/price-seasons/", price_seasons_view),
    path("api/farms/<int:farm_id>/work/", record_work),
    path("api/farms/<int:farm_id>/order-stock/", order_stock),
    path("api/sensor-reading/", receive_reading),
    path("api/farms/<int:farm_id>/read-bill/", read_bill),
    path("api/farms/<int:farm_id>/read-notebook/", read_notebook),
    path("api/farms/<int:farm_id>/read-soil-report/", read_soil_report),
    path("api/farms/<int:farm_id>/save-bill/", save_bill),
    path("api/farms/<int:farm_id>/import/<str:kind>/", import_records),
    path("api/farms/<int:farm_id>/waiting-days/", waiting_days),
    path("api/farms/<int:farm_id>/forecast/", harvest_forecast),
    path("api/public/harvests/<str:token>/", public_harvest),
    path("api/farms/<int:farm_id>/nearby-diseases/", nearby_diseases),
    path("api/farms/<int:farm_id>/advisor/", farm_advisor),
    path("api/farms/<int:farm_id>/brief/", farm_brief),
    path("api/cycles/<int:cycle_id>/review/", season_review),
    path("api/push/", push_device),
    path("api/districts/", districts),
    path("api/health/", health),
    path("api/billing/tiers/", billing.tiers),
    path("api/billing/<int:org_id>/", billing.subscription),
    path("api/billing/<int:org_id>/allowance/", billing.allowance),
    path("api/billing/<int:org_id>/payments/", billing.send_payment),
    path("api/billing/<int:org_id>/payments/<int:payment_id>/", billing.cancel_payment),
    path("api/admin/billing/", billing.admin_billing),
    path("api/admin/growth/", billing.admin_growth),
    path("api/admin/billing/settings/", billing.admin_settings),
    path("api/admin/billing/tiers/<int:tier_id>/", billing.admin_tier),
    path("api/admin/billing/payments/<int:payment_id>/", billing.admin_review_payment),
    path("api/admin/billing/organizations/<int:org_id>/", billing.admin_set_plan),
    path("api/vision/status/", model_status),
    path("api/copilot/status/", copilot_status),
    path("api/copilot/search/", knowledge_search),
    path("api/problems/", problems.report),
    path("api/admin/problems/", problems.admin_problems),
    path("api/admin/problems/<int:problem_id>/solved/", problems.admin_problem_solved),
    path("api/admin/stats/", platform_stats),
    path("api/admin/reset-code/", admin_reset_code),
    path("api/admin/two-step-off/", admin_two_step_off),
    path("api/", include(router.urls)),
]
