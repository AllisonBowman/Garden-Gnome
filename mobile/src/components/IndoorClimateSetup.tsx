// IndoorClimateSetup: the sheet that says how an indoor space is kept.
//
// One screen, questions appearing only as they apply (visibleQuestions):
// what kind of space, then who lives there, how it's heated, how warm it's
// kept (a preset or a stepper, never a keyboard), a humidifier for a
// lived-in room, and the main window. Nothing is pre-selected.

import React, { useEffect, useMemo, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Button, Chip, IconButton, Modal, Portal, SegmentedButtons, Text } from 'react-native-paper';
import type { GrowingArea } from '../types';
import type { GrowingAreaIndoor } from '../api/growingAreas';
import {
  HEAT_LABEL, HEAT_OPTIONS, HUMIDIFIER_PRESETS, IndoorDraft, SETTING_OPTIONS, TEMP_PRESETS,
  USE_OPTIONS, WINDOW_LABEL, WINDOW_OPTIONS, draftFrom, setupPatch, setupWarning, stepTemp,
  visibleQuestions,
} from '../growingAreas/indoorClimate';
import { useAppTheme } from '../theme/ThemeProvider';
import { Fonts, Palette } from '../theme/tokens';
import Eyebrow from './Eyebrow';

interface Props {
  visible: boolean;
  area: GrowingArea;
  saving: boolean;
  onDismiss: () => void;
  onSave: (patch: GrowingAreaIndoor) => void;
}

function Stepper({ label, value, fallback, onChange, s }: {
  label: string; value: number | null; fallback: number;
  onChange: (n: number) => void; s: ReturnType<typeof makeStyles>;
}) {
  return (
    <View style={s.stepper}>
      <Text style={s.stepLabel}>{label}</Text>
      <IconButton icon="minus" size={18} accessibilityLabel={`${label} cooler`}
        onPress={() => onChange(stepTemp(value, -1, fallback))} />
      <Text style={s.stepValue} accessibilityLiveRegion="polite">{value == null ? '—' : `${value}°F`}</Text>
      <IconButton icon="plus" size={18} accessibilityLabel={`${label} warmer`}
        onPress={() => onChange(stepTemp(value, 1, fallback))} />
    </View>
  );
}

export default function IndoorClimateSetup({ visible, area, saving, onDismiss, onSave }: Props) {
  const { palette, fonts } = useAppTheme();
  const s = useMemo(() => makeStyles(palette, fonts), [palette, fonts]);
  const [d, setD] = useState<IndoorDraft>(() => draftFrom(area));
  useEffect(() => { if (visible) setD(draftFrom(area)); }, [visible, area]);
  const q = visibleQuestions(d);
  const warning = setupWarning(d);
  const set = (patch: Partial<IndoorDraft>) => setD((prev) => ({ ...prev, ...patch }));

  const chip = (selected: boolean, label: string, onPress: () => void, key: string) => (
    <Chip key={key} compact selected={selected} showSelectedCheck={false} onPress={onPress}
      style={[s.chip, selected && s.chipOn]} textStyle={selected ? s.chipOnText : undefined}
      accessibilityState={{ selected }}>
      {label}
    </Chip>
  );

  return (
    <Portal>
      <Modal visible={visible} onDismiss={onDismiss} contentContainerStyle={s.modal}>
        <Text variant="titleLarge" style={s.title}>How is this space kept?</Text>
        <ScrollView style={s.scroll}>
          <Eyebrow style={s.label}>What kind of space</Eyebrow>
          <View style={s.wrap}>
            {SETTING_OPTIONS.map((o) => chip(d.setting === o.value, o.label, () => set({ setting: o.value }), o.value))}
          </View>
          {d.setting ? (
            <Text style={s.hint}>{SETTING_OPTIONS.find((o) => o.value === d.setting)?.hint}</Text>
          ) : null}

          {q.use ? (
            <>
              <Eyebrow style={s.label}>Who lives here</Eyebrow>
              <SegmentedButtons
                value={d.use ?? ''}
                onValueChange={(v) => set({ use: v as IndoorDraft['use'] })}
                buttons={USE_OPTIONS.map((o) => ({ value: o.value, label: o.label, style: d.use === o.value ? s.segOn : undefined }))}
              />
            </>
          ) : null}

          {q.heat ? (
            <>
              <Eyebrow style={s.label}>How it’s heated</Eyebrow>
              <View style={s.wrap}>
                {HEAT_OPTIONS.map((h) => chip(d.heat === h, HEAT_LABEL[h], () => set({ heat: h }), h))}
              </View>
            </>
          ) : null}

          {q.temps && d.setting ? (
            <>
              <Eyebrow style={s.label}>How warm it’s kept</Eyebrow>
              <View style={s.wrap}>
                {TEMP_PRESETS[d.setting].map((p) => chip(
                  d.day === p.day && d.night === p.night, p.label,
                  () => set({ day: p.day, night: p.night }), p.label))}
              </View>
              <Stepper label="Day" value={d.day} fallback={TEMP_PRESETS[d.setting][0].day}
                onChange={(n) => set({ day: n })} s={s} />
              <Stepper label="Night" value={d.night} fallback={TEMP_PRESETS[d.setting][0].night}
                onChange={(n) => set({ night: n })} s={s} />
              {warning ? <Text style={s.warn}>{warning}</Text> : null}
            </>
          ) : null}

          {q.humidifier ? (
            <>
              <Eyebrow style={s.label}>A humidifier in this room</Eyebrow>
              <SegmentedButtons
                value={d.humidifier == null ? '' : d.humidifier ? 'yes' : 'no'}
                onValueChange={(v) => set({ humidifier: v === 'yes' })}
                buttons={[
                  { value: 'yes', label: 'Yes', style: d.humidifier === true ? s.segOn : undefined },
                  { value: 'no', label: 'No', style: d.humidifier === false ? s.segOn : undefined },
                ]}
              />
              {q.humidifierPct ? (
                <View style={[s.wrap, { marginTop: 8 }]}>
                  {HUMIDIFIER_PRESETS.map((pct) => chip(d.humidifierPct === pct, `Set to ${pct}%`,
                    () => set({ humidifierPct: pct }), String(pct)))}
                  {chip(d.humidifierPct == null, 'No setting', () => set({ humidifierPct: null }), 'none')}
                </View>
              ) : null}
            </>
          ) : null}

          {q.window ? (
            <>
              <Eyebrow style={s.label}>The main window faces</Eyebrow>
              <View style={s.wrap}>
                {WINDOW_OPTIONS.map((w) => chip(d.window === w, WINDOW_LABEL[w], () => set({ window: w }), w))}
              </View>
            </>
          ) : null}

          <Text style={s.hint}>
            Skip anything you’re not sure of. A blank stays blank: nothing is estimated from a guess.
          </Text>
        </ScrollView>
        <View style={s.actions}>
          <Button onPress={onDismiss}>Cancel</Button>
          <Button mode="contained" loading={saving} disabled={!d.setting || saving}
            onPress={() => onSave(setupPatch(d))}>
            Save
          </Button>
        </View>
      </Modal>
    </Portal>
  );
}

const makeStyles = (p: Palette, f: Fonts) => StyleSheet.create({
  modal: { backgroundColor: p.card, margin: 16, borderRadius: 16, padding: 18, maxHeight: '88%' },
  title: { color: p.ink, fontFamily: f.display, marginBottom: 8 },
  scroll: { flexGrow: 0 },
  label: { marginTop: 16, marginBottom: 6 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { backgroundColor: p.card2, borderColor: p.line, borderWidth: StyleSheet.hairlineWidth },
  chipOn: { backgroundColor: p.btn },
  chipOnText: { color: p.btnInk },
  segOn: { backgroundColor: p.accSoft },
  hint: { color: p.sub, fontSize: 12.5, lineHeight: 18, marginTop: 8 },
  warn: { color: p.warn, fontSize: 12.5, marginTop: 4 },
  stepper: { flexDirection: 'row', alignItems: 'center', marginTop: 4 },
  stepLabel: { color: p.ink, width: 56 },
  stepValue: { color: p.ink, fontFamily: f.numeric, fontSize: 18, minWidth: 60, textAlign: 'center' },
  actions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8, marginTop: 12 },
});
