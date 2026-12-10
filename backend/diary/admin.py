from django.contrib import admin

from .models import Activity, CropCycle, Expense, Harvest, InventoryItem, Sale, StockMovement, Task

for m in (Activity, CropCycle, Expense, Harvest, InventoryItem, Sale, StockMovement, Task):
    admin.site.register(m)
