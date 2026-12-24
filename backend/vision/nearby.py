"""Crop diseases that other farms in the same district photographed lately.

Only between businesses whose owner chose to join, and it works both ways: who does not share
sees nothing. A disease shows once at least two other businesses found it, and only as a number:
no farm, person, place or photo. One business alone could be guessed by its neighbours."""
import datetime as dt

from django.utils import timezone

from .models import Inspection

DAYS, MIN_BUSINESSES = 14, 2


def really(inspection):
    """What the farm said it was, or else a result that is confident or that the farm confirmed."""
    if inspection.feedback == "wrong":
        return inspection.corrected_disease
    return inspection.disease if inspection.status == "confident" or inspection.feedback == "correct" else None


def nearby(farm):
    """[{crop, disease, farms}] with the most widespread first."""
    if not farm.organization.share_diseases or not farm.district:
        return []
    rows = Inspection.objects.filter(
        farm__district__iexact=farm.district, farm__organization__share_diseases=True,
        created_at__gte=timezone.now() - dt.timedelta(days=DAYS),
    ).exclude(farm__organization=farm.organization_id).select_related("disease__crop", "corrected_disease__crop", "farm")
    found = {}
    for i in rows:
        d = really(i)
        if d and d.crop and not d.is_healthy:
            found.setdefault((d.crop.name, d.name), set()).add(i.farm.organization_id)
    out = [{"crop": c, "disease": d, "farms": len(who)} for (c, d), who in found.items() if len(who) >= MIN_BUSINESSES]
    return sorted(out, key=lambda r: (-r["farms"], r["crop"], r["disease"]))
