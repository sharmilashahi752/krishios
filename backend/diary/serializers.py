import datetime as dt
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from crops.models import Crop
from farms.models import Farm, Field
from farms.serializers import OrgOwnedPrimaryKeyField

from accounts.models import Membership
from accounts.permissions import org_ids_for
from . import wages
from .loans import loan_status, overpaid
from .models import (
    Activity, CropCycle, Expense, Harvest, InventoryItem, Labourer, Loan, LoanRepayment, Order, OtherIncome, Sale, StockMovement,
    Task, WorkDay,
)

User = get_user_model()


def FarmField():
    return OrgOwnedPrimaryKeyField(queryset=Farm.objects.all())


def CycleField(**kw):
    return OrgOwnedPrimaryKeyField(queryset=CropCycle.objects.all(), org_lookup="farm__organization_id", **kw)


class HappenedMixin:
    """For records of things that already happened. Catches a mistyped year, such as a
    Bikram Sambat year in an AD date. One day of slack covers other time zones."""

    def validate_date(self, v):
        if v > timezone.localdate() + dt.timedelta(days=1):
            raise serializers.ValidationError("This date is in the future. Check the year.")
        if v.year < 2000:
            raise serializers.ValidationError("This date is too long ago. Check the year.")
        return v


def _not_negative(v):
    if v is not None and v < 0:
        raise serializers.ValidationError("This cannot be less than zero.")
    return v


class HideMoneyMixin:
    """Blanks the money fields of a record for people who are workers on its farm."""

    money_fields = ()

    def farm_of(self, obj):
        return obj.farm

    def to_representation(self, obj):
        data = super().to_representation(obj)
        request = self.context.get("request")
        if request is None:
            return data
        if not hasattr(request, "_worker_orgs"):  # one query per request, not per row
            request._worker_orgs = set(Membership.objects.filter(
                user=request.user, role=Membership.Role.WORKER).values_list("organization_id", flat=True))
        if self.farm_of(obj).organization_id in request._worker_orgs:
            data.update({f: None for f in self.money_fields})
        return data


class SameFarmMixin:
    """Linked records (cycle, task, field) must be on the same farm."""

    links = ("cycle", "task", "field")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        farm = attrs.get("farm") or getattr(self.instance, "farm", None)
        for name in self.links:
            linked = attrs.get(name)
            if linked is not None and farm is not None and linked.farm_id != farm.id:
                raise serializers.ValidationError({name: "This belongs to a different farm."})
        return attrs


class CropCycleSerializer(HideMoneyMixin, SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    field = OrgOwnedPrimaryKeyField(queryset=Field.objects.all(), org_lookup="farm__organization_id",
                                    required=False, allow_null=True)
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all())
    crop_name = serializers.CharField(source="crop.name", read_only=True)
    field_name = serializers.CharField(source="field.name", read_only=True, default=None)
    from_plan = serializers.SerializerMethodField()
    money_fields = ("planned_revenue", "planned_cost")

    validate_planned_yield_kg = staticmethod(_not_negative)
    validate_planned_revenue = staticmethod(_not_negative)
    validate_planned_cost = staticmethod(_not_negative)

    def validate_area_ha(self, v):
        if v <= 0:
            raise serializers.ValidationError("Area must be more than zero.")
        return v

    def validate(self, attrs):
        attrs = super().validate(attrs)
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("expected_end_date", getattr(self.instance, "expected_end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"expected_end_date": "The end date cannot be before the start date."})
        return attrs

    class Meta:
        model = CropCycle
        fields = [
            "id", "farm", "field", "field_name", "crop", "crop_name", "area_ha", "start_date", "expected_end_date",
            "status", "planned_yield_kg", "planned_revenue", "planned_cost", "notes", "from_plan",
        ]

    def get_from_plan(self, obj):
        return obj.plan_item.plan_id if obj.plan_item_id else None


class ColleagueField(serializers.PrimaryKeyRelatedField):
    """A person from one of the user's businesses. Anyone else looks like they do not exist."""

    def get_queryset(self):
        orgs = org_ids_for(self.context["request"].user)
        return super().get_queryset().filter(memberships__organization_id__in=orgs).distinct()


class TaskSerializer(SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    cycle = CycleField(required=False, allow_null=True)
    assigned_to = ColleagueField(queryset=User.objects.all(), required=False, allow_null=True)
    assigned_to_name = serializers.CharField(source="assigned_to.username", read_only=True, default=None)
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True, default=None)

    class Meta:
        model = Task
        fields = ["id", "farm", "cycle", "crop_name", "title", "due_date", "status", "assigned_to",
                  "assigned_to_name", "notes", "completed_at"]
        read_only_fields = ["completed_at"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        user = attrs.get("assigned_to")
        farm = attrs.get("farm") or getattr(self.instance, "farm", None)
        if user and farm and not user.memberships.filter(organization_id=farm.organization_id).exists():
            raise serializers.ValidationError({"assigned_to": "This person is not a member of this farm's organization."})
        return attrs


class ActivitySerializer(HappenedMixin, SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    cycle = CycleField(required=False, allow_null=True)
    task = OrgOwnedPrimaryKeyField(queryset=Task.objects.all(), org_lookup="farm__organization_id",
                                   required=False, allow_null=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True, default=None)
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True, default=None)

    class Meta:
        model = Activity
        fields = ["id", "farm", "cycle", "crop_name", "task", "date", "description", "labour_hours",
                  "recorded_by", "recorded_by_name", "created_at"]
        read_only_fields = ["recorded_by", "created_at"]

    validate_labour_hours = staticmethod(_not_negative)


class ExpenseSerializer(HappenedMixin, SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    cycle = CycleField(required=False, allow_null=True)
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True, default=None)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    due_npr = serializers.FloatField(read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "farm", "cycle", "crop_name", "date", "category", "category_label", "description",
                  "supplier", "amount_npr", "paid_npr", "due_npr", "recorded_by"]
        read_only_fields = ["recorded_by"]

    def validate_amount_npr(self, v):
        if v <= 0:
            raise serializers.ValidationError("Amount must be more than zero.")
        return v

    def validate(self, attrs):
        attrs = super().validate(attrs)
        amount = attrs.get("amount_npr", getattr(self.instance, "amount_npr", None))
        paid = attrs.get("paid_npr", getattr(self.instance, "paid_npr", None))
        _check_paid(paid, amount)
        return attrs


def _check_paid(paid, amount):
    if paid is None or amount is None:
        return
    if paid < 0:
        raise serializers.ValidationError({"paid_npr": "Paid amount cannot be negative."})
    if float(paid) > float(amount) + 0.005:
        raise serializers.ValidationError({"paid_npr": f"Paid amount cannot be more than the total (Rs {float(amount):,.0f})."})


class InventoryItemSerializer(serializers.ModelSerializer):
    farm = FarmField()
    quantity = serializers.FloatField(read_only=True)
    low_stock = serializers.SerializerMethodField()

    class Meta:
        model = InventoryItem
        fields = ["id", "farm", "name", "category", "unit", "low_stock_level", "waiting_days", "quantity", "low_stock"]

    validate_low_stock_level = staticmethod(_not_negative)

    def validate(self, attrs):
        farm = attrs.get("farm") or self.instance.farm
        same = InventoryItem.objects.filter(farm=farm, name__iexact=attrs.get("name", getattr(self.instance, "name", "")))
        if same.exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"name": "You already have an item with this name."})
        return attrs

    def get_validators(self):
        return []  # replaced by the clearer check above

    def get_low_stock(self, obj):
        return obj.low_stock_level > 0 and obj.quantity <= obj.low_stock_level


def stock_after(item, without=None, plus=0.0):
    """What would be left of an item without one movement and with another added."""
    return sum(m.signed_quantity for m in item.movements.all() if m.pk != getattr(without, "pk", None)) + plus


class StockMovementSerializer(HideMoneyMixin, HappenedMixin, serializers.ModelSerializer):
    item = OrgOwnedPrimaryKeyField(queryset=InventoryItem.objects.all(), org_lookup="farm__organization_id")
    cycle = CycleField(required=False, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    record_expense = serializers.BooleanField(write_only=True, required=False, default=False,
                                              help_text="For stock in with a unit cost: also add it as an expense")

    money_fields = ("unit_cost_npr",)
    validate_unit_cost_npr = staticmethod(_not_negative)

    def farm_of(self, obj):
        return obj.item.farm

    class Meta:
        model = StockMovement
        fields = ["id", "item", "item_name", "unit", "date", "kind", "quantity", "unit_cost_npr", "cycle",
                  "expense", "note", "record_expense"]
        read_only_fields = ["expense"]

    def validate(self, attrs):
        item = attrs.get("item") or self.instance.item
        cycle = attrs.get("cycle")
        if cycle and cycle.farm_id != item.farm_id:
            raise serializers.ValidationError({"cycle": "This belongs to a different farm."})
        kind = attrs.get("kind") or self.instance.kind
        qty = attrs.get("quantity", getattr(self.instance, "quantity", None))
        if kind in ("in", "out") and qty is not None and qty <= 0:
            raise serializers.ValidationError({"quantity": "Quantity must be more than zero."})
        new = StockMovement(kind=kind, quantity=qty or 0).signed_quantity
        rest = stock_after(item, without=self.instance)
        # Never below zero, unless this makes an old shortage smaller.
        if rest + new < -1e-9 and rest + new < item.quantity:
            if kind == "in":
                raise serializers.ValidationError({"quantity": f"{-rest:g} {item.unit} of this stock is already used."})
            raise serializers.ValidationError({"quantity": f"Only {max(rest, 0):g} {item.unit} in stock."})
        if self.instance and item.pk != self.instance.item_id and stock_after(self.instance.item, without=self.instance) < -1e-9:
            raise serializers.ValidationError({"item": "Part of this stock is already used, so it cannot be moved to another item."})
        if self.instance and self.instance.expense_id and (kind != "in" or not attrs.get("unit_cost_npr", self.instance.unit_cost_npr)):
            raise serializers.ValidationError("This purchase is also in Expenses. Keep it as stock in with a unit cost, or delete the expense first.")
        if attrs.get("record_expense") and (kind != "in" or not attrs.get("unit_cost_npr", getattr(self.instance, "unit_cost_npr", None))):
            raise serializers.ValidationError({"record_expense": "Only stock in with a unit cost can be recorded as an expense."})
        return attrs

    def create(self, data):
        record_expense = data.pop("record_expense", False)
        movement = super().create(data)
        if record_expense:
            self._add_expense(movement)
        return movement

    def update(self, instance, data):
        record_expense = data.pop("record_expense", False)
        before = (instance.quantity, instance.unit_cost_npr, instance.date, instance.item_id, instance.cycle_id)
        movement = super().update(instance, data)
        if movement.expense_id and before != (movement.quantity, movement.unit_cost_npr, movement.date, movement.item_id, movement.cycle_id):
            e = movement.expense  # keep the money record the same as the stock record
            for k, v in self._expense_values(movement).items():
                setattr(e, k, v)
            _check_paid(e.paid_npr, e.amount_npr)
            e.save()
        elif record_expense and not movement.expense_id:
            self._add_expense(movement)
        return movement

    def _expense_values(self, m):
        return dict(
            cycle=m.cycle, date=m.date,
            category=m.item.category if m.item.category in Expense.Category.values else "other",
            description=f"Bought {m.quantity:g} {m.item.unit} {m.item.name}",
            amount_npr=(m.unit_cost_npr * Decimal(str(m.quantity))).quantize(Decimal("0.01")),
        )

    def _add_expense(self, m):
        m.expense = Expense.objects.create(farm=m.item.farm, recorded_by=self.context["request"].user, **self._expense_values(m))
        m.save(update_fields=["expense"])


def check_sold(cycle, harvested):
    """Harvests cannot be cut to less than what was already sold."""
    sold = sum(s.quantity_kg for s in cycle.sales.all())
    if harvested < sold - 1e-6:
        raise serializers.ValidationError({"quantity_kg": (
            f"{sold:,.1f} kg of this crop is already sold, so the harvest cannot be less than that. Correct the sale first.")})


class HarvestSerializer(HappenedMixin, serializers.ModelSerializer):
    cycle = CycleField()
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True)
    farm = serializers.IntegerField(source="cycle.farm_id", read_only=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True, default=None)

    class Meta:
        model = Harvest
        fields = ["id", "cycle", "crop_name", "farm", "date", "quantity_kg", "grade", "notes", "recorded_by", "recorded_by_name",
                  "public_token"]
        read_only_fields = ["recorded_by", "public_token"]

    def validate_quantity_kg(self, v):
        if v <= 0:
            raise serializers.ValidationError("Quantity must be more than zero.")
        return v

    def validate(self, attrs):
        if self.instance:
            old, new = self.instance.cycle, attrs.get("cycle", self.instance.cycle)
            others = old.harvests.exclude(pk=self.instance.pk).aggregate(s=Sum("quantity_kg"))["s"] or 0
            qty = attrs.get("quantity_kg", self.instance.quantity_kg)
            if new != old or qty < self.instance.quantity_kg:
                check_sold(old, others + (qty if new == old else 0))
        return attrs


class SaleSerializer(HappenedMixin, serializers.ModelSerializer):
    cycle = CycleField()
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True)
    farm = serializers.IntegerField(source="cycle.farm_id", read_only=True)
    amount_npr = serializers.FloatField(read_only=True)
    due_npr = serializers.FloatField(read_only=True)

    class Meta:
        model = Sale
        fields = ["id", "cycle", "crop_name", "farm", "date", "buyer", "quantity_kg", "price_npr_per_kg", "amount_npr",
                  "paid_npr", "due_npr", "recorded_by", "order"]
        read_only_fields = ["recorded_by", "order"]

    def validate(self, attrs):
        if attrs.get("quantity_kg", 1) <= 0 or attrs.get("price_npr_per_kg", 1) <= 0:
            raise serializers.ValidationError("Quantity and price must be more than zero.")
        cycle = attrs.get("cycle", getattr(self.instance, "cycle", None))
        order = getattr(self.instance, "order", None)
        if order and (cycle.farm_id, cycle.crop_id) != (order.farm_id, order.crop_id):
            raise serializers.ValidationError({"cycle": "Choose a crop cycle of the crop that was ordered."})
        qty = attrs.get("quantity_kg", getattr(self.instance, "quantity_kg", None))
        price = attrs.get("price_npr_per_kg", getattr(self.instance, "price_npr_per_kg", None))
        if cycle and qty is not None and ("quantity_kg" in attrs or "cycle" in attrs):
            harvested = cycle.harvests.aggregate(s=Sum("quantity_kg"))["s"] or 0
            others = cycle.sales.exclude(pk=getattr(self.instance, "pk", None))
            left = harvested - sum(s.quantity_kg for s in others)
            if qty > left + 1e-6:
                raise serializers.ValidationError({"quantity_kg": (
                    f"Only {max(left, 0):,.1f} kg of this crop is harvested and not yet sold. "
                    "Record the harvest first.")})
        if qty is not None and price is not None:
            _check_paid(attrs.get("paid_npr", getattr(self.instance, "paid_npr", None)), float(price) * qty)
        return attrs


def _positive(v):
    if v <= 0:
        raise serializers.ValidationError("Amount must be more than zero.")
    return v


class LoanSerializer(HappenedMixin, serializers.ModelSerializer):
    farm = FarmField()
    source_label = serializers.CharField(source="get_source_display", read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = ["id", "farm", "lender", "source", "source_label", "amount_npr", "interest_rate_pct", "date",
                  "due_date", "purpose", "status", "recorded_by"]
        read_only_fields = ["recorded_by"]

    validate_amount_npr = staticmethod(_positive)

    def validate_interest_rate_pct(self, v):
        if v < 0 or v > 60:
            raise serializers.ValidationError("Interest must be between 0% and 60% a year.")
        return v

    def validate(self, attrs):
        start = attrs.get("date", getattr(self.instance, "date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "The due date cannot be before the loan date."})
        if self.instance and {"amount_npr", "interest_rate_pct", "date"} & set(attrs):
            reps = list(self.instance.repayments.all())
            if start and any(r.date < start for r in reps):
                raise serializers.ValidationError({"date": "A repayment was already recorded before this date."})
            changed = Loan(amount_npr=attrs.get("amount_npr", self.instance.amount_npr), date=start,
                           interest_rate_pct=attrs.get("interest_rate_pct", self.instance.interest_rate_pct))
            if overpaid(changed, reps) and not overpaid(self.instance, reps):
                raise serializers.ValidationError({"amount_npr": "More than this is already repaid on this loan. Correct the repayments first."})
        return attrs

    def get_status(self, obj):
        return loan_status(obj)


class LoanRepaymentSerializer(HappenedMixin, serializers.ModelSerializer):
    loan = OrgOwnedPrimaryKeyField(queryset=Loan.objects.all(), org_lookup="farm__organization_id")
    farm = serializers.IntegerField(source="loan.farm_id", read_only=True)
    lender = serializers.CharField(source="loan.lender", read_only=True)

    class Meta:
        model = LoanRepayment
        fields = ["id", "loan", "farm", "lender", "date", "amount_npr", "note", "recorded_by"]
        read_only_fields = ["recorded_by"]

    validate_amount_npr = staticmethod(_positive)

    def validate(self, attrs):
        loan = attrs.get("loan") or self.instance.loan
        date = attrs.get("date", getattr(self.instance, "date", None))
        if date and date < loan.date:
            raise serializers.ValidationError({"date": "A repayment cannot be before the loan date."})
        if {"amount_npr", "date", "loan"} & set(attrs) and date:
            amount = attrs.get("amount_npr", getattr(self.instance, "amount_npr", None))
            others = [r for r in loan.repayments.all() if r.pk != getattr(self.instance, "pk", None)]
            owed = loan_status(loan, date, [r for r in others if r.date <= date])["owed_now"]
            if float(amount) > owed + 0.5:
                raise serializers.ValidationError({"amount_npr": f"Only Rs {owed:,.0f} is owed on this loan on that date."})
            if overpaid(loan, [*others, LoanRepayment(id=getattr(self.instance, "pk", None), date=date, amount_npr=amount)]) and not overpaid(loan, others):
                raise serializers.ValidationError({"amount_npr": "With the later repayments, this is more than was owed on the loan. Check them first."})
        return attrs


class OtherIncomeSerializer(HappenedMixin, serializers.ModelSerializer):
    farm = FarmField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = OtherIncome
        fields = ["id", "farm", "date", "kind", "kind_label", "source", "description", "amount_npr", "recorded_by"]
        read_only_fields = ["recorded_by"]

    validate_amount_npr = staticmethod(_positive)


class LabourerSerializer(serializers.ModelSerializer):
    farm = FarmField()
    owed_npr = serializers.SerializerMethodField()

    class Meta:
        model = Labourer
        fields = ["id", "farm", "name", "day_wage_npr", "active", "owed_npr"]

    def get_owed_npr(self, obj):
        return round(wages.owed(obj), 2)

    def validate_day_wage_npr(self, v):
        if v <= 0:
            raise serializers.ValidationError("Amount must be more than zero.")
        return v

    def validate(self, attrs):
        farm = attrs.get("farm") or self.instance.farm
        same = Labourer.objects.filter(farm=farm, name__iexact=attrs.get("name", getattr(self.instance, "name", "")))
        if same.exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"name": "You already have a worker with this name."})
        return attrs

    def update(self, instance, validated):
        old = instance.name
        obj = super().update(instance, validated)
        if obj.name != old:  # otherwise "money owed" lists one person twice
            Expense.objects.filter(work_day__labourer=obj, supplier=old).update(supplier=obj.name)
        return obj


class WorkDaySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="labourer.name", read_only=True)
    crop_name = serializers.CharField(source="expense.cycle.crop.name", read_only=True, default=None)
    amount_npr = serializers.FloatField(source="expense.amount_npr", read_only=True)
    due_npr = serializers.FloatField(source="expense.due_npr", read_only=True)

    class Meta:
        model = WorkDay
        fields = ["id", "name", "date", "days", "crop_name", "amount_npr", "due_npr"]


def _cycle_of(farm, attrs):
    if attrs.get("cycle"):
        attrs["cycle"] = farm.cycles.filter(id=attrs["cycle"]).first()
        if attrs["cycle"] is None:
            raise serializers.ValidationError({"cycle": "This belongs to a different farm."})


class WorkSerializer(HappenedMixin, serializers.Serializer):
    """Several people on one date, as on the form."""

    class Row(serializers.Serializer):
        labourer = serializers.IntegerField()
        days = serializers.FloatField(min_value=0.25, max_value=wages.MAX_DAYS)

    date = serializers.DateField()
    cycle = serializers.IntegerField(required=False, allow_null=True)
    paid = serializers.BooleanField(default=False)
    rows = Row(many=True, allow_empty=False)

    def validate(self, attrs):
        farm = self.context["farm"]
        _cycle_of(farm, attrs)
        people = {p.id: p for p in farm.labourers.filter(id__in=[r["labourer"] for r in attrs["rows"]])}
        if len(people) != len(attrs["rows"]):
            raise serializers.ValidationError({"rows": "Choose each worker of this farm once."})
        attrs["rows"] = [(people[r["labourer"]], r["days"]) for r in attrs["rows"]]
        return attrs


class BillSerializer(HappenedMixin, serializers.Serializer):
    """The lines of a bill as the person left them on the form."""

    class Row(serializers.Serializer):
        description = serializers.CharField(max_length=200, allow_blank=True)
        category = serializers.ChoiceField(choices=Expense.Category.choices)
        amount_npr = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))

    date = serializers.DateField()
    supplier = serializers.CharField(max_length=120, allow_blank=True)
    cycle = serializers.IntegerField(required=False, allow_null=True)
    paid_npr = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    rows = Row(many=True, allow_empty=False, max_length=30)

    def validate(self, attrs):
        _cycle_of(self.context["farm"], attrs)
        _check_paid(attrs.get("paid_npr"), sum(r["amount_npr"] for r in attrs["rows"]))
        return attrs


MAX_IMPORT = 500  # as in frontend/src/lib/importExpenses.ts


class OrderSerializer(SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all())
    crop_name = serializers.CharField(source="crop.name", read_only=True)
    delivered_kg = serializers.FloatField(read_only=True)
    left_kg = serializers.FloatField(read_only=True)

    class Meta:
        model = Order
        fields = ["id", "farm", "crop", "crop_name", "buyer", "quantity_kg", "price_npr_per_kg", "deliver_on", "notes", "closed",
                  "delivered_kg", "left_kg"]
        extra_kwargs = {"price_npr_per_kg": {"min_value": Decimal("0.01")}}

    def validate_quantity_kg(self, v):
        if v <= 0:
            raise serializers.ValidationError("Quantity must be more than zero.")
        return v

    def validate_deliver_on(self, v):
        if not timezone.localdate() - dt.timedelta(days=365) <= v <= timezone.localdate() + dt.timedelta(days=730):
            raise serializers.ValidationError("Check the year of this date.")
        return v

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance and "crop" in attrs and attrs["crop"] != self.instance.crop and self.instance.sales.exists():
            raise serializers.ValidationError({"crop": "Part of this order is already delivered, so its crop cannot change."})
        return attrs
