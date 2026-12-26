"""Everything a farm business has recorded, as one ZIP of CSV tables and files, so an owner is
never locked in. tests/test_leaving.py fails when a new kind of record is not listed here."""
import csv
import io
import tempfile
import zipfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.db.models import ForeignKey

# File name -> (model, path to the business)
TABLES = {
    "people": ("accounts.Membership", "organization"),
    "invitations": ("accounts.Invitation", "organization"),
    "change log": ("accounts.AuditLog", "organization"),
    "farms": ("farms.Farm", "organization"),
    "fields": ("farms.Field", "farm__organization"),
    "soil tests": ("farms.SoilTest", "field__farm__organization"),
    "soil sensors": ("farms.Sensor", "field__farm__organization"),
    "soil sensor readings": ("farms.SensorReading", "sensor__field__farm__organization"),
    "crop plans": ("planner.Plan", "farm__organization"),
    "crop plan items": ("planner.PlanItem", "plan__farm__organization"),
    "crop cycles": ("diary.CropCycle", "farm__organization"),
    "tasks": ("diary.Task", "farm__organization"),
    "daily log": ("diary.Activity", "farm__organization"),
    "expenses": ("diary.Expense", "farm__organization"),
    "daily workers": ("diary.Labourer", "farm__organization"),
    "work days": ("diary.WorkDay", "labourer__farm__organization"),
    "inventory": ("diary.InventoryItem", "farm__organization"),
    "stock movements": ("diary.StockMovement", "item__farm__organization"),
    "harvests": ("diary.Harvest", "cycle__farm__organization"),
    "orders": ("diary.Order", "farm__organization"),
    "sales": ("diary.Sale", "cycle__farm__organization"),
    "loans": ("diary.Loan", "farm__organization"),
    "loan repayments": ("diary.LoanRepayment", "loan__farm__organization"),
    "other income": ("diary.OtherIncome", "farm__organization"),
    "leaf photos": ("vision.Inspection", "farm__organization"),
    "documents": ("copilot.KnowledgeDocument", "organization"),
    "price alerts": ("advisor.PriceAlert", "farm__organization"),
    "season reviews": ("advisor.SeasonReview", "cycle__farm__organization"),
    "advisor plans": ("advisor.Brief", "farm__organization"),
    "payments": ("billing.Payment", "organization"),
}
FILES = {"leaf photos": "image", "documents": "file"}
# Copilot chats and notifications belong to one person, so an owner does not get other people's.
# The rest holds nothing the owner recorded: search text of the documents, the current plan and counters.
NOT_EXPORTED = {"copilot.Conversation", "copilot.Message", "advisor.Notification", "copilot.DocumentChunk",
                "billing.Subscription", "billing.Usage"}


def cell(value):
    # A name such as "=HYPERLINK(...)" typed by someone else must not run as a formula in Excel.
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" and value else value


def rows(model, path, org):
    fields = [f for f in model._meta.concrete_fields if f.name != "key_hash"]
    links = [f.name for f in fields if isinstance(f, ForeignKey)]
    yield [f.name for f in fields]
    for obj in model.objects.filter(**{path: org}).select_related(*links).order_by("pk").iterator():
        yield [cell(f"{getattr(obj, f.attname)}: {getattr(obj, f.name)}" if f.name in links and getattr(obj, f.attname)
                    else getattr(obj, f.attname)) for f in fields]


def build(org):
    """An open temporary file with the ZIP in it; it is deleted when closed."""
    out = tempfile.TemporaryFile()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, (label, path) in TABLES.items():
            text = io.StringIO()
            csv.writer(text).writerows(rows(apps.get_model(label), path, org))
            z.writestr(f"{name}.csv", "\ufeff" + text.getvalue())  # the mark lets Excel read Nepali
        for name, field in FILES.items():
            label, path = TABLES[name]
            for stored in apps.get_model(label).objects.filter(**{path: org}).values_list(field, flat=True):
                file = Path(settings.MEDIA_ROOT) / stored if stored else None
                if file and file.is_file():
                    z.write(file, f"files/{stored}", zipfile.ZIP_STORED)
    out.seek(0)
    return out
