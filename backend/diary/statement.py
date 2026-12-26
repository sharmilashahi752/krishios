"""Income and costs of a farm between two dates, to print for a bank or cooperative.

Same rules as the farm's own profit: a sale or purchase counts on its day, also on credit; borrowed
money is not income and only its interest is a cost. Payments of credit have no date of their own,
so what is owed is always as of today."""
import datetime as dt
from collections import defaultdict

from django.db.models import Sum
from django.utils import timezone

from config import bikram_sambat as bs

from .loans import finance_summary, loan_status
from .models import Expense, Harvest, Loan, OtherIncome, Sale


def fiscal_years(today=None, n=3):
    """[("2083/84", first day, last day)], newest first. Nepal's fiscal year starts on 1 Shrawan."""
    today = today or timezone.localdate()
    now = bs.to_bs(today)
    if now is None:
        return []
    out = []
    for y in range(now[0] - (now[1] < 4), now[0] - (now[1] < 4) - n, -1):
        try:
            out.append((f"{y}/{(y + 1) % 100:02d}", bs.to_ad(y, 4, 1), bs.to_ad(y + 1, 4, 1) - dt.timedelta(days=1)))
        except ValueError:  # outside the calendar table
            break
    return out


def _interest(farm, first, last):
    """Interest that grew in the period."""
    total = 0.0
    for loan in Loan.objects.filter(farm=farm, date__lte=last).prefetch_related("repayments"):
        def until(day):
            if day <= loan.date:
                return 0.0
            return loan_status(loan, day, [r for r in loan.repayments.all() if r.date <= day])["interest_so_far"]
        total += until(last) - until(first - dt.timedelta(days=1))
    return round(total, 2)


def statement(farm, first, last):
    today = timezone.localdate()
    when = {"date__gte": first, "date__lte": last}
    crops = defaultdict(lambda: {"harvested_kg": 0.0, "sold_kg": 0.0, "amount": 0.0})
    for s in Sale.objects.filter(cycle__farm=farm, **when).select_related("cycle__crop"):
        c = crops[s.cycle.crop.name]
        c["sold_kg"] += s.quantity_kg
        c["amount"] += s.amount_npr
    for name, kg in Harvest.objects.filter(cycle__farm=farm, **when).order_by().values_list("cycle__crop__name").annotate(Sum("quantity_kg")):
        crops[name]["harvested_kg"] += float(kg or 0)
    costs = [{"label": Expense.Category(k).label, "amount": float(a)} for k, a in
             Expense.objects.filter(farm=farm, **when).order_by().values_list("category").annotate(Sum("amount_npr"))]
    other = [{"label": OtherIncome.Kind(k).label, "amount": float(a)} for k, a in
             OtherIncome.objects.filter(farm=farm, **when).order_by().values_list("kind").annotate(Sum("amount_npr"))]
    sales = sum(c["amount"] for c in crops.values())
    income = sales + sum(o["amount"] for o in other)
    spent, interest = sum(c["amount"] for c in costs), _interest(farm, first, min(last, today))
    f = finance_summary(farm)
    return {
        "from": first, "to": last, "today": today,
        "business": farm.organization.name, "farm": farm.name, "place": ", ".join(x for x in (farm.municipality, farm.district) if x),
        "area_ha": farm.total_area_ha, "fields": farm.fields.count(),
        "crops": sorted(({"crop": k, **v} for k, v in crops.items()), key=lambda c: -c["amount"]),
        "other_income": sorted(other, key=lambda o: -o["amount"]), "costs": sorted(costs, key=lambda c: -c["amount"]),
        "sales": sales, "income": income, "spent": spent, "interest": interest, "profit": income - spent - interest,
        "owed_to_farm": sum(s.due_npr for s in Sale.objects.filter(cycle__farm=farm, paid_npr__isnull=False)),
        "farm_owes": sum(e.due_npr for e in Expense.objects.filter(farm=farm, paid_npr__isnull=False)),
        "loans": [{k: x[k] for k in ("lender", "amount", "rate", "date", "due_date", "repaid", "owed_now", "overdue")} for x in f["loans"] if not x["closed"]],
        "fiscal_years": [{"name": n, "from": a, "to": b} for n, a, b in fiscal_years(today)],
    }
