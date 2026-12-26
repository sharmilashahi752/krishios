"""Gregorian (AD) to Bikram Sambat (B.S.) dates.

B.S. month lengths follow no formula, so they come from a table. 2079-2087 were
compared with the Hamro Patro calendar on 2026-12-20; earlier years are from the
nepali-date-converter package (MIT). Add years here and in frontend/src/lib/bs.ts
(a test checks that the two tables match)."""
import datetime as dt

FIRST_YEAR = 2070
FIRST_DAY = dt.date(2013, 4, 14)  # 1 Baisakh 2070
MONTH_DAYS = [
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2070
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2071
    [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2072
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2073
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2074
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2075
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2076
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2077
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2078
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2079
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2080
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2081
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2082
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2083
    [31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30],  # 2084
    [31, 32, 31, 32, 30, 31, 30, 30, 29, 30, 30, 30],  # 2085
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2086
    [31, 31, 32, 31, 31, 31, 30, 30, 29, 30, 30, 30],  # 2087
]
MONTHS = ["वैशाख", "जेठ", "असार", "साउन", "भदौ", "असोज", "कात्तिक", "मंसिर", "पुस", "माघ", "फागुन", "चैत"]


def to_bs(date: dt.date):
    """(year, month, day) in B.S., or None outside the table."""
    left = (date - FIRST_DAY).days
    if left < 0:
        return None
    for i, months in enumerate(MONTH_DAYS):
        for m, days in enumerate(months, 1):
            if left < days:
                return FIRST_YEAR + i, m, left + 1
            left -= days
    return None


def to_ad(year, month, day):
    """The AD date of a B.S. date. ValueError for a day that does not exist or is outside the table."""
    if not (0 <= year - FIRST_YEAR < len(MONTH_DAYS) and 1 <= month <= 12 and 1 <= day <= MONTH_DAYS[year - FIRST_YEAR][month - 1]):
        raise ValueError("no such date")
    before = sum(map(sum, MONTH_DAYS[:year - FIRST_YEAR])) + sum(MONTH_DAYS[year - FIRST_YEAR][:month - 1])
    return FIRST_DAY + dt.timedelta(days=before + day - 1)


def label(date: dt.date) -> str:
    """"5 पुस 2083", or the AD date outside the table."""
    bs = to_bs(date)
    return f"{bs[2]} {MONTHS[bs[1] - 1]} {bs[0]}" if bs else date.isoformat()


def month_key(date: dt.date) -> str:
    """"2083-09", for grouping and sorting by B.S. month."""
    bs = to_bs(date)
    return f"{bs[0]}-{bs[1]:02d}" if bs else date.strftime("%Y-%m")


def month_starts(date: dt.date, before=2, after=12):
    """[(first AD day, "पुस 2083")] for the B.S. months around a date."""
    out, start = [], FIRST_DAY
    for i, months in enumerate(MONTH_DAYS):
        for m, days in enumerate(months):
            out.append((start, f"{MONTHS[m]} {FIRST_YEAR + i}"))
            start += dt.timedelta(days=days)
    now = sum(1 for s, _ in out if s <= date) - 1
    return out[max(now - before, 0):now + after + 1]
