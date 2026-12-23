"""Load starting coefficients for the five prototype crops.

Yield, price and cost come from published Nepal sources (below), but they are
averages: still not reviewed by an agronomist for any one farm. Water, labour
and duration are rough estimates without a published source. Edit them on the
Crops page (and record the source and date) before using results for a real decision.

Sources
- Production Cost Analysis of Major Vegetables (tomato, potato, cauliflower,
  cucumber) at Province 3 (Bagmati), Directorate of Agriculture Development,
  household survey 2019 (Chitwan, Makwanpur, Dhading, Nuwakot, Rasuwa,
  Kathmandu valley).
  https://doad.bagamati.gov.np/sites/default/files/publication/vegetable%20production%20cost%20leaflet%20(1)_0.pdf
  Cost/ha  = mean of the six district costs per ropani x 19.66 ropani/ha
  Yield/ha = (cost per ropani / cost per kg, Table 7) x 19.66
  Price/kg = mean income per ropani / yield per ropani (farm-gate, 2019)
- Statistical Information on Nepalese Agriculture 2081/82 (2024/25), MoALD,
  Table 7.3 national total (cabbage yield 16.09 mt/ha).
  https://ncpvs.gov.np/progressfiles/Statistical-Information-on-Nepalese-Agriculture-2081_082-1787218940.pdf
- Cabbage is not in the Bagmati survey: cost uses cauliflower (same family and
  practices) and price uses the Kalimati wholesale average of Rs 25/kg
  (28 Nov 2026), which is above farm-gate.
"""
import datetime

from django.core.management.base import BaseCommand

from crops.models import Crop, TaskTemplate

BAGMATI = ("Bagmati DoAD vegetable production cost survey 2019 (yield, farm-gate price, cost); "
           "water, labour, duration estimated")
CABBAGE = ("Yield: MoALD Statistical Information 2081/82 national average; price: Kalimati avg Nov 2026; "
           "cost: cauliflower (Bagmati DoAD 2019) as proxy; water, labour, duration estimated")

CROPS = [
    # name, nepali, yield kg/ha, price NPR/kg, cost NPR/ha, water m3/ha, labour days/ha, days, seasons, source, date
    ("Tomato", "गोलभेडा", 47600, 30, 778000, 6000, 420, 120, ["spring", "summer"], BAGMATI, datetime.date(2019, 1, 1)),
    ("Potato", "आलु", 19600, 33, 360000, 4500, 220, 100, ["winter", "spring"], BAGMATI, datetime.date(2019, 1, 1)),
    ("Cucumber", "काँक्रो", 26600, 29, 473000, 5000, 300, 80, ["spring", "summer"], BAGMATI, datetime.date(2019, 1, 1)),
    ("Cabbage", "बन्दा", 16100, 25, 307000, 4000, 230, 90, ["winter", "spring"], CABBAGE, datetime.date(2025, 7, 16)),
    ("Cauliflower", "काउली", 14800, 38, 307000, 4500, 260, 95, ["winter", "summer"], BAGMATI, datetime.date(2019, 1, 1)),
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


FAMILY = {"Tomato": "Solanaceae", "Potato": "Solanaceae", "Cabbage": "Brassicaceae", "Cauliflower": "Brassicaceae",
          "Cucumber": "Cucurbitaceae"}


class Command(BaseCommand):
    help = "Create or update the five prototype crops with sourced Nepal coefficients."

    def handle(self, *args, **opts):
        for name, ne, y, p, c, w, l, d, seasons, source, date in CROPS:
            crop, created = Crop.objects.update_or_create(
                name=name,
                defaults=dict(
                    name_ne=ne, family=FAMILY[name], expected_yield_kg_per_ha=y, expected_price_npr_per_kg=p, cost_npr_per_ha=c,
                    water_m3_per_ha=w, labour_days_per_ha=l, duration_days=d, seasons=seasons,
                    source=source, source_date=date, reviewed=False,
                ),
            )
            if not crop.task_templates.exists():
                TaskTemplate.objects.bulk_create(
                    [TaskTemplate(crop=crop, day_offset=off, title=t) for off, t in TASKS[name]]
                )
            self.stdout.write(f"{'Created' if created else 'Updated'} {name}")
