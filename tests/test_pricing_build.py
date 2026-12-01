import build
import pricing


def test_estimates_are_labelled_and_typos_flagged():
    s = {"locality": "Whitefield", "prices": {"2": {"buy": {"median": 10_000_000}}, "3": {"rent": {"median": 60_000}},
                                              "4": {"buy": {"median": 30_000_000}, "rent": {"median": 2_000_000}}}}
    pricing.flag_typos(s["prices"])
    assert "rent" in s["prices"]["4"]["flags"]
    model = {"city": 0.03, "bhk": {}, "locality": {}, "pairs": 0}
    pricing.add_estimates(s, model, {"2": 1200, "3": 1600, "5": 3000}, 8000)
    assert s["prices"]["2"]["rent_est"]["value"] == 25_000
    assert s["prices"]["3"]["buy_est"]["value"] == 24_000_000
    assert s["prices"]["5"]["buy_est"]["value"] == 24_000_000 and "sq ft" in s["prices"]["5"]["buy_est"]["how"]
    assert pricing.buy_price(s["prices"]["2"]) == 10_000_000 and pricing.rent_price(s["prices"]["4"]) is not None


def test_dedupe_merges_phases_close_together():
    ps = [{"name": "Prestige Lakeside Habitat", "lat": 12.95, "lng": 77.75, "url": "a"},
          {"name": "Prestige Lakeside Habitat Phase 2", "lat": 12.951, "lng": 77.751, "url": "b"},
          {"name": "Prestige Lakeside Habitat", "lat": 13.05, "lng": 77.60, "url": "c"}]
    kept = build.dedupe(ps, {"bangalore"})
    assert [p["url"] for p in kept] == ["a", "c"] and kept[0]["merged"] == ["b"]


def test_kind_of():
    assert build.kind_of({"config_text": "2, 3 BHK Multistorey Apartments"}) == ("apartment", False)
    assert build.kind_of({"name": "Green Valley Plots"}) == ("plot", True)
    assert build.kind_of({"units_list": [{"code": "10003"}]}) == ("builder floor", False)


def test_example_verified_file_loads(tmp_path, monkeypatch):
    import shutil

    import verified
    from config import VERIFIED
    shutil.copy(VERIFIED / "_example.json", tmp_path / "demo.json")
    monkeypatch.setattr(verified, "VERIFIED", tmp_path)
    v = verified.load("demo")[0]
    assert v["units"][0]["complete"] and v["units"][0]["bedrooms"][0] == [11.0, 13.0]
    assert not v["units"][1]["complete"]  # smallest_only -> likely, never a full match
