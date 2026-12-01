"""Paths and city settings shared by every pipeline step. Works the same on Windows, macOS and Linux."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "pipeline" / "cache"
OUT = ROOT / "pipeline" / "out"
WEB_DATA = ROOT / "web" / "public" / "data"
VERIFIED = DATA / "verified"


def read_json(path, default=None):
    path = pathlib.Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, obj, compact=False):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, separators=(",", ":"), ensure_ascii=False) if compact else json.dumps(obj, indent=1, ensure_ascii=False)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)  # atomic, so Ctrl+C never leaves a half-written file


def cities():
    return read_json(DATA / "cities.json")


def city(cid):
    all_ = cities()
    if cid not in all_:
        raise SystemExit(f"unknown city '{cid}'. Known: {', '.join(all_)}")
    return {"id": cid, **all_[cid]}


def out_dir(cid):
    d = OUT / cid
    d.mkdir(parents=True, exist_ok=True)
    return d
