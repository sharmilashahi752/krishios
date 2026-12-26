"""Records Copilot can fill in from a sentence such as "sold 50 kg tomato to Ram for 60 rupees".

propose() checks the record with the same rules as the app's own forms and returns the proposal;
save() runs only after the person presses Confirm, and checks everything again."""
import math
from types import SimpleNamespace

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import Membership
from accounts.permissions import EDITORS, audit, require_role
from advisor.models import PriceAlert
from advisor.price_alerts import PriceAlertSerializer
from crops.models import Crop
from diary.models import CropCycle, Expense
from diary.serializers import (
    ActivitySerializer, ExpenseSerializer, HarvestSerializer, SaleSerializer, StockMovementSerializer, TaskSerializer,
)

ALL = EDITORS | {Membership.Role.WORKER}
# type -> (serializer, who may record it, keeps who recorded it); the same roles as in diary/views.py
KINDS = {
    "task": (TaskSerializer, EDITORS, False),
    "expense": (ExpenseSerializer, EDITORS, True),
    "harvest": (HarvestSerializer, ALL, True),
    "sale": (SaleSerializer, EDITORS, True),
    "activity": (ActivitySerializer, ALL, True),
    "stock": (StockMovementSerializer, EDITORS, False),
    "price_alert": (PriceAlertSerializer, EDITORS, False),
}


class Refused(Exception):
    """Told to the model, so that it can ask the farmer or correct itself."""


def number(v, name):
    v = float(v)
    if not math.isfinite(v):
        raise Refused(f"{name} must be a number.")
    return v


def money(v, name):
    return f"{number(v, name):.2f}"


def check_role(kind, role):
    if role not in KINDS[kind][1]:
        raise Refused("Only owners and managers can record this. Ask the farm owner or manager.")


def find_cycle(farm, crop, cycle_id=None, required=False):
    """The crop cycle a record belongs to. Two running cycles of one crop: ask, never guess."""
    if not crop and not cycle_id:
        if required:
            raise Refused("Say which crop this is for.")
        return None
    cycles = CropCycle.objects.filter(farm=farm).select_related("crop", "field")
    if cycle_id:
        c = cycles.filter(id=int(cycle_id)).first()
        if not c:
            raise Refused("There is no crop cycle with this id on this farm.")
        return c
    same = list(cycles.filter(crop__name__iexact=crop.strip()))
    running = [c for c in same if c.status in ("growing", "harvesting")] or [c for c in same if c.status == "planned"]
    if not running and required:
        running = same[:1]  # the last season's crop can still be sold after its cycle is closed
    if len(running) == 1:
        return running[0]
    if running:
        raise Refused("There is more than one crop cycle of this crop. Ask the farmer which one, then pass its cycle_id: " + "; ".join(
            f"cycle_id {c.id}: started {c.start_date}, field {c.field.name if c.field else 'not set'}" for c in running))
    names = sorted(set(cycles.exclude(status="closed").values_list("crop__name", flat=True)))
    raise Refused(f"This farm has no running crop cycle of {crop}. Running crops: {', '.join(names) or 'none'}."
                  + ("" if required else " Leave the crop out to record it for the whole farm."))


def find_item(farm, name):
    items = list(farm.inventory.all())
    word = name.strip().lower()
    found = [i for i in items if i.name.lower() == word] or [i for i in items if word and word in i.name.lower()]
    if len(found) == 1:
        return found[0]
    raise Refused(f"{'Several stock items match' if found else 'There is no stock item called'} {name}. Items: "
                  f"{', '.join(i.name for i in found or items) or 'none'}. A new item is added on the Inventory page.")


def _serializer(kind, farm, data, request):
    cls = KINDS[kind][0]
    if kind in ("task", "expense", "activity"):
        data = {**data, "farm": farm.id}
    if kind == "price_alert":
        crop = Crop.objects.filter(active=True, name__iexact=str(data["crop"]).strip()).first()
        if not crop:
            raise Refused(f"KrishiOS has no prices for {data['crop']}. Crops: {', '.join(Crop.objects.filter(active=True).values_list('name', flat=True))}.")
        # A new price for the same crop replaces the old alert.
        old = PriceAlert.objects.filter(farm=farm, crop=crop, below=data["below"]).first()
        return cls(old, data={**data, "farm": farm.id, "crop": crop.id}, context={"request": request})
    return cls(data=data, context={"request": request})


def _flat(errors):
    if isinstance(errors, dict):
        return " ".join(f"{k}: {_flat(v)}" for k, v in errors.items())
    if isinstance(errors, list):
        return " ".join(_flat(e) for e in errors)
    return str(errors)


def _waiting(kind, data, actions):
    """What the same answer already proposes to add: "picked 50 kg and sold 40 kg" is one sentence."""
    if kind == "sale":
        return sum(a["data"]["quantity_kg"] for a in actions if a["type"] == "harvest" and a["data"]["cycle"] == data["cycle"])
    if kind == "stock" and data["kind"] == "out":
        return sum(a["data"]["quantity"] for a in actions
                   if a["type"] == "stock" and a["data"]["kind"] == "in" and a["data"]["item"] == data["item"])
    return 0


def propose(kind, user, role, farm, data, summary, actions):
    check_role(kind, role)
    s = _serializer(kind, farm, data, SimpleNamespace(user=user))
    if not s.is_valid():
        # Too much sold or used may be fine once the harvest in the same answer is confirmed. Checked again in save().
        if set(s.errors) - {"quantity_kg", "quantity"} or not _waiting(kind, data, actions):
            raise Refused(_flat(s.errors))
    action = {"id": len(actions) + 1, "type": kind, "status": "pending", "data": data, "summary": summary[:300]}
    actions.append(action)
    return action


def save(act, request, farm):
    """Save a confirmed proposal and return the new record."""
    kind = act["type"]
    if kind not in KINDS:
        raise ValidationError("This proposal was already handled.")
    _, roles, recorded = KINDS[kind]
    require_role(request.user, farm.organization_id, roles)
    data = dict(act["data"])
    if kind != "price_alert" and "cycle" not in data and data.get("crop"):  # proposals made before cycles were stored with them
        c = CropCycle.objects.filter(farm=farm, crop__name__iexact=data["crop"]).exclude(status="closed").first()
        data["cycle"] = c.id if c else None
    if kind == "expense":
        data["amount_npr"] = money(data["amount_npr"], "amount_npr")
    s = _serializer(kind, farm, data, request)
    s.is_valid(raise_exception=True)
    obj = s.save(**({"recorded_by": request.user} if recorded else {}))
    audit(request.user, farm.organization_id, "create", obj, f"From Copilot: {act['summary']}")
    return obj


def today():
    return str(timezone.localdate())


def category(value):
    return value if value in Expense.Category.values else "other"
