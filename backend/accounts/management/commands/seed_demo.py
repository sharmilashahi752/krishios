"""Create a demo farm with a full season of records, for presentations.

Logins (password for all: krishios-demo-2026):
  sita  - farm owner      gita - manager      ram - worker      admin - platform admin
All records are made up for demonstration.
"""
import datetime as dt
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Membership, Organization
from billing.models import PlanTier, Subscription
from crops.models import Crop
from diary.models import (
    Activity, CropCycle, Expense, Harvest, InventoryItem, Loan, LoanRepayment, OtherIncome, Sale, StockMovement, Task,
)
from farms.models import Farm, Field
from planner import services

PASSWORD = "krishios-demo-2026"
User = get_user_model()


class Command(BaseCommand):
    help = "Create demo users, a farm, an approved plan and a season of records."

    @transaction.atomic
    def handle(self, *args, **opts):
        call_command("seed_crops", verbosity=0)
        call_command("seed_diseases", verbosity=0)
        call_command("seed_knowledge", verbosity=0)
        if Organization.objects.filter(name="Sita Vegetable Farm (demo)").exists():
            self.stdout.write("Demo data already exists.")
            return

        def user(name, first, staff=False):
            u, _ = User.objects.get_or_create(username=name, defaults={"first_name": first, "is_staff": staff, "is_superuser": staff})
            u.set_password(PASSWORD)
            u.save()
            return u

        sita, gita, ram = user("sita", "Sita"), user("gita", "Gita"), user("ram", "Ram")
        user("admin", "Admin", staff=True)
        org = Organization.objects.create(name="Sita Vegetable Farm (demo)")
        for u, role in ((sita, "owner"), (gita, "manager"), (ram, "worker")):
            Membership.objects.create(user=u, organization=org, role=role)
        Subscription.objects.create(organization=org, tier=PlanTier.objects.get(code="business"), source="gift",
                                    ends_on=timezone.localdate() + dt.timedelta(days=365))

        farm = Farm.objects.create(organization=org, name="Kohalpur farm", district="Banke",
                                   municipality="Kohalpur", preferred_land_unit="kattha")
        upper = Field.objects.create(farm=farm, name="Upper plot", area_ha=0.5079, irrigated=True)  # 15 kattha
        lower = Field.objects.create(farm=farm, name="Lower plot", area_ha=0.3386, irrigated=True)  # 10 kattha
        Field.objects.create(farm=farm, name="Dry corner", area_ha=0.1016, irrigated=False)  # 3 kattha

        self._past_season(farm, sita, gita, ram, upper, lower)
        self._loan_and_subsidy(farm, sita)

        start = dt.date(2026, 9, 18)  # harvests and sales fall before 20 December 2026
        limits = dict(land_ha=0.9481, budget_npr=260000, water_m3=4000, labour_days=230, max_share=0.6)
        items = services.build_inputs(farm, "winter", [{"crop": c} for c in Crop.objects.filter(active=True)])
        result = services.run(items, limits, services.irrigated_area(farm))
        plan = services.save_plan(farm, sita, {"name": "Winter 2026 plan", "season": "winter", "start_date": start, **limits}, items, result)
        cycles = services.approve_plan(plan, sita, {})
        for c in cycles:
            c.field = [upper, lower][cycles.index(c) % 2]
            c.status = CropCycle.Status.HARVESTING
            c.save()

        tasks = list(Task.objects.filter(farm=farm).order_by("due_date"))
        # The crops are being harvested, so every task up to the harvest is done.
        for t in tasks:
            t.status = Task.Status.DONE
            t.assigned_to = ram
            t.save()

        urea = InventoryItem.objects.create(farm=farm, name="Urea", category="fertilizer", unit="kg", low_stock_level=10)
        compost = InventoryItem.objects.create(farm=farm, name="Compost", category="fertilizer", unit="kg", low_stock_level=100)
        for item, qty, cost in ((urea, 50, "38"), (compost, 1500, "6")):
            # Compost bought on credit from the agrovet: Rs 5,000 paid so far.
            exp = Expense.objects.create(farm=farm, date=start, category="fertilizer", amount_npr=Decimal(cost) * qty,
                                         description=f"Bought {qty} kg {item.name}", supplier="Kohalpur Agrovet",
                                         paid_npr=Decimal("5000") if item is compost else None, recorded_by=gita)
            StockMovement.objects.create(item=item, date=start, kind="in", quantity=qty, unit_cost_npr=Decimal(cost), expense=exp)
        Expense.objects.create(farm=farm, date=start, category="equipment", amount_npr=Decimal("6500"),
                               description="Sprayer repair (whole farm)", supplier="Bhandari Workshop", recorded_by=gita)

        for i, c in enumerate(cycles):
            share = c.planned_cost
            Expense.objects.create(farm=farm, cycle=c, date=start + dt.timedelta(days=3), category="seed",
                                   amount_npr=Decimal(round(share * 0.18)), description=f"{c.crop.name} seed", recorded_by=gita)
            Expense.objects.create(farm=farm, cycle=c, date=start + dt.timedelta(days=30), category="labour",
                                   amount_npr=Decimal(round(share * 0.55)), description="Hired labour", recorded_by=gita)
            Expense.objects.create(farm=farm, cycle=c, date=start + dt.timedelta(days=50), category="pesticide",
                                   amount_npr=Decimal(round(share * (0.25 + 0.1 * i))), description="Spray", recorded_by=gita)
            StockMovement.objects.create(item=urea, date=start + dt.timedelta(days=45), kind="out", quantity=20, cycle=c)
            Activity.objects.create(farm=farm, cycle=c, date=start + dt.timedelta(days=46), labour_hours=6,
                                    description=f"Top-dressed {c.crop.name} with urea", recorded_by=ram)
            harvest = c.planned_yield_kg * (0.85 + 0.15 * i)
            Harvest.objects.create(cycle=c, date=start + dt.timedelta(days=c.crop.duration_days - 5),
                                   quantity_kg=round(harvest), grade="A", recorded_by=ram)
            price = c.plan_item.price_npr_per_kg * (0.9 + 0.12 * i)
            qty, rate = round(harvest * 0.9), Decimal(str(round(price, 2)))
            # The wholesaler pays the second crop later: 40% received so far.
            Sale.objects.create(cycle=c, date=start + dt.timedelta(days=c.crop.duration_days - 3),
                                buyer="Nepalgunj wholesale", quantity_kg=qty, price_npr_per_kg=rate,
                                paid_npr=(rate * qty * Decimal("0.4")).quantize(Decimal("1")) if i == 1 else None,
                                recorded_by=gita)

        self.stdout.write(self.style.SUCCESS(
            f"Demo ready. Log in as sita / gita / ram / admin with password {PASSWORD}"))

    def _loan_and_subsidy(self, farm, sita):
        """A cooperative loan taken for the spring season, partly repaid, and a municipal subsidy."""
        loan = Loan.objects.create(farm=farm, lender="Kohalpur Krishi Sahakari", source="cooperative",
                                   amount_npr=Decimal("200000"), interest_rate_pct=11, date=dt.date(2026, 2, 1),
                                   due_date=dt.date(2027, 2, 1), purpose="Seed, labour and drip pipes", recorded_by=sita)
        LoanRepayment.objects.create(loan=loan, date=dt.date(2026, 8, 1), amount_npr=Decimal("60000"),
                                     note="After the spring harvest", recorded_by=sita)
        OtherIncome.objects.create(farm=farm, date=dt.date(2026, 10, 10), kind="subsidy", source="Kohalpur Municipality",
                                   description="Vegetable seed and plastic tunnel subsidy", amount_npr=Decimal("25000"),
                                   recorded_by=sita)

    def _past_season(self, farm, sita, gita, ram, upper, lower):
        """A finished spring 2026 season, so Analytics can compare seasons and suggest lessons."""
        start = dt.date(2026, 2, 15)
        limits = dict(land_ha=0.8465, budget_npr=240000, water_m3=4200, labour_days=220, max_share=0.6)
        items = services.build_inputs(farm, "spring", [{"crop": c} for c in Crop.objects.filter(active=True)])
        result = services.run(items, limits, services.irrigated_area(farm))
        plan = services.save_plan(farm, sita, {"name": "Spring 2026 plan", "season": "spring", "start_date": start, **limits}, items, result)
        cycles = services.approve_plan(plan, sita, {})
        # How the season really went: first crop did worse than planned, the others a bit better.
        outcome = [(0.72, 0.88, 1.12), (1.05, 1.04, 0.97), (1.1, 0.95, 1.0), (0.95, 1.0, 1.05)]
        for i, c in enumerate(cycles):
            yld, price, cost = outcome[i % len(outcome)]
            c.field = [upper, lower][i % 2]
            c.status = CropCycle.Status.CLOSED
            c.save()
            for days, cat, share in ((2, "seed", 0.2), (25, "labour", 0.45), (40, "fertilizer", 0.15), (55, "pesticide", 0.2)):
                Expense.objects.create(farm=farm, cycle=c, date=start + dt.timedelta(days=days), category=cat,
                                       amount_npr=Decimal(round(c.planned_cost * share * cost)),
                                       description=f"{c.crop.name} {cat}", recorded_by=gita)
            end = start + dt.timedelta(days=c.crop.duration_days)
            harvested = round(c.planned_yield_kg * yld)
            Harvest.objects.create(cycle=c, date=end - dt.timedelta(days=8), quantity_kg=round(harvested * 0.6), grade="A", recorded_by=ram)
            Harvest.objects.create(cycle=c, date=end - dt.timedelta(days=2), quantity_kg=round(harvested * 0.35), grade="B", recorded_by=ram)
            Harvest.objects.create(cycle=c, date=end - dt.timedelta(days=2), quantity_kg=round(harvested * 0.05), grade="reject", recorded_by=ram)
            p = c.plan_item.price_npr_per_kg * price
            Sale.objects.create(cycle=c, date=end - dt.timedelta(days=7), buyer="Kohalpur haat bazaar", quantity_kg=round(harvested * 0.6),
                                price_npr_per_kg=Decimal(str(round(p, 2))), recorded_by=gita)
            Sale.objects.create(cycle=c, date=end - dt.timedelta(days=1), buyer="Nepalgunj wholesale", quantity_kg=round(harvested * 0.34),
                                price_npr_per_kg=Decimal(str(round(p * 0.85, 2))), recorded_by=gita)
        Task.objects.filter(cycle__in=cycles).update(status=Task.Status.DONE, assigned_to=ram)
        plan.status = plan.Status.ARCHIVED
        plan.save(update_fields=["status"])
