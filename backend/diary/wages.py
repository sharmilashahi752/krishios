"""Daily workers: who worked when, what they earned and what is still owed to them.

Each day of work is also an expense (labour, on credit until it is paid), so profit, crop costs,
"money owed" and the reports count it without a second set of books."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from rest_framework import serializers

from .models import Expense, WorkDay

MAX_DAYS = 2  # one person on one date; more is a typing mistake


def record(farm, user, date, cycle, rows, paid):
    """[(labourer, days)] on one date. All or nothing."""
    out = []
    with transaction.atomic():
        for person, days in rows:
            before = person.work_days.filter(date=date).aggregate(s=Sum("days"))["s"] or 0
            if before + days > MAX_DAYS:
                raise serializers.ValidationError({"detail": f"{person.name} already has {before:g} days recorded on this date."})
            amount = (person.day_wage_npr * Decimal(str(days))).quantize(Decimal("0.01"))
            e = Expense.objects.create(farm=farm, cycle=cycle, date=date, category=Expense.Category.LABOUR, supplier=person.name,
                                       amount_npr=amount, paid_npr=None if paid else 0, recorded_by=user)
            out.append(WorkDay.objects.create(labourer=person, date=date, days=days, expense=e))
    return out


def owed(person):
    return sum(w.expense.due_npr for w in person.work_days.all())


@transaction.atomic
def pay(person, amount):
    """Pays the oldest days first."""
    rows = [e for e in Expense.objects.select_for_update().filter(work_day__labourer=person).order_by("date", "id") if e.due_npr > 0.005]
    due = round(sum(Decimal(str(e.due_npr)) for e in rows), 2)
    if amount <= 0:
        raise serializers.ValidationError({"amount_npr": "Amount must be more than zero."})
    if amount > due:
        raise serializers.ValidationError({"amount_npr": f"Only Rs {due:,.2f} is owed."})
    for e in rows:
        part = min(amount, round(Decimal(str(e.due_npr)), 2))
        e.paid_npr += part
        e.save(update_fields=["paid_npr"])
        amount -= part
        if amount <= 0:
            break
