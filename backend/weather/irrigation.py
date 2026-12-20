"""How much water each growing crop needs in the coming days.

Method: FAO Irrigation and Drainage Paper 56, single crop coefficient.
Crop water use (ETc) = Kc x ET0. ET0 is the reference evapotranspiration, which
Open-Meteo works out with the FAO-56 Penman-Monteith equation. Kc follows the
crop's growth: flat at first, rising, flat in mid-season, then falling.
Irrigation need = ETc - useful rain.

This says what the crop will use from now on. It does not know how wet the soil
already is or when the farmer last watered, and the page says so.
"""
import datetime as dt

# days from the cycle's start to planting in the field (nursery before that, as in
# the crop's standard tasks), FAO-56 Table 11 stage lengths, Table 12 Kc values
# (the vegetable family's value where the crop has none of its own; tomato's
# end value is the middle of 0.70-0.90).
CROPS = {
    #               field  init dev mid late   ini   mid   end
    "Tomato":      (28, (30, 40, 40, 25), (0.60, 1.15, 0.80)),
    "Potato":      (5, (25, 30, 30, 30), (0.50, 1.15, 0.75)),
    "Cucumber":    (3, (20, 30, 40, 15), (0.60, 1.00, 0.75)),
    "Cabbage":     (30, (40, 60, 50, 15), (0.70, 1.05, 0.95)),
    "Cauliflower": (30, (35, 50, 40, 15), (0.70, 1.05, 0.95)),
}
STAGES = ("initial", "development", "mid", "late")
# FAO-56: rain below 0.2 x ET0 evaporates before it helps. Of the rest, 80% is
# counted, because some runs off or drains away (an assumption, not a measurement).
SMALL_RAIN, USEFUL_RAIN = 0.2, 0.8


def crop_stage(name: str, day: int, duration: int):
    """(stage, Kc) on a day of the cycle, counting the start as day 0. The FAO stage
    lengths are stretched or squeezed to the cycle's own length. Kc is None in the nursery."""
    field_day, lengths, (ini, mid, end) = CROPS[name]
    if day < field_day:
        return "nursery", None
    scale = max(duration - field_day, 1) / sum(lengths)
    init, dev, middle, late = (n * scale for n in lengths)
    t = day - field_day
    if t < init:
        return "initial", ini
    if t < init + dev:
        return "development", ini + (mid - ini) * (t - init) / dev
    if t < init + dev + middle:
        return "mid", mid
    return "late", mid + (end - mid) * min((t - init - dev - middle) / late, 1)


def useful_rain(rain: float, et0: float) -> float:
    return rain * USEFUL_RAIN if rain >= SMALL_RAIN * et0 else 0.0


def water_need(days: list[dict], cycles) -> list[dict]:
    """One row per cycle. `net_mm` is what the roots need; the water to pump is more,
    depending on the irrigation method, and the frontend works that out."""
    days = [d for d in days if d.get("et0_mm") is not None]
    out = []
    for c in cycles if days else ():
        row = {"cycle": c.id, "crop": c.crop.name, "field": c.field.name if c.field else None, "area_ha": c.area_ha,
               "days": len(days)}
        if c.crop.name not in CROPS:
            out.append({**row, "stage": None})
            continue
        end = c.expected_end_date or c.start_date + dt.timedelta(days=c.crop.duration_days)
        duration = (end - c.start_date).days
        stages = [crop_stage(c.crop.name, (dt.date.fromisoformat(d["date"]) - c.start_date).days, duration) for d in days]
        if stages[0][1] is None:
            out.append({**row, "stage": "nursery"})
            continue
        use = sum(kc * d["et0_mm"] for (_, kc), d in zip(stages, days))
        rain = sum(useful_rain(d["rain_mm"], d["et0_mm"]) for d in days)
        net = max(use - rain, 0)
        out.append({**row, "stage": stages[0][0], "kc": round(stages[0][1], 2), "use_mm": round(use, 1),
                    "rain_mm": round(rain, 1), "net_mm": round(net, 1),
                    "net_m3": round(net * 10 * c.area_ha, 1)})  # 1 mm on 1 ha = 10 m3
    return out
