import {
  climateTiles, draftFrom, fineLine, humidityTrack, missingLine, plantsNeedingAttention,
  setupPatch, setupSummary, setupWarning, stepTemp, visibleQuestions, IndoorDraft,
} from './indoorClimate';
import type { IndoorClimate } from '../api/growingAreas';
import type { GrowingArea } from '../types';

const AREA = {
  id: 1, uuid: 'u', name: 'Den', type: 'home', city: '', region: '', country: '',
  shelter: 'sheltered', temp_exposure: 'indoor', sun_exposure: 'partial_sun',
  created_at: '', plant_count: 0,
} as GrowingArea;

const blank: IndoorDraft = draftFrom(AREA);

describe('the setup sheet', () => {
  it('starts with nothing answered and nothing guessed', () => {
    expect(blank).toEqual({
      setting: null, use: null, heat: null, day: null, night: null,
      humidifier: null, humidifierPct: null, window: null,
    });
    expect(visibleQuestions(blank)).toEqual({
      use: false, heat: false, temps: false, humidifier: false, humidifierPct: false, window: false,
    });
  });

  it('asks about a humidifier only for a lived-in room, and its setting only when there is one', () => {
    const lived = { ...blank, setting: 'living_space' as const };
    expect(visibleQuestions(lived).humidifier).toBe(true);
    expect(visibleQuestions(lived).humidifierPct).toBe(false);
    expect(visibleQuestions({ ...lived, humidifier: true }).humidifierPct).toBe(true);
    expect(visibleQuestions({ ...blank, setting: 'cool_room' }).humidifier).toBe(false);
  });

  it('does not ask storage about heat or windows', () => {
    const q = visibleQuestions({ ...blank, setting: 'dormant_storage' });
    expect(q.heat).toBe(false);
    expect(q.window).toBe(false);
  });

  it('clears answers that no longer apply when saved', () => {
    const patch = setupPatch({
      ...blank, setting: 'dormant_storage', use: 'winter_only', heat: 'forced_air',
      day: 48, night: 42, humidifier: true, humidifierPct: 45, window: 'south',
    });
    expect(patch).toEqual({
      indoor_setting: 'dormant_storage', indoor_use: 'winter_only', heat_source: 'unheated',
      day_temp_f: 48, night_temp_f: 42, humidifier: null, humidifier_target_pct: null,
      window_facing: null,
    });
  });

  it('keeps the stepper inside what the server accepts', () => {
    expect(stepTemp(null, 1, 68)).toBe(69);
    expect(stepTemp(95, 1, 68)).toBe(95);
    expect(stepTemp(28, -1, 68)).toBe(28);
  });

  it('warns without blocking', () => {
    expect(setupWarning({ ...blank, day: 60, night: 65 })).toMatch(/warmer than day/);
    expect(setupWarning({ ...blank, setting: 'living_space', day: 60, night: 45 })).toMatch(/50°F/);
    expect(setupWarning({ ...blank, day: 68, night: 62 })).toBeNull();
  });

  it('says the setup in one line', () => {
    expect(setupSummary(AREA)).toBeNull();
    expect(setupSummary({
      ...AREA, indoor_setting: 'living_space', indoor_use: 'winter_only',
      heat_source: 'forced_air', humidifier: true, window_facing: 'south',
    })).toBe('Living space · winter guests · forced air · humidifier · south window');
  });
});

const READ: IndoorClimate = {
  applies: true, configured: true, missing: [],
  temperature: { day_f: 68, night_f: 62 },
  humidity: {
    available: true, basis: 'dwelling_model', band: 'dryish', line: '', sources: [],
    day: { low: 24, mid: 31, high: 39 }, night: { low: 29, mid: 37, high: 46 },
  },
  plants: [
    { plant_id: 1, name: 'Fern', species: 'Maidenhair', notes: [
      { axis: 'humidity', verdict: 'misfits', sentence: 'dry', authorities: [], borrowed: false },
      { axis: 'night', verdict: 'fits', sentence: 'ok', authorities: [], borrowed: false },
    ] },
    { plant_id: 2, name: 'Jade', species: 'Jade', notes: [
      { axis: 'humidity', verdict: 'fits', sentence: 'ok', authorities: [], borrowed: false },
    ] },
    { plant_id: 3, name: 'Cyclamen', species: 'Cyclamen', notes: [
      { axis: 'rest', verdict: 'note', sentence: 'cool rest', authorities: [], borrowed: false },
    ] },
  ],
};

describe('the card', () => {
  it('shows three numbers, the humidity marked as an estimate with its range', () => {
    expect(climateTiles(READ)).toEqual([
      { key: 'day', value: '68°', label: 'Day' },
      { key: 'night', value: '62°', label: 'Night' },
      { key: 'humidity', value: '~31%', label: 'Humidity (est.)', sub: '24–39%' },
    ]);
  });

  it('shows a dash, never a zero, for what nobody said', () => {
    const tiles = climateTiles({ applies: true, temperature: { day_f: null, night_f: null },
      humidity: { available: false, basis: null, band: null, line: '', sources: [] } });
    expect(tiles.map((t) => t.value)).toEqual(['—', '—', '—']);
  });

  it('calls a humidifier’s number set, not estimated', () => {
    const t = climateTiles({ ...READ, humidity: { ...READ.humidity!, basis: 'humidifier',
      day: { low: 45, mid: 45, high: 45 } } });
    expect(t[2]).toEqual({ key: 'humidity', value: '45%', label: 'Humidity (set)', sub: undefined });
  });

  it('lists only plants with something to address, and counts the rest', () => {
    const p = plantsNeedingAttention(READ);
    expect(p.needing.map((r) => r.name)).toEqual(['Fern']);
    expect(p.needing[0].notes).toHaveLength(1);
    expect(p.fine).toBe(1);
    expect(p.rests).toEqual([{ name: 'Cyclamen', sentence: 'cool rest' }]);
    expect(fineLine(1)).toMatch(/^1 plant here/);
    expect(fineLine(0)).toBeNull();
  });

  it('places the estimate on the track', () => {
    expect(humidityTrack({ low: 24, mid: 31, high: 39 })).toEqual(
      { low: 0.24, mid: 0.31, high: 0.39, bandStart: 0.4, bandEnd: 0.6 });
  });

  it('asks for what is missing', () => {
    expect(missingLine(['indoor_setting', 'day_temp_f'])).toMatch(/what kind of space/);
    expect(missingLine(['day_temp_f'])).toMatch(/how warm/);
  });
});
