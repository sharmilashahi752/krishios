"""Soil moisture sensors in the field. A small board (for example an ESP32) sends its own reading with a secret key.

Cheap sensors give a number that differs from piece to piece. The farmer tells KrishiOS that number once in dry soil and
once just after watering; the percentage lies between those two. It is not the water content that a laboratory measures,
and the limit for watering is the farmer's own: we found no figure that fits every soil and every sensor."""
import datetime as dt
import hashlib
import math
import secrets

from django.db import transaction
from django.db.models import Avg
from django.db.models.functions import TruncHour
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config.throttles import SensorThrottle

from .models import Sensor, SensorReading

FRESH = dt.timedelta(hours=24)  # an older reading says nothing about the soil today
KEEP_EVERY = dt.timedelta(minutes=5)  # a board that sends more often only changes its newest reading
KEEP = dt.timedelta(days=400)
CHART_DAYS = 7
WET_AGAIN = 3  # percent above the limit before a dry spell counts as over, so a value that wobbles does not tell again
MAX_SENSORS = 50  # for one farm


def new_key(sensor):
    """Only the hash is kept, so the key can be shown once."""
    key = secrets.token_urlsafe(24)
    sensor.key_hash = hashlib.sha256(key.encode()).hexdigest()
    sensor.save(update_fields=["key_hash"])
    return key


def percent(sensor, raw):
    if sensor.dry_raw is None or sensor.wet_raw is None:
        return None
    return min(max((raw - sensor.dry_raw) / (sensor.wet_raw - sensor.dry_raw) * 100, 0), 100)


def _number(data, name, low, high):
    v = data.get(name)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not low <= v <= high:
        raise ValidationError({name: f"Send a number between {low} and {high}."})
    return float(v)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([SensorThrottle])
def receive(request):
    """{"raw": 2310} or {"moisture_pct": 41.5}, and "temperature_c" if the board has it. The key goes in X-Sensor-Key."""
    key = request.headers.get("X-Sensor-Key", "")
    sensor = Sensor.objects.filter(key_hash=hashlib.sha256(key.encode()).hexdigest()).select_related("field__farm__organization").first() if key else None
    if sensor is None:
        return Response({"detail": "This sensor key is not known."}, status=401)
    data = request.data if isinstance(request.data, dict) else {}
    raw, pct = _number(data, "raw", -1_000_000, 1_000_000), _number(data, "moisture_pct", 0, 100)
    temperature = _number(data, "temperature_c", -40, 85)
    if raw is None and pct is None:
        raise ValidationError({"detail": "Send raw or moisture_pct."})
    if pct is None:
        pct = percent(sensor, raw)
    now = timezone.now()
    known_dry = sensor.dry_since
    with transaction.atomic():
        newest = sensor.readings.first()
        if pct is not None or temperature is not None:
            values = {"moisture_pct": pct, "temperature_c": temperature}
            if newest and now - newest.at < KEEP_EVERY:
                SensorReading.objects.filter(pk=newest.pk).update(**values)
            else:
                sensor.readings.create(at=now, **values)
        sensor.last_raw, sensor.last_pct, sensor.last_temperature_c, sensor.last_at = raw, pct, temperature, now
        if is_dry(sensor, now):
            sensor.dry_since = sensor.dry_since or now
        elif pct is not None and sensor.water_below_pct is not None and pct >= min(sensor.water_below_pct + WET_AGAIN, 100):
            sensor.dry_since = None
        sensor.save(update_fields=["last_raw", "last_pct", "last_temperature_c", "last_at", "dry_since"])
    if is_dry(sensor, now) and not known_dry:
        from advisor.notify import send_signals

        send_signals(sensor.field.farm, list(signals(sensor.field.farm)))
    return Response({"moisture_pct": None if pct is None else round(pct, 1)})


def is_fresh(s, now=None):
    return s.last_at is not None and (now or timezone.now()) - s.last_at < FRESH


def is_dry(s, now=None):
    return is_fresh(s, now) and s.last_pct is not None and s.water_below_pct is not None and s.last_pct < s.water_below_pct


def of_farm(farm):
    return Sensor.objects.filter(field__farm=farm).select_related("field")


def soil_of_fields(farm):
    """{field id: {"state": "dry" or "wet", "pct", "limit"}} for fields with a fresh reading and a limit. One dry
    sensor makes the field dry, because that part of it needs water."""
    out = {}
    for s in of_farm(farm):
        if is_fresh(s) and s.last_pct is not None and s.water_below_pct is not None:
            dry = is_dry(s)
            if s.field_id not in out or (dry and (out[s.field_id]["state"] == "wet" or s.last_pct < out[s.field_id]["pct"])):
                out[s.field_id] = {"state": "dry" if dry else "wet", "pct": round(s.last_pct, 1), "limit": s.water_below_pct}
    return out


def signals(farm):
    from advisor.signals import _due, _signal
    from diary.models import CropCycle

    today, now = timezone.localdate(), timezone.now()
    for s in of_farm(farm):
        if is_dry(s, now):
            cycle = CropCycle.objects.filter(field=s.field_id, status="growing").select_related("crop").first()
            yield _signal("soil_dry", "amber", "/sensors", f"{s.id}-{s.dry_since:%Y%m%d%H%M}" if s.dry_since else str(s.id), task={**_due(today), **({"cycle": cycle.id} if cycle else {})},
                          field=s.field.name, pct=round(s.last_pct), limit=round(s.water_below_pct), crop=cycle.crop.name if cycle else "")
        elif s.last_at and FRESH <= now - s.last_at < dt.timedelta(days=30):
            yield _signal("sensor_silent", "blue", "/sensors", str(s.id), sensor=s.name, field=s.field.name, date=timezone.localdate(s.last_at))


def chart(sensor):
    """The last days, one point for each hour."""
    rows = sensor.readings.filter(at__gte=timezone.now() - dt.timedelta(days=CHART_DAYS)).order_by().annotate(hour=TruncHour("at")).values(
        "hour").annotate(moisture_pct=Avg("moisture_pct"), temperature_c=Avg("temperature_c")).order_by("hour")
    return [{"at": r["hour"], **{k: None if r[k] is None else round(r[k], 1) for k in ("moisture_pct", "temperature_c")}} for r in rows]


def forget_old():
    SensorReading.objects.filter(at__lt=timezone.now() - KEEP).delete()
