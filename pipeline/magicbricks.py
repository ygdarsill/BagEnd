"""Read Magicbricks list pages and project pages from the JSON state embedded in each page."""
import html as htmllib
import json
import re

IMG = "https://img.staticmb.com/mbimages/project/"
LIST_URL = "https://www.magicbricks.com/residential-projects-in-{slug}-nprid/page-{page}"
_DEC = json.JSONDecoder()


def page_state(html):
    """The object assigned to window.SERVER_PRELOADED_STATE_ (empty dict if missing)."""
    i = (html or "").find("window.SERVER_PRELOADED_STATE_")
    if i < 0:
        return {}
    j = html.find("=", i) + 1
    try:
        obj, _ = _DEC.raw_decode(html[j:].lstrip())
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        return {}


def num(v):
    try:
        f = float(str(v).replace(",", ""))
        return f if f == f and f != 0 else None
    except (TypeError, ValueError):
        return None


def whole(v):
    s = str(v or "").strip()
    return int(s) if s.isdigit() else None


def total_count(html):
    m = re.search(r'"totalCount":(\d+)', html or "")
    return int(m.group(1)) if m else None


def list_cards(html):
    cards = page_state(html).get("searchResult") or []
    seen, out = set(), []
    for c in cards:
        if isinstance(c, dict) and c.get("psmid") and c.get("pdpUrl") and c["psmid"] not in seen:
            seen.add(c["psmid"])
            out.append(c)
    return out


def unit_info(raw):
    """'2 , 10002 , 1484  Sq-ft | 3 , 10002 , 1852 Sq-ft' -> [{bhk, sqft, code}]; entries without a size are dropped."""
    units = []
    for part in (raw or "").split("|"):
        bits = [b.strip() for b in part.split(",")]
        if len(bits) != 3:
            continue
        m = re.match(r"([\d.]+)\s*Sq-ft", bits[2], re.I)
        if m:
            units.append({"bhk": whole(bits[0]), "sqft": float(m.group(1)), "code": bits[1]})
    return units


def photos(paths, n=8):
    out = []
    for p in (paths or "").split(","):
        p = p.strip()
        if not p or "." not in p or "Floor-Plan" in p:
            continue
        stem, ext = p.rsplit(".", 1)
        out.append({"thumb": f"{IMG}Photo_h310_w462/{stem}_310_462.{ext}", "full": IMG + p})
    return out[:n]


def card_to_project(c):
    acres = num(c.get("projArea")) if (c.get("projAreaUnitDesc") or "").lower().startswith("acre") else None
    return {
        "mb_id": str(c["psmid"]),
        "name": (c.get("psmName") or "").strip(),
        "developer": c.get("devName"),
        "locality": (c.get("lmtDName") or "").strip() or None,
        "pincode": c.get("pincode"),
        "status": c.get("showReadyToMove"),
        "possession": c.get("prjPossYear"),
        "units": whole(c.get("totalUnits")),
        "towers": whole(c.get("noTower")),
        "acres": acres,
        "price_min": num(c.get("seoSMinPrice")),
        "price_max": num(c.get("seoSMaxPrice")),
        "brochure_url": c.get("sblink") or None,
        "card_units": unit_info(c.get("unitInfo")),
        "type_codes": [t.strip() for t in str(c.get("ty") or "").split(",") if t.strip()],
        "images": photos(c.get("image")),
        "url": "https://www.magicbricks.com/" + c["pdpUrl"].lstrip("/"),
    }


def _text(s, limit):
    t = re.sub(r"<[^>]+>", " ", s or "")
    t = re.sub(r"\s+", " ", htmllib.unescape(t)).strip()
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + "…"


def _listing(r):
    return {"bhk": whole(r.get("bedroomD")), "price": num(r.get("price")), "sqft": num(r.get("caSqFt")),
            "psf": num(r.get("sqFtPrice")), "furnished": r.get("furnishedD"), "posted": (r.get("postDateT") or "")[:10]}


RATINGS = {"waterRt": "water", "electricityRt": "power", "backupRt": "power backup", "securityRt": "security",
           "maintenanceRt": "maintenance", "constQualityRt": "construction", "parkingRt": "parking", "sportsRt": "sports",
           "gardenRt": "green areas", "shopsRt": "shops nearby", "staffRt": "staff", "sewageRt": "sewage"}


def project_details(html):
    """Everything useful on a project page: location, RERA, units, plan images, amenities, listings, ratings."""
    st = page_state(html)
    pdd = st.get("projectDetailData") or {}
    mob = pdd.get("prjMobileBean") or {}
    info, det = mob.get("infoBean") or {}, mob.get("detailBean") or {}
    seo = st.get("projectPageSeoStaticData") or {}

    by_bhk = {}
    for key, rows in (seo.get("pdpUnitPricing") or {}).items():
        m = re.match(r"(\d+)\s*BHK", key)
        if not m or not isinstance(rows, list):
            continue
        lo = [r["minPriceD"] for r in rows if num(r.get("minPriceD"))]
        hi = [r["maxPriceD"] for r in rows if num(r.get("maxPriceD"))]
        by_bhk[m.group(1)] = {
            "price_min": min(lo) if lo else None, "price_max": max(hi) if hi else None,
            "plans": sorted({IMG + r["unitFlrPlanImg"] for r in rows if r.get("unitFlrPlanImg")}),
        }

    rb = mob.get("ratingBean") or {}
    groups = ((seo.get("bhkDetailsDTO") or {}).get("bhkProjectDetailsMap") or {}).get("ALL") or {}
    reviews, seen = [], set()
    for r in (seo.get("projectReviews") or {}).get("resultList") or []:
        if r.get("isSponsered") in (True, "Y", "true", 1) or len(reviews) >= 6:
            continue
        text = _text(r.get("reviewDescription"), 320)
        key = re.sub(r"\W+", "", text.lower())[:60]
        if text and key not in seen:
            seen.add(key)
            reviews.append({"title": _text(r.get("reviewTitle"), 90), "text": text, "date": r.get("reviewedOn"), "rating": r.get("overAllRating")})
    m = re.search(r"₹\s?([\d,]+)", mob.get("priceTrendsCont") or "")

    return {
        "lat": num(info.get("psmLatitude")), "lng": num(info.get("psmLongitude")),
        "rera_id": det.get("reraId") or None,
        "towers": num(det.get("towers")), "units": num(det.get("units")),
        "status": det.get("status") or None,
        "config_text": det.get("prjConfig") or None,
        "amenities": [a["amenityName"].strip() for a in mob.get("amenitiesList") or [] if a.get("amenityName")],
        "units_list": unit_info(pdd.get("mUnitInfo")),
        "by_bhk": by_bhk,
        "rating": num(rb.get("psmAvgRt")), "rating_count": whole(rb.get("totalRating")),
        "ratings": {name: rb[k] for k, name in RATINGS.items() if rb.get(k)},
        "reviews": reviews,
        "sale_count": whole(mob.get("sellCountProperty")), "rent_count": whole(mob.get("rentCountProperty")),
        "sale_listings": [_listing(r) for r in groups.get("groupedResult") or [] if r.get("price")],
        "rent_listings": [_listing(r) for r in groups.get("groupedRentResult") or [] if r.get("price")],
        "psf_now": num(m.group(1)) if m else None,
        "description": _text((mob.get("projectDescription") or {}).get("fullDesc"), 600),
    }
