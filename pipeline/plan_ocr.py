"""Step 4 (optional): read bedroom sizes from Magicbricks floor plan images with Tesseract OCR (free, runs on Windows).

    python bagend.py ocr <city> [--limit N]

Install Tesseract first (scripts/setup-windows.ps1 does it). Pillow is used to enlarge small images if installed.
Writes data/verified/<city>-ocr.json. Each plan gets:
  status "read"     every bedroom of the BHK was found with a size  -> can be a full match
  status "partial"  some bedrooms were found                         -> at best "likely"
  status "none"     nothing readable (3D render, no printed sizes)
OCR makes mistakes: spot-check a few plans by eye. Hand-checked rows always win over OCR.
"""
import csv
import io
import os
import re
import shutil
import subprocess
import tempfile

import fetch
import rooms
from config import VERIFIED, out_dir, read_json, write_json

LABEL = re.compile(r"\b(M\.?\s?B\.?\s?R|BED\s?-?\s?ROOM|BED\s?RM|BEDRM|M\.?\s?BED|BED|MASTER|KID'?S?|CHILD|GUEST|BR\s?-?\d?)\b", re.I)
NOT_BEDROOM = re.compile(r"TOI|BATH|DRESS|W\.?C|WARD|BALC|SIT[- ]?OUT|PASSAGE|LOBBY", re.I)
WIN_PATHS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


def tesseract_exe():
    exe = os.environ.get("TESSERACT") or shutil.which("tesseract")
    if exe:
        return exe
    for p in WIN_PATHS:
        if os.path.exists(p):
            return p
    raise SystemExit("Tesseract not found. On Windows run: winget install UB-Mannheim.TesseractOCR (or scripts/setup-windows.ps1)")


def words_from_tsv(tsv):
    rows = []
    for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        t = (r.get("text") or "").strip()
        if t and r.get("conf") not in (None, "-1"):
            x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
            rows.append({"t": t, "x": x, "y": y, "w": w, "h": h})
    return rows


def lines_from_words(words):
    """Group words that sit on the same baseline and close together into short phrases."""
    words = sorted(words, key=lambda w: (w["y"] + w["h"] / 2, w["x"]))
    lines = []
    for w in words:
        cy = w["y"] + w["h"] / 2
        for ln in lines:
            if abs(ln["cy"] - cy) < max(ln["h"], w["h"]) * 0.6 and -w["h"] * 0.5 < w["x"] - ln["x1"] < max(ln["h"], w["h"]) * 1.8:
                ln["t"] += " " + w["t"]
                ln["x1"] = w["x"] + w["w"]
                ln["h"] = max(ln["h"], w["h"])
                break
        else:
            lines.append({"t": w["t"], "x0": w["x"], "x1": w["x"] + w["w"], "cy": cy, "h": w["h"]})
    return lines


def pair_bedrooms(lines):
    """Each bedroom label takes the nearest unused size printed on its line or just below it."""
    sizes = []
    for i, ln in enumerate(lines):
        for s in rooms.find_all(ln["t"]):
            sizes.append({"i": i, "size": s, "cx": (ln["x0"] + ln["x1"]) / 2, "cy": ln["cy"], "used": False})
    beds = []
    for i, ln in enumerate(lines):
        if not LABEL.search(ln["t"]) or NOT_BEDROOM.search(ln["t"]):
            continue
        cx = (ln["x0"] + ln["x1"]) / 2
        best, best_d = None, None
        for s in sizes:
            if s["used"]:
                continue
            dy, dx = s["cy"] - ln["cy"], abs(s["cx"] - cx)
            if s["i"] != i and not (0 < dy < ln["h"] * 4 and dx < max(ln["x1"] - ln["x0"], ln["h"] * 6)):
                continue
            d = dx + abs(dy) * 2
            if best is None or d < best_d:
                best, best_d = s, d
        if best:
            best["used"] = True
            if best["size"][0] >= 8:  # narrower than 8 ft is a mis-pairing, not a bedroom
                beds.append(list(best["size"]))
    return beds


def read_plan(path, exe):
    src = path
    try:
        from PIL import Image  # optional: small plan images read much better enlarged
        im = Image.open(path)
        if im.width < 1600:
            k = 1600 / im.width
            im = im.convert("L").resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
            src = path + ".big.png"
            im.save(src)
    except ImportError:
        pass
    tsv = subprocess.run([exe, src, "stdout", "--psm", "11", "tsv"], capture_output=True, text=True,
                         encoding="utf-8", errors="ignore").stdout
    return pair_bedrooms(lines_from_words(words_from_tsv(tsv)))


def main(cid, limit=None):
    exe = tesseract_exe()
    projects = read_json(out_dir(cid) / "projects.json") or []
    out_file = VERIFIED / f"{cid}-ocr.json"
    done = (read_json(out_file) or {}).get("plans", {})
    jobs = [(p, bhk, url) for p in projects for bhk, v in (p.get("by_bhk") or {}).items() for url in v.get("plans", [])]
    jobs = [j for j in jobs if j[2] not in done][: limit or None]
    print(f"{len(jobs)} floor plans to read ({len(done)} done before)", flush=True)
    tmp = tempfile.mkdtemp(prefix="bagend-ocr-")
    for i, (p, bhk, url) in enumerate(jobs, 1):
        raw = fetch.get(url, f"plans/{cid}", binary=True)
        if not raw:
            continue
        path = os.path.join(tmp, f"plan{os.path.splitext(url)[1][:5] or '.jpg'}")
        with open(path, "wb") as f:
            f.write(raw)
        beds = read_plan(path, exe)
        n = int(bhk)
        # more sizes than bedrooms means some pairing is wrong, so that plan only counts as partial
        status = "read" if len(beds) == n else ("partial" if beds else "none")
        done[url] = {"sid": f"s{p['mb_id']}", "bhk": n, "status": status, "bedrooms": beds}
        if i % 25 == 0 or i == len(jobs):
            write_json(out_file, {"plans": done})
            got = sum(1 for d in done.values() if d["status"] == "read")
            print(f"  plan {i}/{len(jobs)}: {got} fully read so far", flush=True)
    write_json(out_file, {"plans": done})
    shutil.rmtree(tmp, ignore_errors=True)
