import csv
import datetime as dt
import re

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from crops import swings
from crops.market import MARKET, crop_matchers
from crops.models import Crop, MarketPrice


def number(text):
    m = re.search(r"\d+(?:\.\d+)?", (text or "").replace(",", ""))
    return float(m[0]) if m else 0.0


COLUMNS = ["commodity", "date", "unit", "minimum", "maximum", "average"]


def day(text):
    """2021-01-31, or 1/31/2021 with the month first, as in Open Data Nepal's file from May 2021."""
    text = (text or "").strip()
    if "/" in text:
        return dt.datetime.strptime(text, "%m/%d/%Y").date()
    return dt.date.fromisoformat(text[:10])


class Command(BaseCommand):
    help = ("Load older Kalimati prices from a CSV with the columns Commodity, Date (2020-01-31 or 1/31/2020), "
            "Unit, Minimum, Maximum and, if there is one, Average. A file without column names must have them in this order. Prices already saved are not changed.")

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?")
        parser.add_argument("--source", default="Open Data Nepal", help="who collected the prices; the app credits them")
        parser.add_argument("--undo", action="store_true", help="remove every price loaded from this source")

    def handle(self, *args, file, source, undo, **opts):
        source = source.strip()
        if not source or len(source) > 80:
            raise CommandError("Give a --source of 1 to 80 characters.")
        if undo:
            n, _ = MarketPrice.objects.filter(source=source).delete()
            cache.delete(swings.KEY)
            self.stdout.write(f"{n} prices from {source} removed.")
            return
        if not file:
            raise CommandError("Name the CSV file.")
        matchers, rows, left_out = crop_matchers(), [], 0
        try:
            with open(file, encoding="utf-8-sig", newline="") as f:
                first = [(n or "").strip().casefold() for n in next(csv.reader(f), [])]
                named = "commodity" in first or len(first) != len(COLUMNS)
                if not named:
                    f.seek(0)
                reader = csv.DictReader(f, fieldnames=first if named else COLUMNS)
                missing = {"commodity", "date", "unit", "minimum", "maximum"} - set(reader.fieldnames)
                if missing:
                    raise CommandError(f"The file has no column {', '.join(sorted(missing))}.")
                for r in reader:
                    name = (r["commodity"] or "").strip()
                    crop = next((c for c, own in matchers if own.match(name)), None)
                    if crop is None or (r["unit"] or "").strip().casefold() != "kg":
                        continue
                    try:
                        date = day(r["date"])
                    except ValueError:
                        left_out += 1
                        continue
                    low, high = number(r["minimum"]), number(r["maximum"])
                    avg = number(r.get("average")) or (low + high) / 2
                    if not 0 < low <= avg <= high or len(name) > 80:
                        left_out += 1
                        continue
                    rows.append(MarketPrice(crop=crop, date=date, market=MARKET, commodity=name, source=source,
                                            min_npr_per_kg=low, max_npr_per_kg=high, avg_npr_per_kg=avg))
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            raise CommandError(f"The file could not be read: {e}") from None
        before = MarketPrice.objects.count()
        MarketPrice.objects.bulk_create(rows, batch_size=1000, ignore_conflicts=True)
        cache.delete(swings.KEY)
        self.stdout.write(f"{MarketPrice.objects.count() - before} prices added from {len(rows)} rows for our crops; "
                          f"{left_out} rows left out because the date or price made no sense.")
        names = dict(Crop.objects.values_list("id", "name"))
        for crop, s in sorted(swings.swings().items(), key=lambda x: names[x[0]]):
            self.stdout.write(f"  {names[crop]}: moves about {s['swing']:.0%} from year to year ({s['from']} to {s['to']})")
