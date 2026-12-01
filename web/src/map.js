// MapLibre map: raster basemap (switchable), society points and 3D building shapes coloured by match state.
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

export const BASEMAPS = {
  dark: { label: 'Dark', tiles: ['a', 'b', 'c', 'd'].map((s) => `https://${s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png`), attr: '© OpenStreetMap contributors © CARTO' },
  streets: { label: 'Streets', tiles: ['a', 'b', 'c', 'd'].map((s) => `https://${s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png`), attr: '© OpenStreetMap contributors © CARTO' },
  satellite: { label: 'Satellite', tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'], attr: 'Imagery © Esri' },
};

export const COLORS = { match: '#4ade80', likely: '#fbbf24', unknown: '#94a3b8', no: '#475569', sel: '#ffffff' };
const STATE_NUM = { match: 0, likely: 1, unknown: 2, no: 3 };
const colorExpr = ['match', ['coalesce', ['feature-state', 'st'], 3], 0, COLORS.match, 1, COLORS.likely, 2, COLORS.unknown, COLORS.no];
const sel = (a, b) => ['case', ['boolean', ['feature-state', 'sel'], false], a, b];

export function createMap(el, { center, zoom, basemap = 'dark', onPick }) {
  const style = {
    version: 8,
    glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
    sources: Object.fromEntries(Object.entries(BASEMAPS).map(([k, b]) => [`bm-${k}`, { type: 'raster', tiles: b.tiles, tileSize: 256, attribution: b.attr, maxzoom: 19 }])),
    layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#0b1020' } },
      ...Object.keys(BASEMAPS).map((k) => ({ id: `bm-${k}`, type: 'raster', source: `bm-${k}`, layout: { visibility: k === basemap ? 'visible' : 'none' } }))],
  };
  const map = new maplibregl.Map({ container: el, style, center, zoom, pitch: 45, maxPitch: 70, attributionControl: { compact: true } });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');
  map.addControl(new maplibregl.GeolocateControl({ trackUserLocation: false }), 'bottom-right');

  let selected = null, ready, data = { pts: null, shapes: null };
  const loaded = new Promise((r) => (ready = r));
  map.on('load', () => {
    map.addSource('shapes', { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, promoteId: 'sid' });
    map.addSource('pts', { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, promoteId: 'sid' });
    map.addLayer({ id: 'site', type: 'fill', source: 'shapes', minzoom: 13, filter: ['==', ['get', 'role'], 'site'],
      paint: { 'fill-color': colorExpr, 'fill-opacity': ['match', ['coalesce', ['feature-state', 'st'], 3], 3, 0.04, 2, 0.08, 0.18] } });
    map.addLayer({ id: 'site-line', type: 'line', source: 'shapes', minzoom: 13, filter: ['==', ['get', 'role'], 'site'],
      paint: { 'line-color': sel(COLORS.sel, colorExpr), 'line-width': sel(3, 1), 'line-opacity': ['match', ['coalesce', ['feature-state', 'st'], 3], 3, 0.25, 0.8] } });
    map.addLayer({ id: 'bld', type: 'fill-extrusion', source: 'shapes', minzoom: 13, filter: ['==', ['get', 'role'], 'bld'],
      paint: { 'fill-extrusion-color': colorExpr, 'fill-extrusion-height': ['get', 'h'],
        'fill-extrusion-opacity': 0.85 } });
    map.addLayer({ id: 'pts', type: 'circle', source: 'pts', maxzoom: 15,
      paint: { 'circle-color': colorExpr, 'circle-stroke-color': sel('#fff', '#0b1020'), 'circle-stroke-width': sel(3, 0.6),
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 9, ['match', ['coalesce', ['feature-state', 'st'], 3], 0, 4, 1, 3.5, 2.5], 14, 8],
        'circle-opacity': ['interpolate', ['linear'], ['zoom'], 13.5, ['match', ['coalesce', ['feature-state', 'st'], 3], 3, 0.35, 1], 15, 0],
        'circle-stroke-opacity': ['interpolate', ['linear'], ['zoom'], 13.5, 1, 15, 0] } });
    map.addLayer({ id: 'labels', type: 'symbol', source: 'pts', minzoom: 14.5,
      filter: ['==', ['get', 'show'], 1],
      layout: { 'text-field': ['get', 'name'], 'text-size': 12, 'text-offset': [0, 1.2], 'text-font': ['Open Sans Semibold'], 'text-optional': true },
      paint: { 'text-color': '#fff', 'text-halo-color': '#0b1020', 'text-halo-width': 1.5 } });
    for (const id of ['pts', 'bld', 'site']) {
      map.on('click', id, (e) => onPick?.(e.features[0].properties.sid));
      map.on('mouseenter', id, () => (map.getCanvas().style.cursor = 'pointer'));
      map.on('mouseleave', id, () => (map.getCanvas().style.cursor = ''));
    }
    ready();
  });

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, className: 'hover-pop' });
  map.on('mousemove', 'pts', (e) => popup.setLngLat(e.lngLat).setText(e.features[0].properties.name).addTo(map));
  map.on('mouseleave', 'pts', () => popup.remove());

  return {
    map,
    loaded,
    async setData(societies, shapes) {
      await loaded;
      data.pts = { type: 'FeatureCollection', features: societies.map((s) => ({ type: 'Feature', properties: { sid: s.id, name: s.name, show: 1 }, geometry: { type: 'Point', coordinates: [s.lng, s.lat] } })) };
      map.getSource('pts').setData(data.pts);
      map.getSource('shapes').setData(shapes || { type: 'FeatureCollection', features: [] });
    },
    async setStates(states) {
      await loaded;
      for (const [sid, st] of states) {
        map.setFeatureState({ source: 'pts', id: sid }, { st: STATE_NUM[st] });
        map.setFeatureState({ source: 'shapes', id: sid }, { st: STATE_NUM[st] });
      }
    },
    select(sid) {
      for (const src of ['pts', 'shapes']) {
        if (selected) map.setFeatureState({ source: src, id: selected }, { sel: false });
        if (sid) map.setFeatureState({ source: src, id: sid }, { sel: true });
      }
      selected = sid;
    },
    flyTo(s) { map.flyTo({ center: [s.lng, s.lat], zoom: Math.max(map.getZoom(), 15.5), pitch: 55, speed: 1.4 }); },
    setBasemap(k) {
      for (const b of Object.keys(BASEMAPS)) map.setLayoutProperty(`bm-${b}`, 'visibility', b === k ? 'visible' : 'none');
    },
    jump(center, zoom) { map.jumpTo({ center, zoom, pitch: 45 }); },
  };
}
