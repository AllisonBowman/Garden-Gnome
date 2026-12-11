import React, { useMemo, useState } from 'react';
import {
  ScrollView, View, StyleSheet, Platform, Alert,
} from 'react-native';
import {
  Text, Card, Chip, ActivityIndicator, Surface, Divider, Button, TouchableRipple,
} from 'react-native-paper';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { RouteProp, useNavigation, useRoute } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import {
  fetchGrowingArea, fetchGrowingAreaWeather, updateGrowingArea,
  fetchCandidatePage, fetchMisfits, fetchIndoorClimate, GrowingAreaIndoor,
} from '../api/growingAreas';
import IndoorClimateCard from '../components/IndoorClimateCard';
import IndoorClimateSetup from '../components/IndoorClimateSetup';
import { setupSummary } from '../growingAreas/indoorClimate';
import { WeatherDay } from '../types';
import {
  conditionText, weekday, exposureSummary, translateWeather,
} from '../weather/translate';
import { GrowingAreasStackParamList } from '../../App';
import WeatherCredit from '../components/WeatherCredit';
import AddressPicker from '../components/AddressPicker';
import EmptyState from '../components/EmptyState';
import {
  LOAD_FAILED, loadFailedBody, loadFailedTitle, loadView,
} from '../care/loadFailed';
import RefreshFailed from '../components/RefreshFailed';
import { ResolvedPlace } from '../location/geocode';
import { useAppTheme } from '../theme/ThemeProvider';
import { Palette, Fonts } from '../theme/tokens';
import { useCareTasks } from '../care/useCareTasks';
import CareCalendar from '../care/CareCalendar';
import { unreadLine, unscheduledLine } from '../care/schedule';
import {
  SURFACE_LABEL, GOALS, areaTypeLabel, dimensionPrompts, measuredLength, uncheckedNotes,
} from '../growingAreas/realEstate';
import {
  CHECK_FAILED, candidateHazard, confirmedLine, plantTitle,
} from '../growingAreas/fitFindings';
import { FIRST_FEW, cutNote, listIntro } from '../growingAreas/ranking';
import Eyebrow from '../components/Eyebrow';
import FitFindingRow from '../components/FitFindingRow';

type Route = RouteProp<GrowingAreasStackParamList, 'SpaceDetail'>;
type Nav = NativeStackNavigationProp<GrowingAreasStackParamList, 'SpaceDetail'>;

const SHELTER_LABEL: Record<string, string> = {
  sheltered: '🏠 Sheltered',
  partial: '⛱️ Partial cover',
  exposed: '🌤️ Exposed',
};
// The same words the setup asks it in: whether the spot is indoors or out.
const TEMP_LABEL: Record<string, string> = {
  indoor: '🌡️ Indoors',
  outdoor: '🍃 Outdoors',
};
const SUN_LABEL: Record<string, string> = {
  full_sun: '☀️ Full sun',
  partial_sun: '🌤️ Partial sun',
  shade: '🌥️ Shade',
};

function ForecastDay({ day }: { day: WeatherDay }) {
  const { palette, fonts } = useAppTheme();
  const styles = useMemo(() => makeStyles(palette, fonts), [palette, fonts]);
  return (
    <View style={styles.foreDay}>
      <Text style={styles.foreDow}>{weekday(day.date)}</Text>
      <Text style={styles.foreTemp}>
        {day.high_f != null ? `${day.high_f}°` : '—'}
      </Text>
      <Text style={styles.foreLow}>
        {day.low_f != null ? `${day.low_f}°` : '—'}
      </Text>
      <Text style={styles.foreMeta}>💧{day.precip_chance_pct ?? 0}%</Text>
      {day.uv_max != null ? <Text style={styles.foreMeta}>UV {day.uv_max}</Text> : null}
    </View>
  );
}

export default function GrowingAreaDetailScreen() {
  const route = useRoute<Route>();
  const navigation = useNavigation<Nav>();
  const { growingAreaId } = route.params;
  const { palette, fonts } = useAppTheme();
  const styles = useMemo(() => makeStyles(palette, fonts), [palette, fonts]);
  const queryClient = useQueryClient();

  const {
    data: env, isError, error, refetch, isFetching,
  } = useQuery({
    queryKey: ['growingArea', growingAreaId],
    queryFn: () => fetchGrowingArea(growingAreaId),
  });

  const { data: weatherResp, isLoading: weatherLoading } = useQuery({
    queryKey: ['growingAreaWeather', growingAreaId],
    queryFn: () => fetchGrowingAreaWeather(growingAreaId),
    staleTime: 30 * 60 * 1000, // weather is cached hourly server-side
  });

  // Care schedule for the plants living in THIS growing area (scoped by id).
  const {
    tasks: careTasks, unscheduled, unreadCount, isLoading: careLoading,
    isError: careError, loaded: careLoaded, refetch: refetchCare,
  } = useCareTasks(growingAreaId);
  // Failed only while nothing has arrived: a failed refresh keeps the last
  // calendar on screen.
  const careFailed = careError && !careLoaded;
  // The plants here the calendar leaves out, and why — said under it, so an
  // empty or thin calendar is not read as "nothing needed".
  const careLeftOut = [unscheduledLine(unscheduled), unreadLine(unreadCount)]
    .filter((l): l is string => l != null);

  // What doesn't suit this space, and what would. Two reads of the same
  // comparison, so they are fetched together and shown together. A failed
  // read is kept apart from an empty one: an empty misfit list is an
  // all-clear, and a request that never arrived has cleared nothing.
  const {
    data: misfitRows = [], isLoading: misfitsLoading, isError: misfitsFailed,
    refetch: refetchMisfits,
  } = useQuery({
    queryKey: ['growingAreaMisfits', growingAreaId],
    queryFn: () => fetchMisfits(growingAreaId),
  });
  // The first few candidates, the count of all of them, and one more than is
  // shown: whether that one is level with the last shown is what says if the
  // cut fell between equals — an alphabet, not a verdict.
  const {
    data: candidatePage, isLoading: candidatesLoading, isError: candidatesFailed,
    refetch: refetchCandidates,
  } = useQuery({
    queryKey: ['growingAreaCandidates', growingAreaId, 'first', FIRST_FEW],
    queryFn: () => fetchCandidatePage(growingAreaId, FIRST_FEW + 1),
  });
  const candidateRows = candidatePage?.rows.slice(0, FIRST_FEW) ?? [];
  const pastTheCut = candidatePage?.rows[FIRST_FEW];
  const candidateTotal = candidatePage?.total ?? null;

  // Setting a location on a growing area that has none. GrowingAreas created
  // before the address picker existed have no coordinates, and until now there
  // was no screen anywhere that could add them — granting location permission
  // did nothing for them, because permission is only consulted inside the
  // picker at creation time.
  const [place, setPlace] = useState<ResolvedPlace | null>(null);
  const saveLocation = useMutation({
    mutationFn: () => updateGrowingArea(growingAreaId, {
      city: place?.city ?? '',
      region: place?.region ?? '',
      country: place?.country ?? '',
      lat: place?.lat,
      lng: place?.lng,
    }),
    onSuccess: () => {
      setPlace(null);
      queryClient.invalidateQueries({ queryKey: ['growingArea', growingAreaId] });
      queryClient.invalidateQueries({ queryKey: ['growingAreaWeather', growingAreaId] });
      queryClient.invalidateQueries({ queryKey: ['growingAreas'] });
    },
    onError: () => Alert.alert(
      'Could not save that place',
      'PlantAdvocate could not reach the server. Check your connection and try again.',
    ),
  });

  // Indoor climate: how the space is kept, and what that means for its
  // plants. Fetched only for an indoor area; the server answers
  // `applies: false` for an outdoor one anyway.
  const isIndoor = env?.temp_exposure === 'indoor';
  const {
    data: indoorClimate, isLoading: indoorLoading, isError: indoorFailed,
    refetch: refetchIndoor,
  } = useQuery({
    queryKey: ['growingAreaIndoorClimate', growingAreaId],
    queryFn: () => fetchIndoorClimate(growingAreaId),
    enabled: isIndoor,
    staleTime: 30 * 60 * 1000,
  });
  const [indoorSetupOpen, setIndoorSetupOpen] = useState(false);
  const saveIndoor = useMutation({
    mutationFn: (patch: GrowingAreaIndoor) => updateGrowingArea(growingAreaId, patch),
    onSuccess: () => {
      setIndoorSetupOpen(false);
      queryClient.invalidateQueries({ queryKey: ['growingArea', growingAreaId] });
      queryClient.invalidateQueries({ queryKey: ['growingAreaIndoorClimate', growingAreaId] });
      queryClient.invalidateQueries({ queryKey: ['growingAreas'] });
    },
    onError: () => Alert.alert(
      'Could not save how this space is kept',
      'PlantAdvocate could not reach the server. Check your connection and try again.',
    ),
  });

  // The area stays on screen when a later refresh fails (with a line saying
  // so); the card is for an area that never loaded, and says why.
  const view = loadView(env !== undefined, isError);
  if (view === 'loading') {
    return <ActivityIndicator style={styles.center} size="large" />;
  }
  if (view === 'failed' || !env) {
    return (
      <View style={styles.scroll}>
        <EmptyState
          emoji={LOAD_FAILED.emoji}
          title={loadFailedTitle('this growing area')}
          body={loadFailedBody(error)}
          actionLabel={LOAD_FAILED.action}
          onAction={() => refetch()}
          busy={isFetching}
        />
      </View>
    );
  }

  const weather = weatherResp?.available ? weatherResp.weather : null;
  const cur = weather?.current;
  const location = [env.city, env.region].filter(Boolean).join(', ');
  // Distinguishes "we don't know where this is" from "the weather service
  // didn't answer" — they look identical to a caretaker but only one of them
  // is theirs to fix.
  const hasCoords = env.lat != null && env.lng != null;

  // Measured and unmeasured are shown separately and on purpose. A blank
  // rendered as "0 sq ft" would read as a bed with no room in it; naming what
  // nobody has measured is the honest version, and it is also the prompt.
  // Which axes this space turns on that the catalog simply cannot answer.
  // Shown above the list, because a short list is otherwise read as a verdict
  // on the space rather than as a gap in the evidence. Read off the rows
  // shown: a confirmed axis adds to a score, so whatever the whole list
  // confirms surfaces at its top.
  const candidatesIn = !candidatesLoading && !candidatesFailed;
  const caveats = candidatesIn ? uncheckedNotes(env, candidateRows) : [];
  // How many there are and how they are ordered, over the list; where it
  // stops and why, under it.
  const intro = candidatesIn && candidateRows.length > 0
    ? listIntro(candidateTotal, candidateRows.length) : null;
  const cut = candidatesIn ? cutNote(candidateRows, pastTheCut, candidateTotal) : null;

  const prompts = dimensionPrompts(env.surface ?? null);
  // Lengths are said the way the reasons below say them — "7 ft (84 in)" —
  // so the 7 ft in "there is 7 ft of headroom" is visibly this number.
  const dims = [
    { label: prompts.area.label, raw: env.area_sqft, say: (n: number) => `${n} sq ft` },
    { label: prompts.headroom.label, raw: env.headroom_in, say: measuredLength },
    { label: prompts.depth.label, raw: env.soil_depth_in, say: measuredLength },
  ];
  const measurements = dims
    .filter((d) => d.raw != null)
    .map((d) => ({ label: d.label.replace(/ \(.*\)$/, ''), value: d.say(d.raw as number) }));
  const unmeasured = dims
    .filter((d) => d.raw == null)
    .map((d) => d.label.replace(/ \(.*\)$/, '').toLowerCase());

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      {/* Drawn from what loaded before: an error now is a failed refresh. */}
      {isError ? <RefreshFailed onRetry={() => refetch()} retrying={isFetching} /> : null}
      {/* Header */}
      <Surface style={styles.header} elevation={1}>
        <Text variant="headlineSmall" style={styles.envName}>
          {env.name}
        </Text>
        <Text variant="bodyMedium" style={styles.subtle}>
          {areaTypeLabel(env.type)}
        </Text>
        {location ? <Text variant="bodySmall" style={styles.subtle}>📍 {location}</Text> : null}
        {/* The way on from everything below: what suits this space is only
            worth reading if a plant can be put in it from here. */}
        <Button
          mode="outlined"
          icon="plus"
          compact
          onPress={() => navigation.navigate('AddPlant', { growingAreaId })}
          style={styles.addHere}
        >
          Add a plant here
        </Button>
      </Surface>

      {/* The space itself — what there is to plant into, and what it is for */}
      <Card style={styles.card}>
        <Card.Title title="The space" titleVariant="titleMedium" titleStyle={styles.cardTitle} />
        <Card.Content>
          <View style={styles.chipRow}>
            {env.surface ? (
              <Chip compact style={styles.chip}>{SURFACE_LABEL[env.surface]}</Chip>
            ) : null}
            <Chip compact style={styles.chip}>{SHELTER_LABEL[env.shelter] ?? env.shelter}</Chip>
            <Chip compact style={styles.chip}>{TEMP_LABEL[env.temp_exposure] ?? env.temp_exposure}</Chip>
            <Chip compact style={styles.chip}>{SUN_LABEL[env.sun_exposure] ?? env.sun_exposure}</Chip>
          </View>

          {measurements.length > 0 ? (
            <View style={styles.measureRow}>
              {measurements.map((m) => (
                <View key={m.label} style={styles.measure}>
                  <Text style={styles.measureValue}>{m.value}</Text>
                  <Text style={styles.measureLabel}>{m.label}</Text>
                </View>
              ))}
            </View>
          ) : null}

          {unmeasured.length > 0 ? (
            <Text style={styles.unmeasured}>
              Not measured yet: {unmeasured.join(', ')}. Until it is, nothing is
              recommended or ruled out on size here.
            </Text>
          ) : null}

          {env.goals != null ? (
            <>
              <Eyebrow style={styles.goalsLabel}>What it’s for</Eyebrow>
              {env.goals.length === 0 ? (
                <Text style={styles.unmeasured}>
                  Nothing in particular — anything that fits the space.
                </Text>
              ) : (
                <View style={styles.chipRow}>
                  {GOALS.filter((g) => env.goals!.includes(g.value)).map((g) => (
                    <Chip key={g.value} compact style={styles.chip}>{g.label}</Chip>
                  ))}
                </View>
              )}
            </>
          ) : null}
        </Card.Content>
      </Card>

      {/* Indoor climate — right under the space it describes, and only for
          an indoor one. */}
      {isIndoor ? (
        <>
          <IndoorClimateCard
            climate={indoorClimate}
            loading={indoorLoading}
            failed={indoorFailed}
            onRetry={() => refetchIndoor()}
            summary={setupSummary(env)}
            onEdit={() => setIndoorSetupOpen(true)}
          />
          <IndoorClimateSetup
            visible={indoorSetupOpen}
            area={env}
            saving={saveIndoor.isPending}
            onDismiss={() => setIndoorSetupOpen(false)}
            onSave={(patch) => saveIndoor.mutate(patch)}
          />
        </>
      ) : null}

      {/* Needs addressing — the specific ways a plant here doesn't suit the
          space. First card on the screen: it is the one thing on this page
          that asks the caretaker to do something. */}
      <Card style={styles.card}>
        <Card.Title
          title="Needs addressing"
          titleVariant="titleMedium"
          titleStyle={styles.cardTitle}
        />
        <Card.Content>
          {misfitsLoading ? (
            <ActivityIndicator style={{ marginVertical: 16 }} />
          ) : misfitsFailed ? (
            <View>
              <Text style={styles.unavailable}>{CHECK_FAILED}</Text>
              <Button compact onPress={() => refetchMisfits()} style={styles.retry}>
                Try again
              </Button>
            </View>
          ) : misfitRows.length === 0 ? (
            <Text style={styles.unavailable}>
              {env.plant_count === 0
                ? 'No plants here yet. Anything this space has against a plant '
                  + 'you add here will show up on this card.'
                : 'Nothing here contradicts the space. Plants the catalog can’t '
                  + 'judge aren’t listed as fine — they’re just not listed.'}
            </Text>
          ) : (
            misfitRows.map((m) => {
              const title = plantTitle(m.nickname, m.common_name);
              return (
                <View key={m.plant_id} style={styles.misfit}>
                  <Text style={styles.misfitName}>
                    {title.name}
                    {title.species
                      ? <Text style={styles.misfitSpecies}>{`  ${title.species}`}</Text> : null}
                  </Text>
                  {/* The axis and whose word it is, then the server's own
                      sentence — never re-worded here. */}
                  {m.misfits.map((f, i) => <FitFindingRow key={`${f.axis}-${i}`} finding={f} />)}
                </View>
              );
            })
          )}
        </Card.Content>
      </Card>

      {/* Good candidates — species with nothing against them here AND at
          least one axis the catalog actually confirmed. */}
      <Card style={styles.card}>
        <Card.Title
          title="Good candidates here"
          titleVariant="titleMedium"
          titleStyle={styles.cardTitle}
        />
        <Card.Content>
          {intro ? <Text style={styles.listIntro}>{intro}</Text> : null}
          {caveats.map((note, i) => (
            <Text key={i} style={styles.caveat}>{note}</Text>
          ))}
          {candidatesLoading ? (
            <ActivityIndicator style={{ marginVertical: 16 }} />
          ) : candidatesFailed ? (
            <View>
              <Text style={styles.unavailable}>{CHECK_FAILED}</Text>
              <Button compact onPress={() => refetchCandidates()} style={styles.retry}>
                Try again
              </Button>
            </View>
          ) : candidateRows.length === 0 ? (
            <Text style={styles.unavailable}>
              Nothing to put forward yet. A species only appears here once a
              source has confirmed it suits this spot — an unresearched plant
              isn’t a recommendation.
            </Text>
          ) : (
            candidateRows.map((c) => {
              const hazard = candidateHazard(c);
              return (
              <TouchableRipple
                key={c.species_id}
                onPress={() => navigation.navigate(
                  'SpeciesDetail', { speciesId: c.species_id, growingAreaId })}
                accessibilityRole="button"
                accessibilityHint={`Opens ${c.common_name}, with how it suits this space`}
                style={styles.candidate}
              >
                <View>
                  <View style={styles.candidateHead}>
                    <Text style={styles.candidateName}>{c.common_name}</Text>
                    <Text style={styles.candidateMore}>›</Text>
                  </View>
                  <Text style={styles.candidateLatin}>{c.scientific_name}</Text>
                  {/* Above the reasons, never below them: a recommendation
                      that buries its hazard under "confirmed here" reads as
                      an all-clear. */}
                  {hazard ? <Text style={styles.candidateHazard}>⚠️ {hazard}</Text> : null}
                  {/* One line per candidate — which axes were confirmed — and
                      the findings themselves, each with whose word it is, on
                      the species page this opens. Six near-identical rows a
                      candidate made twelve candidates about seventy lines.
                      Only confirmed axes: an unknown is never a reason. */}
                  <Text style={styles.candidateWhy}>{confirmedLine(c.fits)}</Text>
                </View>
              </TouchableRipple>
              );
            })
          )}
          {/* The rest: the Almanac narrowed to this area, in the same order. */}
          {cut ? (
            <View style={styles.cut}>
              <Text style={styles.cutNote}>{cut}</Text>
              <Button
                compact
                icon="book-open-variant"
                onPress={() => navigation.navigate('Almanac', { growingAreaId })}
                style={styles.seeAll}
              >
                {candidateTotal != null
                  ? `See all ${candidateTotal} in the Almanac`
                  : 'See the rest in the Almanac'}
              </Button>
            </View>
          ) : null}
        </Card.Content>
      </Card>

      {/* Care calendar — the schedule for plants living in this growing area */}
      <Card style={styles.card}>
        <Card.Title title="Care calendar" titleVariant="titleMedium" titleStyle={styles.cardTitle} />
        <Card.Content>
          {careLoading ? (
            <ActivityIndicator style={{ marginVertical: 16 }} />
          ) : careFailed ? (
            <View>
              <Text style={styles.unavailable}>
                Couldn’t load the care calendar just now — that isn’t an all-clear.
              </Text>
              <Button compact onPress={() => refetchCare()} style={styles.retry}>
                Try again
              </Button>
            </View>
          ) : careTasks.length === 0 && careLeftOut.length === 0 ? (
            <Text style={styles.unavailable}>
              {env.plant_count === 0
                ? 'No checks scheduled here yet. Add plants to this growing area and '
                  + 'their checks fill in the calendar.'
                : 'Nothing in season to check here right now.'}
            </Text>
          ) : (
            <>
              {careTasks.length > 0 ? <CareCalendar tasks={careTasks} /> : null}
              {careLeftOut.map((line, i) => (
                <Text key={i} style={[styles.unavailable, careTasks.length > 0 && styles.leftOut]}>
                  {line}
                </Text>
              ))}
            </>
          )}
        </Card.Content>
      </Card>

      {/* Weather strip */}
      <Card style={styles.card}>
        <Card.Title title="Local weather" titleVariant="titleMedium" titleStyle={styles.cardTitle} />
        <Card.Content>
          {weatherLoading ? (
            <ActivityIndicator style={{ marginVertical: 16 }} />
          ) : !hasCoords ? (
            // The fix belongs where the problem is stated. Telling someone to
            // add a location without giving them a way to do it is how this
            // looked like a broken feature rather than an unfinished setup.
            <View>
              <Text style={styles.unavailable}>
                This growing area has no place yet, so there’s no forecast to
                show. Set where it is and the weather follows.
              </Text>
              <AddressPicker onChange={setPlace} />
              <Button
                mode="contained"
                disabled={!place || saveLocation.isPending}
                loading={saveLocation.isPending}
                onPress={() => saveLocation.mutate()}
                style={styles.saveLocationBtn}
              >
                Save this place
              </Button>
            </View>
          ) : !weather ? (
            <Text style={styles.unavailable}>
              {weatherResp?.detail ?? 'Weather isn’t available for this spot yet.'}
            </Text>
          ) : (
            <>
              {/* Now */}
              <View style={styles.nowRow}>
                <View style={styles.nowMain}>
                  <Text style={styles.nowTemp}>
                    {cur?.temp_f != null ? `${cur.temp_f}°F` : '—'}
                  </Text>
                  <Text style={styles.nowCond}>{conditionText(cur?.condition ?? null)}</Text>
                </View>
                <View style={styles.nowStats}>
                  {cur?.humidity_pct != null ? (
                    <Text style={styles.nowStat}>💧 {cur.humidity_pct}% humidity</Text>
                  ) : null}
                  {cur?.uv_index != null ? (
                    <Text style={styles.nowStat}>😎 UV {cur.uv_index}</Text>
                  ) : null}
                </View>
              </View>

              {weather.daily.length > 0 && (
                <>
                  <Divider style={styles.divider} />
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.foreRow}>
                    {weather.daily.map((d) => <ForecastDay key={d.date} day={d} />)}
                  </ScrollView>
                </>
              )}

              {/* Apple Weather attribution — required wherever WeatherKit data shows */}
              <WeatherCredit attribution={weather.attribution} style={styles.attribution} />
            </>
          )}
        </Card.Content>
      </Card>

      {/* OUTSIDE → IN HERE translation */}
      {weather && (
        <Card style={styles.specimenCard}>
          <View style={styles.specimenHeader}>
            <Text style={styles.specimenLabel}>OUTSIDE → IN HERE</Text>
            <Text style={styles.specimenSub}>{exposureSummary(env)}</Text>
          </View>
          <Card.Content style={styles.specimenBody}>
            {translateWeather(env, weather).map((line, i) => (
              <Text key={i} style={styles.translateLine}>{line}</Text>
            ))}
            <Text style={styles.translateFootnote}>
              Per-plant timing lives in each plant’s “Ask the Gnome” advice.
            </Text>
          </Card.Content>
        </Card>
      )}
    </ScrollView>
  );
}

const makeStyles = (p: Palette, f: Fonts) => StyleSheet.create({
  scroll: { flex: 1, backgroundColor: p.bg },
  content: { padding: 12, paddingBottom: 48 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { borderRadius: 12, padding: 16, marginBottom: 12, backgroundColor: p.card },
  envName: { color: p.acc, fontFamily: f.display },
  subtle: { color: p.sub, marginTop: 2 },
  addHere: { alignSelf: 'flex-start', marginTop: 12 },
  card: { marginBottom: 12, borderRadius: 12, backgroundColor: p.card },
  cardTitle: { color: p.ink, fontFamily: f.display },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { backgroundColor: p.accSoft },
  unavailable: { color: p.sub, fontStyle: 'italic', lineHeight: 20 },
  measureRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 20, marginTop: 14 },
  measure: {},
  measureValue: { fontSize: 17, fontWeight: '700', color: p.ink, fontFamily: f.numeric },
  measureLabel: { fontSize: 11.5, color: p.faint, marginTop: 2 },
  unmeasured: { color: p.sub, fontStyle: 'italic', lineHeight: 19, marginTop: 12, fontSize: 13 },
  goalsLabel: { marginTop: 16, marginBottom: 8 },

  misfit: { marginBottom: 16 },
  misfitName: { fontSize: 15, fontWeight: '700', color: p.ink, marginBottom: 6 },
  misfitSpecies: { fontSize: 13, fontWeight: '400', color: p.faint },
  candidate: { marginBottom: 16, borderRadius: 8 },
  candidateHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  candidateName: { fontSize: 15, fontWeight: '700', color: p.ink, flexShrink: 1 },
  candidateMore: { fontSize: 20, color: p.faint },
  candidateLatin: { fontSize: 12.5, fontStyle: 'italic', color: p.faint, marginBottom: 4 },
  candidateWhy: { fontSize: 13, lineHeight: 18, color: p.sub },
  candidateHazard: { fontSize: 13, lineHeight: 18, color: p.warn, fontWeight: '600', marginBottom: 4 },
  caveat: { fontSize: 13, lineHeight: 19, color: p.warn, marginBottom: 12 },
  listIntro: { fontSize: 13, lineHeight: 19, color: p.sub, marginBottom: 12 },
  cut: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: p.line, paddingTop: 12 },
  cutNote: { fontSize: 13, lineHeight: 19, color: p.sub },
  seeAll: { alignSelf: 'flex-start', marginTop: 6 },
  retry: { alignSelf: 'flex-start', marginTop: 6 },
  leftOut: { marginTop: 10, fontSize: 13 },

  nowRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  nowMain: {},
  nowTemp: { fontSize: 34, fontWeight: '700', color: p.ink, fontFamily: f.numeric },
  nowCond: { color: p.sub, marginTop: 2 },
  nowStats: { alignItems: 'flex-end', gap: 4 },
  nowStat: { color: p.sub, fontSize: 13 },

  divider: { marginVertical: 12 },
  foreRow: { gap: 14, paddingVertical: 2 },
  foreDay: { alignItems: 'center', minWidth: 52 },
  foreDow: { fontSize: 12, color: p.faint, marginBottom: 4, fontWeight: '600' },
  foreTemp: { fontSize: 16, fontWeight: '700', color: p.ink, fontFamily: f.numeric },
  foreLow: { fontSize: 13, color: p.faint, fontFamily: f.numeric },
  foreMeta: { fontSize: 11, color: p.sub, marginTop: 3 },

  attribution: { marginTop: 14 },
  saveLocationBtn: { marginTop: 12, borderRadius: 8 },

  // Notebook "outside → in here" card
  specimenCard: { marginBottom: 12, borderRadius: 12, backgroundColor: p.desk },
  specimenHeader: {
    paddingHorizontal: 16,
    paddingTop: 16,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderStyle: 'dashed',
    borderBottomColor: p.line,
  },
  specimenLabel: {
    fontSize: 11,
    letterSpacing: 1.5,
    color: p.warn,
    fontWeight: '600',
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
  },
  specimenSub: { fontSize: 13, lineHeight: 19, color: p.sub, marginTop: 6 },
  specimenBody: { paddingTop: 14, gap: 8 },
  translateLine: { lineHeight: 21, color: p.ink, fontSize: 14.5 },
  translateFootnote: { marginTop: 6, fontSize: 12, fontStyle: 'italic', color: p.sub },
});
