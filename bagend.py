"""BagEnd: every housing society in a city on one map, filterable by budget, BHK, amenities and bedroom size.

Usage (Windows: use `py` instead of `python`):

    python bagend.py cities                 list the configured cities
    python bagend.py city bangalore         crawl + OSM + build, all in one (resumable)
    python bagend.py crawl bangalore        step 1: Magicbricks projects (about 1 hour per 3,000 projects)
    python bagend.py osm bangalore          step 2: OpenStreetMap areas, buildings, places nearby
    python bagend.py build bangalore        step 3: website data files and CSV exports
    python bagend.py ocr bangalore [--limit N]   optional: read floor plans with Tesseract OCR, then build again
    python bagend.py refresh bangalore      forget cached Magicbricks pages so the next crawl gets fresh prices

Several cities at once: python bagend.py city bangalore hyderabad mumbai
"""
import pathlib
import shutil
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "pipeline"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252: keep ₹ printable

import config  # noqa: E402


def run(cmd, cids, opts):
    import build
    import crawl
    import fetch
    import osm
    import plan_ocr

    for cid in cids:
        config.city(cid)
        t = time.time()
        print(f"\n== {cmd} {cid} ==", flush=True)
        try:
            if cmd == "crawl":
                crawl.main(cid)
            elif cmd == "osm":
                osm.main(cid)
            elif cmd == "build":
                build.main(cid)
            elif cmd == "ocr":
                plan_ocr.main(cid, int(opts["--limit"]) if "--limit" in opts else None)
            elif cmd == "city":
                crawl.main(cid)
                osm.main(cid)
                build.main(cid)
            elif cmd == "refresh":
                shutil.rmtree(config.CACHE / "mb" / cid, ignore_errors=True)
                for f in ("index.json", "projects.json"):
                    (config.OUT / cid / f).unlink(missing_ok=True)
                print("  cleared. Run: python bagend.py city", cid)
        except fetch.Blocked as e:
            print("\nSTOPPED:", e)
            print("Magicbricks is limiting requests. Wait a few hours and run the same command again; nothing is lost.")
            sys.exit(2)
        print(f"   done in {(time.time() - t) / 60:.1f} min", flush=True)


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == "cities":
        for cid, c in sorted(config.cities().items(), key=lambda kv: kv[1].get("priority", 99)):
            built = (config.WEB_DATA / f"{cid}.json").exists()
            print(f"  {cid:15} {c['name']:15} {c.get('group', ''):12} {'built' if built else '-'}")
        return
    if cmd not in ("crawl", "osm", "build", "ocr", "city", "refresh"):
        raise SystemExit(f"unknown command '{cmd}'. Run: python bagend.py help")
    opts, cids, i = {}, [], 0
    while i < len(rest):
        if rest[i].startswith("--"):
            opts[rest[i]] = rest[i + 1] if i + 1 < len(rest) else ""
            i += 2
        else:
            cids.append(rest[i])
            i += 1
    if not cids:
        raise SystemExit("name at least one city, e.g. python bagend.py city bangalore")
    run(cmd, cids, opts)


if __name__ == "__main__":
    main(sys.argv[1:])
