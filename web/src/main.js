import './style.css';
import { renderCard } from './card.js';
import { AMENITIES, DEFAULTS, KINDS, RANK, buyPrice, fromQuery, inr, judge, parseMoney, parseSize, rentPrice, toQuery, ftIn } from './filters.js';
import { BASEMAPS, COLORS, createMap } from './map.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
let crit = fromQuery(params);
let cities = {}, cityId = null, data = null, details = null, verdicts = new Map(), openId = null, mapApi = null, shown = 150;
const store = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };

async function boot() {
  cities = await fetch('/data/cities.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
  const ids = Object.keys(cities).sort((a, b) => cities[a].priority - cities[b].priority || cities[a].name.localeCompare(cities[b].name));
  if (!ids.length) {
    $('loading').innerHTML = 'No city data yet. Run <code>py bagend.py city bangalore</code> first, then reload.';
    return;
  }
  const groups = {};
  for (const id of ids) (groups[cities[id].group] ||= []).push(id);
  $('city').innerHTML = Object.entries(groups).map(([g, list]) => list.length > 1
    ? `<optgroup label="${g}">${list.map((id) => `<option value="${id}">${cities[id].name}</option>`).join('')}</optgroup>`
    : `<option value="${list[0]}">${cities[list[0]].name}</option>`).join('');
  cityId = cities[params.get('city')] ? params.get('city') : cities[store.get('city')] ? store.get('city') : ids[0];
  $('city').value = cityId;
  $('city').onchange = () => loadCity($('city').value, true);
  buildControls();
  await loadCity(cityId, false);
  if (params.get('open')) openCard(params.get('open'), true);
}

async function loadCity(id, fly) {
  $('loading').hidden = false;
  cityId = id;
  store.set('city', id);
  closeCard();
  const [doc, shapes] = await Promise.all([
    fetch(`/data/${id}.json`).then((r) => r.json()),
    fetch(`/data/${id}-shapes.geojson`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]);
  data = doc;
  details = null;
  data.byId = new Map(data.societies.map((s) => [s.id, s]));
  const { center, zoom } = data.city;
  if (!mapApi) {
    const basemap = BASEMAPS[store.get('basemap')] ? store.get('basemap') : 'dark';
    mapApi = createMap($('map'), { center, zoom, basemap, onPick: (sid) => openCard(sid, false) });
    markBasemap(basemap);
  } else if (fly) mapApi.jump(center, zoom);
  await mapApi.setData(data.societies, shapes);
  $('loading').hidden = true;
  apply();
}

async function loadDetails() {
  if (!details) details = fetch(`/data/${cityId}-details.json`).then((r) => r.json()).catch(() => ({}));
  return details;
}

// ---------- controls ----------
function chips(el, items, get, set) {
  el.innerHTML = items.map(([v, label]) => `<button data-v="${v}">${label}</button>`).join('');
  const paint = () => el.querySelectorAll('button').forEach((b) => b.classList.toggle('on', get().includes(b.dataset.v)));
  el.onclick = (e) => {
    const v = e.target.closest('button')?.dataset.v;
    if (!v) return;
    const cur = get();
    set(cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v]);
    paint();
    apply();
  };
  paint();
  return paint;
}

function seg(el, get, set) {
  const paint = () => el.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.v === get()));
  el.onclick = (e) => { const v = e.target.closest('button')?.dataset.v; if (v) { set(v); paint(); apply(); } };
  paint();
  return paint;
}

let painters = [];
function buildControls() {
  painters = [
    seg($('mode'), () => crit.mode, (v) => { crit.mode = v; syncBudget(); }),
    chips($('bhk'), [1, 2, 3, 4, 5].map((b) => [String(b), b === 5 ? '5+' : `${b}`]), () => crit.bhk.filter((b) => b <= 5).map(String), (v) => (crit.bhk = v.map(Number).flatMap((b) => (b === 5 ? [5, 6, 7, 8] : [b])).filter((b, i, a) => a.indexOf(b) === i))),
    chips($('amenities'), Object.entries(AMENITIES).map(([k, a]) => [k, a.label]), () => crit.amenities, (v) => (crit.amenities = v)),
    chips($('kinds'), KINDS.map((k) => [k, k[0].toUpperCase() + k.slice(1)]), () => crit.kinds, (v) => (crit.kinds = v)),
    seg($('status'), () => crit.status, (v) => (crit.status = v)),
  ];
  const num = (id, key, parse = (x) => (x.trim() ? Number(x.replace(/[, ]/g, '')) || null : null)) => {
    $(id).value = crit[key] ?? '';
    $(id).onchange = () => { crit[key] = parse($(id).value); apply(); };
  };
  num('minSqft', 'minSqft');
  num('maxSqft', 'maxSqft');
  for (const [id, key] of [['metro', 'maxMetroM'], ['park', 'maxParkM'], ['rating', 'minRating']]) {
    $(id).value = crit[key] ?? '';
    $(id).onchange = () => { crit[key] = $(id).value ? Number($(id).value) : null; apply(); };
  }
  $('unpriced').checked = crit.includeUnpriced;
  $('unpriced').onchange = () => { crit.includeUnpriced = $('unpriced').checked; apply(); };

  $('budget').oninput = () => {
    const v = parseMoney($('budget').value);
    crit[crit.mode === 'rent' ? 'maxRent' : 'maxBuy'] = v;
    $('budget-unit').textContent = v ? `= ${inr(v)}` : '';
    clearTimeout(boot.t);
    boot.t = setTimeout(apply, 250);
  };
  $('bed').value = crit.bed ? `${ftIn(crit.bed[0])} x ${ftIn(crit.bed[1])}` : '';
  $('bed').onchange = () => {
    const raw = $('bed').value.trim();
    crit.bed = raw ? parseSize(raw) : null;
    $('bed-hint').textContent = raw && !crit.bed ? "Could not read that. Try 11'0 x 12'0 or 11.5 x 13."
      : crit.bed ? `Every bedroom at least ${ftIn(crit.bed[0])} × ${ftIn(crit.bed[1])} (either way round).` : 'Every bedroom must be at least this big, in either direction.';
    apply();
  };
  $('bed').onchange();
  $('q').value = crit.q;
  $('q').oninput = () => { crit.q = $('q').value.trim(); clearTimeout(boot.q); boot.q = setTimeout(apply, 200); };
  $('reset').onclick = () => { crit = structuredClone(DEFAULTS); buildControls(); apply(); };
  $('sort').onchange = () => { shown = 150; renderList(); };
  $('export').onclick = exportCsv;
  $('basemap').innerHTML = Object.entries(BASEMAPS).map(([k, b]) => `<button data-v="${k}">${b.label}</button>`).join('');
  $('basemap').onclick = (e) => { const k = e.target.closest('button')?.dataset.v; if (k) { mapApi.setBasemap(k); store.set('basemap', k); markBasemap(k); } };
  $('tabs').onclick = (e) => { const t = e.target.closest('button')?.dataset.t; if (t) showTab(t); };
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && document.activeElement.tagName !== 'INPUT') { e.preventDefault(); $('q').focus(); }
    if (e.key === 'Escape') closeCard();
  });
  syncBudget();
}

function syncBudget() {
  const v = crit.mode === 'rent' ? crit.maxRent : crit.maxBuy;
  $('budget').value = v ? inr(v).replace('₹', '') : '';
  $('budget').placeholder = crit.mode === 'rent' ? 'e.g. 45k per month' : 'e.g. 1.2cr';
  $('budget-unit').textContent = v ? `= ${inr(v)}` : crit.mode === 'rent' ? 'per month' : '';
  const quick = crit.mode === 'rent' ? [25e3, 40e3, 60e3, 1e5, 1.5e5] : [5e6, 8e6, 1.2e7, 2e7, 3e7];
  $('budget-quick').innerHTML = quick.map((q) => `<button data-v="${q}">${inr(q)}</button>`).join('') + '<button data-v="">Any</button>';
  $('budget-quick').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    crit[crit.mode === 'rent' ? 'maxRent' : 'maxBuy'] = b.dataset.v ? Number(b.dataset.v) : null;
    syncBudget();
    apply();
  };
}

function markBasemap(k) { $('basemap').querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.v === k)); }

// ---------- apply filters ----------
function apply() {
  if (!data) return;
  verdicts = new Map(data.societies.map((s) => [s.id, judge(s, crit)]));
  mapApi.setStates(new Map([...verdicts].map(([k, v]) => [k, v.state])));
  const q = toQuery(crit);
  q.set('city', cityId);
  if (openId) q.set('open', openId);
  history.replaceState(null, '', `?${q}`);
  const n = { match: 0, likely: 0, unknown: 0, no: 0 };
  for (const v of verdicts.values()) n[v.state]++;
  const c = data.counts;
  $('summary').innerHTML = `
    <div class="nums"><span style="color:${COLORS.match}"><b>${n.match.toLocaleString('en-IN')}</b> match</span>
    ${crit.bed ? `<span style="color:${COLORS.likely}"><b>${n.likely}</b> likely</span><span style="color:${COLORS.unknown}"><b>${n.unknown.toLocaleString('en-IN')}</b> not checked</span>` : ''}</div>
    <small class="muted">${c.on_map.toLocaleString('en-IN')} societies in ${data.city.name} · ${(c.for_sale || 0).toLocaleString('en-IN')} homes for sale, ${(c.for_rent || 0).toLocaleString('en-IN')} for rent · ${c.hand_checked} hand-checked</small>`;
  shown = 150;
  renderList();
  if (openId) openCard(openId, false, true);
}

function priceFor(s) {
  const bhks = verdicts.get(s.id)?.bhks?.filter((b) => b != null) || [];
  let best = null;
  for (const b of bhks) {
    const pr = crit.mode === 'rent' ? rentPrice(s.prices?.[b]) : buyPrice(s.prices?.[b]);
    if (pr && (!best || pr.v < best.v)) best = { ...pr, b };
  }
  return best;
}

function sorted() {
  const list = data.societies.filter((s) => verdicts.get(s.id).state !== 'no');
  const key = $('sort').value;
  const rank = (s) => RANK[verdicts.get(s.id).state];
  const cmp = {
    best: (a, b) => rank(a) - rank(b) || (b.rating || 0) - (a.rating || 0) || (b.sale_count || 0) + (b.rent_count || 0) - (a.sale_count || 0) - (a.rent_count || 0),
    price: (a, b) => (priceFor(a)?.v ?? 1e12) - (priceFor(b)?.v ?? 1e12),
    rating: (a, b) => (b.rating || 0) - (a.rating || 0),
    metro: (a, b) => Math.min(a.nearby?.metro?.m ?? 1e9, a.nearby?.rail?.m ?? 1e9) - Math.min(b.nearby?.metro?.m ?? 1e9, b.nearby?.rail?.m ?? 1e9),
  }[key];
  return list.sort(cmp);
}

function renderList() {
  const list = sorted();
  const items = list.slice(0, shown).map((s) => {
    const v = verdicts.get(s.id), pr = priceFor(s);
    const price = pr ? `${pr.est ? '~' : ''}${inr(pr.v)}${crit.mode === 'rent' ? '/mo' : ''} <small>${pr.b} BHK</small>` : '';
    return `<li data-id="${s.id}" class="${v.state}"><i></i><div><b>${s.name.replace(/</g, '&lt;')}</b>
      <small>${(s.locality || '').replace(/</g, '&lt;')}${s.rating ? ` · ★ ${(+s.rating).toFixed(1)}` : ''}${s.nearby?.metro ? ` · metro ${s.nearby.metro.m < 1000 ? s.nearby.metro.m + ' m' : (s.nearby.metro.m / 1000).toFixed(1) + ' km'}` : ''}</small></div>
      <span class="price">${price}</span></li>`;
  });
  $('list').innerHTML = items.join('') + (list.length > shown ? `<li class="more"><button id="more">Show more (${list.length - shown} left)</button></li>` : '')
    + (!list.length ? '<li class="empty">Nothing fits. Try a bigger budget or fewer must-haves.</li>' : '');
  $('list').onclick = (e) => {
    if (e.target.id === 'more') { shown += 300; renderList(); return; }
    const li = e.target.closest('li[data-id]');
    if (li) openCard(li.dataset.id, true);
  };
}

async function openCard(sid, fly, quiet) {
  const s = data?.byId.get(sid);
  if (!s) return;
  openId = sid;
  mapApi.select(sid);
  if (fly) mapApi.flyTo(s);
  const d = (await loadDetails())[sid];
  if (openId !== sid) return;
  $('card').innerHTML = renderCard(s, d, verdicts.get(sid));
  $('card').hidden = false;
  $('list').hidden = true;
  $('back').onclick = closeCard;
  if (!quiet) {
    $('side').scrollTop = 0;
    showTab('side');
    const q = new URLSearchParams(location.search);
    q.set('open', sid);
    history.replaceState(null, '', `?${q}`);
  }
}

function closeCard() {
  if (!openId) return;
  openId = null;
  mapApi?.select(null);
  $('card').hidden = true;
  $('list').hidden = false;
  const q = new URLSearchParams(location.search);
  q.delete('open');
  history.replaceState(null, '', `?${q}`);
}

function showTab(t) {
  document.body.dataset.tab = t;
  $('tabs').querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.t === t));
  if (t === 'map') mapApi?.map.resize();
}

function exportCsv() {
  const cols = ['name', 'locality', 'developer', 'type', 'status', 'verdict', 'bhk', 'price', 'price_is_estimate', 'rating', 'metro_m', 'park_m', 'smallest_bedroom', 'magicbricks', 'google_maps'];
  const q = (v) => (v == null ? '' : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const rows = sorted().map((s) => {
    const v = verdicts.get(s.id), pr = priceFor(s);
    const beds = (s.units || []).flatMap((u) => u.bedrooms || []);
    const small = beds.length ? beds.reduce((a, b) => (b[0] < a[0] ? b : a)) : null;
    return [s.name, s.locality, s.developer, s.kind, s.status, v.state, pr?.b, pr?.v, pr?.est, s.rating, s.nearby?.metro?.m, s.nearby?.park?.m,
      small ? `${ftIn(small[0])} x ${ftIn(small[1])}` : '', s.url, s.gmaps].map(q).join(',');
  });
  const blob = new Blob(['﻿' + [cols.join(','), ...rows].join('\r\n')], { type: 'text/csv;charset=utf-8' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `bagend-${cityId}-${crit.mode}.csv` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

document.body.dataset.tab = 'map';
boot().catch((e) => { $('loading').textContent = `Could not load: ${e.message}`; console.error(e); });
