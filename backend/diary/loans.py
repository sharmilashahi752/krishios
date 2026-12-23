"""Loan maths: simple yearly interest worked out day by day on what is still owed.

Each repayment first clears the interest built up so far, then reduces the amount
borrowed. This is how most Nepali banks and cooperatives apply a payment."""
import datetime as dt

from django.db.models import Sum
from django.utils import timezone


def loan_status(loan, today=None, repayments=None):
    today = today or timezone.localdate()
    rate = loan.interest_rate_pct / 100 / 365
    principal, unpaid_interest, interest_total, interest_paid, paid = float(loan.amount_npr), 0.0, 0.0, 0.0, 0.0
    last = loan.date
    reps = repayments if repayments is not None else loan.repayments.all()
    for r in sorted(reps, key=lambda r: (r.date, r.id or 0)):
        days = max((r.date - last).days, 0)
        grow = principal * rate * days
        unpaid_interest += grow
        interest_total += grow
        last = max(last, r.date)
        amount = float(r.amount_npr)
        paid += amount
        to_interest = min(amount, unpaid_interest)
        unpaid_interest -= to_interest
        interest_paid += to_interest
        principal = max(principal - (amount - to_interest), 0.0)
    if today > last and principal > 0.005:
        grow = principal * rate * (today - last).days
        unpaid_interest += grow
        interest_total += grow
    owed = principal + unpaid_interest
    closed = owed < 0.5
    return {
        "principal_left": round(principal, 2),
        "interest_unpaid": round(unpaid_interest, 2),
        "owed_now": round(owed, 2),
        "repaid": round(paid, 2),
        "interest_paid": round(interest_paid, 2),
        "interest_so_far": round(interest_total, 2),
        "closed": closed,
        "overdue": bool(loan.due_date and loan.due_date < today and not closed),
        "days_to_due": (loan.due_date - today).days if loan.due_date and not closed else None,
    }


def overpaid(loan, repayments):
    """True if any repayment is more than was owed on its day, given all the others."""
    reps = sorted(repayments, key=lambda r: (r.date, r.id or 0))
    return any(float(r.amount_npr) > loan_status(loan, r.date, reps[:i])["owed_now"] + 0.5 for i, r in enumerate(reps))


def interest_cost(farm, until=None):
    """Interest built up on all the farm's loans until `until` (default today): a farm cost."""
    from .models import Loan

    return sum(loan_status(l, until)["interest_so_far"] for l in Loan.objects.filter(farm=farm).prefetch_related("repayments"))


def finance_summary(farm, today=None):
    """Loans, subsidies and their effect on farm profit and cash."""
    from .models import Loan, OtherIncome

    today = today or timezone.localdate()
    loans = []
    for l in Loan.objects.filter(farm=farm).prefetch_related("repayments"):
        s = loan_status(l, today)
        loans.append({"id": l.id, "lender": l.lender, "source": l.source, "source_label": l.get_source_display(),
                      "amount": float(l.amount_npr), "rate": l.interest_rate_pct, "date": l.date,
                      "due_date": l.due_date, "purpose": l.purpose, **s})
    income = OtherIncome.objects.filter(farm=farm)
    return {
        "borrowed": sum(l["amount"] for l in loans),
        "owed_now": sum(l["owed_now"] for l in loans),
        "repaid": sum(l["repaid"] for l in loans),
        "interest_so_far": sum(l["interest_so_far"] for l in loans),
        "overdue": sum(1 for l in loans if l["overdue"]),
        "other_income": float(income.aggregate(s=Sum("amount_npr"))["s"] or 0),
        "loans": loans,
    }
