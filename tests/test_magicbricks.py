import pathlib

import magicbricks as mb

FX = pathlib.Path(__file__).parent / "fixtures"


def read(name):
    return (FX / name).read_text(encoding="utf-8", errors="ignore")


def test_list_page():
    h = read("mb_list.html")
    assert mb.total_count(h) == 2708
    cards = mb.list_cards(h)
    assert len(cards) == 20
    p = mb.card_to_project(cards[0])
    assert p["name"] == "Solutrean Gateway95" and p["locality"] == "Sector 95"
    assert p["url"].startswith("https://www.magicbricks.com/solutrean-gateway95")
    assert p["price_min"] == 8_000_000 and p["acres"] == 7


def test_card_units():
    cards = {c["psmName"]: c for c in mb.list_cards(read("mb_list.html"))}
    p = mb.card_to_project(cards["Ganga Anantam"])
    assert p["card_units"][0] == {"bhk": 3, "sqft": 2050.0, "code": "10002"}


def test_flat_project_page():
    d = mb.project_details(read("mb_project_flat.html"))
    assert round(d["lat"], 4) == 28.383 and round(d["lng"], 4) == 77.0679
    assert d["towers"] == 27 and d["units"] == 1356
    assert (4, 2740.0) in [(u["bhk"], u["sqft"]) for u in d["units_list"]]
    assert d["by_bhk"]["3"]["plans"][0].endswith(".jpg") and d["by_bhk"]["2"]["price_min"] == 22052000
    assert d["rating"] == 4.5 and d["ratings"]["maintenance"] == 4.7
    assert d["sale_count"] == 140 and d["rent_listings"][0]["price"] == 45000
    assert len({r["text"][:60] for r in d["reviews"]}) == len(d["reviews"])


def test_plot_project_page():
    d = mb.project_details(read("mb_project_plot.html"))
    assert d["rera_id"].startswith("GGM/607") and "Outdoor Tennis Courts" in d["amenities"]


def test_missing_state_is_empty():
    assert mb.list_cards("<html></html>") == [] and mb.project_details("")["lat"] is None
