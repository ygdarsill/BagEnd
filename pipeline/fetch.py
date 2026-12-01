"""Polite HTTP: one request per second per thread, cached on disk (gzip), retried, resumable."""
import gzip
import hashlib
import threading
import time
import urllib.error
import urllib.request

from config import CACHE

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
DELAY = 1.0
_lock = threading.Lock()
_last = [0.0]


class Blocked(Exception):
    """The site answered with a captcha or a 403/429. We stop instead of working around it."""


def _cache_file(url, bucket):
    d = CACHE / bucket
    d.mkdir(parents=True, exist_ok=True)
    return d / (hashlib.sha1(url.encode()).hexdigest() + ".gz")


def _wait_turn():
    with _lock:  # space requests out across all threads
        gap = DELAY - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        _last[0] = time.time()


def get(url, bucket="web", binary=False, min_size=2000, timeout=40, headers=None):
    f = _cache_file(url, bucket)
    if f.exists() and f.stat().st_size > 50:
        raw = gzip.decompress(f.read_bytes())
        return raw if binary else raw.decode("utf-8", "ignore")
    for attempt in range(4):
        _wait_turn()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9", **(headers or {})})
            raw = urllib.request.urlopen(req, timeout=timeout).read()
            if not binary:
                text = raw.decode("utf-8", "ignore")
                if "captcha" in text[:20000].lower() and len(text) < 30000:
                    raise Blocked(f"captcha page at {url}")
                if len(raw) < min_size:
                    raise ValueError(f"suspiciously small page ({len(raw)} bytes)")
            f.write_bytes(gzip.compress(raw, 6))
            return raw if binary else raw.decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                raise Blocked(f"HTTP {e.code} at {url}. Stop, wait a few hours, then run again (the cache keeps your progress).")
            if e.code == 404:
                return None
            print(f"  retry {attempt + 1}: {url} ({e})", flush=True)
        except Blocked:
            raise
        except Exception as e:  # network hiccup: back off and retry
            print(f"  retry {attempt + 1}: {url} ({e})", flush=True)
        time.sleep(5 * (attempt + 1))
    return None
