"""Hand-checked bedroom sizes, read from builder brochures or RERA plans: data/verified/<city>.json.

Format (a list of societies):
[
  {
    "name": "Prestige Shantiniketan", "match": ["Prestige Shantiniketan"], "locality": "Whitefield",
    "note": "optional free text",
    "unit_types": [
      { "label": "3 BHK 1,850 sq ft", "bhk": 3, "super_sqft": 1850, "carpet_sqft": null,
        "bedrooms": ["11'0\\"x13'0\\"", "12'0\\"x14'0\\"", "12'0\\"x15'0\\""],
        "source": "https://.../brochure.pdf", "page": "14" }
    ]
  }
]
List every bedroom exactly as printed. Add "others_larger": true if the plan only says the rest are bigger,
or "smallest_only": true if you only know the smallest one. Either of those makes the result "likely", not a match.
"""
import re

import rooms
from config import VERIFIED, read_json


def norm(name):
    return " ".join(re.findall(r"[a-z0-9]+", (name or "").lower()))


def load(cid):
    rows = read_json(VERIFIED / f"{cid}.json", []) or []
    out = []
    for v in rows:
        units = []
        for u in v.get("unit_types", []):
            beds = [rooms.parse(b) for b in u.get("bedrooms", [])]
            bad = [b for b, p in zip(u.get("bedrooms", []), beds) if p is None]
            if bad:
                raise SystemExit(f"{cid}.json, {v['name']}: cannot read bedroom size(s) {bad}")
            units.append({
                "label": u.get("label") or f"{u.get('bhk')} BHK", "bhk": u.get("bhk"),
                "sqft": u.get("super_sqft") or u.get("carpet_sqft"), "carpet_sqft": u.get("carpet_sqft"),
                "bedrooms": [list(b) for b in beds], "printed": u.get("bedrooms", []),
                "complete": not (u.get("others_larger") or u.get("smallest_only")) and bool(beds)
                and (not u.get("bhk") or len(beds) >= u["bhk"]),
                "how": "checked by hand", "source": u.get("source"), "page": u.get("page"),
            })
        out.append({"name": v["name"], "match": v.get("match") or [v["name"]], "locality": v.get("locality"),
                    "note": v.get("note"), "units": units})
    return out


def find_project(v, projects, taken):
    """Portal project for a verified society: a match name must appear whole in the portal name (+ same locality if given)."""
    best = None
    for p in projects:
        if p["mb_id"] in taken:
            continue
        if v.get("locality") and norm(v["locality"]) not in norm(p.get("locality")):
            continue
        name = f" {norm(p['name'])} "
        if any(f" {norm(m)} " in name for m in v["match"]):
            if best is None or len(p["name"]) < len(best["name"]):
                best = p
    return best
