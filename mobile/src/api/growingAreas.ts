import { apiClient } from './client';
import {
  GrowingArea, GrowingAreaType, Shelter, TempExposure, SunExposure, Weather,
  GrowingSurface, GrowingGoal, IndoorSetting, IndoorUse, HeatSource, WindowFacing,
} from '../types';
import { totalCount } from '../growingAreas/ranking';

export interface GrowingAreaClimate {
  shelter?: Shelter;
  temp_exposure?: TempExposure;
  sun_exposure?: SunExposure;
}

/** The real estate: what there is to plant into, and what it is for.
 *
 * Every field is optional and none is defaulted on the way out. Sending 0 for
 * a dimension nobody measured would land in the catalog matcher as a real
 * measurement; leaving it off is what keeps it `unknown`. */
export interface GrowingAreaRealEstate {
  surface?: GrowingSurface;
  area_sqft?: number;
  headroom_in?: number;
  soil_depth_in?: number;
  goals?: GrowingGoal[];
}

/** How an indoor space is kept. Optional and never defaulted on the way out,
 *  for the reason the real estate isn't: a thermostat nobody set would land
 *  on the server as the owner's word. */
export interface GrowingAreaIndoor {
  indoor_setting?: IndoorSetting | null;
  indoor_use?: IndoorUse | null;
  heat_source?: HeatSource | null;
  day_temp_f?: number | null;
  night_temp_f?: number | null;
  humidifier?: boolean | null;
  humidifier_target_pct?: number | null;
  window_facing?: WindowFacing | null;
}

export async function fetchGrowingAreas(): Promise<GrowingArea[]> {
  const client = await apiClient();
  const { data } = await client.get<GrowingArea[]>('/growing-areas/');
  return data;
}

export async function fetchGrowingArea(id: number): Promise<GrowingArea> {
  const client = await apiClient();
  const { data } = await client.get<GrowingArea>(`/growing-areas/${id}`);
  return data;
}

export interface GrowingAreaWeatherResponse {
  available: boolean;
  detail: string;
  weather: Weather | null;
}

export async function fetchGrowingAreaWeather(id: number): Promise<GrowingAreaWeatherResponse> {
  const client = await apiClient();
  const { data } = await client.get<GrowingAreaWeatherResponse>(`/growing-areas/${id}/weather`);
  return data;
}

export async function createGrowingArea(payload: {
  name: string;
  type: GrowingAreaType;
  city?: string;
  region?: string;
  country?: string;
  lat?: number;
  lng?: number;
} & GrowingAreaClimate & GrowingAreaRealEstate): Promise<GrowingArea> {
  const client = await apiClient();
  const { data } = await client.post<GrowingArea>('/growing-areas/', payload);
  return data;
}

export async function updateGrowingArea(
  id: number,
  patch: Partial<{
    name: string;
    type: GrowingAreaType;
    city: string;
    region: string;
    country: string;
    lat: number;
    lng: number;
  } & GrowingAreaClimate & GrowingAreaRealEstate & GrowingAreaIndoor>,
): Promise<GrowingArea> {
  const client = await apiClient();
  const { data } = await client.patch<GrowingArea>(`/growing-areas/${id}`, patch);
  return data;
}

// --- Fit: does this species belong in this area? -------------------------

/** One axis's verdict, and the sentence a person reads for it.
 *
 * `sentence` already carries the genus-borrowed label when the value behind
 * it was inherited (ADR 0002), so render it as-is — never rebuild it here. */
export interface FitFinding {
  axis: 'indoor_outdoor' | 'sun' | 'soil' | 'footprint' | 'upkeep' | 'goal';
  verdict: 'fits' | 'misfits' | 'unknown';
  sentence: string;
  borrowed: boolean;
  /** Whose word it is: the authorities whose pages settled a value this
   *  finding rests on, for this species itself. Empty for an unknown and
   *  for a value only the genus answered (`borrowed` says that). Absent from
   *  a server that predates it. */
  authorities?: string[];
  /** Which of the area's goals this finding answers. Edible and pollinators
   *  share the `goal` axis, so this is the only way to tell them apart.
   *  Absent from a server that predates it. */
  goal?: GrowingGoal | null;
}

export type FitAxis = FitFinding['axis'];

/** A species put forward for an area. `fits` holds only confirmed axes —
 *  never the unknown ones, because "no idea how big it gets" is not a reason
 *  to plant something. `score` is their count. */
export interface Candidate {
  species_id: number;
  common_name: string;
  scientific_name: string;
  score: number;
  fits: FitFinding[];
  /** One short caution line when the species is recorded toxic to pets or
   *  people ("Toxic to pets and people if eaten."), null otherwise. Shown as
   *  a warning on every row or card that lists the candidate, because a
   *  recommendation is exactly where a hazard must not go unsaid. Absent
   *  from a server that predates it. */
  hazard?: string | null;
}

/** A plant already standing here, and what specifically doesn't suit it. */
export interface PlantMisfit {
  plant_id: number;
  nickname: string;
  species_id: number;
  common_name: string;
  misfits: FitFinding[];
}

/** A limit no catalog this app holds will reach, for a caller that needs
 *  every candidate rather than the best few. The endpoint ranks and then
 *  truncates, so a filter built on a truncated list silently drops whatever
 *  ranked past the cut — and in a "fits this area" filter, a species that
 *  is missing reads as one that does not fit. */
export const EVERY_CANDIDATE = 100_000;

export async function fetchCandidates(
  id: number, limit = 20,
): Promise<Candidate[]> {
  const client = await apiClient();
  const { data } = await client.get<Candidate[]>(
    `/growing-areas/${id}/candidates`, { params: { limit } });
  return data;
}

/** The first `limit` of an area's ranked candidates, and how many there are
 *  in all — counted by the server before it cut the list. `total` is null
 *  from a server too old to send the count. */
export interface CandidatePage {
  rows: Candidate[];
  total: number | null;
}

export async function fetchCandidatePage(id: number, limit: number): Promise<CandidatePage> {
  const client = await apiClient();
  const resp = await client.get<Candidate[]>(
    `/growing-areas/${id}/candidates`, { params: { limit } });
  return { rows: resp.data, total: totalCount(resp.headers) };
}

export async function fetchMisfits(id: number): Promise<PlantMisfit[]> {
  const client = await apiClient();
  const { data } = await client.get<PlantMisfit[]>(`/growing-areas/${id}/misfits`);
  return data;
}

/** One species against one area, every axis — what Add Plant asks before
 *  the plant is saved. `findings` holds fits, misfits and unknowns alike;
 *  `candidate` is the server's own Candidate verdict, never re-derived. */
export interface SpeciesFit {
  species_id: number;
  common_name: string;
  scientific_name: string;
  score: number;
  candidate: boolean;
  findings: FitFinding[];
}

export async function fetchSpeciesFit(
  areaId: number, speciesId: number,
): Promise<SpeciesFit> {
  const client = await apiClient();
  const { data } = await client.get<SpeciesFit>(
    `/growing-areas/${areaId}/fit/${speciesId}`);
  return data;
}

// --- Indoor climate --------------------------------------------------------

export interface SourceRef { name: string; detail: string; url: string }

export interface HumidityRange { low: number; mid: number; high: number }

export interface IndoorPlantNote {
  axis: 'night' | 'day' | 'cold' | 'humidity' | 'rest' | 'light';
  verdict: 'fits' | 'misfits' | 'unknown' | 'note';
  /** Already carries the genus label where it applies. Render as-is. */
  sentence: string;
  authorities: string[];
  borrowed: boolean;
}

export interface IndoorStep { text: string; source: SourceRef }

/** GET /growing-areas/:id/indoor-climate. `applies: false` for an outdoor
 *  area, and nothing else is sent. */
export interface IndoorClimate {
  applies: boolean;
  configured?: boolean;
  missing?: string[];
  setting?: IndoorSetting | null;
  use?: IndoorUse | null;
  temperature?: { day_f: number | null; night_f: number | null };
  humidity?: {
    available: boolean;
    basis: 'humidifier' | 'dwelling_model' | 'outdoor_air_warmed' | null;
    day?: HumidityRange;
    night?: HumidityRange;
    line: string;
    outdoor?: { temp_f: number; humidity_pct: number; daily_mean_f: number };
    band: 'dry' | 'dryish' | 'comfortable' | 'humid' | null;
    sources: SourceRef[];
  };
  heat?: { source: HeatSource | null; line: string | null; general: string; sources: SourceRef[] };
  light?: { facing: WindowFacing | null; line: string | null; winter_hours?: number; summer_hours?: number };
  storage?: { range_f: [number, number]; line: string; in_range: boolean | null; source: SourceRef } | null;
  seasonal?: {
    move_in_threshold_f: number;
    move_in_text: string | null;
    move_out_text: string | null;
    forecast_cold: { date: string; low_f: number } | null;
    first_in: { name: string; chill_damage_f: number } | null;
    steps: IndoorStep[];
    sources: SourceRef[];
  } | null;
  plants?: { plant_id: number; name: string; species: string; notes: IndoorPlantNote[] }[];
  headline?: string;
  winter_care?: IndoorStep[];
}

export async function fetchIndoorClimate(id: number): Promise<IndoorClimate> {
  const client = await apiClient();
  const { data } = await client.get<IndoorClimate>(`/growing-areas/${id}/indoor-climate`);
  return data;
}
