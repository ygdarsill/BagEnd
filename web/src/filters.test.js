import { describe, expect, it } from 'vitest';
import { DEFAULTS, buyPrice, fromQuery, inr, judge, parseMoney, parseSize, toQuery } from './filters.js';

const c = (over) => ({ ...structuredClone(DEFAULTS), ...over });
const soc = (over = {}) => ({
  name: 'Test Habitat', kind: 'apartment', status: 'Ready To Move', amenities: ['Swimming Pool', 'Reserved Parking'],
  prices: { 2: { buy: { median: 9e6 }, rent_est: { value: 30000, how: 'yield' } }, 3: { list: { min: 1.5e7 } } },
  units: [{ bhk: 3, sqft: 1600, bedrooms: [], complete: false, how: 'portal' }],
  nearby: { metro: { m: 800 }, park: { m: 200 } }, ...over,
});

describe('sizes and money', () => {
  it('parses room sizes in feet-inches, decimals and millimetres', () => {
    expect(parseSize("11'3x12'3")).toEqual([11.25, 12.25]);
    expect(parseSize("12' 3\" x 11' 3\"")).toEqual([11.25, 12.25]);
    expect(parseSize('11.5 x 14')).toEqual([11.5, 14]);
    expect(parseSize('3350x3750')[0]).toBeCloseTo(10.99, 2);
    expect(parseSize('nonsense')).toBeNull();
  });
  it('reads and prints Indian amounts', () => {
    expect(parseMoney('85L')).toBe(8500000);
    expect(parseMoney('1.2 cr')).toBe(12000000);
    expect(parseMoney('80k')).toBe(80000);
    expect(inr(8500000)).toBe('₹85 L');
    expect(inr(12000000)).toBe('₹1.2 Cr');
    expect(inr(45000)).toBe('₹45k');
  });
});

describe('judge', () => {
  it('matches without filters', () => expect(judge(soc(), c()).state).toBe('match'));
  it('filters by BHK, budget and amenity', () => {
    expect(judge(soc(), c({ bhk: [4] })).state).toBe('no');
    expect(judge(soc(), c({ bhk: [2], maxBuy: 1e7 })).state).toBe('match');
    expect(judge(soc(), c({ bhk: [3], maxBuy: 1e7 })).state).toBe('no');
    expect(judge(soc(), c({ amenities: ['pool'] })).state).toBe('match');
    expect(judge(soc(), c({ amenities: ['park'] })).state).toBe('no'); // "Reserved Parking" is not a park
  });
  it('uses labelled estimates for rent and skips unpriced unless asked', () => {
    expect(judge(soc(), c({ mode: 'rent', bhk: [2], maxRent: 35000 })).state).toBe('match');
    expect(judge(soc(), c({ mode: 'rent', bhk: [3], maxRent: 35000 })).state).toBe('no');
    expect(judge(soc(), c({ mode: 'rent', bhk: [3], maxRent: 35000, includeUnpriced: true })).state).toBe('match');
  });
  it('room sizes: match, likely, unknown, no', () => {
    const need = c({ bhk: [3], bed: [11.25, 12.25] });
    expect(judge(soc(), need).state).toBe('unknown');
    const read = (beds, complete) => soc({ units: [{ bhk: 3, sqft: 1600, bedrooms: beds, complete, how: 'hand' }] });
    expect(judge(read([[11.58, 16], [12, 14], [12, 13]], true), need).state).toBe('match');
    expect(judge(read([[11.58, 16]], false), need).state).toBe('likely');
    expect(judge(read([[10, 14], [12, 14], [12, 13]], true), need).state).toBe('no');
  });
  it('distance and status filters', () => {
    expect(judge(soc(), c({ maxMetroM: 500 })).state).toBe('no');
    expect(judge(soc(), c({ maxMetroM: 1000, status: 'ready' })).state).toBe('match');
    expect(judge(soc({ nearby: undefined }), c({ maxParkM: 500 })).state).toBe('no');
  });
  it('prefers listings over developer price over estimate', () => {
    expect(buyPrice({ buy: { median: 1 }, list: { min: 2 } }).v).toBe(1);
    expect(buyPrice({ buy: { median: 1 }, flags: { buy: 'x' }, list: { min: 2 } }).v).toBe(2);
    expect(buyPrice({ buy_est: { value: 3, how: '' } }).est).toBe(true);
  });
});

describe('url state', () => {
  it('round-trips filters', () => {
    const f = c({ bhk: [2, 3], maxBuy: 9e6, bed: [11.25, 12.25], amenities: ['pool'], mode: 'buy' });
    const back = fromQuery(toQuery(f));
    expect(back.bhk).toEqual([2, 3]);
    expect(back.maxBuy).toBe(9e6);
    expect(back.bed[0]).toBeCloseTo(11.25, 3);
    expect(back.amenities).toEqual(['pool']);
    expect(back.kinds).toEqual(DEFAULTS.kinds);
  });
});
