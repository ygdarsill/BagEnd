// The society card: everything we know, every number with its source.
import { AMENITIES, bhksOf, buyPrice, ftIn, inr, rentPrice } from './filters.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const dist = (m) => (m == null ? '–' : m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
const NEAR = { metro: 'Metro', rail: 'Railway station', park: 'Park', school: 'School', hospital: 'Hospital', shopping: 'Mall / supermarket' };
const STATE_TEXT = { match: 'Matches your search', likely: 'Likely match', unknown: 'Bedrooms not checked yet', no: 'Does not match' };

function priceCell(pr, stats) {
  if (!pr) return '<td class="muted">–</td>';
  const range = stats && stats.n > 1 ? `<small>${inr(stats.min)} to ${inr(stats.max)} · ${stats.n} listings</small>` : stats ? '<small>1 listing</small>' : `<small>${esc(pr.src)}</small>`;
  return `<td${pr.est ? ` title="Estimate: ${esc(pr.src)}"` : ''}>${pr.est ? '~' : ''}${inr(pr.v)}${range}</td>`;
}

export function renderCard(s, details, verdict) {
  const d = details || {};
  const rows = bhksOf(s).map((b) => {
    const p = s.prices?.[b] || {};
    const flags = p.flags ? `<tr><td></td><td colspan="2" class="warn">Flagged: ${esc(Object.values(p.flags).join('; '))}</td></tr>` : '';
    return `<tr><th>${b} BHK</th>${priceCell(buyPrice(p), p.flags?.buy ? null : p.buy)}${priceCell(rentPrice(p), p.flags?.rent ? null : p.rent)}</tr>${flags}`;
  }).join('');

  const units = (s.units || []).map((u) => {
    const beds = u.bedrooms?.length
      ? `<div class="beds">${u.bedrooms.map((r) => `<span>${ftIn(r[0])} × ${ftIn(r[1])}</span>`).join('')}${u.complete ? '' : '<span class="muted">not every bedroom read</span>'}</div>`
      : '';
    const src = u.source ? `<a href="${esc(u.source)}" target="_blank" rel="noopener">${esc(u.how)}${u.page ? `, p.${esc(u.page)}` : ''}</a>` : esc(u.how);
    return `<li><b>${esc(u.label)}</b> <small class="muted">${src}</small>${beds}</li>`;
  }).join('');

  const plans = Object.entries(s.plans || {}).map(([b, urls]) => urls.map((url, i) => `<a href="${esc(url)}" target="_blank" rel="noopener">${b} BHK plan ${i + 1}</a>`).join(' ')).join(' ');
  const near = Object.entries(NEAR).filter(([k]) => s.nearby?.[k]).map(([k, label]) => {
    const n = s.nearby[k];
    return `<li><span>${label}</span><b>${dist(n.m)}</b><small class="muted">${esc(n.name || '')}${n.n1km > 1 ? ` · ${n.n1km} within 1 km` : ''}</small></li>`;
  }).join('');
  const amen = (s.amenities || []).map((a) => {
    const key = Object.values(AMENITIES).some((x) => x.re.test(a));
    return `<span class="tag${key ? ' key' : ''}">${esc(a)}</span>`;
  }).join('');
  const ratings = Object.entries(d.ratings || {}).map(([k, v]) => `<li><span>${esc(k)}</span><b>${(+v).toFixed(1)}</b></li>`).join('');
  const reviews = (d.reviews || []).map((r) => `<blockquote><b>${esc(r.title)}</b> ${r.rating ? `<small>${esc(r.rating)}★</small>` : ''}<p>${esc(r.text)}</p><small class="muted">${esc(r.date || '')}</small></blockquote>`).join('');
  const photos = (d.images || []).map((p) => `<a href="${esc(p.full)}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(p.thumb)}" alt="" /></a>`).join('');
  const facts = [s.kind + (s.kind_guessed ? ' (guessed from name)' : ''), s.status, s.possession && `possession ${s.possession}`,
    s.towers && `${s.towers} towers`, s.units_count && `${(+s.units_count).toLocaleString('en-IN')} units`, s.acres && `${s.acres} acres`]
    .filter(Boolean).map(esc).join(' · ');

  return `
    <button class="back" id="back">← Back to list</button>
    <div class="verdict ${verdict.state}">${STATE_TEXT[verdict.state]}${verdict.why ? `<small>${esc(verdict.why)}</small>` : ''}</div>
    <h2>${esc(s.name)}</h2>
    <p class="muted">${esc(s.developer || '')}${s.developer ? ' · ' : ''}${esc(s.locality || '')}</p>
    <p class="facts">${facts}</p>
    ${s.rating ? `<p class="rating">★ ${(+s.rating).toFixed(1)} <small class="muted">${s.rating_count || ''} resident ratings</small></p>` : ''}
    ${photos ? `<div class="photos">${photos}</div>` : ''}
    <div class="links">
      <a href="${esc(s.url)}" target="_blank" rel="noopener">Magicbricks</a>
      <a href="${esc(s.gmaps)}" target="_blank" rel="noopener">Google Maps &amp; reviews</a>
      <a href="https://www.google.com/maps/dir/?api=1&destination=${s.lat},${s.lng}" target="_blank" rel="noopener">Directions</a>
      ${s.brochure_url ? `<a href="${esc(s.brochure_url)}" target="_blank" rel="noopener">Brochure</a>` : ''}
    </div>
    ${rows ? `<h3>Prices</h3><table class="prices"><tr><th></th><th>Buy</th><th>Rent / month</th></tr>${rows}</table>
      <p class="hint">~ = estimate, hover to see how. Others are medians of live listings or the developer's price.</p>` : ''}
    ${units ? `<h3>Unit types and bedrooms</h3><ul class="units">${units}</ul>` : ''}
    ${plans ? `<p class="plans">Floor plans: ${plans}</p>` : ''}
    ${s.verified ? `<p class="ok">Bedroom sizes checked by hand from the builder's own documents.${s.note ? ` ${esc(s.note)}` : ''}</p>` : ''}
    ${s.rera_id ? `<p><small class="muted">RERA: ${esc(s.rera_id)}</small></p>` : ''}
    ${near ? `<h3>Nearby (straight line)</h3><ul class="near">${near}</ul>` : ''}
    ${amen ? `<h3>Amenities</h3><div class="tags">${amen}</div>` : ''}
    ${ratings ? `<h3>Residents rate</h3><ul class="near">${ratings}</ul>` : ''}
    ${reviews ? `<h3>Reviews</h3>${reviews}` : ''}
    ${d.description ? `<h3>About</h3><p class="muted">${esc(d.description)}</p>` : ''}
    ${s.shape === 'generated' ? '<p class="hint">Map shape is approximate (drawn from the tower count).</p>' : ''}
    ${s.merged?.length ? `<p class="hint">Also listed as: ${s.merged.map((u, i) => `<a href="${esc(u)}" target="_blank" rel="noopener">listing ${i + 2}</a>`).join(', ')}</p>` : ''}
  `;
}
