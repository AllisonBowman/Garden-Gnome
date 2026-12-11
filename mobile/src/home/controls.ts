import { Vitals } from '../types/site';
import { HomeForm } from './form';

// Home's "What this report uses" strip: what is switched on, where each part
// of the report comes from, and one tap to change it. Pure, so the wording and
// the rules can be pinned by tests. DRAFT (branch claude/vitals-home): never
// run on a device.
//
// Rules
// - Say what is on or off in plain words. No setting is described by a
//   colour alone (the screen adds a word, "On" or "Off", to every row).
// - Never push the apartment grower toward land: with no land the land row
//   says "Optional", and it shows only when the server can add land.
// - Alerts are off until the person turns them on (PLAN.md section 7), so
//   "Off" is the normal state and is not styled as a problem.

export type ControlKey = 'forecast' | 'land' | 'alerts';
export type ControlState = 'on' | 'off' | 'optional';
/** Where a row leads. All four screens take no required parameters. */
export type ControlTarget = 'Settings' | 'PropertySetup' | 'Land' | 'Spaces';

export interface ControlRow {
  key: ControlKey;
  label: string;
  /** The word shown beside the label: "On", "Off" or "Optional". */
  stateWord: string;
  state: ControlState;
  /** One plain line: what it is and where it comes from. */
  line: string;
  target: ControlTarget;
}

export interface ControlsInput {
  form: HomeForm;
  vitals: Vitals | null | undefined;
  /** The "Frost and weather alerts" switch; null until it has been read. */
  alertsOn: boolean | null;
}

const STATE_WORD: Record<ControlState, string> = { on: 'On', off: 'Off', optional: 'Optional' };

function row(
  key: ControlKey, label: string, state: ControlState, line: string, target: ControlTarget,
): ControlRow {
  return { key, label, state, stateWord: STATE_WORD[state], line, target };
}

/** The rows, in the order shown. Empty while Home has nothing to report on. */
export function controlRows({ form, vitals, alertsOn }: ControlsInput): ControlRow[] {
  if (form === 'loading' || form === 'failed') return [];
  const rows: ControlRow[] = [];
  const hasLand = form === 'land';

  const provider = vitals?.forecast?.provider_name?.trim();
  if (provider) {
    rows.push(row('forecast', 'Forecast', 'on', `From ${provider}.`, 'Settings'));
  } else {
    rows.push(row('forecast', 'Forecast', 'off',
      'Needs a growing space with a location, or your land.', 'Spaces'));
  }

  if (hasLand) {
    rows.push(row('land', 'Land readings', 'on',
      'Sun, soil and water are estimated from public maps. Each says how sure it is.', 'Land'));
  } else if (form === 'no_land' && vitals?.can_add_land === true) {
    rows.push(row('land', 'Land readings', 'optional',
      'Only for a yard or garden beds. Pots and windowsills need nothing more.', 'PropertySetup'));
  }

  if (alertsOn !== null) {
    rows.push(row('alerts', 'Frost and weather alerts', alertsOn ? 'on' : 'off',
      alertsOn
        ? 'A note before a frost or freeze night. Planned on your phone.'
        : hasLand ? 'Off until you turn them on.' : 'Off. They need your land added.',
      'Settings'));
  }
  return rows;
}

/** Spoken label for a row: the state first, then what it is. */
export function controlA11yLabel(r: ControlRow): string {
  return `${r.label}. ${r.stateWord}. ${r.line} Opens ${r.target === 'Settings' ? 'settings' : 'it'}.`;
}
