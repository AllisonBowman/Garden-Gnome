"""Who the candidate list may put forward, judged on the catalog that ships.

A fixture can say a rule is right; only the real tranche says which plants it
lets through. Commit 798f905 kept food crops NC State rates highly on the
list by exempting anything recorded as eaten, and Mayapple -- eaten for its
ripe fruit, highly poisonous everywhere else -- walked back on with them. So
this module seeds a scratch database the way a cold start does (app.data.seed,
then the claim sync over every verified batch) and pins, by name, which
high-severity plants the crop exception admits.
"""
import itertools
import shutil
from pathlib import Path

import pytest
from sqlmodel import Session, create_engine, delete, select

from app.models.models import (
    Authority, CareLog, CareSchedule, Claim, GrowingArea, Plant, Species,
    SpeciesTrait, SyncState,
)
from app.services import fit
from app.services.reviewed_hazards import (
    HIGH_POISON_SEVERITY, INVASIVE_IN_US, _key, high_poison_severity, invasive_in_us,
)
from app.services.toxicity import (
    describe, hazard_line, is_food_crop, never_put_forward, safety_of,
)

#: The crops NC State rates a high-severity poison for people that still
#: belong on a vegetable bed's list. A new name here is a product decision.
CROPS = {
    "Solanum tuberosum", "Solanum melongena", "Arachis hypogaea",
    "Physalis philadelphica", "Phaseolus lunatus",
}
#: Recorded as eaten, and never put forward: Mayapple is rated high by NC
#: State with only its ripe fruit eaten; the two Asian wisterias are tagged
#: invasive species on NC State's own pages.
NEVER = {"Podophyllum peltatum", "Wisteria floribunda", "Wisteria sinensis"}


@pytest.fixture(scope="module")
def catalog(migrated_db_url, tmp_path_factory):
    """The shipped catalog in a private database: seed, then claim sync."""
    from app.data import seed as seed_module
    from app.data.claims.sync import sync_catalog

    work = tmp_path_factory.mktemp("real") / "catalog.db"
    shutil.copy(Path(migrated_db_url.removeprefix("sqlite:///")), work)
    engine = create_engine(f"sqlite:///{work.as_posix()}")
    with Session(engine) as s:
        # Whatever other tests left in the shared database, gone.
        for model in (Claim, Authority, CareLog, CareSchedule, SpeciesTrait,
                      Plant, Species, SyncState):
            s.exec(delete(model))
        s.commit()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(seed_module, "engine", engine)
        mp.setattr(seed_module, "run_migrations", lambda: None)
        seed_module.seed()
    with Session(engine) as s:
        report = sync_catalog(s)
        assert not report.skipped
    session = Session(engine)
    yield session
    session.close()
    engine.dispose()


def _species(session) -> dict[str, Species]:
    return {sp.scientific_name: sp for sp in session.exec(select(Species)).all()}


def _beds(goals):
    for sun, surface in itertools.product(
            ["full_sun", "partial_sun", "shade"],
            ["in_ground_bed", "raised_bed", "containers"]):
        yield GrowingArea(name="bed", temp_exposure="outdoor", shelter="exposed",
                          sun_exposure=sun, surface=surface, goals=goals)


def _candidate_names(session, area) -> set[str]:
    return {c.species.scientific_name
            for c in fit.candidates(session.exec(select(Species)).all(), area)}


def test_the_crop_exception_admits_exactly_the_five_crops(catalog):
    """Across the whole tranche: every species a source rates high or fatal
    for people that is still allowed on a list is one of the five crops."""
    admitted = set()
    for name, sp in _species(catalog).items():
        safety = safety_of(sp)
        if never_put_forward(safety.toxicity, safety.evidence) \
                and not fit.never_a_candidate(sp):
            admitted.add(name)
    assert admitted == CROPS


@pytest.mark.parametrize("goals", [None, ["edible"]])
def test_crops_stay_and_mayapple_and_wisteria_stay_out_whatever_the_goals(
        catalog, goals):
    """The exception does not read the bed's goals: a bed that asked for
    nothing gets the crops too, and one that asked for food does not get
    Mayapple back."""
    offered: set[str] = set()
    for area in _beds(goals):
        offered |= _candidate_names(catalog, area)
    assert CROPS <= offered, CROPS - offered
    assert not NEVER & offered, NEVER & offered


def test_mayapple_is_recorded_as_eaten_and_still_ruled_out(catalog):
    mayapple = _species(catalog)["Podophyllum peltatum"]
    assert mayapple.is_edible is True
    assert not is_food_crop(mayapple.scientific_name)
    assert fit.never_a_candidate(mayapple)


def test_taro_is_not_a_crop_the_exception_knows_and_is_rated_medium(catalog):
    """Taro (Colocasia esculenta) is eaten only cooked ("Poisonous until
    cooked") and the exception does not know it as a crop, so a high rating
    would take it off the list. NC State rates it Medium, the same as
    tomato, so the high-severity rule does not reach it: it is offered with
    its hazard line and its edibility note, like tomato."""
    taro = _species(catalog)["Colocasia esculenta"]
    safety = safety_of(taro)
    assert not is_food_crop(taro.scientific_name)
    assert safety.evidence.edibility_conditional
    assert safety.evidence.rating == "medium"
    assert not never_put_forward(safety.toxicity, safety.evidence)


# --- the hand-reviewed lists (app/services/reviewed_hazards.py) -----------------

def test_no_reviewed_invasive_or_high_poison_plant_is_offered_outdoors(catalog):
    offered: set[str] = set()
    for area in _beds(None):
        offered |= _candidate_names(catalog, area)
    bad = {n for n in offered if invasive_in_us(n) or high_poison_severity(n)}
    assert not bad
    assert len(offered) > 500, "the lists take off a few plants, not the catalog"


def test_every_reviewed_name_is_a_plant_in_the_catalog(catalog):
    """A misspelt entry would protect nobody and say nothing about it."""
    names = _species(catalog)
    assert {k for k in map(_key, names) if k in INVASIVE_IN_US} == set(INVASIVE_IN_US)
    assert sum(high_poison_severity(n) for n in names) == len(HIGH_POISON_SEVERITY)


def test_an_invasive_houseplant_is_ruled_out_of_a_bed_and_not_of_a_room(catalog):
    umbrella = _species(catalog)["Heptapleurum actinophyllum"]
    assert umbrella.is_houseplant is True
    room = GrowingArea(name="room", temp_exposure="indoor")
    assert fit.never_a_candidate(umbrella)
    assert fit.never_a_candidate(umbrella, next(_beds(None)))
    assert not fit.never_a_candidate(umbrella, room)
    # Poison is no safer indoors.
    assert fit.never_a_candidate(_species(catalog)["Cycas revoluta"], room)


def test_sago_palm_does_not_carry_the_line_mint_does(catalog):
    names = _species(catalog)
    line = {n: hazard_line(safety_of(names[n]).toxicity)
            for n in ("Cycas revoluta", "Convallaria majalis", "Nerium oleander",
                      "Mentha spicata")}
    assert line["Mentha spicata"] == "Toxic to pets and people."
    for n in ("Cycas revoluta", "Convallaria majalis"):
        assert line[n].startswith("Seriously toxic to cats and dogs"), n
    assert line["Nerium oleander"].startswith("Seriously toxic to cats, dogs"), line
    text = describe(safety_of(names["Cycas revoluta"]).toxicity, "Sago Palm")
    assert text.startswith("⚠️ Seriously toxic to cats and dogs")
    assert "liver failure" in text and "1-888-426-4435" in text
    assert "Do not wait for symptoms." in text


@pytest.mark.parametrize("name", [
    "Berberis thunbergii 'Crimson Pygmy'", "Lonicera x heckrottii",
    "Lonicera ×heckrottii", "Pyrus calleryana 'Bradford'", "Cenchrus alopecuroides"])
def test_cultivars_hybrids_and_synonyms_meet_the_same_entry(name):
    assert invasive_in_us(name)


def test_a_native_relative_is_not_caught_by_its_genus():
    for name in ("Lonicera sempervirens", "Wisteria frutescens", "Morus rubra", "", None):
        assert not invasive_in_us(name)
