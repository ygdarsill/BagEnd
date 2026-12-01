"""Buy and rent prices per society and BHK.

Real numbers first: medians of live Magicbricks listings, and the developer's price range per BHK.
Where a society has no listing, an estimate is added and always labelled as one ("~" on the site):
  rent from buy price (or buy from rent) using the rental yield measured on societies that have both,
  from the same locality when it has 4+ pairs, else the city figure for that BHK, else the city figure;
  with no listings at all, unit size x the price per sq ft, then rent via yield.
Medians that look like typos (rent typed as yearly, impossible price per sq ft) are flagged and ignored.
"""
import statistics
from collections import defaultdict

MIN_LOCAL_PAIRS = 4


def summary(values):
    v = sorted(x for x in values if x)
    if not v:
        return None
    return {"median": round(statistics.median(v)), "min": round(v[0]), "max": round(v[-1]), "n": len(v)}


def from_listings(project):
    """{bhk: {buy, rent, psf, list}} from a project's sample listings and developer prices."""
    out = defaultdict(dict)
    for kind, key in (("buy", "sale_listings"), ("rent", "rent_listings")):
        by = defaultdict(list)
        for l in project.get(key) or []:
            if l.get("bhk") and l.get("price"):
                by[str(l["bhk"])].append(l)
        for bhk, ls in by.items():
            out[bhk][kind] = summary(l["price"] for l in ls)
            if kind == "buy":
                psf = [l["psf"] for l in ls if l.get("psf")]
                if psf:
                    out[bhk]["psf"] = round(statistics.median(psf))
    for bhk, v in (project.get("by_bhk") or {}).items():
        if v.get("price_min"):
            out[bhk]["list"] = {"min": v["price_min"], "max": v.get("price_max") or v["price_min"]}
    return dict(out)


def flag_typos(prices):
    for bhk, p in prices.items():
        flags = {}
        b, r = (p.get("buy") or {}).get("median"), (p.get("rent") or {}).get("median")
        if r and (r < 2000 or r > 2_000_000):
            flags["rent"] = "monthly rent outside 2,000 to 20 lakh"
        if b and (b < 500_000 or b > 2_000_000_000):
            flags["buy"] = "price outside 5 lakh to 200 crore"
        if b and r and "rent" not in flags and "buy" not in flags:
            y = r * 12 / b
            if y > 0.15:
                flags["rent"] = f"rent is {y:.0%} of the price per year (likely yearly rent typed as monthly)"
            elif y < 0.004:
                flags["buy"] = f"rent is only {y:.1%} of the price per year"
        if flags:
            p["flags"] = flags


def good(p, kind):
    return (p.get(kind) or {}).get("median") if kind not in (p.get("flags") or {}) else None


def fit_yields(societies):
    pairs = []
    for s in societies:
        for bhk, p in s["prices"].items():
            b, r = good(p, "buy"), good(p, "rent")
            if b and r:
                pairs.append((s.get("locality"), bhk, r * 12 / b))
    by_loc, by_bhk = defaultdict(list), defaultdict(list)
    for loc, bhk, y in pairs:
        by_loc[loc].append(y)
        by_bhk[bhk].append(y)
    return {
        "pairs": len(pairs),
        "city": round(statistics.median([p[2] for p in pairs]), 4) if pairs else 0.03,
        "bhk": {b: round(statistics.median(v), 4) for b, v in by_bhk.items() if len(v) >= 3},
        "locality": {l: round(statistics.median(v), 4) for l, v in by_loc.items() if l and len(v) >= MIN_LOCAL_PAIRS},
    }


def yield_for(model, locality, bhk):
    if locality in model["locality"]:
        return model["locality"][locality], f"rental yield measured in {locality}"
    if bhk in model["bhk"]:
        return model["bhk"][bhk], f"city rental yield for {bhk} BHK"
    return model["city"], "city rental yield"


def add_estimates(s, model, sizes, psf):
    """Fill buy_est / rent_est for each BHK the society offers. sizes: {bhk: median sqft}."""
    for bhk in sorted(set(sizes) | set(s["prices"])):
        p = s["prices"].setdefault(bhk, {})
        y, why = yield_for(model, s.get("locality"), bhk)
        buy, rent = good(p, "buy"), good(p, "rent")
        list_price = (p.get("list") or {}).get("min")
        if not buy:
            if rent:
                p["buy_est"] = {"value": round(rent * 12 / y, -4), "how": f"rent x 12 / {y:.1%} ({why})"}
            elif list_price:
                buy = list_price
            elif sizes.get(bhk) and psf:
                p["buy_est"] = {"value": round(sizes[bhk] * psf, -4), "how": f"{sizes[bhk]:,.0f} sq ft x ₹{psf:,.0f} per sq ft"}
        base = buy or (p.get("buy_est") or {}).get("value")
        if not rent and base:
            p["rent_est"] = {"value": round(base * y / 12, -2), "how": f"price x {y:.1%} / 12 ({why})"}


def buy_price(p):
    """The number used to filter by budget: listing median, else developer price, else estimate."""
    return good(p, "buy") or (p.get("list") or {}).get("min") or (p.get("buy_est") or {}).get("value")


def rent_price(p):
    return good(p, "rent") or (p.get("rent_est") or {}).get("value")
