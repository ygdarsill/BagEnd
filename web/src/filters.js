// Pure filtering logic, shared by the map, the list and the tests. No DOM here.

export const AMENITIES = {
  pool: { label: 'Swimming pool', re: /swimming|\bpool\b/i },
  gym: { label: 'Gym', re: /gym/i },
  club: { label: 'Clubhouse', re: /club ?house/i },
  park: { label: 'Park / garden', re: /\bpark\b|garden|landscap/i },
  kids: { label: 'Kids play area', re: /kid|children|play ?area|creche|day care/i },
  jogging: { label: 'Jogging track', re: /jogging|walking|track/i },
  tennis: { label: 'Tennis', re: /tennis/i },
  badminton: { label: 'Badminton', re: /badminton/i },
  squash: { label: 'Squash', re: /squash/i },
  backup: { label: 'Power backup', re: /power back ?up/i },
  security: { label: '24x7 security', re: /security|cctv|surveillance/i },
  lift: { label: 'Lift', re: /\blift/i },
  gas: { label: 'Piped gas', re: /piped gas|gas pipe/i },
  pet: { label: 'Pet friendly', re: /\bpet/i },
};

export const KINDS = ['apartment', 'builder floor', 'villa', 'plot'];

export const DEFAULTS = {
  bhk: [], mode: 'buy', maxBuy: null, maxRent: null, minSqft: null, maxSqft: null, bed: null,
  amenities: [], kinds: ['apartment', 'builder floor', 'villa'], status: 'any', maxMetroM: null, maxParkM: null,
  minRating: null, includeUnpriced: false, q: '',
};

const Q = { '’': "'", '‘': "'", '′': "'", '`': "'", '”': '"', '“': '"', '″': '"' };

// "11'3x12'3", "11' 3\" x 12' 3\"", "11.25x12.25", "3350x3750" (mm) -> [short, long] feet, or null
export function parseSize(text) {
  const t = String(text || '').replace(/[’‘′`”“″]/g, (c) => Q[c]).trim();
  let m = t.match(/^(\d{1,2})\s*'\s*-?\s*(\d{1,2}(?:\.\d+)?)?\s*"?\s*[xX×*]\s*(\d{1,2})\s*'\s*-?\s*(\d{1,2}(?:\.\d+)?)?\s*"?$/);
  if (m) return sides(+m[1] + (+m[2] || 0) / 12, +m[3] + (+m[4] || 0) / 12);
  m = t.match(/^(\d{1,4}(?:\.\d+)?)\s*(mm|m|ft)?\s*[xX×*]\s*(\d{1,4}(?:\.\d+)?)\s*(mm|m|ft)?$/i);
  if (!m) return null;
  const unit = (m[2] || m[4] || '').toLowerCase();
  const conv = (v) => (unit === 'mm' || (!unit && v >= 1000) ? v / 304.8 : unit === 'm' ? v * 3.28084 : v);
  return sides(conv(+m[1]), conv(+m[3]));
}

const sides = (a, b) => (a > 0 && b > 0 ? [Math.min(a, b), Math.max(a, b)] : null);

export function fits(room, need) {
  const [rs, rl] = [Math.min(...room), Math.max(...room)];
  return rs + 1e-6 >= need[0] && rl + 1e-6 >= need[1];
}

export const ftIn = (ft) => {
  let f = Math.floor(ft), i = Math.round((ft - f) * 12);
  if (i === 12) { f += 1; i = 0; }
  return `${f}'${i}"`;
};

// prices[bhk] -> number used for budgets, and whether it is an estimate
const good = (p, kind) => (p?.flags?.[kind] ? null : p?.[kind]?.median);
export function buyPrice(p) {
  if (!p) return null;
  const v = good(p, 'buy');
  if (v) return { v, est: false, src: 'listings' };
  if (p.list?.min) return { v: p.list.min, est: false, src: 'developer price' };
  if (p.buy_est?.value) return { v: p.buy_est.value, est: true, src: p.buy_est.how };
  return null;
}
export function rentPrice(p) {
  if (!p) return null;
  const v = good(p, 'rent');
  if (v) return { v, est: false, src: 'listings' };
  if (p.rent_est?.value) return { v: p.rent_est.value, est: true, src: p.rent_est.how };
  return null;
}

export function bhksOf(s) {
  const set = new Set(Object.keys(s.prices || {}).map(Number));
  for (const u of s.units || []) if (u.bhk) set.add(u.bhk);
  return [...set].filter((b) => b > 0).sort((a, b) => a - b);
}

export function hasAmenity(s, key) {
  const a = AMENITIES[key];
  return !!a && (s.amenities || []).some((x) => a.re.test(x));
}

// -> { state: 'match' | 'likely' | 'unknown' | 'no', why: string, bhks: [bhk that fit] }
export function judge(s, c) {
  const no = (why) => ({ state: 'no', why, bhks: [] });
  if (c.q && !`${s.name} ${s.locality || ''} ${s.developer || ''}`.toLowerCase().includes(c.q.toLowerCase())) return no('name');
  if (c.kinds?.length && !c.kinds.includes(s.kind)) return no('type');
  const ready = /ready/i.test(s.status || '');
  if (c.status === 'ready' && !ready) return no('not ready to move');
  if (c.status === 'uc' && ready) return no('already built');
  for (const a of c.amenities || []) if (!hasAmenity(s, a)) return no(`no ${AMENITIES[a]?.label || a} listed`);
  if (c.maxMetroM && !((s.nearby?.metro?.m ?? 1e9) <= c.maxMetroM)) return no('metro too far');
  if (c.maxParkM && !((s.nearby?.park?.m ?? 1e9) <= c.maxParkM)) return no('park too far');
  if (c.minRating && !((s.rating || 0) >= c.minRating)) return no('rating');

  const offered = bhksOf(s);
  let want = c.bhk?.length ? offered.filter((b) => c.bhk.includes(b)) : offered;
  if (c.bhk?.length && !want.length) return no('BHK not offered');
  if (!want.length) want = [null]; // society with no unit data at all

  const max = c.mode === 'rent' ? c.maxRent : c.maxBuy;
  const fitting = want.filter((b) => {
    if (b === null) return !max || c.includeUnpriced;
    if (max) {
      const pr = c.mode === 'rent' ? rentPrice(s.prices?.[b]) : buyPrice(s.prices?.[b]);
      if (pr ? pr.v > max : !c.includeUnpriced) return false;
    }
    if (c.minSqft || c.maxSqft) {
      const sizes = (s.units || []).filter((u) => u.bhk === b && u.sqft).map((u) => u.sqft);
      if (sizes.length && !sizes.some((x) => (!c.minSqft || x >= c.minSqft) && (!c.maxSqft || x <= c.maxSqft))) return false;
    }
    return true;
  });
  if (!fitting.length) return no(max ? 'over budget or size' : 'size');

  if (!c.bed) return { state: 'match', why: '', bhks: fitting };
  let anyLikely = false, anyUnread = false;
  for (const b of fitting) {
    const units = (s.units || []).filter((u) => b === null || u.bhk === b);
    const read = units.filter((u) => u.bedrooms?.length);
    if (!read.length) { anyUnread = true; continue; }
    for (const u of read) {
      const pass = u.bedrooms.every((r) => fits(r, c.bed));
      if (pass && u.complete) return { state: 'match', why: `every bedroom read (${u.how})`, bhks: fitting };
      if (pass) anyLikely = true;
    }
    if (units.length > read.length) anyUnread = true;
  }
  if (anyLikely) return { state: 'likely', why: 'bedrooms read so far fit; not all were read', bhks: fitting };
  if (anyUnread) return { state: 'unknown', why: 'bedroom sizes not checked yet', bhks: fitting };
  return no('a bedroom is too small');
}

export const RANK = { match: 0, likely: 1, unknown: 2, no: 3 };

// Indian number formatting: 85,00,000 -> "85 L", 1,20,00,000 -> "1.2 Cr"
export function inr(v) {
  if (v == null) return '–';
  if (v >= 1e7) return `₹${(v / 1e7).toFixed(v >= 1e8 ? 1 : 2).replace(/\.?0+$/, '')} Cr`;
  if (v >= 1e5) return `₹${(v / 1e5).toFixed(v >= 1e6 ? 0 : 1).replace(/\.0$/, '')} L`;
  if (v >= 1e3) return `₹${(v / 1e3).toFixed(v >= 1e4 ? 0 : 1).replace(/\.0$/, '')}k`;
  return `₹${Math.round(v)}`;
}

// "85L", "1.2cr", "80k", "8500000" -> rupees
export function parseMoney(text) {
  const m = String(text || '').trim().toLowerCase().replace(/[₹,\s]/g, '').match(/^(\d+(?:\.\d+)?)(cr|crore|l|lac|lakh|lakhs|k)?$/);
  if (!m) return null;
  const mult = { cr: 1e7, crore: 1e7, l: 1e5, lac: 1e5, lakh: 1e5, lakhs: 1e5, k: 1e3 }[m[2]] || 1;
  return Math.round(+m[1] * mult);
}

// filters <-> URL query, so a search can be bookmarked or shared
export function toQuery(c) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(c)) {
    if (JSON.stringify(v) === JSON.stringify(DEFAULTS[k])) continue;
    if (k === 'bed') p.set(k, v ? `${v[0].toFixed(3)}x${v[1].toFixed(3)}` : '');
    else if (Array.isArray(v)) p.set(k, v.join(','));
    else if (v != null && v !== '') p.set(k, String(v));
  }
  return p;
}

export function fromQuery(params) {
  const c = structuredClone(DEFAULTS);
  for (const k of Object.keys(DEFAULTS)) {
    if (!params.has(k)) continue;
    const v = params.get(k);
    if (k === 'bed') c.bed = parseSize(v);
    else if (k === 'bhk') c.bhk = v.split(',').map(Number).filter(Boolean);
    else if (k === 'amenities' || k === 'kinds') c[k] = v ? v.split(',') : [];
    else if (k === 'includeUnpriced') c[k] = v === 'true';
    else if (k === 'mode' || k === 'status' || k === 'q') c[k] = v;
    else c[k] = v === '' ? null : Number(v);
  }
  return c;
}
