"""Step 2: OpenStreetMap data for a city (needs step 1 first).

    python bagend.py osm <city>

- named residential areas (society boundaries) for the whole city
- building outlines only within 300 m of a crawled project, fetched in small batches so big cities
  like Bengaluru or Mumbai never need a huge download
- places nearby: parks, metro and rail stations, schools, hospitals, malls and supermarkets
"""
import hashlib
import json
import time
import urllib.parse
import urllib.request

from config import CACHE, city as city_cfg, out_dir, read_json, write_json

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
BATCH = 40  # projects per buildings query


def overpass(query, cid, name):
    d = CACHE / "osm" / cid
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    body = urllib.parse.urlencode({"data": query}).encode()
    for url in MIRRORS * 2:
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "bagend-flat-map/0.1"})
            raw = urllib.request.urlopen(req, timeout=300).read()
            data = json.loads(raw)
            f.write_bytes(raw)
            time.sleep(2)
            return data
        except Exception as e:
            print("  Overpass mirror failed:", url, e, flush=True)
            time.sleep(10)
    raise SystemExit("All Overpass mirrors failed. Try again later; finished parts are cached.")


def pts(geom):
    return [(round(p["lon"], 6), round(p["lat"], 6)) for p in geom]


def join_rings(el):
    """Join a multipolygon relation's outer ways into closed rings."""
    segs = [pts(m["geometry"]) for m in el.get("members", []) if m.get("role") == "outer" and m.get("geometry")]
    rings = []
    while segs:
        ring = segs.pop(0)
        grown = True
        while ring[0] != ring[-1] and grown:
            grown = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring += s[1:]
                elif s[-1] == ring[-1]:
                    ring += s[::-1][1:]
                elif s[-1] == ring[0]:
                    ring = s[:-1] + ring
                elif s[0] == ring[0]:
                    ring = s[::-1][:-1] + ring
                else:
                    continue
                segs.pop(i)
                grown = True
                break
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        if len(ring) >= 4:
            rings.append(ring)
    return rings


def height(tags):
    try:
        if tags.get("height"):
            return float(str(tags["height"]).split()[0].rstrip("m"))
        if tags.get("building:levels"):
            return float(tags["building:levels"]) * 3.2
    except ValueError:
        pass
    return None


def poi_kind(t):
    name = (t.get("name") or "").lower()
    if t.get("leisure") == "park":
        return "park"
    if t.get("station") == "subway" or t.get("subway") == "yes" or "metro" in name:
        return "metro"
    if t.get("railway") in ("station", "halt"):
        return "rail"
    if t.get("amenity") in ("school", "hospital"):
        return t["amenity"]
    if t.get("shop") in ("mall", "supermarket"):
        return "shopping"
    return None


def main(cid):
    cfg = city_cfg(cid)
    out = out_dir(cid)
    s, w, n, e = cfg["bbox"]
    bb = f"({s},{w},{n},{e})"

    areas = overpass(f'[out:json][timeout:280];(way["landuse"="residential"]["name"]{bb};'
                     f'relation["landuse"="residential"]["name"]{bb};);out geom;', cid, "areas")
    feats = []
    for el in areas["elements"]:
        rings = join_rings(el) if el["type"] == "relation" else ([pts(el["geometry"])] if el.get("geometry") else [])
        for r in rings:
            feats.append({"type": "Feature", "properties": {"osm": f"{el['type']}/{el['id']}", "name": el["tags"]["name"]},
                          "geometry": {"type": "Polygon", "coordinates": [r]}})
    write_json(out / "osm_areas.geojson", {"type": "FeatureCollection", "features": feats}, compact=True)
    print("  named residential areas:", len(feats), flush=True)

    pq = "".join(f'{t}["{k}"="{v}"]{bb};' for t in ("node", "way") for k, v in
                 (("leisure", "park"), ("amenity", "school"), ("amenity", "hospital"), ("shop", "mall"), ("shop", "supermarket")))
    pq += f'node["railway"="station"]{bb};node["railway"="halt"]{bb};node["station"="subway"]{bb};relation["leisure"="park"]{bb};'
    data = overpass(f"[out:json][timeout:280];({pq});out center tags;", cid, "pois")
    pois = []
    for el in data["elements"]:
        c = el.get("center") or ({"lat": el["lat"], "lon": el["lon"]} if "lat" in el else None)
        k = poi_kind(el.get("tags", {}))
        if c and k:
            pois.append({"k": k, "name": el.get("tags", {}).get("name"), "lng": round(c["lon"], 5), "lat": round(c["lat"], 5)})
    write_json(out / "osm_pois.json", pois, compact=True)
    print("  places nearby:", len(pois), flush=True)

    projects = read_json(out / "projects.json") or read_json(out / "index.json") or []
    located = [p for p in projects if p.get("lat") and p.get("lng")]
    if not located:
        print("  no located projects yet: run the crawl first, then osm again for building outlines")
        return
    blds, seen = [], set()
    batches = [located[i:i + BATCH] for i in range(0, len(located), BATCH)]
    for bi, batch in enumerate(batches, 1):
        q = "".join(f'way["building"](around:300,{p["lat"]},{p["lng"]});' for p in batch)
        data = overpass(f"[out:json][timeout:180];({q});out geom tags;", cid, "bld-" + hashlib.sha1(q.encode()).hexdigest()[:12])
        for el in data["elements"]:
            if el["id"] in seen or "geometry" not in el:
                continue
            seen.add(el["id"])
            r = pts(el["geometry"])
            if r[0] != r[-1]:
                r.append(r[0])
            blds.append({"type": "Feature", "properties": {"osm": el["id"], "h": height(el.get("tags", {}))},
                         "geometry": {"type": "Polygon", "coordinates": [r]}})
        if bi % 10 == 0 or bi == len(batches):
            print(f"  buildings batch {bi}/{len(batches)}: {len(blds)} outlines", flush=True)
    write_json(out / "osm_buildings.geojson", {"type": "FeatureCollection", "features": blds}, compact=True)
