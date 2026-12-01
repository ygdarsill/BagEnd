"""Step 1: collect every residential project in a city from Magicbricks.

    python bagend.py crawl <city>

Writes pipeline/out/<city>/projects.json. Safe to stop with Ctrl+C and run again: pages are cached.
"""
from concurrent.futures import ThreadPoolExecutor

import fetch
import magicbricks as mb
from config import city as city_cfg, out_dir, read_json, write_json


def crawl_list(cid):
    cfg = city_cfg(cid)
    first = fetch.get(mb.LIST_URL.format(slug=cfg["magicbricks"], page=1), f"mb/{cid}")
    total = mb.total_count(first)
    if not total:
        raise SystemExit(f"No projects found for '{cfg['magicbricks']}'. Check the 'magicbricks' slug in data/cities.json "
                         f"by opening https://www.magicbricks.com/residential-projects-in-{cfg['magicbricks']}-nprid in a browser.")
    pages = -(-total // 20)
    print(f"{cfg['name']}: Magicbricks lists {total} projects on {pages} pages", flush=True)
    projects = {}
    for n in range(1, pages + 1):
        html = first if n == 1 else fetch.get(mb.LIST_URL.format(slug=cfg["magicbricks"], page=n), f"mb/{cid}")
        for c in mb.list_cards(html or ""):
            projects[str(c["psmid"])] = mb.card_to_project(c)
        if n % 10 == 0 or n == pages:
            print(f"  list page {n}/{pages}: {len(projects)} projects", flush=True)
    write_json(out_dir(cid) / "index.json", list(projects.values()))
    return list(projects.values())


def crawl_projects(cid, index):
    def one(p):
        html = fetch.get(p["url"], f"mb/{cid}")
        try:
            d = mb.project_details(html) if html else {}
        except Exception as e:  # one odd page should not stop a 3,000 page run
            print("  could not read", p["url"], e, flush=True)
            d = {}
        return {**p, **{k: v for k, v in d.items() if v not in (None, [], {}, "")}}

    out = []
    with ThreadPoolExecutor(max_workers=2) as ex:
        for i, p in enumerate(ex.map(one, index), 1):
            out.append(p)
            if i % 50 == 0 or i == len(index):
                print(f"  project page {i}/{len(index)}", flush=True)
                write_json(out_dir(cid) / "projects.json", out)
    return out


def main(cid, list_only=False):
    idx_file = out_dir(cid) / "index.json"
    index = read_json(idx_file) or crawl_list(cid)
    if not list_only:
        crawl_projects(cid, index)
