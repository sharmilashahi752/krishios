from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from crops.models import Crop
from farms.models import Farm, Field


class CropCycle(models.Model):
    """One planting of one crop, from land preparation to final sale."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        GROWING = "growing", "Growing"
        HARVESTING = "harvesting", "Harvesting"
        CLOSED = "closed", "Closed"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="cycles")
    field = models.ForeignKey(Field, null=True, blank=True, on_delete=models.SET_NULL, related_name="cycles")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    # A crop planned on two fields becomes two cycles.
    plan_item = models.ForeignKey("planner.PlanItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="cycles")
    area_ha = models.FloatField()
    start_date = models.DateField()
    expected_end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    # Planned figures (copied from the approved plan, or typed in for unplanned cycles)
    planned_yield_kg = models.FloatField(default=0)
    planned_revenue = models.FloatField(default=0)
    planned_cost = models.FloatField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.crop} ({self.area_ha:.3f} ha, {self.start_date})"


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "To do"
        DOING = "doing", "In progress"
        DONE = "done", "Done"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="tasks")
    cycle = models.ForeignKey(CropCycle, null=True, blank=True, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=150)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.TODO)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["status", "due_date", "id"]

    def __str__(self):
        return self.title


class Activity(models.Model):
    """A daily log entry: what was done, by whom, and how long it took."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="activities")
    cycle = models.ForeignKey(CropCycle, null=True, blank=True, on_delete=models.SET_NULL, related_name="activities")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="activities")
    date = models.DateField()
    description = models.TextField()
    labour_hours = models.FloatField(default=0)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name_plural = "activities"

    def __str__(self):
        return f"{self.date}: {self.description[:40]}"


class Expense(models.Model):
    class Category(models.TextChoices):
        SEED = "seed", "Seeds and seedlings"
        FERTILIZER = "fertilizer", "Fertilizer and compost"
        PESTICIDE = "pesticide", "Pesticide"
        LABOUR = "labour", "Labour"
        IRRIGATION = "irrigation", "Irrigation"
        EQUIPMENT = "equipment", "Equipment and tools"
        TRANSPORT = "transport", "Transport"
        OTHER = "other", "Other"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="expenses")
    cycle = models.ForeignKey(CropCycle, null=True, blank=True, on_delete=models.SET_NULL, related_name="expenses")
    date = models.DateField()
    category = models.CharField(max_length=12, choices=Category.choices)
    description = models.CharField(max_length=200, blank=True)
    amount_npr = models.DecimalField(max_digits=12, decimal_places=2)
    supplier = models.CharField(max_length=120, blank=True, help_text="Shop or person paid, e.g. the agrovet")
    paid_npr = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                   help_text="Paid so far, if bought on credit. Empty means paid in full.")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    @property
    def due_npr(self):
        return 0.0 if self.paid_npr is None else max(float(self.amount_npr) - float(self.paid_npr), 0.0)

    def __str__(self):
        return f"{self.date} {self.get_category_display()} NPR {self.amount_npr}"


class Labourer(models.Model):
    """Someone who works on the farm for a daily wage. Not a KrishiOS account."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="labourers")
    name = models.CharField(max_length=80)
    day_wage_npr = models.DecimalField(max_digits=8, decimal_places=2)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-active", "name"]

    def __str__(self):
        return self.name


class WorkDay(models.Model):
    """What a labourer worked on one date. The wage and the crop are on its expense (wages.py)."""

    labourer = models.ForeignKey(Labourer, on_delete=models.CASCADE, related_name="work_days")
    date = models.DateField()
    days = models.FloatField()
    expense = models.OneToOneField(Expense, on_delete=models.CASCADE, related_name="work_day")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.labourer}: {self.days:g} days"


class InventoryItem(models.Model):
    class Category(models.TextChoices):
        SEED = "seed", "Seed"
        FERTILIZER = "fertilizer", "Fertilizer"
        PESTICIDE = "pesticide", "Pesticide"
        TOOL = "tool", "Tool"
        PRODUCE = "produce", "Produce"
        OTHER = "other", "Other"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="inventory")
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER)
    unit = models.CharField(max_length=20, default="kg")
    low_stock_level = models.FloatField(default=0)
    waiting_days = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(365)],
                                                    help_text="Pesticides: days to wait before harvest, from the label")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["farm", "name"], name="unique_item_per_farm")]

    def __str__(self):
        return self.name

    @property
    def quantity(self):
        total = 0.0
        for m in self.movements.all():
            total += m.signed_quantity
        return total


class StockMovement(models.Model):
    class Kind(models.TextChoices):
        IN = "in", "Stock in (bought or produced)"
        OUT = "out", "Stock out (used or sold)"
        ADJUST = "adjust", "Count correction (+/−)"

    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name="movements")
    date = models.DateField()
    kind = models.CharField(max_length=6, choices=Kind.choices)
    quantity = models.FloatField(help_text="Positive for in/out; adjustments may be negative")
    unit_cost_npr = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cycle = models.ForeignKey(CropCycle, null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movements")
    expense = models.OneToOneField(Expense, null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movement")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.item} {self.kind} {self.quantity:g} {self.item.unit}"

    @property
    def signed_quantity(self):
        if self.kind == self.Kind.OUT:
            return -abs(self.quantity)
        if self.kind == self.Kind.IN:
            return abs(self.quantity)
        return self.quantity


class Harvest(models.Model):
    cycle = models.ForeignKey(CropCycle, on_delete=models.CASCADE, related_name="harvests")
    date = models.DateField()
    quantity_kg = models.FloatField()
    grade = models.CharField(max_length=20, blank=True, help_text="e.g. A, B, reject")
    notes = models.CharField(max_length=200, blank=True)
    public_token = models.CharField(max_length=24, null=True, blank=True, unique=True, editable=False,
                                    help_text="Set while buyers may open this harvest's page")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.cycle.crop} {self.quantity_kg:g} kg"


class Order(models.Model):
    """Something a buyer asked for, often before the harvest. Each delivery is a Sale (orders.py)."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="orders")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT, related_name="+")
    buyer = models.CharField(max_length=120)
    quantity_kg = models.FloatField()
    price_npr_per_kg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Empty: agreed on delivery")
    deliver_on = models.DateField()
    notes = models.CharField(max_length=200, blank=True)
    closed = models.BooleanField(default=False, help_text="Cancelled, or finished with less than was ordered")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["closed", "deliver_on", "id"]

    def __str__(self):
        return f"{self.buyer}: {self.quantity_kg:g} kg {self.crop}, {self.deliver_on}"

    @property
    def delivered_kg(self):
        if hasattr(self, "delivered"):  # from orders.with_delivered
            return self.delivered or 0.0
        return sum(s.quantity_kg for s in self.sales.all())

    @property
    def left_kg(self):
        return max(self.quantity_kg - self.delivered_kg, 0.0)


class Sale(models.Model):
    cycle = models.ForeignKey(CropCycle, on_delete=models.CASCADE, related_name="sales")
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL, related_name="sales")
    date = models.DateField()
    buyer = models.CharField(max_length=120, blank=True)
    quantity_kg = models.FloatField()
    price_npr_per_kg = models.DecimalField(max_digits=10, decimal_places=2)
    paid_npr = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                   help_text="Received so far, if sold on credit. Empty means paid in full.")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.cycle.crop} {self.quantity_kg:g} kg"

    @property
    def amount_npr(self):
        return float(self.price_npr_per_kg) * self.quantity_kg

    @property
    def due_npr(self):
        return 0.0 if self.paid_npr is None else max(self.amount_npr - float(self.paid_npr), 0.0)


class Loan(models.Model):
    """Money borrowed for the farm. Borrowed money is not income; only its interest is a cost."""

    class Source(models.TextChoices):
        BANK = "bank", "Bank"
        COOPERATIVE = "cooperative", "Cooperative (sahakari)"
        MICROFINANCE = "microfinance", "Microfinance"
        PERSON = "person", "Relative or moneylender"
        OTHER = "other", "Other"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="loans")
    lender = models.CharField(max_length=120)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.BANK)
    amount_npr = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate_pct = models.FloatField(help_text="Yearly interest, simple, e.g. 12 for 12%")
    date = models.DateField(help_text="Date the money was received")
    due_date = models.DateField(null=True, blank=True)
    purpose = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.lender} NPR {self.amount_npr}"


class LoanRepayment(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="repayments")
    date = models.DateField()
    amount_npr = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.loan.lender} NPR {self.amount_npr}"


class OtherIncome(models.Model):
    """Farm income that is not a crop sale, such as a government subsidy or a grant."""

    class Kind(models.TextChoices):
        SUBSIDY = "subsidy", "Government subsidy"
        GRANT = "grant", "Grant or project support"
        INSURANCE = "insurance", "Crop insurance claim"
        OTHER = "other", "Other income"

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="other_income")
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.SUBSIDY)
    source = models.CharField(max_length=120, blank=True, help_text="e.g. Prime Minister Agriculture Modernization Project")
    description = models.CharField(max_length=200, blank=True)
    amount_npr = models.DecimalField(max_digits=12, decimal_places=2)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.get_kind_display()} NPR {self.amount_npr}"
