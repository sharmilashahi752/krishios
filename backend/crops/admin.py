from django.contrib import admin

from .models import Crop, MarketPrice, TaskTemplate


class TaskTemplateInline(admin.TabularInline):
    model = TaskTemplate
    extra = 0


@admin.register(Crop)
class CropAdmin(admin.ModelAdmin):
    list_display = ["name", "expected_yield_kg_per_ha", "expected_price_npr_per_kg", "cost_npr_per_ha", "reviewed", "source_date"]
    inlines = [TaskTemplateInline]


@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    list_display = ["crop", "commodity", "date", "market", "avg_npr_per_kg"]
    list_filter = ["crop", "date"]
