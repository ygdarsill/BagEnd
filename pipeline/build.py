"""Step 3: merge portal projects, OSM shapes and room-size readings into the files the website loads.

    python bagend.py build <city>

Writes web/public/data/<city>.json (societies), <city>-details.json (reviews, photos; loaded when a card opens),
<city>-shapes.geojson (map outlines), <city>-societies.csv, <city>-units.csv and the city list cities.json.
Rules: never invent a data number. Unknown stays empty. Estimates are labelled. Generated tower shapes are visual only.
"""
import csv
import math
import re
import statistics
import urllib.parse
from collections import Counter, defaultdict

import geo
import pricing
import verified
from config import VERIFIED, WEB_DATA, city as city_cfg, cities, out_dir, read_json, write_json

GENERIC = {"the", "of", "at", "in", "sector", "phase", "residency", "residences", "homes", "apartments", "apartment", "towers",
           "tower", "heights", "city", "park", "estate", "floors", "society", "cghs", "chs", "group", "housing", "and", "by",
           "new", "greens", "green", "plaza", "enclave", "nagar", "layout", "road", "colony", "complex", "project"}
UNIT_KIND = {"10002": "apartment", "10021": "apartment", "10022": "apartment", "10003": "builder floor", "10000": "plot",
             "10017": "villa", "10001": "villa", "10007": "commercial", "10008": "commercial", "10009": "commercial"}
TOWER_H = 55.0
MAX_FILE_MB = 24  # Cloudflare Pages serves files up to 25 MiB


def tokens(name, extra=()):
    return {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if t not in GENERIC and t not in extra and len(t) > 2}


def kind_of(p):
    t = (p.get("config_text") or "").lower()
    if t:
        for words, k in ((("apartment", "penthouse", "studio", "flat"), "apartment"), (("floor",), "builder floor"),
                         (("villa", "house", "bungalow", "row"), "villa"), (("plot", "land"), "plot")):
            if any(w in t for w in words):
                return k, False
        if re.search(r"\bbhk\b", t):
            return "apartment", False
    codes = [u.get("code") for u in (p.get("units_list") or p.get("card_units") or [])] + (p.get("type_codes") or [])
    kinds = {UNIT_KIND.get(c) for c in codes} - {None}
    for k in ("apartment", "builder floor", "villa", "plot", "commercial"):
        if k in kinds:
            return k, False
    n = f" {(p.get('name') or '').lower()} "  # last resort: guess from the name, marked as a guess
    for pat, k in ((r"\b(plots?|land)\b", "plot"), (r"\b(villas?|bungalows?|kothi)\b", "villa"), (r"\bfloors?\b", "builder floor"),
                   (r"\b(business|mall|office|commercial|corporate|retail|arcade)\b", "commercial")):
        if re.search(pat, n):
            return k, True
    return "apartment", True


def dedupe(projects, city_words):
    """Phases or duplicate listings: same name tokens and under 400 m apart become one society."""
    kept, grid = [], defaultdict(list)
    for p in projects:
        key = frozenset(tokens(p["name"], city_words))
        cell = (round(p["lat"], 2), round(p["lng"], 2))
        twin = None
        if key:
            for dx in (-0.01, 0, 0.01):
                for dy in (-0.01, 0, 0.01):
                    for q in grid[(round(cell[0] + dx, 2), round(cell[1] + dy, 2))]:
                        if q["_key"] == key and geo.dist_m((p["lng"], p["lat"]), (q["lng"], q["lat"])) < 400:
                            twin = q
        if twin:
            twin.setdefault("merged", []).append(p["url"])
            continue
        p["_key"] = key
        grid[cell].append(p)
        kept.append(p)
    return kept


def match_area(s, area_grid, city_words):
    """Named OSM residential area holding the society point, or a name-matching one within 300 m."""
    pt = (s["lng"], s["lat"])
    want = tokens(s["name"], city_words)
    best, best_score = None, 0
    for a in area_grid.near(pt):
        ring = a["geometry"]["coordinates"][0]
        inside = geo.inside(pt, ring)
        shared = len(want & tokens(a["properties"]["name"], city_words))
        if not inside and not shared:
            continue
        d = 0 if inside else geo.dist_m(pt, a["_c"])
        if d > 300 or a["_area"] > max(250_000, 3 * (s.get("acres") or 0) * 4047):
            continue  # neighbourhood-sized polygon, not this society
        score = shared * 10 + (5 if inside else 0) - d / 100
        if score > best_score:
            best, best_score = a, score
    return best


def portal_units(p):
    out = []
    for u in p.get("units_list") or p.get("card_units") or []:
        label = f"{u['bhk']} BHK, {int(u['sqft']):,} sq ft" if u.get("bhk") else f"{int(u['sqft']):,} sq ft"
        out.append({"label": label, "bhk": u.get("bhk"), "sqft": u["sqft"], "bedrooms": [], "complete": False,
                    "how": "portal", "source": p["url"]})
    return out


def shapes_for(s, area, bld_grid, seed):
    feats, tall = [], s["kind"] == "apartment"
    site_feat = lambda ring: {"type": "Feature", "properties": {"sid": s["id"], "role": "site"}, "geometry": {"type": "Polygon", "coordinates": [ring]}}
    if area:
        ring = area["geometry"]["coordinates"][0]
        feats.append(site_feat(ring))
        x0, y0 = min(p[0] for p in ring), min(p[1] for p in ring)
        x1, y1 = max(p[0] for p in ring), max(p[1] for p in ring)
        inside = [b for b in bld_grid.near(area["_c"], r=2)
                  if x0 <= b["_c"][0] <= x1 and y0 <= b["_c"][1] <= y1 and geo.inside(b["_c"], ring) and not b.get("_used")]
        if inside:
            for b in inside:
                b["_used"] = True
                feats.append({"type": "Feature", "properties": {"sid": s["id"], "role": "bld", "h": round(b["properties"]["h"] or (TOWER_H if tall else 9)), "gen": 0},
                              "geometry": b["geometry"]})
            return feats, "osm"
        site, shape = ring, "osm-site"
    else:
        acres = s.get("acres") or 3
        r = math.sqrt(acres * 4047 / math.pi) if acres < 200 else 120
        site, shape = geo.circle((s["lng"], s["lat"]), max(40, min(r, 400))), "generated"
        feats.append(site_feat(site))
    if s["kind"] == "plot":
        return feats, shape
    n = int(s.get("towers") or 0) or (max(2, min(12, round((s.get("units_count") or 300) / 120))) if tall else 6)
    w, d = (24, 18) if tall else (12, 10)
    for t in geo.towers(site, min(n, 40), seed, w, d):
        feats.append({"type": "Feature", "properties": {"sid": s["id"], "role": "bld", "h": TOWER_H if tall else 10, "gen": 1},
                      "geometry": {"type": "Polygon", "coordinates": [t]}})
    return feats, shape


def clean(d):
    return {k: v for k, v in d.items() if v not in (None, [], {}, "")}


def main(cid):
    cfg = city_cfg(cid)
    out = out_dir(cid)
    raw = read_json(out / "projects.json")
    if not raw:
        raise SystemExit(f"no pipeline/out/{cid}/projects.json yet: run  python bagend.py crawl {cid}  first")
    s_, w_, n_, e_ = cfg["bbox"]
    pad = 0.15
    located = [p for p in raw if p.get("lat") and p.get("lng") and s_ - pad < p["lat"] < n_ + pad and w_ - pad < p["lng"] < e_ + pad]
    city_words = set(re.findall(r"[a-z]+", (cfg["name"] + " " + cfg["magicbricks"] + " " + cid).lower()))
    projects = dedupe(located, city_words)

    areas = (read_json(out / "osm_areas.geojson") or {"features": []})["features"]
    for a in areas:
        a["_c"] = geo.centroid(a["geometry"]["coordinates"][0])
        a["_area"] = geo.area_m2(a["geometry"]["coordinates"][0])
    area_grid = geo.Grid(areas, lambda a: a["_c"])
    blds = (read_json(out / "osm_buildings.geojson") or {"features": []})["features"]
    for b in blds:
        b["_c"] = geo.centroid(b["geometry"]["coordinates"][0])
    bld_grid = geo.Grid(blds, lambda b: b["_c"])
    pois = read_json(out / "osm_pois.json") or []
    poi_grid = geo.Grid(pois, lambda q: (q["lng"], q["lat"]))

    societies, by_id = [], {}
    for p in projects:
        kind, guessed = kind_of(p)
        towers = p.get("towers") if (p.get("towers") or 0) <= 60 else None  # 1,500 towers is a portal typo
        s = {
            "id": f"s{p['mb_id']}", "name": p["name"], "developer": p.get("developer"), "locality": p.get("locality"),
            "lat": round(p["lat"], 6), "lng": round(p["lng"], 6), "kind": kind, "kind_guessed": guessed or None,
            "status": p.get("status"), "possession": p.get("possession"), "rera_id": p.get("rera_id"),
            "towers": towers, "units_count": p.get("units"), "acres": p.get("acres"),
            "price_min": p.get("price_min"), "price_max": p.get("price_max"), "psf_now": p.get("psf_now"),
            "amenities": p.get("amenities") or [], "units": portal_units(p),
            "plans": {b: v["plans"] for b, v in (p.get("by_bhk") or {}).items() if v.get("plans")},
            "prices": pricing.from_listings(p),
            "rating": p.get("rating"), "rating_count": p.get("rating_count"),
            "sale_count": p.get("sale_count"), "rent_count": p.get("rent_count"),
            "url": p["url"], "brochure_url": p.get("brochure_url"), "merged": p.get("merged"),
            "gmaps": "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(f"{p['name']}, {p.get('locality') or ''}, {cfg['name']}"),
            "_details": {"reviews": p.get("reviews"), "ratings": p.get("ratings"), "images": p.get("images"), "description": p.get("description")},
        }
        pricing.flag_typos(s["prices"])
        societies.append(s)
        by_id[s["id"]] = s

    # 1. hand-checked rooms (most trusted) replace portal rows for the same BHK
    taken = set()
    for v in verified.load(cid):
        p = verified.find_project(v, projects, taken)
        if not p:
            print("  hand-checked society not found in portal data:", v["name"])
            continue
        taken.add(p["mb_id"])
        s = by_id[f"s{p['mb_id']}"]
        s["verified"], s["note"] = True, v.get("note")
        bhks = {u["bhk"] for u in v["units"]}
        s["units"] = v["units"] + [u for u in s["units"] if u["bhk"] not in bhks]

    # 2. OCR of floor plan images, only for societies nobody checked by hand
    for url, o in ((read_json(VERIFIED / f"{cid}-ocr.json") or {}).get("plans") or {}).items():
        s = by_id.get(o.get("sid"))
        if not s or s.get("verified") or o.get("status") not in ("read", "partial"):
            continue
        s["units"].append({"label": f"{o['bhk']} BHK floor plan", "bhk": o["bhk"], "bedrooms": o["bedrooms"],
                           "complete": o["status"] == "read", "how": "OCR of floor plan", "source": url, "page": "plan image"})

    # 3. places nearby (closest of each kind within 3 km, and how many within 1 km)
    for s in societies:
        here, near = (s["lng"], s["lat"]), {}
        for q in poi_grid.near(here, r=3):
            d = geo.dist_m(here, (q["lng"], q["lat"]))
            if d > 3000:
                continue
            cur = near.setdefault(q["k"], {"m": 9e9, "name": None, "n1km": 0})
            if d < cur["m"]:
                cur.update(m=round(d, -1), name=q["name"])
            if d <= 1000:
                cur["n1km"] += 1
        s["nearby"] = near

    # 4. prices: estimates where listings are missing
    model = pricing.fit_yields(societies)
    loc_psf = defaultdict(list)
    for s in societies:
        for b in s["prices"].values():
            if b.get("psf") and "buy" not in (b.get("flags") or {}):
                loc_psf[s["locality"]].append(b["psf"])
    for s in societies:
        if s["kind"] in ("plot", "commercial"):
            continue
        sizes = defaultdict(list)
        for u in s["units"]:
            if u.get("bhk") and u.get("sqft"):
                sizes[str(u["bhk"])].append(u["sqft"])
        own = [b["psf"] for b in s["prices"].values() if b.get("psf") and "buy" not in (b.get("flags") or {})]
        psf = (statistics.median(own) if own else s.get("psf_now")
               or (statistics.median(loc_psf[s["locality"]]) if len(loc_psf[s["locality"]]) >= 3 else None))
        pricing.add_estimates(s, model, {b: statistics.median(v) for b, v in sizes.items()}, psf)

    # 5. map shapes
    shapes, used = [], set()
    for i, s in enumerate(societies):
        area = match_area(s, area_grid, city_words)
        if area and area["properties"]["osm"] in used:
            area = None  # another society already owns this boundary
        if area:
            used.add(area["properties"]["osm"])
        feats, s["shape"] = shapes_for(s, area, bld_grid, i)
        shapes.extend(feats)
    for f in shapes:
        f["geometry"]["coordinates"] = [[[round(x, 5), round(y, 5)] for x, y in r] for r in f["geometry"]["coordinates"]]

    # 6. write
    details = {s["id"]: clean(s.pop("_details")) for s in societies}
    counts = {"listed": len(raw), "on_map": len(societies), "not_located": len(raw) - len(located),
              "merged_duplicates": len(located) - len(projects),
              "hand_checked": sum(1 for s in societies if s.get("verified")),
              "ocr_read": sum(1 for s in societies if any(u["how"].startswith("OCR") for u in s["units"])),
              "for_sale": sum(s["sale_count"] or 0 for s in societies), "for_rent": sum(s["rent_count"] or 0 for s in societies)}
    doc = {"city": {"id": cid, "name": cfg["name"], "group": cfg.get("group"), "center": cfg["center"], "zoom": cfg["zoom"]},
           "counts": counts, "price_model": model,
           "sources": ["Magicbricks project pages", "OpenStreetMap contributors (ODbL)", "Builder brochures and RERA plans (hand-checked rows)"],
           "societies": [clean(s) for s in societies]}
    write_json(WEB_DATA / f"{cid}.json", doc, compact=True)
    write_json(WEB_DATA / f"{cid}-details.json", details, compact=True)
    write_json(WEB_DATA / f"{cid}-shapes.geojson", {"type": "FeatureCollection", "features": shapes}, compact=True)
    write_csv(cid, societies)
    update_city_list()
    for f in (f"{cid}.json", f"{cid}-details.json", f"{cid}-shapes.geojson"):
        mb = (WEB_DATA / f).stat().st_size / 1e6
        if mb > MAX_FILE_MB:
            print(f"  WARNING: {f} is {mb:.0f} MB; Cloudflare Pages refuses files over 25 MiB")
    print(f"  {cfg['name']}: {counts}")
    print("  shapes:", dict(Counter(s["shape"] for s in societies)), " types:", dict(Counter(s["kind"] for s in societies)))
    return counts


def update_city_list():
    allc = cities()
    built = {}
    for f in sorted(WEB_DATA.glob("*.json")):
        if f.stem in allc:
            c = allc[f.stem]
            built[f.stem] = {"name": c["name"], "group": c.get("group", c["name"]), "priority": c.get("priority", 99)}
    write_json(WEB_DATA / "cities.json", built)


def write_csv(cid, societies):
    """Spreadsheet exports (open in Excel): one row per society, one row per unit type."""
    cols = ["id", "name", "developer", "locality", "type", "lat", "lng", "status", "possession", "rera_id", "towers", "units",
            "acres", "listings_for_sale", "listings_for_rent", "price_per_sqft"]
    for b in range(1, 6):
        cols += [f"buy_{b}bhk", f"buy_{b}bhk_is_estimate", f"rent_{b}bhk", f"rent_{b}bhk_is_estimate"]
    cols += ["rating", "amenities", "hand_checked", "smallest_bedroom_ft", "nearest_metro_m", "nearest_park_m", "magicbricks", "google_maps"]
    with open(WEB_DATA / f"{cid}-societies.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for s in societies:
            row = [s["id"], s["name"], s["developer"], s["locality"], s["kind"], s["lat"], s["lng"], s["status"], s["possession"],
                   s["rera_id"], s["towers"], s["units_count"], s["acres"], s["sale_count"], s["rent_count"], s["psf_now"]]
            for b in range(1, 6):
                p = s["prices"].get(str(b), {})
                buy, rent = pricing.buy_price(p), pricing.rent_price(p)
                row += [buy, bool(buy and not pricing.good(p, "buy") and not p.get("list")), rent, bool(rent and not pricing.good(p, "rent"))]
            beds = [r for u in s["units"] for r in u.get("bedrooms") or []]
            small = min(beds) if beds else None
            row += [s["rating"], "; ".join(s["amenities"]), bool(s.get("verified")), f"{small[0]:.2f} x {small[1]:.2f}" if small else None,
                    (s["nearby"].get("metro") or {}).get("m"), (s["nearby"].get("park") or {}).get("m"), s["url"], s["gmaps"]]
            w.writerow(row)
    with open(WEB_DATA / f"{cid}-units.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["society_id", "society", "unit", "bhk", "sqft", "bedrooms_ft", "all_bedrooms_read", "how", "source", "page"])
        for s in societies:
            for u in s["units"]:
                w.writerow([s["id"], s["name"], u["label"], u.get("bhk"), u.get("sqft"),
                            "; ".join(f"{a:.2f} x {b:.2f}" for a, b in u.get("bedrooms") or []), u.get("complete"),
                            u.get("how"), u.get("source"), u.get("page")])
