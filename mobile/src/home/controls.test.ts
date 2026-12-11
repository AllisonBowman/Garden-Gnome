import { controlA11yLabel, controlRows } from './controls';
import { Property, Vitals } from '../types/site';

const base: Vitals = {
  generated_at: '2026-12-11T12:00:00Z', headline: '', property: null, forecast: null,
  cards: [], this_week: [], season_ahead: [], spaces: [], notes: [],
};
const property = { id: 1 } as Property;
const forecast = { provider_name: 'the National Weather Service' } as Vitals['forecast'];

test('nothing to report on while Home loads or has failed', () => {
  expect(controlRows({ form: 'loading', vitals: undefined, alertsOn: false })).toEqual([]);
  expect(controlRows({ form: 'failed', vitals: undefined, alertsOn: false })).toEqual([]);
});

test('with land: forecast source, land readings and alerts, in that order', () => {
  const rows = controlRows({
    form: 'land', vitals: { ...base, property, forecast }, alertsOn: true,
  });
  expect(rows.map((r) => r.key)).toEqual(['forecast', 'land', 'alerts']);
  expect(rows[0].line).toBe('From the National Weather Service.');
  expect(rows.map((r) => r.stateWord)).toEqual(['On', 'On', 'On']);
});

test('apartment form: land is optional and never pushed; alerts say why they are off', () => {
  const rows = controlRows({
    form: 'no_land', vitals: { ...base, can_add_land: true }, alertsOn: false,
  });
  const land = rows.find((r) => r.key === 'land')!;
  expect(land.state).toBe('optional');
  expect(land.stateWord).toBe('Optional');
  expect(land.target).toBe('PropertySetup');
  expect(land.line).toMatch(/Pots and windowsills need nothing more/);
  const alerts = rows.find((r) => r.key === 'alerts')!;
  expect(alerts.stateWord).toBe('Off');
  expect(alerts.line).toMatch(/need your land added/);
});

test('no land row when the server cannot add land, or in the feature-off form', () => {
  const none = controlRows({ form: 'no_land', vitals: { ...base, can_add_land: false }, alertsOn: false });
  expect(none.some((r) => r.key === 'land')).toBe(false);
  const off = controlRows({ form: 'feature_off', vitals: null, alertsOn: false });
  expect(off.some((r) => r.key === 'land')).toBe(false);
});

test('no forecast says what would give one, and leads to Spaces', () => {
  const f = controlRows({ form: 'no_land', vitals: base, alertsOn: false })[0];
  expect(f.state).toBe('off');
  expect(f.target).toBe('Spaces');
});

test('alerts row waits until the switch has been read', () => {
  const rows = controlRows({ form: 'land', vitals: { ...base, property, forecast }, alertsOn: null });
  expect(rows.some((r) => r.key === 'alerts')).toBe(false);
});

test('every row has a state word, and the spoken label starts with the name and the state', () => {
  const rows = controlRows({ form: 'land', vitals: { ...base, property, forecast }, alertsOn: false });
  for (const r of rows) {
    expect(['On', 'Off', 'Optional']).toContain(r.stateWord);
    expect(controlA11yLabel(r).startsWith(`${r.label}. ${r.stateWord}.`)).toBe(true);
    expect(r.line).not.toMatch(/—/); // no em dashes in owner-facing text
  }
});
