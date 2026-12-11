"""Indoor climate: how a heated room, a cool room and a garage are kept.

The estimate is only as honest as what it refuses to guess. These tests pin
the physics (warming outdoor air dries it), the measured moisture excess, the
refusals (no thermostat, no estimate), and the sentences that compare a plant
against the space using only resolved, cited fields.
"""
from types import SimpleNamespace

import pytest

from app.models.models import GrowingArea, Species
from app.services import indoor_climate as ic


def area(**kw):
    base = dict(name="Living room", temp_exposure="indoor",
                indoor_setting="living_space", indoor_use="year_round",
                heat_source="forced_air", day_temp_f=68, night_temp_f=62)
    base.update(kw)
    return GrowingArea(**base)


WINTER = {"current": {"temp_f": 25, "humidity_pct": 70},
          "days": [{"date": "2026-12-12", "high_f": 30, "low_f": 20}]}


def species(**kw):
    s = Species(common_name=kw.pop("common_name", "Test plant"),
                scientific_name="Testus plantus", **kw)
    return s


def plant(pid=1, nickname="Fern"):
    return SimpleNamespace(id=pid, nickname=nickname)


# --- physics -------------------------------------------------------------------

def test_saturation_matches_the_tables():
    # 20 °C holds ~17.3 g/m³ of water; 0 °C ~4.85.
    assert ic.vapour_density(20, 100) == pytest.approx(17.3, abs=0.1)
    assert ic.vapour_density(0, 100) == pytest.approx(4.85, abs=0.05)


def test_warming_winter_air_without_adding_water_makes_it_dry():
    v = ic.vapour_density(ic.f_to_c(25), 70)
    assert ic.rh_at(v, ic.f_to_c(68)) == pytest.approx(15, abs=1)


def test_the_measured_excess_follows_the_outdoor_temperature():
    assert ic.moisture_excess(-10) == 2.8
    assert ic.moisture_excess(10) == 1.4
    assert ic.moisture_excess(25) == 0.3


# --- humidity estimate -------------------------------------------------------------

def test_a_heated_room_in_winter_lands_near_thirty_percent_with_a_range():
    rh = ic.humidity_estimate(area(), WINTER)
    assert rh["available"] and rh["basis"] == "dwelling_model"
    assert 25 <= rh["day"]["mid"] <= 35
    assert rh["day"]["low"] < rh["day"]["mid"] < rh["day"]["high"]
    # A cooler night holds the same water closer to saturation.
    assert rh["night"]["mid"] > rh["day"]["mid"]
    assert rh["sources"][0]["url"].startswith("https://core.ac.uk")


def test_a_cool_room_gets_only_the_floor_not_a_dwelling_figure():
    rh = ic.humidity_estimate(area(indoor_setting="cool_room", day_temp_f=55,
                                   night_temp_f=45), WINTER)
    assert rh["basis"] == "outdoor_air_warmed"
    assert rh["day"]["low"] == rh["day"]["mid"] == rh["day"]["high"]
    assert rh["sources"] == []


def test_no_thermostat_means_no_estimate():
    rh = ic.humidity_estimate(area(day_temp_f=None), WINTER)
    assert rh["available"] is False
    assert "how warm" in rh["line"]


def test_no_weather_says_what_it_lacks():
    assert ic.humidity_estimate(area(), None)["available"] is False
    assert "location" in ic.humidity_estimate(area(), None)["line"]


def test_a_humidifier_setting_is_the_owners_number():
    rh = ic.humidity_estimate(area(humidifier=True, humidifier_target_pct=45), WINTER)
    assert rh["basis"] == "humidifier" and rh["day"]["mid"] == 45


# --- what is missing ------------------------------------------------------------------

def test_an_unanswered_area_lists_what_to_answer_and_guesses_nothing():
    out = ic.assess(GrowingArea(name="Den", temp_exposure="indoor"), WINTER, None, [])
    assert out["applies"] and not out["configured"]
    assert set(out["missing"]) == {"indoor_setting", "day_temp_f", "night_temp_f"}
    assert out["temperature"] == {"day_f": None, "night_f": None}
    assert out["humidity"]["available"] is False


def test_an_outdoor_area_does_not_apply():
    assert ic.assess(GrowingArea(name="Bed", temp_exposure="outdoor"), WINTER, None, []) == {"applies": False}


# --- plants against the space ----------------------------------------------------------

def test_a_humid_lover_in_a_dry_room_is_named():
    fern = species(common_name="Maidenhair fern", humidity_need="high")
    out = ic.assess(area(), WINTER, None, [(plant(), fern)])
    notes = out["plants"][0]["notes"]
    assert notes[0]["axis"] == "humidity" and notes[0]["verdict"] == "misfits"
    assert "drier than Fern" in out["headline"]


def test_a_cactus_is_fine_in_dry_air():
    cactus = species(humidity_need="low")
    out = ic.assess(area(), WINTER, None, [(plant(), cactus)])
    assert out["plants"][0]["notes"][0]["verdict"] == "fits"


def test_a_night_setback_below_the_cold_damage_line_leads_the_card():
    tropical = species(chill_damage_f=55)
    out = ic.assess(area(night_temp_f=52), WINTER, None, [(plant(nickname="Croton"), tropical)])
    assert out["plants"][0]["notes"][0]["axis"] == "cold"
    assert out["headline"].startswith("Croton is kept colder")


def test_nights_are_compared_with_the_resolved_minimum_only():
    s = species(night_f_min=65, temp_f_min=40)  # legacy band ignored
    notes = ic.plant_notes(area(night_temp_f=60), s, {"available": False})
    assert notes[0].axis == "night" and notes[0].verdict == "misfits"
    assert ic.plant_notes(area(night_temp_f=60), species(temp_f_min=70), {"available": False}) == []


def test_a_borrowed_value_says_so():
    s = species(night_f_min=65, care_provenance={"night_f_min": "genus_inferred"})
    note = ic.plant_notes(area(night_temp_f=60), s, {"available": False})[0]
    assert note.borrowed and note.sentence.endswith(ic.BORROWED_LABEL)


def test_a_cool_rest_is_passed_on():
    s = species(cool_rest_note="50–55°F nights in winter to set buds")
    notes = ic.plant_notes(area(), s, {"available": False})
    assert notes[-1].axis == "rest" and "set buds" in notes[-1].sentence


# --- winter guests and storage ---------------------------------------------------------

NORMALS = {"daily": {"fall_low50": "10-03", "spring_low50": "05-18"}}


def test_winter_guests_get_typical_dates_and_steps():
    out = ic.assess(area(indoor_use="winter_only"), WINTER, NORMALS, [])
    seasonal = out["seasonal"]
    assert seasonal["move_in_text"] == "3 October"
    assert seasonal["move_out_text"] == "18 May"
    assert len(seasonal["steps"]) == 5
    assert seasonal["forecast_cold"]["low_f"] == 20
    assert out["headline"].startswith("A 20°F night is forecast for Saturday 12 December")


def test_the_most_tender_guest_decides_when_the_move_starts():
    guests = [(plant(1), species(common_name="Mandevilla", chill_damage_f=55)),
              (plant(2), species(common_name="Rosemary", chill_damage_f=30))]
    seasonal = ic.seasonal_plan(area(indoor_use="winter_only"), NORMALS, None, guests)
    assert seasonal["first_in"] == {"name": "Mandevilla", "chill_damage_f": 55}


def test_year_round_spaces_have_no_seasonal_plan():
    assert ic.assess(area(), WINTER, NORMALS, [])["seasonal"] is None


def test_dormant_storage_checks_its_range():
    out = ic.assess(area(indoor_setting="dormant_storage", heat_source="unheated",
                         day_temp_f=48, night_temp_f=42), WINTER, None, [])
    assert out["storage"]["in_range"] is True
    out = ic.assess(area(indoor_setting="dormant_storage", day_temp_f=40,
                         night_temp_f=30), WINTER, None, [])
    assert out["storage"]["in_range"] is False


def test_heat_and_window_advice_follow_the_answers():
    out = ic.assess(area(window_facing="north"), WINTER, None, [])
    assert "registers" in out["heat"]["line"]
    assert "grow light" in out["light"]["line"]


def test_winter_daylight_comes_from_the_latitude():
    out = ic.assess(area(lat=45.0, lng=-93.0), WINTER, None, [])
    assert 8.5 < out["light"]["winter_hours"] < 9.2
    assert out["light"]["summer_hours"] > 15
