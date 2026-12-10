from django.contrib import admin

from .models import Plan, PlanItem


class PlanItemInline(admin.TabularInline):
    model = PlanItem
    extra = 0


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ["name", "farm", "season", "status", "expected_profit", "created_at"]
    list_filter = ["status", "season"]
    inlines = [PlanItemInline]
