"""Room sizes as printed on plans -> (short side, long side) in feet.

Understands 12'10"x16'4", 12'-10" X 16'-4", 12' x 16', 3350x3750 (mm), 3.35 x 3.75 (m), 3.35m x 3.75m, 11.5 x 14 (ft).
Curly quotes and OCR variants (’ ” ″ ′ `) are normalised first.
"""
import re

QUOTES = str.maketrans({"’": "'", "‘": "'", "′": "'", "`": "'", "´": "'", "”": '"', "“": '"', "″": '"'})
FTIN = r"(\d{1,2})\s*'\s*-?\s*(\d{1,2}(?:\.\d+)?)?\s*(?:\"|'')?"
SEP = r"\s*[xX×*]\s*"
PAIR_FTIN = re.compile(FTIN + SEP + FTIN)
PAIR_NUM = re.compile(r"(\d{1,4}(?:\.\d{1,2})?)\s*(m|mm|ft)?" + SEP + r"(\d{1,4}(?:\.\d{1,2})?)\s*(m|mm|ft)?", re.I)
MIN_SIDE, MAX_SIDE = 7.0, 40.0  # a "bedroom" outside this range is a mis-read


def _ft(feet, inches):
    return int(feet) + (float(inches) if inches else 0.0) / 12


def _num_to_ft(v, unit):
    v = float(v)
    unit = (unit or "").lower()
    if unit == "mm" or (not unit and v >= 1000):
        return v / 304.8
    if unit == "m" or (not unit and v < 7.5 and "." in str(v)):
        return v * 3.28084
    return v  # plain feet like 11.5 x 14


def parse(text):
    """First room size found in text, as (short, long) feet, or None."""
    found = find_all(text)
    return found[0] if found else None


def find_all(text):
    t = (text or "").translate(QUOTES).replace("''", '"')
    out = []
    for m in PAIR_FTIN.finditer(t):
        out.append((m.start(), _ft(m.group(1), m.group(2)), _ft(m.group(3), m.group(4))))
    taken = [(m.start(), m.end()) for m in PAIR_FTIN.finditer(t)]
    for m in PAIR_NUM.finditer(t):
        if any(a <= m.start() < b for a, b in taken):
            continue
        a, b = _num_to_ft(m.group(1), m.group(2) or m.group(4)), _num_to_ft(m.group(3), m.group(4) or m.group(2))
        out.append((m.start(), a, b))
    sizes = []
    for _, a, b in sorted(out):
        s, l = sorted((round(a, 3), round(b, 3)))
        if MIN_SIDE <= s and l <= MAX_SIDE:
            sizes.append((s, l))
    return sizes


def fits(room, need):
    """Does a room (short, long) fit a requirement (short, long)? Orientation does not matter."""
    rs, rl = sorted(room)
    ns, nl = sorted(need)
    return rs + 1e-6 >= ns and rl + 1e-6 >= nl
