// IndoorClimateCard: how an indoor space is likely to feel to its plants,
// from GET /growing-areas/:id/indoor-climate.
//
// Layout, top to bottom, and why (growingAreas/indoorClimate.ts has the rules):
//   1. One sentence: the server's headline, the most consequential thing.
//   2. Three tiles: day, night, humidity — the numbers at a glance.
//   3. The humidity track: where the estimate sits against the 40–60% band.
//   4. Plants with something to address (only those), then a count of the rest.
//   5. Winter guests or storage, when the space is one.
//   6. "More about this space": heat, window, winter care and sources,
//      folded away so the card stays short.
// The setup line under the title opens the setup sheet.

import React, { useMemo, useState } from 'react';
import { Linking, Pressable, StyleSheet, View } from 'react-native';
import { ActivityIndicator, Button, Card, Text } from 'react-native-paper';
import Svg, { Circle, Rect } from 'react-native-svg';
import type { IndoorClimate, SourceRef } from '../api/growingAreas';
import {
  climateTiles, daylightLine, fineLine, humidityTrack, missingLine, plantsNeedingAttention,
} from '../growingAreas/indoorClimate';
import { useAppTheme } from '../theme/ThemeProvider';
import { Fonts, Palette } from '../theme/tokens';
import { useMeasuredWidth } from './useMeasuredWidth';
import Eyebrow from './Eyebrow';

interface Props {
  climate: IndoorClimate | undefined;
  loading: boolean;
  failed: boolean;
  onRetry: () => void;
  /** "Living space · forced air · south window", or null when unanswered. */
  summary: string | null;
  onEdit: () => void;
}

function Track({ climate, palette }: { climate: IndoorClimate; palette: Palette }) {
  const { width: w, measureProps } = useMeasuredWidth();
  const day = climate.humidity?.day;
  if (!day) return null;
  const t = humidityTrack(day);
  const H = 10;
  return (
    <View
      accessible
      accessibilityLabel={`Estimated humidity about ${day.mid} percent, between ${day.low} and ${day.high}. Most houseplants prefer 40 to 60.`}
    >
      <View {...measureProps} style={{ marginTop: 10 }}>
        {w > 0 ? (
          <Svg width={w} height={H + 6}>
            <Rect x={0} y={3} width={w} height={H} rx={H / 2} fill={palette.line2} />
            <Rect x={t.bandStart * w} y={3} width={(t.bandEnd - t.bandStart) * w} height={H} fill={palette.accSoft} />
            <Rect x={t.low * w} y={3} width={Math.max(2, (t.high - t.low) * w)} height={H} rx={H / 2} fill={palette.warn} opacity={0.35} />
            <Circle cx={Math.max(H / 2, Math.min(w - H / 2, t.mid * w))} cy={3 + H / 2} r={H / 2 + 1} fill={palette.card} stroke={palette.warn} strokeWidth={2} />
          </Svg>
        ) : null}
      </View>
      <View style={styles.trackEnds}>
        <Text style={[styles.end, { color: palette.sub }]}>Dry</Text>
        <Text style={[styles.end, { color: palette.sub }]}>40–60% most houseplants</Text>
        <Text style={[styles.end, { color: palette.sub }]}>Humid</Text>
      </View>
    </View>
  );
}

function Sources({ sources, s }: { sources: SourceRef[]; s: ReturnType<typeof makeStyles> }) {
  const seen = new Set<string>();
  const unique = sources.filter((x) => (seen.has(x.url) ? false : (seen.add(x.url), true)));
  if (unique.length === 0) return null;
  return (
    <View style={{ marginTop: 6 }}>
      {unique.map((src) => (
        <Text
          key={src.url}
          style={s.source}
          accessibilityRole="link"
          onPress={() => Linking.openURL(src.url)}
        >
          {src.name}: {src.detail}
        </Text>
      ))}
    </View>
  );
}

export default function IndoorClimateCard({ climate, loading, failed, onRetry, summary, onEdit }: Props) {
  const { palette, fonts } = useAppTheme();
  const s = useMemo(() => makeStyles(palette, fonts), [palette, fonts]);
  const [more, setMore] = useState(false);

  const title = <Card.Title title="Indoor climate" titleVariant="titleMedium" titleStyle={s.cardTitle} />;
  const setupLine = (
    <Pressable onPress={onEdit} accessibilityRole="button" accessibilityHint="Opens how this space is kept">
      <Text style={s.setup}>{summary ? `${summary}  ·  Change` : 'Set up how this space is kept ›'}</Text>
    </Pressable>
  );

  if (loading) {
    return <Card style={s.card}>{title}<Card.Content><ActivityIndicator style={{ marginVertical: 16 }} /></Card.Content></Card>;
  }
  if (failed || !climate) {
    return (
      <Card style={s.card}>{title}
        <Card.Content>
          <Text style={s.quiet}>Couldn’t work out this space’s climate just now. That isn’t an all-clear.</Text>
          <Button compact onPress={onRetry} style={{ alignSelf: 'flex-start' }}>Try again</Button>
        </Card.Content>
      </Card>
    );
  }
  if (!climate.applies) return null;

  if (!climate.configured) {
    return (
      <Card style={s.card}>{title}
        <Card.Content>
          <Text style={s.quiet}>{missingLine(climate.missing ?? [])}</Text>
          <Button mode="outlined" compact icon="thermometer" onPress={onEdit} style={s.cta}>
            Set up this space
          </Button>
        </Card.Content>
      </Card>
    );
  }

  const tiles = climateTiles(climate);
  const plants = plantsNeedingAttention(climate);
  const fine = fineLine(plants.fine);
  const seasonal = climate.seasonal;
  const storage = climate.storage;
  const daylight = daylightLine(climate);
  const allSources: SourceRef[] = [
    ...(climate.humidity?.sources ?? []),
    ...(seasonal?.sources ?? []),
    ...(storage ? [storage.source] : []),
    ...(climate.heat?.sources ?? []),
    ...(climate.winter_care ?? []).map((w) => w.source),
  ];

  return (
    <Card style={s.card}>
      {title}
      <Card.Content>
        {setupLine}
        {climate.headline ? <Text style={s.headline}>{climate.headline}</Text> : null}

        <View style={s.tiles}>
          {tiles.map((t) => (
            <View key={t.key} style={s.tile} accessible accessibilityLabel={`${t.label} ${t.value}${t.sub ? `, range ${t.sub}` : ''}`}>
              <Text style={s.tileValue}>{t.value}</Text>
              <Text style={s.tileLabel}>{t.label}</Text>
              {t.sub ? <Text style={s.tileSub}>{t.sub}</Text> : null}
            </View>
          ))}
        </View>

        {climate.humidity?.available && climate.humidity.basis !== 'humidifier' ? (
          <Track climate={climate} palette={palette} />
        ) : null}
        {climate.humidity ? <Text style={s.quiet}>{climate.humidity.line}</Text> : null}

        {plants.needing.length > 0 ? (
          <>
            <Eyebrow style={s.section}>Needs addressing</Eyebrow>
            {plants.needing.map((r) => (
              <View key={r.plant_id} style={s.plant}>
                <Text style={s.plantName}>{r.name}{r.name !== r.species ? <Text style={s.species}>{`  ${r.species}`}</Text> : null}</Text>
                {r.notes.map((n, i) => (
                  <Text key={i} style={s.note}>
                    {n.sentence}
                    {n.authorities.length > 0 ? <Text style={s.who}>{`  — ${n.authorities.join(', ')}`}</Text> : null}
                  </Text>
                ))}
              </View>
            ))}
          </>
        ) : null}
        {fine ? <Text style={s.quiet}>{fine}</Text> : null}
        {plants.rests.map((r, i) => (
          <Text key={i} style={s.quiet}>💤 {r.name}: {r.sentence}</Text>
        ))}

        {seasonal ? (
          <>
            <Eyebrow style={s.section}>Winter guests</Eyebrow>
            <View style={s.dates}>
              <View style={s.date}>
                <Text style={s.dateValue}>{seasonal.move_in_text ?? '—'}</Text>
                <Text style={s.tileLabel}>Typical first night under {seasonal.move_in_threshold_f}°F</Text>
              </View>
              <View style={s.date}>
                <Text style={s.dateValue}>{seasonal.move_out_text ?? '—'}</Text>
                <Text style={s.tileLabel}>Typical last night under {seasonal.move_in_threshold_f}°F</Text>
              </View>
            </View>
            {seasonal.first_in ? (
              <Text style={s.note}>
                {seasonal.first_in.name} takes cold damage below {seasonal.first_in.chill_damage_f}°F, so it comes in first.
              </Text>
            ) : null}
            {seasonal.steps.map((st, i) => (
              <Text key={i} style={s.step}>{i + 1}. {st.text}</Text>
            ))}
          </>
        ) : null}

        {storage ? (
          <>
            <Eyebrow style={s.section}>Dormant storage</Eyebrow>
            <Text style={storage.in_range === false ? s.warn : s.note}>
              {storage.in_range === false ? '⚠️ Outside the range. ' : ''}{storage.line}
            </Text>
          </>
        ) : null}

        <Pressable
          onPress={() => setMore((m) => !m)}
          accessibilityRole="button"
          accessibilityState={{ expanded: more }}
          style={s.moreToggle}
        >
          <Text style={s.moreText}>{more ? 'Less' : 'Heat, light and winter care'} {more ? '▴' : '▾'}</Text>
        </Pressable>
        {more ? (
          <View>
            {climate.heat?.line ? <Text style={s.note}>🔥 {climate.heat.line}</Text> : null}
            {climate.heat ? <Text style={s.note}>🪟 {climate.heat.general}</Text> : null}
            {climate.light?.line ? <Text style={s.note}>☀️ {climate.light.line}</Text> : null}
            {daylight ? <Text style={s.quiet}>{daylight}</Text> : null}
            {(climate.winter_care ?? []).map((w, i) => (
              <Text key={i} style={s.note}>• {w.text}</Text>
            ))}
            <Eyebrow style={s.section}>What this rests on</Eyebrow>
            <Text style={s.quiet}>
              Humidity is estimated from the weather outside and how warm the space is kept. Heating adds
              no water, so cold air brought indoors and warmed gets drier; households add some back.
            </Text>
            <Sources sources={allSources} s={s} />
          </View>
        ) : null}
      </Card.Content>
    </Card>
  );
}

const styles = StyleSheet.create({
  trackEnds: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 2 },
  end: { fontSize: 11 },
});

const makeStyles = (p: Palette, f: Fonts) => StyleSheet.create({
  card: { marginBottom: 12, borderRadius: 12, backgroundColor: p.card },
  cardTitle: { color: p.ink, fontFamily: f.display },
  setup: { color: p.acc, fontSize: 13, marginBottom: 8 },
  cta: { alignSelf: 'flex-start', marginTop: 8 },
  headline: { color: p.ink, fontFamily: f.display, fontSize: 16, lineHeight: 22, marginBottom: 10 },
  tiles: { flexDirection: 'row', gap: 8 },
  tile: {
    flex: 1, borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: p.line,
    backgroundColor: p.card2, paddingVertical: 10, alignItems: 'center',
  },
  tileValue: { color: p.ink, fontFamily: f.numeric, fontSize: 22 },
  tileLabel: { color: p.sub, fontSize: 11, marginTop: 2, textAlign: 'center' },
  tileSub: { color: p.faint, fontSize: 11 },
  quiet: { color: p.sub, lineHeight: 20, marginTop: 8 },
  section: { marginTop: 16, marginBottom: 4 },
  plant: { marginTop: 6 },
  plantName: { color: p.ink, fontWeight: '600' },
  species: { color: p.sub, fontWeight: '400', fontStyle: 'italic' },
  note: { color: p.ink, lineHeight: 20, marginTop: 4 },
  warn: { color: p.warn, lineHeight: 20, marginTop: 4 },
  who: { color: p.faint, fontSize: 12 },
  step: { color: p.ink, lineHeight: 20, marginTop: 4 },
  dates: { flexDirection: 'row', gap: 8, marginTop: 4, marginBottom: 4 },
  date: {
    flex: 1, borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: p.line,
    padding: 8, alignItems: 'center',
  },
  dateValue: { color: p.ink, fontFamily: f.numeric, fontSize: 17 },
  moreToggle: { marginTop: 14, paddingVertical: 6 },
  moreText: { color: p.acc, fontWeight: '600' },
  source: { color: p.acc, fontSize: 12, lineHeight: 18, textDecorationLine: 'underline' },
});
