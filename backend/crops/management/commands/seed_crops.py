"""Load starting coefficients for the five prototype crops.

IMPORTANT: these numbers are rough, illustrative starting values for testing
the software. They are NOT verified agronomic data. Replace them with values
from agricultural guides, expert review and farmer estimates (and record the
source and date) before using results for any real decision.
"""
from django.core.management.base import BaseCommand

from crops.models import Crop, TaskTemplate

SOURCE = "Illustrative placeholder values for software testing - replace with verified data"

CROPS = [
    # name, nepali, yield kg/ha, price NPR/kg, cost NPR/ha, water m3/ha, labour days/ha, days, seasons
    ("Tomato", "गोलभेडा", 20000, 45, 550000, 6000, 420, 120, ["spring", "summer"]),
    ("Potato", "आलु", 16000, 32, 380000, 4500, 220, 100, ["winter", "spring"]),
    ("Cucumber", "काँक्रो", 18000, 38, 320000, 5000, 300, 80, ["spring", "summer"]),
    ("Cabbage", "बन्दा", 26000, 22, 280000, 4000, 230, 90, ["winter", "spring"]),
    ("Cauliflower", "काउली", 17000, 42, 340000, 4500, 260, 95, ["winter", "summer"]),
]

TASKS = {
    "Tomato": [(0, "Prepare nursery beds"), (10, "Prepare field and apply compost"), (28, "Transplant seedlings"),
               (40, "Stake plants"), (45, "Top-dress fertilizer"), (55, "Scout for blight and pests"), (85, "Start harvest")],
    "Potato": [(0, "Prepare field and apply compost"), (5, "Plant seed tubers"), (35, "Earth up"),
               (45, "Scout for late blight"), (95, "Harvest")],
    "Cucumber": [(0, "Prepare field and pits"), (3, "Sow seeds"), (20, "Set up trellis"),
                 (30, "Top-dress fertilizer"), (35, "Scout for downy mildew"), (50, "Start harvest")],
    "Cabbage": [(0, "Prepare nursery"), (10, "Prepare field"), (30, "Transplant seedlings"),
                (50, "Top-dress fertilizer"), (55, "Scout for diamondback moth"), (85, "Harvest heads")],
    "Cauliflower": [(0, "Prepare nursery"), (10, "Prepare field"), (30, "Transplant seedlings"),
                    (50, "Top-dress fertilizer"), (60, "Blanch curds"), (90, "Harvest curds")],
}


class Command(BaseCommand):
    help = "Create or update the five prototype crops with placeholder coefficients."

    def handle(self, *args, **opts):
        for name, ne, y, p, c, w, l, d, seasons in CROPS:
            crop, created = Crop.objects.update_or_create(
                name=name,
                defaults=dict(
                    name_ne=ne, expected_yield_kg_per_ha=y, expected_price_npr_per_kg=p, cost_npr_per_ha=c,
                    water_m3_per_ha=w, labour_days_per_ha=l, duration_days=d, seasons=seasons,
                    source=SOURCE, reviewed=False,
                ),
            )
            if not crop.task_templates.exists():
                TaskTemplate.objects.bulk_create(
                    [TaskTemplate(crop=crop, day_offset=off, title=t) for off, t in TASKS[name]]
                )
            self.stdout.write(f"{'Created' if created else 'Updated'} {name}")
