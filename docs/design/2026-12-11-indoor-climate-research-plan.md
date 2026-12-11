# Indoor climate: research plan and display rules

2026-12-11. Branch `claude/project-thread-n72zoj`.

`temp_exposure = indoor` used to mean "climate-controlled; stable ambient
temperature" and nothing more. Winter is when that is least true. This plan
covers what an indoor grow environment has to model for three kinds of plant:

1. **Year-round houseplants** living through a heated winter.
2. **Winter guests**: outdoor plants brought in for the cold months and taken
   back out in spring.
3. **Dormant plants** stored cool and dark (figs, brugmansia, geraniums,
   cannas, dahlias).

It records what this first slice builds, what each number rests on, and what
is still to research before any of it is called a fact.

## What is built in this slice

| Piece | Where |
|---|---|
| Eight nullable fields on a growing area: setting, use, heat source, day and night temperature, humidifier and its setting, window direction | `models.py`, migration `0032` |
| The model: humidity estimate, plant comparisons, winter-guest timing, storage check, heat and window advice | `app/services/indoor_climate.py` |
| `GET /growing-areas/{id}/indoor-climate` | `app/routers/growing_areas.py` |
| Indoor climate card and setup sheet on the space screen | `IndoorClimateCard.tsx`, `IndoorClimateSetup.tsx`, `growingAreas/indoorClimate.ts` |

Nothing is defaulted. An area whose owner has not said how it is kept gets no
temperature and no humidity estimate, and the card asks for the answers.

## The consequential factors, and how each is handled

### 1. Temperature, as the owner keeps it

* **Inputs**: day and night temperature from the owner (presets or a stepper).
  A night setback is a real night to a plant.
* **Compared against**: the resolved catalog fields `night_f_min`,
  `day_f_min`, `day_f_max`, and `chill_damage_f`. A night at or below the
  cold-damage line leads the card. The legacy `temp_f_*` band is **not** read,
  because imported rows can carry derived values.
* **Research still to do**: how far near-glass temperatures fall below room
  temperature on winter nights (single vs double glazing), so that "on the
  sill" can be modelled as its own microclimate rather than left as advice.

### 2. Humidity, estimated

Heating adds no water. Indoor air holds what the outdoor air holds plus what
the household adds:

    v_in = v_out + moisture_excess        (water vapour, g/m³)
    RH_in = v_in / capacity(T_room)

* `v_out` comes from the current outdoor temperature and humidity (Magnus
  formula, WMO coefficients).
* `moisture_excess` is measured, not chosen: Ilomets, Kalamees & Vinha
  (2017), 237 Estonian and Finnish dwellings. The average is **2.8 g/m³**
  (SD 1.6) when the daily mean outdoor temperature is below +5 °C,
  **1.4 g/m³** between +5 and +20 °C, and **0.3 g/m³** above +20 °C. The app
  shows the average with a ±1 SD range, floored at zero.
* Worked example: 25°F and 70% outside, kept at 68°F by day and 62°F at
  night, gives about 31% by day (22 to 41%) and 38% at night. Penn State
  says winter levels "can easily fall below 30%"; Illinois "sometimes
  plummeting below 20%". The model lands where the extension services do.
* A **cool room** or **dormant storage** gets only the floor (outdoor air
  warmed, nothing added), because the dwelling figure doesn't apply there.
* A **humidifier** with a setting replaces the estimate with that setting.
* **Compared against**: `humidity_need` (UGA bands: average 40 to 50%, high
  above 50%). The legacy `humidity_pct_*` columns are not read
  (`Species.humidity_sourced`).

**Research still to do**

* The paper's estimates are Nordic dwellings. Check against North American
  measurements (ASHRAE Fundamentals ch. 36, ASHRAE 160's design indoor
  humidity, and EN ISO 13788 humidity classes) before calling the range
  anything more than an estimate.
* The excess scales with occupancy (the paper gives
  `Dn = 54.98 × O^−0.836` g/m³ for the average, O in m² per person). Asking
  household size would narrow the range. Deferred: it is a personal question
  for a small gain.
* Tight new homes vs leaky old ones differ by air-change rate. A "drafty /
  average / tight" question may matter more than heat type.
* Use the day's mean outdoor dew point rather than the current reading when a
  provider gives it (Open-Meteo does; NWS observations do).

### 3. Heat source

Heat type changes **where** a plant can stand more than the room's average.
Each answer gives one placement line (registers, radiators, baseboards, heated
floors, heat pump airflow, stoves, space heaters, unheated). Illinois: keep
plants "away from drafts, cold windows, or heat vents."

**Research still to do**: the specific lines for heated floors (root-zone
warming and faster dry-down) and wood stoves are reasoned, not yet cited. Find
extension or university sources, or soften them to "check the soil".

### 4. Light in winter

* Window direction is asked; each gets one line (south and west best, north
  thin). Midwinter vs June day length is computed from latitude
  (`season/daylength.py`, NOAA solar equations).
* The fit engine already answers indoor light with `unknown`, because only 3%
  of the catalog cites footcandles. That stays true.
* **Research still to do**: typical winter footcandles by window direction and
  distance from glass (University of Florida IFAS and Clemson publish ranges),
  which would let window direction become a real fit axis against
  `light_fc_min`.

### 5. Water and feeding

Not modelled numerically. The card carries the winter care that is cited:
water by the soil, not the calendar ("more houseplants die during winter from
over-watering", Illinois), and misting and pebble trays "barely change the
air" (Penn State). The existing feeding season gate (November to February off)
already applies.

**Next**: use `water_dormant_days_est` where it exists to widen the check
window for plants in a cool room or storage.

### 6. Winter guests (`indoor_use = winter_only`)

* **When they come in**: the typical first night below 50°F at the nearest
  NOAA station (`fall_low50`, 1991 to 2020 normals), and any forecast night
  below 50°F (UMN, Penn State). When a guest has a `chill_damage_f` above
  50°F, it is named as the one to bring in first.
* **When they go out**: the typical last night below 50°F (`spring_low50`),
  then 2 to 3 weeks of gradual acclimation (Iowa State).
* **The move**: cut light 1 to 2 weeks before, inspect and rinse, soak the
  pot to the rim for 15 minutes, quarantine 3 to 4 weeks (Penn State), and
  expect leaf drop (UMN).

**Next**: link a plant to its winter space (`Plant.winter_growing_area_id`),
so the move becomes a scheduled check on both ends, and the outdoor advisor's
cold-night nudge can say where to take it.

### 7. Dormant storage

40 to 55°F, dark, soil nearly dry, light watering every few weeks (Iowa State).
The card checks the owner's night temperature against that range. **Next**:
mark which species store dormant (a `stores_dormant` claim), since that is a
property of the species, not of the room.

## Display rules (so the feature isn't clumsy)

1. **One card, one sentence first.** The server picks the most consequential
   thing (cold damage, then a forecast move-in night, then missing answers,
   then dry air) and the card leads with it.
2. **Three numbers at a glance**: day, night, humidity. Humidity is always
   marked "est." with its range, or "set" when it is the humidifier's.
3. **A dash, never a zero**, for anything the owner hasn't said.
4. **One graphic**: the humidity estimate on a 0 to 100% track, with the 40 to
   60% band most houseplants prefer shaded behind it.
5. **Only what needs attention is listed.** Plants that fit are counted in one
   line. Cool-rest notes get one line each.
6. **Sections appear only when they apply**: winter guests only for a winter
   space, storage only for storage.
7. **Everything else is folded**: heat, window, daylight, winter care, and the
   sources sit behind "Heat, light and winter care".
8. **The setup asks only what applies.** Heat only for heated settings, a
   humidifier only for a living space, its setting only when there is one.
   Temperatures come from presets or a stepper, never a keyboard, and nothing
   is pre-selected.
9. **Saving clears what no longer applies**, so a room switched to storage
   does not keep a humidifier.
10. **Every number names its source**, and the sources are links.

## Sources

* Ilomets, Kalamees & Vinha (2017), indoor hygrothermal loads in Estonian and
  Finnish dwellings: https://core.ac.uk/download/417849215.pdf
* Penn State Extension, Humidity and houseplants:
  https://extension.psu.edu/humidity-and-houseplants
* Penn State Extension, Before the first frost:
  https://extension.psu.edu/before-the-first-frost-bringing-your-plants-indoors-for-winter
* Penn State Extension, Tropical plants to overwinter:
  https://extension.psu.edu/tropical-plants-to-overwinter
* University of Minnesota Extension, Bringing houseplants in for winter:
  https://extension.umn.edu/bringing-houseplants-in-for-winter
* University of Illinois Extension, Overwintering houseplants:
  https://extension.illinois.edu/blogs/garden-scoop/2019-11-23-overwintering-houseplants
* Iowa State University Extension, How to overwinter plants:
  https://yardandgarden.extension.iastate.edu/how-to/how-overwinter-plants
* NOAA U.S. Climate Normals 1991 to 2020 (already in `season/data`).

## Not done yet

* VoiceOver has not been run over the new card and sheet.
* The card has not been seen on a device or simulator; type check and unit
  tests only.
* Spanish strings for the new copy (the i18n branch is separate).
