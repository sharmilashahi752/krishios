from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from rest_framework import serializers

from crops.models import Crop
from farms.models import Farm, Field
from farms.serializers import OrgOwnedPrimaryKeyField

from .loans import loan_status
from .models import (
    Activity, CropCycle, Expense, Harvest, InventoryItem, Loan, LoanRepayment, OtherIncome, Sale, StockMovement, Task,
)

User = get_user_model()


def FarmField():
    return OrgOwnedPrimaryKeyField(queryset=Farm.objects.all())


def CycleField(**kw):
    return OrgOwnedPrimaryKeyField(queryset=CropCycle.objects.all(), org_lookup="farm__organization_id", **kw)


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


class CropCycleSerializer(SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    field = OrgOwnedPrimaryKeyField(queryset=Field.objects.all(), org_lookup="farm__organization_id",
                                    required=False, allow_null=True)
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all())
    crop_name = serializers.CharField(source="crop.name", read_only=True)
    field_name = serializers.CharField(source="field.name", read_only=True, default=None)
    from_plan = serializers.SerializerMethodField()

    class Meta:
        model = CropCycle
        fields = [
            "id", "farm", "field", "field_name", "crop", "crop_name", "area_ha", "start_date", "expected_end_date",
            "status", "planned_yield_kg", "planned_revenue", "planned_cost", "notes", "from_plan",
        ]

    def get_from_plan(self, obj):
        return obj.plan_item.plan_id if obj.plan_item_id else None


class TaskSerializer(SameFarmMixin, serializers.ModelSerializer):
    farm = FarmField()
    cycle = CycleField(required=False, allow_null=True)
    assigned_to = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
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


class ActivitySerializer(SameFarmMixin, serializers.ModelSerializer):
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


class ExpenseSerializer(SameFarmMixin, serializers.ModelSerializer):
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
        fields = ["id", "farm", "name", "category", "unit", "low_stock_level", "quantity", "low_stock"]

    def get_low_stock(self, obj):
        return obj.low_stock_level > 0 and obj.quantity <= obj.low_stock_level


class StockMovementSerializer(serializers.ModelSerializer):
    item = OrgOwnedPrimaryKeyField(queryset=InventoryItem.objects.all(), org_lookup="farm__organization_id")
    cycle = CycleField(required=False, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    record_expense = serializers.BooleanField(write_only=True, required=False, default=False,
                                              help_text="For stock in with a unit cost: also add it as an expense")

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
        if kind == "out" and not self.instance and qty > item.quantity + 1e-9:
            raise serializers.ValidationError({"quantity": f"Only {item.quantity:g} {item.unit} in stock."})
        if attrs.get("record_expense") and (kind != "in" or not attrs.get("unit_cost_npr")):
            raise serializers.ValidationError({"record_expense": "Only stock in with a unit cost can be recorded as an expense."})
        return attrs

    def create(self, data):
        record_expense = data.pop("record_expense", False)
        movement = super().create(data)
        if record_expense:
            category = movement.item.category if movement.item.category in Expense.Category.values else "other"
            movement.expense = Expense.objects.create(
                farm=movement.item.farm, cycle=movement.cycle, date=movement.date, category=category,
                description=f"Bought {movement.quantity:g} {movement.item.unit} {movement.item.name}",
                amount_npr=movement.unit_cost_npr * Decimal(str(movement.quantity)),
                recorded_by=self.context["request"].user,
            )
            movement.save(update_fields=["expense"])
        return movement

    def update(self, instance, data):
        data.pop("record_expense", None)
        return super().update(instance, data)


class HarvestSerializer(serializers.ModelSerializer):
    cycle = CycleField()
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True)
    farm = serializers.IntegerField(source="cycle.farm_id", read_only=True)
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True, default=None)

    class Meta:
        model = Harvest
        fields = ["id", "cycle", "crop_name", "farm", "date", "quantity_kg", "grade", "notes", "recorded_by", "recorded_by_name"]
        read_only_fields = ["recorded_by"]

    def validate_quantity_kg(self, v):
        if v <= 0:
            raise serializers.ValidationError("Quantity must be more than zero.")
        return v


class SaleSerializer(serializers.ModelSerializer):
    cycle = CycleField()
    crop_name = serializers.CharField(source="cycle.crop.name", read_only=True)
    farm = serializers.IntegerField(source="cycle.farm_id", read_only=True)
    amount_npr = serializers.FloatField(read_only=True)
    due_npr = serializers.FloatField(read_only=True)

    class Meta:
        model = Sale
        fields = ["id", "cycle", "crop_name", "farm", "date", "buyer", "quantity_kg", "price_npr_per_kg", "amount_npr",
                  "paid_npr", "due_npr", "recorded_by"]
        read_only_fields = ["recorded_by"]

    def validate(self, attrs):
        if attrs.get("quantity_kg", 1) <= 0 or attrs.get("price_npr_per_kg", 1) <= 0:
            raise serializers.ValidationError("Quantity and price must be more than zero.")
        cycle = attrs.get("cycle", getattr(self.instance, "cycle", None))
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


class LoanSerializer(serializers.ModelSerializer):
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
        return attrs

    def get_status(self, obj):
        return loan_status(obj)


class LoanRepaymentSerializer(serializers.ModelSerializer):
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
        if "amount_npr" in attrs and date:
            others = [r for r in loan.repayments.all() if r.pk != getattr(self.instance, "pk", None) and r.date <= date]
            owed = loan_status(loan, date, others)["owed_now"]
            if float(attrs["amount_npr"]) > owed + 0.5:
                raise serializers.ValidationError({"amount_npr": f"Only Rs {owed:,.0f} is owed on this loan on that date."})
        return attrs


class OtherIncomeSerializer(serializers.ModelSerializer):
    farm = FarmField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = OtherIncome
        fields = ["id", "farm", "date", "kind", "kind_label", "source", "description", "amount_npr", "recorded_by"]
        read_only_fields = ["recorded_by"]

    validate_amount_npr = staticmethod(_positive)
