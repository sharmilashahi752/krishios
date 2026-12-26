"""Looks up every number an AI text says in the figures it was given. A small model sometimes misreads or
adds wrongly: it once wrote Rs 1,36,275 for a profit of Rs 13,628."""
import re

NUMBER = r"\d[\d,]*(?:\.\d+)?"
NE_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def in_text(text):
    return [float(m.replace(",", "")) for m in re.findall(NUMBER, text.translate(NE_DIGITS))]


def numbers(x):
    """All numbers in the values of nested lists and dicts, without their sign."""
    if isinstance(x, dict):
        x = x.values()
    elif not isinstance(x, (list, tuple)):
        return [abs(float(x))] if isinstance(x, (int, float)) and not isinstance(x, bool) else []
    return [n for v in x for n in numbers(v)]


def with_texts(x):
    """The same, and also numbers inside sentences, such as guide passages."""
    if isinstance(x, str):
        return in_text(x)
    if isinstance(x, dict):
        x = x.values()
    elif not isinstance(x, (list, tuple)):
        return numbers(x)
    return [n for v in x for n in with_texts(v)]


def _rounded(n, k):
    """12,700 for 12,665 is fine; 12,765 is not."""
    return n >= 1000 and n % 100 == 0 and abs(n - k) <= 0.01 * k


def strange(text, known):
    """Numbers in the text that are in none of the figures. Below 32 (days, counts) and years are not looked at."""
    out = []
    for m in re.findall(NUMBER, text.translate(NE_DIGITS)):
        n = float(m.replace(",", ""))
        if n < 32 or (n == int(n) and 1990 <= n <= 2100 and "," not in m.strip(",")):
            continue
        if not any(abs(n - k) <= 0.5 or _rounded(n, k) for k in known) and m.strip(",") not in out:
            out.append(m.strip(","))
    return out


def tidy(x):
    """Floats without their long tail (13627.520000000019), which a small model misreads."""
    if isinstance(x, float):
        return round(x, 2 if abs(x) >= 1 else 4)
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    return [tidy(v) for v in x] if isinstance(x, (list, tuple)) else x
