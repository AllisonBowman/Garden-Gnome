// Indoor climate: the words, choices and small derivations behind the
// "Indoor climate" card and its setup sheet. Pure, so the rules that keep
// the feature from being clumsy are tested rather than eyeballed:
//
//  - One card, led by one sentence (the server's `headline`), then three
//    numbers at a glance. Everything else is one tap away, never stacked.
//  - Only what needs attention is listed per plant; the plants that fit
//    are counted, not listed.
//  - The setup asks only what applies: heat and a humidifier only for a
//    lived-in room, the humidifier's setting only when there is one.
//  - Numbers come from presets or a stepper, not a keyboard, and the
//    sheet never fills one in for the owner: a preset is a tap they make.
//  - Every humidity number is called an estimate and shown with its range.

import {
  GrowingArea, HeatSource, IndoorSetting, IndoorUse, WindowFacing,
} from '../types';
import type { GrowingAreaIndoor, IndoorClimate, IndoorPlantNote, HumidityRange } from '../api/growingAreas';

export const SETTING_OPTIONS: { value: IndoorSetting; label: string; hint: string }[] = [
  { value: 'living_space', label: 'Living space', hint: 'Heated rooms you live in.' },
  { value: 'cool_room', label: 'Cool room', hint: 'Sunroom, enclosed porch, a cold spare room.' },
  { value: 'dormant_storage', label: 'Dormant storage', hint: 'Garage or cellar: dark, cool, above freezing.' },
];

export const USE_OPTIONS: { value: IndoorUse; label: string; hint: string }[] = [
  { value: 'year_round', label: 'All year', hint: 'Plants that live here all the time.' },
  { value: 'winter_only', label: 'Winter guests', hint: 'Outdoor plants that come in for winter.' },
];

export const HEAT_LABEL: Record<HeatSource, string> = {
  forced_air: 'Forced air',
  radiator: 'Radiators',
  baseboard: 'Baseboard',
  radiant_floor: 'Heated floor',
  heat_pump: 'Heat pump',
  wood_stove: 'Wood stove',
  space_heater: 'Space heater',
  unheated: 'Unheated',
};
export const HEAT_OPTIONS = Object.keys(HEAT_LABEL) as HeatSource[];

export const WINDOW_LABEL: Record<WindowFacing, string> = {
  south: 'South', west: 'West', east: 'East', north: 'North', none: 'No window',
};
export const WINDOW_OPTIONS: WindowFacing[] = ['south', 'west', 'east', 'north', 'none'];

export const SETTING_LABEL: Record<IndoorSetting, string> = {
  living_space: 'Living space', cool_room: 'Cool room', dormant_storage: 'Dormant storage',
};

/** One-tap thermostat answers for each setting. A tap the owner makes, so
 *  the numbers are theirs; nothing is pre-selected. */
export const TEMP_PRESETS: Record<IndoorSetting, { label: string; day: number; night: number }[]> = {
  living_space: [
    { label: 'Steady 70°', day: 70, night: 70 },
    { label: '68° · 62° at night', day: 68, night: 62 },
    { label: 'Cool house 65° · 58°', day: 65, night: 58 },
  ],
  cool_room: [
    { label: '60° · 50° at night', day: 60, night: 50 },
    { label: '55° · 45° at night', day: 55, night: 45 },
  ],
  dormant_storage: [
    { label: '50° · 45°', day: 50, night: 45 },
    { label: '45° · 40°', day: 45, night: 40 },
  ],
};

/** The server accepts 28–95 °F; the stepper keeps inside it. */
export const TEMP_MIN = 28;
export const TEMP_MAX = 95;
export const HUMIDIFIER_PRESETS = [35, 40, 45, 50];

export function stepTemp(value: number | null, delta: number, fallback: number): number {
  const base = value ?? fallback;
  return Math.max(TEMP_MIN, Math.min(TEMP_MAX, base + delta));
}

export interface IndoorDraft {
  setting: IndoorSetting | null;
  use: IndoorUse | null;
  heat: HeatSource | null;
  day: number | null;
  night: number | null;
  humidifier: boolean | null;
  humidifierPct: number | null;
  window: WindowFacing | null;
}

export function draftFrom(area: GrowingArea): IndoorDraft {
  return {
    setting: area.indoor_setting ?? null,
    use: area.indoor_use ?? null,
    heat: area.heat_source ?? null,
    day: area.day_temp_f ?? null,
    night: area.night_temp_f ?? null,
    humidifier: area.humidifier ?? null,
    humidifierPct: area.humidifier_target_pct ?? null,
    window: area.window_facing ?? null,
  };
}

/** Which questions the sheet shows for this draft. */
export function visibleQuestions(d: IndoorDraft) {
  const lived = d.setting === 'living_space';
  return {
    use: d.setting !== null,
    heat: d.setting !== null && d.setting !== 'dormant_storage',
    temps: d.setting !== null,
    humidifier: lived,
    humidifierPct: lived && d.humidifier === true,
    window: d.setting !== null && d.setting !== 'dormant_storage',
  };
}

/** The patch to save. Questions that do not apply are cleared, so a room
 *  switched to storage does not keep a humidifier it no longer has. */
export function setupPatch(d: IndoorDraft): GrowingAreaIndoor {
  const q = visibleQuestions(d);
  return {
    indoor_setting: d.setting,
    indoor_use: q.use ? d.use : null,
    heat_source: q.heat ? d.heat : d.setting === 'dormant_storage' ? 'unheated' : null,
    day_temp_f: q.temps ? d.day : null,
    night_temp_f: q.temps ? d.night : null,
    humidifier: q.humidifier ? d.humidifier : null,
    humidifier_target_pct: q.humidifierPct ? d.humidifierPct : null,
    window_facing: q.window ? d.window : null,
  };
}

/** A gentle check before saving, or null. Never blocks the save. */
export function setupWarning(d: IndoorDraft): string | null {
  if (d.day != null && d.night != null && d.night > d.day) {
    return 'Night is set warmer than day. That’s fine if it’s true.';
  }
  if (d.setting === 'living_space' && d.night != null && d.night < 50) {
    return 'Below 50°F most houseplants start to suffer.';
  }
  return null;
}

/** "Living space · forced air · south window" — the setup in one line. */
export function setupSummary(area: GrowingArea): string | null {
  if (!area.indoor_setting) return null;
  const parts: string[] = [SETTING_LABEL[area.indoor_setting]];
  if (area.indoor_use === 'winter_only') parts.push('winter guests');
  if (area.heat_source && area.indoor_setting !== 'dormant_storage') {
    parts.push(HEAT_LABEL[area.heat_source].toLowerCase());
  }
  if (area.humidifier) parts.push('humidifier');
  if (area.window_facing) {
    parts.push(area.window_facing === 'none' ? 'no window' : `${area.window_facing} window`);
  }
  return parts.join(' · ');
}

export interface ClimateTile { key: 'day' | 'night' | 'humidity'; value: string; label: string; sub?: string }

/** The three numbers at a glance. A number nobody gave is a dash, not 0. */
export function climateTiles(c: IndoorClimate): ClimateTile[] {
  const t = c.temperature;
  const h = c.humidity;
  const deg = (n: number | null | undefined) => (n == null ? '—' : `${n}°`);
  const tiles: ClimateTile[] = [
    { key: 'day', value: deg(t?.day_f), label: 'Day' },
    { key: 'night', value: deg(t?.night_f), label: 'Night' },
  ];
  if (h?.available && h.day) {
    const exact = h.basis === 'humidifier';
    tiles.push({
      key: 'humidity',
      value: `${exact ? '' : '~'}${h.day.mid}%`,
      label: exact ? 'Humidity (set)' : 'Humidity (est.)',
      sub: exact || h.day.low === h.day.high ? undefined : `${h.day.low}–${h.day.high}%`,
    });
  } else {
    tiles.push({ key: 'humidity', value: '—', label: 'Humidity' });
  }
  return tiles;
}

/** Where the estimate sits on a 0–100% track, with the 40–60% band most
 *  houseplants prefer (Illinois: 40–50; ASHRAE via Penn State: 30–60). */
export function humidityTrack(r: HumidityRange) {
  const f = (n: number) => Math.max(0, Math.min(1, n / 100));
  return { low: f(r.low), mid: f(r.mid), high: f(r.high), bandStart: 0.4, bandEnd: 0.6 };
}

const ATTENTION: IndoorPlantNote['verdict'][] = ['misfits'];

/** Plants with something to address, each with only those notes; the rest
 *  are counted. A list of every plant that is fine is noise. */
export function plantsNeedingAttention(c: IndoorClimate) {
  const rows = c.plants ?? [];
  const needing = rows
    .map((r) => ({ ...r, notes: r.notes.filter((n) => ATTENTION.includes(n.verdict)) }))
    .filter((r) => r.notes.length > 0);
  const rests = rows.flatMap((r) => r.notes.filter((n) => n.axis === 'rest')
    .map((n) => ({ name: r.name, sentence: n.sentence })));
  const fine = rows.filter((r) => !r.notes.some((n) => n.verdict === 'misfits')
    && r.notes.some((n) => n.verdict === 'fits')).length;
  return { needing, fine, rests };
}

export function fineLine(n: number): string | null {
  if (n === 0) return null;
  return n === 1 ? '1 plant here is kept as it’s recorded as wanting.'
    : `${n} plants here are kept as they’re recorded as wanting.`;
}

/** What the unanswered card asks, in words. */
export function missingLine(missing: string[]): string {
  if (missing.includes('indoor_setting')) {
    return 'Say what kind of space this is and how warm it’s kept, and PlantAdvocate '
      + 'will estimate its winter humidity and check its plants against it.';
  }
  return 'Say how warm this space is kept, day and night, to see its estimate.';
}

export function daylightLine(c: IndoorClimate): string | null {
  const l = c.light;
  if (!l || l.winter_hours == null || l.summer_hours == null) return null;
  return `About ${l.winter_hours} hours of daylight at midwinter here, against ${l.summer_hours} in June.`;
}
