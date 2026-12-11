"""What an indoor space is like to live in, estimated from how it is kept.

`temp_exposure = indoor` used to end the conversation: "climate-controlled;
stable ambient temperature". Winter is when that is least true. A heated room
holds the outdoor air's water and warms it, so its relative humidity falls
as the weather gets colder; a night setback is a real night to a plant that
needs warm ones; a sunroom is a cool room; a garage that keeps a fig dormant
is indoors too. This module turns what the owner says about the space (its
setting, heat, thermostat, humidifier, window) and what the weather says
outside into the handful of numbers and sentences a caretaker can act on.

Pure, like `fit`: it takes rows and dicts and returns a dict. The router
fetches the weather, the frost normals and the plants.

THE HUMIDITY MODEL
------------------
Indoor air holds what the outdoor air holds, plus what the household adds
(people, cooking, showers, plants), minus nothing -- heating adds no water.
So, as absolute humidity (water vapour density, g/m³):

    v_in = v_out + moisture_excess

and the relative humidity indoors is v_in over what air at the thermostat's
temperature can hold. `v_out` comes from the current outdoor temperature and
relative humidity (Magnus formula, WMO coefficients). The excess is the one
number this rests on, and it is measured, not chosen: Ilomets, Kalamees and
Vinha (2017), 237 Estonian and Finnish dwellings, give an average of
2.8 g/m³ (standard deviation 1.6) when the daily mean outdoor temperature is
below +5 °C, 1.4 g/m³ between +5 and +20 °C, and 0.3 g/m³ above +20 °C. The
range the app shows is the average plus and minus that one standard
deviation, floored at zero, because a house is not an average house and the
range is the honest way to say so. A humidifier the owner says they run
replaces the estimate with its setting -- it is the owner's number, and a
humidifier that keeps up is exactly what makes the model's number moot.

The excess is a dwelling figure. In a cool room or dormant storage it does
not apply, and only the floor -- outdoor air warmed, nothing added -- is
given there.

WHAT IS DELIBERATELY NOT HERE
-----------------------------
No default thermostat. An area whose owner has not said how warm it is kept
gets no temperature and no humidity estimate, and the result says what to
answer to get one. And no per-species humidity percentage: `humidity_need`
is a band (UGA: below 20% low, 40-50% average, above 50% high, HumidityNeed)
and the legacy `humidity_pct_*` columns on imported rows were derived from a
watering category (`Species.humidity_sourced`), so nothing here reads them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from app.models.models import (
    GrowingArea, HeatSource, IndoorSetting, IndoorUse, Species, TempExposure,
    WindowFacing,
)
from app.services.care_facts import token
from app.services.fit import BORROWED_LABEL, _authorities, _borrowed

# --- sources -----------------------------------------------------------------
# Every sentence below that states a number or a threshold names one of these.

SOURCES = {
    "ilomets": {
        "name": "Ilomets, Kalamees & Vinha (2017), Journal of Building Physics",
        "detail": "Indoor hygrothermal loads in 237 Estonian and Finnish dwellings",
        "url": "https://core.ac.uk/download/417849215.pdf",
    },
    "psu_humidity": {
        "name": "Penn State Extension",
        "detail": "Humidity and houseplants",
        "url": "https://extension.psu.edu/humidity-and-houseplants",
    },
    "psu_frost": {
        "name": "Penn State Extension",
        "detail": "Before the first frost: bringing your plants indoors for winter",
        "url": "https://extension.psu.edu/before-the-first-frost-bringing-your-plants-indoors-for-winter",
    },
    "umn": {
        "name": "University of Minnesota Extension",
        "detail": "Bringing houseplants in for winter",
        "url": "https://extension.umn.edu/bringing-houseplants-in-for-winter",
    },
    "illinois": {
        "name": "University of Illinois Extension",
        "detail": "Overwintering houseplants",
        "url": "https://extension.illinois.edu/blogs/garden-scoop/2019-11-23-overwintering-houseplants",
    },
    "isu": {
        "name": "Iowa State University Extension",
        "detail": "How to overwinter plants",
        "url": "https://yardandgarden.extension.iastate.edu/how-to/how-overwinter-plants",
    },
    "noaa": {
        "name": "NOAA U.S. Climate Normals 1991 to 2020",
        "detail": "Typical first and last nights below 50°F at the nearest station",
        "url": "https://www.ncei.noaa.gov/products/land-based-station/us-climate-normals",
    },
}

#: Measured moisture excess, g/m³, by daily mean outdoor temperature (°C).
#: (upper bound of the band, mean). Ilomets et al. 2017.
EXCESS_BANDS = ((5.0, 2.8), (20.0, 1.4), (math.inf, 0.3))
#: The cold-period standard deviation the same paper gives; used as the
#: spread for every band because it is the only one published.
EXCESS_SD = 1.6

#: "Most houseplants … need to be brought in when the temperature is below
#: 50 degrees" (UMN); "temperatures fall below 50°F" (Penn State).
MOVE_IN_F = 50
#: Penn State: start reducing light one to two weeks before; quarantine three
#: to four weeks. Iowa State: acclimate over two to three weeks going out.
LIGHT_STEP_DOWN = "1–2 weeks"
QUARANTINE = "3–4 weeks"
ACCLIMATE_OUT = "2–3 weeks"
#: Iowa State's range for stem-stored tropicals and dormant tubers.
DORMANT_F = (40, 55)
#: Illinois: "most houseplants prefer 40% to 50% humidity"; UGA's bands
#: (HumidityNeed) put average at 40-50 and high above 50.
NEED_FLOOR_PCT = {"low": None, "average": 40, "high": 50}

HEAT_ADVICE = {
    "forced_air": "Keep plants out of the stream from the registers: moving hot air dries leaves and soil much faster than the room’s humidity suggests.",
    "radiator": "Don’t stand plants on or just above a radiator; a foot or two away the air is the room’s, right beside it it is hot and dry.",
    "baseboard": "Keep pots off the baseboard heaters and leaves out of the warm air rising from them.",
    "radiant_floor": "A pot on a heated floor has warmer roots than the room, and its soil dries from the bottom. Check the soil with a finger rather than by the calendar, or lift pots on feet.",
    "heat_pump": "Keep plants out of the indoor unit’s airflow; otherwise heat pumps are gentle on plants.",
    "wood_stove": "Keep plants well back from the stove. Stove-heated rooms swing from hot by day to cool by night, so a plant near a window can see both.",
    "space_heater": "Keep plants well away from the heater and out of its airflow, and don’t let it run beside a pot.",
    "unheated": "Nothing heats this space, so it follows the weather more than a heated room does. Watch the coldest nights.",
}

WINDOW_ADVICE = {
    "south": "A south window gives the most winter light. Plants that need bright light belong here; most can sit close to the glass from November to February.",
    "west": "A west window gives strong afternoon light. Good for most bright-light plants in winter.",
    "east": "An east window gives gentle morning light, and in winter that can be thin. Move light-hungry plants closer to the glass.",
    "north": "A north window gives the least light, and in winter it can be too little for most plants that flower or fruit. Keep them close to the glass or add a grow light.",
    "none": "No window: these plants depend on whatever light you give them. A grow light on a timer is the reliable way through winter.",
}


# --- psychrometrics ------------------------------------------------------------

def f_to_c(f: float) -> float:
    return (f - 32.0) * 5.0 / 9.0


def saturation_hpa(t_c: float) -> float:
    """Saturation vapour pressure over water, hPa (Magnus, WMO coefficients)."""
    return 6.112 * math.exp(17.62 * t_c / (243.12 + t_c))


def vapour_density(t_c: float, rh_pct: float) -> float:
    """Water vapour in the air, g/m³."""
    e_pa = saturation_hpa(t_c) * 100.0 * rh_pct / 100.0
    return e_pa / (461.5 * (t_c + 273.15)) * 1000.0


def rh_at(v_gm3: float, t_c: float) -> float:
    """The relative humidity, %, that `v_gm3` of water makes at `t_c`."""
    capacity = vapour_density(t_c, 100.0)
    return max(0.0, min(100.0, 100.0 * v_gm3 / capacity))


def moisture_excess(daily_mean_c: float) -> float:
    for upper, mean in EXCESS_BANDS:
        if daily_mean_c < upper:
            return mean
    return EXCESS_BANDS[-1][1]


# --- result shapes ---------------------------------------------------------------

@dataclass
class PlantNote:
    """One plant against this space on one axis."""
    axis: str          # night | day | cold | humidity | rest | light
    verdict: str       # fits | misfits | unknown | note
    sentence: str
    authorities: tuple[str, ...] = ()
    borrowed: bool = False


@dataclass
class PlantRow:
    plant_id: int
    name: str
    species: str
    notes: list[PlantNote] = field(default_factory=list)


def _note(axis: str, verdict: str, sentence: str, species: Species, *fields: str) -> PlantNote:
    borrowed = _borrowed(species, *fields)
    return PlantNote(axis, verdict, sentence + (BORROWED_LABEL if borrowed else ""),
                     _authorities(species, *fields), borrowed)


# --- the pieces -------------------------------------------------------------------

def missing_answers(area: GrowingArea) -> list[str]:
    """What the owner has not said that an estimate needs, as field names."""
    setting = token(area.indoor_setting)
    out = []
    if setting is None:
        out.append("indoor_setting")
    if area.day_temp_f is None:
        out.append("day_temp_f")
    if area.night_temp_f is None:
        out.append("night_temp_f")
    if setting == IndoorSetting.living_space.value and area.heat_source is None:
        out.append("heat_source")
    return out


def humidity_estimate(area: GrowingArea, weather: Optional[dict]) -> dict:
    """Estimated relative humidity by day and by night, or why there is none."""
    if area.humidifier and area.humidifier_target_pct is not None:
        pct = area.humidifier_target_pct
        return {
            "available": True, "basis": "humidifier",
            "day": {"low": pct, "mid": pct, "high": pct},
            "night": {"low": pct, "mid": pct, "high": pct},
            "line": f"Held near {pct}% by your humidifier, as long as it keeps up.",
            "sources": [],
        }
    if area.day_temp_f is None or area.night_temp_f is None:
        return {"available": False, "basis": None,
                "line": "Say how warm this space is kept, day and night, to estimate its humidity.",
                "sources": []}
    cur = (weather or {}).get("current") or {}
    t_out, rh_out = cur.get("temp_f"), cur.get("humidity_pct")
    if t_out is None or rh_out is None:
        return {"available": False, "basis": None,
                "line": ("The outdoor humidity isn’t available right now, and the estimate starts from it."
                         if weather else
                         "Add this space’s location to estimate its humidity from the weather outside."),
                "sources": []}

    days = (weather or {}).get("days") or []
    today = days[0] if days else {}
    hi, lo = today.get("high_f"), today.get("low_f")
    daily_mean_f = (hi + lo) / 2 if hi is not None and lo is not None else t_out
    v_out = vapour_density(f_to_c(t_out), rh_out)

    dwelling = token(area.indoor_setting) == IndoorSetting.living_space.value
    if dwelling:
        mean = moisture_excess(f_to_c(daily_mean_f))
        lows, mids, highs = max(0.0, mean - EXCESS_SD), mean, mean + EXCESS_SD
    else:
        lows = mids = highs = 0.0

    def at(temp_f: int) -> dict:
        t = f_to_c(temp_f)
        return {"low": round(rh_at(v_out + lows, t)),
                "mid": round(rh_at(v_out + mids, t)),
                "high": round(rh_at(v_out + highs, t))}

    day, night = at(area.day_temp_f), at(area.night_temp_f)
    if dwelling:
        line = (f"About {day['mid']}% by day ({day['low']}–{day['high']}%), "
                f"{night['mid']}% at night, with it {t_out}°F and {rh_out}% outside.")
    else:
        line = (f"At least {day['mid']}% by day and {night['mid']}% at night: the outdoor air "
                f"({t_out}°F, {rh_out}%) warmed to this space’s temperature.")
    return {
        "available": True, "basis": "dwelling_model" if dwelling else "outdoor_air_warmed",
        "day": day, "night": night, "line": line,
        "outdoor": {"temp_f": t_out, "humidity_pct": rh_out, "daily_mean_f": round(daily_mean_f)},
        "sources": [SOURCES["ilomets"]] if dwelling else [],
    }


def humidity_band(pct: Optional[int]) -> Optional[str]:
    """UGA's bands (HumidityNeed), read the other way: what a room is."""
    if pct is None:
        return None
    if pct < 30:
        return "dry"
    if pct < 40:
        return "dryish"
    if pct <= 60:
        return "comfortable"
    return "humid"


def light_line(area: GrowingArea, lat: Optional[float]) -> dict:
    from app.services.season.daylength import day_length_hours
    facing = token(area.window_facing)
    out: dict = {"facing": facing, "line": WINDOW_ADVICE.get(facing) if facing else None}
    if lat is not None:
        year = date.today().year
        out["winter_hours"] = round(day_length_hours(lat, date(year, 12, 21)), 1)
        out["summer_hours"] = round(day_length_hours(lat, date(year, 6, 21)), 1)
    return out


def seasonal_plan(area: GrowingArea, normals: Optional[dict],
                  weather: Optional[dict], plants: list[tuple[object, Species]]) -> Optional[dict]:
    """For a winter-only space: when its guests come in and go back out."""
    if token(area.indoor_use) != IndoorUse.winter_only.value:
        return None
    from app.services.season.normals import mmdd_text
    daily = (normals or {}).get("daily") or {}
    move_in, move_out = daily.get("fall_low50"), daily.get("spring_low50")
    steps = [
        {"text": f"Start cutting their light {LIGHT_STEP_DOWN} before they come in: move them into shade outdoors.",
         "source": SOURCES["psu_frost"]},
        {"text": "Look them over for pests, rinse the leaves, and soak each pot to the rim in lukewarm water for 15 minutes to flush what lives in the soil.",
         "source": SOURCES["psu_frost"]},
        {"text": f"Keep them away from your year-round plants for {QUARANTINE} once inside.",
         "source": SOURCES["psu_frost"]},
        {"text": "Expect some yellow leaves and leaf drop in the first weeks; shorter days alone set off hibiscus, ficus and citrus.",
         "source": SOURCES["umn"]},
        {"text": f"In spring, take them back out over {ACCLIMATE_OUT}, a few hours more each day.",
         "source": SOURCES["isu"]},
    ]
    soon = None
    for d in (weather or {}).get("days") or []:
        if d.get("low_f") is not None and d["low_f"] < MOVE_IN_F:
            soon = {"date": d["date"], "low_f": d["low_f"]}
            break
    # The warmest cold-damage line among the guests: the plant that has to
    # come in first decides when the move starts.
    lines = [(s.chill_damage_f, s) for _, s in plants if s.chill_damage_f is not None]
    first = max(lines, key=lambda x: x[0]) if lines else None
    return {
        "move_in_threshold_f": MOVE_IN_F,
        "move_in_typical": move_in, "move_in_text": mmdd_text(move_in) if move_in else None,
        "move_out_typical": move_out, "move_out_text": mmdd_text(move_out) if move_out else None,
        "forecast_cold": soon,
        "first_in": ({"name": first[1].common_name, "chill_damage_f": first[0]}
                     if first and first[0] > MOVE_IN_F else None),
        "steps": steps,
        "sources": [SOURCES["noaa"], SOURCES["umn"], SOURCES["psu_frost"], SOURCES["isu"]],
    }


def plant_notes(area: GrowingArea, species: Species, rh: dict) -> list[PlantNote]:
    """How this space's temperature and humidity sit against one species.

    Only resolved care fields are read (`night_f_min`, `day_f_min`,
    `day_f_max`, `chill_damage_f`, `humidity_need`, `cool_rest_note`); the
    legacy bands can be fabricated and are not."""
    notes: list[PlantNote] = []
    night, day = area.night_temp_f, area.day_temp_f
    setting = token(area.indoor_setting)

    if night is not None and species.chill_damage_f is not None and night <= species.chill_damage_f:
        notes.append(_note("cold", "misfits",
            f"Nights here ({night}°F) reach where cold damage starts for it ({species.chill_damage_f}°F).",
            species, "chill_damage_f"))
    elif night is not None and species.night_f_min is not None:
        if night < species.night_f_min:
            notes.append(_note("night", "misfits",
                f"Nights here ({night}°F) are cooler than the {species.night_f_min}°F it’s recorded as wanting.",
                species, "night_f_min"))
        else:
            notes.append(_note("night", "fits",
                f"Nights here ({night}°F) are warm enough for it (at least {species.night_f_min}°F).",
                species, "night_f_min"))

    if day is not None and setting != IndoorSetting.dormant_storage.value:
        if species.day_f_min is not None and day < species.day_f_min:
            notes.append(_note("day", "misfits",
                f"Days here ({day}°F) are cooler than the {species.day_f_min}°F it’s recorded as wanting.",
                species, "day_f_min"))
        elif species.day_f_max is not None and day > species.day_f_max:
            notes.append(_note("day", "misfits",
                f"Days here ({day}°F) are warmer than the {species.day_f_max}°F it’s recorded as tolerating.",
                species, "day_f_max"))

    need = token(species.humidity_need)
    if rh.get("available") and need in NEED_FLOOR_PCT and setting != IndoorSetting.dormant_storage.value:
        floor = NEED_FLOOR_PCT[need]
        mid = rh["day"]["mid"]
        if floor is None:
            notes.append(_note("humidity", "fits",
                "It’s recorded as doing well in dry air, so a dry winter room suits it.",
                species, "humidity_need"))
        elif mid < floor:
            notes.append(_note("humidity", "misfits",
                f"It’s recorded as wanting {need} humidity ({floor}% or more); this space runs about {mid}%.",
                species, "humidity_need"))
        else:
            notes.append(_note("humidity", "fits",
                f"It’s recorded as wanting {need} humidity, and this space runs about {mid}%.",
                species, "humidity_need"))

    if species.cool_rest_note:
        notes.append(_note("rest", "note",
            f"Recorded as wanting a cool rest: {species.cool_rest_note}", species, "cool_rest_note"))
    return notes


def _day(iso: str) -> str:
    """"Monday 14 December" from "2026-12-14"; the string itself if it isn't one."""
    try:
        d = date.fromisoformat(iso[:10])
    except (TypeError, ValueError):
        return iso
    return f"{d.strftime('%A')} {d.day} {d.strftime('%B')}"


def headline(area: GrowingArea, rh: dict, rows: list[PlantRow],
             seasonal: Optional[dict], missing: list[str]) -> str:
    """The one sentence the card leads with: the most consequential thing."""
    cold = [r for r in rows if any(n.axis == "cold" and n.verdict == "misfits" for n in r.notes)]
    if cold:
        return (f"{cold[0].name} is kept colder here than it can take."
                if len(cold) == 1 else f"{len(cold)} plants are kept colder here than they can take.")
    if seasonal and seasonal.get("forecast_cold"):
        fc = seasonal["forecast_cold"]
        return f"A {fc['low_f']}°F night is forecast for {_day(fc['date'])}: time to bring the winter guests in."
    if missing:
        return "Say how this space is kept to see its winter temperature and humidity."
    dry = [r for r in rows if any(n.axis == "humidity" and n.verdict == "misfits" for n in r.notes)]
    if dry:
        return (f"The air here is drier than {dry[0].name} likes."
                if len(dry) == 1 else f"The air here is drier than {len(dry)} of these plants like.")
    if rh.get("available"):
        band = humidity_band(rh["day"]["mid"])
        if band == "dry":
            return "Winter air here is dry. Plants from humid places will feel it first."
        return "Nothing here is kept outside what its plants are recorded as wanting."
    return "Nothing here is kept outside what its plants are recorded as wanting."


def assess(area: GrowingArea, weather: Optional[dict], normals: Optional[dict],
           plants: Iterable[tuple[object, Species]]) -> dict:
    """The whole indoor-climate read for one growing area.

    `plants` is (plant, species) pairs; a plant needs `id`, `nickname`."""
    plants = list(plants)
    if token(area.temp_exposure) != TempExposure.indoor.value:
        return {"applies": False}
    missing = missing_answers(area)
    rh = humidity_estimate(area, weather)
    heat = token(area.heat_source)
    seasonal = seasonal_plan(area, normals, weather, plants)

    rows: list[PlantRow] = []
    for plant, species in plants:
        notes = plant_notes(area, species, rh)
        if notes:
            rows.append(PlantRow(plant.id, plant.nickname or species.common_name,
                                 species.common_name, notes))
    # Worst first, as the misfit list orders: the plant with most against it.
    rows.sort(key=lambda r: (-sum(n.verdict == "misfits" for n in r.notes), r.name))

    setting = token(area.indoor_setting)
    storage = None
    if setting == IndoorSetting.dormant_storage.value:
        lo, hi = DORMANT_F
        night = area.night_temp_f
        storage = {
            "range_f": [lo, hi],
            "line": (f"Dormant storage wants {lo}–{hi}°F, dark, and soil kept nearly dry: "
                     "water lightly every few weeks, and check for rot."),
            "in_range": (None if night is None else lo <= night <= hi),
            "source": SOURCES["isu"],
        }

    return {
        "applies": True,
        "configured": not missing,
        "missing": missing,
        "setting": setting,
        "use": token(area.indoor_use),
        "temperature": {"day_f": area.day_temp_f, "night_f": area.night_temp_f},
        "humidity": {**rh, "band": humidity_band(rh["day"]["mid"]) if rh.get("available") else None},
        "heat": {"source": heat, "line": HEAT_ADVICE.get(heat) if heat else None,
                 "general": "Keep plants away from drafts, cold windows and heat vents.",
                 "sources": [SOURCES["illinois"]]},
        "light": light_line(area, area.lat),
        "storage": storage,
        "seasonal": seasonal,
        "plants": [
            {"plant_id": r.plant_id, "name": r.name, "species": r.species,
             "notes": [n.__dict__ | {"authorities": list(n.authorities)} for n in r.notes]}
            for r in rows
        ],
        "headline": headline(area, rh, rows, seasonal, missing),
        "winter_care": [
            {"text": "Water by the soil, not the calendar: more houseplants die in winter from too much water than too little.",
             "source": SOURCES["illinois"]},
            {"text": "Misting and pebble trays barely change the air; a humidifier and grouping plants do more.",
             "source": SOURCES["psu_humidity"]},
        ],
    }
