"""Small geometry helpers in (lng, lat) using a local metre projection. Accurate enough at city scale."""
import math
import random
from collections import defaultdict

M_LAT = 111_320.0


def m_lng(lat):
    return M_LAT * math.cos(math.radians(lat))


def dist_m(a, b):
    dx = (a[0] - b[0]) * m_lng((a[1] + b[1]) / 2)
    dy = (a[1] - b[1]) * M_LAT
    return math.hypot(dx, dy)


def centroid(ring):
    pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def area_m2(ring):
    c = centroid(ring)
    kx, ky = m_lng(c[1]), M_LAT
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        s += (x1 * kx) * (y2 * ky) - (x2 * kx) * (y1 * ky)
    return abs(s) / 2


def inside(pt, ring):
    x, y = pt
    hit = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi:
            hit = not hit
        j = i
    return hit


def circle(center, r_m, n=24):
    cx, cy = center
    ring = [(cx + r_m * math.cos(2 * math.pi * i / n) / m_lng(cy), cy + r_m * math.sin(2 * math.pi * i / n) / M_LAT) for i in range(n)]
    return ring + [ring[0]]


def rect(center, w_m, d_m, angle):
    cx, cy = center
    ca, sa = math.cos(angle), math.sin(angle)
    pts = []
    for dx, dy in ((-w_m / 2, -d_m / 2), (w_m / 2, -d_m / 2), (w_m / 2, d_m / 2), (-w_m / 2, d_m / 2)):
        x, y = dx * ca - dy * sa, dx * sa + dy * ca
        pts.append((cx + x / m_lng(cy), cy + y / M_LAT))
    return pts + [pts[0]]


def towers(site, n, seed, w_m=24, d_m=18):
    """n tower footprints placed inside a site ring, spaced apart, deterministic for a seed. Visual only."""
    rnd = random.Random(seed)
    xs, ys = [p[0] for p in site], [p[1] for p in site]
    c = centroid(site)
    angle = rnd.uniform(0, math.pi / 2)
    placed, out = [], []
    min_gap = max(w_m, d_m) * 1.6
    for _ in range(n * 40):
        if len(out) >= n:
            break
        pt = (rnd.uniform(min(xs), max(xs)), rnd.uniform(min(ys), max(ys)))
        if not inside(pt, site) or any(dist_m(pt, q) < min_gap for q in placed):
            continue
        placed.append(pt)
        out.append(rect(pt, w_m, d_m, angle))
    if not out:
        out.append(rect(c, w_m, d_m, angle))
    return out


class Grid:
    """Bucket items by ~1 km cells for fast nearby lookups."""

    def __init__(self, items, key):
        self.cells = defaultdict(list)
        for it in items:
            x, y = key(it)
            self.cells[(int(x * 100), int(y * 100))].append(it)

    def near(self, pt, r=1):
        cx, cy = int(pt[0] * 100), int(pt[1] * 100)
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                yield from self.cells.get((cx + dx, cy + dy), [])
