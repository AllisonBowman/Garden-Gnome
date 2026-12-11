from datetime import datetime, date
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import (
    JSON, CheckConstraint, Column, DateTime, Index, Integer, LargeBinary,
    UniqueConstraint, text,
)
from sqlmodel import SQLModel, Field, Relationship


def _utc_naive(**kwargs):
    """A datetime column that stores naive UTC, as every one here always has.

    Every timestamp in this schema is written with `datetime.utcnow()` and read
    back naive from SQLite, and the code compares them that way (token expiry,
    the census, care-log ordering). SQLModel 0.0.47 changed what a bare
    `datetime` field maps to: a UTC-aware column type that refuses a naive
    value outright -- CI picked it up through the unpinned `sqlmodel>=` in
    requirements.txt and 60 tests failed on their first insert. Making every
    timestamp aware instead would change the stored representation and break
    each comparison against a value already in the database. Naming the column
    type keeps the schema exactly what it was on every SQLModel version."""
    return Field(sa_type=DateTime(timezone=False), **kwargs)


class MaturityStage(str, Enum):
    seedling = "seedling"
    juvenile = "juvenile"
    mature = "mature"
    flowering = "flowering"


class LightNeed(str, Enum):
    low = "low"
    medium = "medium"
    bright_indirect = "bright_indirect"
    direct = "direct"


class CareType(str, Enum):
    water = "water"
    fertilize = "fertilize"
    mist = "mist"
    prune = "prune"
    repot = "repot"
    rotate = "rotate"
    clean = "clean"
    other = "other"


class CareOutcome(str, Enum):
    """What a care to-do actually ended in.

    The reminder's verb is *check*, not *do* — so "I looked and it didn't
    need doing" is a first-class result, not a dismissal. A null outcome on
    old rows means the log predates outcomes; the action was done.
    """

    watered = "watered"
    checked_not_needed = "checked_not_needed"
    repotted = "repotted"
    top_dressed = "top_dressed"
    checked_fine = "checked_fine"


# Which outcomes make sense for which action. Actions absent here take no
# outcome at all — a pruning is just a pruning.
OUTCOMES_BY_ACTION: dict[CareType, set[CareOutcome]] = {
    CareType.water: {CareOutcome.watered, CareOutcome.checked_not_needed},
    CareType.repot: {
        CareOutcome.repotted,
        CareOutcome.top_dressed,
        CareOutcome.checked_fine,
    },
}


class SoilMoisture(str, Enum):
    dry = "dry"
    moist = "moist"
    wet = "wet"


class LeafCondition(str, Enum):
    healthy = "healthy"
    yellowing = "yellowing"
    browning = "browning"
    wilting = "wilting"
    pest_damage = "pest_damage"
    dropping = "dropping"


class GrowingAreaType(str, Enum):
    home = "home"
    nursery = "nursery"
    community_garden = "community_garden"  # plan's "community_plot" maps here
    conservation = "conservation"
    research = "research"
    # Added 2026-07-15 (auth plan decision 1) — per-user growing areas
    balcony = "balcony"
    greenhouse = "greenhouse"
    other = "other"


# --- GrowingArea real estate (fit feature) ---
# What the gardener actually has to plant into. Distinct from the climate
# characteristics below, which say how much weather reaches the space; these
# say how much space there is and what it is for.

class GrowingSurface(str, Enum):
    """What a plant would physically sit in here.

    The distinction the catalog can act on is rooting volume and soil control:
    a bed is whatever soil is already there and effectively unlimited depth, a
    container is a mix of the owner's choosing and a hard floor a few inches
    down. `pond_or_water` is neither, which is why it is not "a container with
    wet soil"."""
    in_ground_bed = "in_ground_bed"
    raised_bed = "raised_bed"
    containers = "containers"
    windowsill = "windowsill"
    shelf_or_floor = "shelf_or_floor"   # indoors, off the sill — a plant stand
    hanging = "hanging"
    greenhouse_bench = "greenhouse_bench"
    pond_or_water = "pond_or_water"


class GrowingGoal(str, Enum):
    """What the gardener wants out of the space.

    A goal narrows recommendations; it never loosens them. Nothing here can
    make a species fit a space it does not fit."""
    edible = "edible"              # herbs, veg, fruit — grown to eat
    low_upkeep = "low_upkeep"      # tolerates being left alone
    pollinators = "pollinators"    # feeds bees, butterflies, hummingbirds


# --- GrowingArea climate characteristics (weather feature) ---
# These describe how much the outside world reaches a plant, so weather-driven
# advice applies only where it makes sense (an exposed balcony, not a desk).

class Shelter(str, Enum):
    sheltered = "sheltered"      # roofed/indoors — rain and wind don't reach it
    partial = "partial"          # covered balcony/porch — some exposure
    exposed = "exposed"          # open to the sky — full rain and wind


class TempExposure(str, Enum):
    indoor = "indoor"            # climate-controlled; stable ambient temperature
    outdoor = "outdoor"          # experiences the outside air temperature


class SunExposure(str, Enum):
    full_sun = "full_sun"        # 6+ hours of direct sun
    partial_sun = "partial_sun"  # 3–6 hours
    shade = "shade"              # under 3 hours of direct sun


# --- Indoor climate (0032) -------------------------------------------------
# How an indoor space is kept, so its temperature and winter humidity can be
# estimated instead of assumed "stable". New vocabularies in new enums: the
# three above are frozen for the 1.1.x client (PLAN.md D20). Every column that
# uses these is nullable -- an unset value is "nobody has said", and the
# estimate says so rather than inventing a thermostat.

class IndoorSetting(str, Enum):
    """What kind of indoor space it is, which decides which model applies."""
    living_space = "living_space"        # heated rooms people live in
    cool_room = "cool_room"              # sunroom, enclosed porch, cool spare room
    dormant_storage = "dormant_storage"  # garage, cellar: dark, cool, near freezing


class IndoorUse(str, Enum):
    """Who lives here: plants that stay all year, or outdoor plants wintering."""
    year_round = "year_round"
    winter_only = "winter_only"


class HeatSource(str, Enum):
    """How the space is heated. Changes where a plant can safely stand more
    than it changes the room's average: hot dry air from a register or a
    stove reaches a plant beside it, not the plant across the room."""
    forced_air = "forced_air"
    radiator = "radiator"
    baseboard = "baseboard"
    radiant_floor = "radiant_floor"
    heat_pump = "heat_pump"
    wood_stove = "wood_stove"
    space_heater = "space_heater"
    unheated = "unheated"


class WindowFacing(str, Enum):
    """The main window's direction -- the single biggest thing about indoor
    light in winter, and the one a person can answer without a meter."""
    north = "north"
    east = "east"
    south = "south"
    west = "west"
    none = "none"


# --- Land stewardship (PLAN.md section 5) -----------------------------------
# New vocabularies live in new enums. The ones the 1.1.x client reads above
# are frozen (PLAN.md D20).

class PinSource(str, Enum):
    owner_pin = "owner_pin"              # the owner placed it on the aerial image
    device_location = "device_location"  # the phone's location, confirmed by the owner


class FrostBias(str, Enum):
    """The owner's "frost comes earlier / later here than the forecast says"."""
    earlier = "earlier"
    later = "later"


class LotContent(str, Enum):
    """Answers to "What's on your lot?" (PLAN.md D19). Stored on the property."""
    trees_that_drop_leaves = "trees_that_drop_leaves"
    evergreens = "evergreens"
    shrubs = "shrubs"
    lawn = "lawn"
    garden_beds = "garden_beds"
    potted_plants = "potted_plants"
    vegetables = "vegetables"
    mostly_paved = "mostly_paved"


class VegetationType(str, Enum):
    """What grows in a zone (PLAN.md D18). Potted plants are not a zone type."""
    tree = "tree"
    shrub = "shrub"
    grass = "grass"
    garden_bed = "garden_bed"
    bare_hardscape = "bare_hardscape"


class LeafHabit(str, Enum):
    drops_leaves = "drops_leaves"
    evergreen = "evergreen"
    mixed = "mixed"


class BoundarySource(str, Enum):
    default = "default"  # the approximate square around the pin, a guess
    owner = "owner"      # a box the owner drew


class ReadingLevel(str, Enum):
    """Internal confidence (PLAN.md D17). Shown to the owner in plain words."""
    high = "high"
    medium = "medium"
    low = "low"
    unknown = "unknown"


class ReadingProvenance(str, Enum):
    public_map = "public_map"
    modelled = "modelled"
    default = "default"


class OverrideMethod(str, Enum):
    tap = "tap"
    measured = "measured"
    old_client_edit = "old_client_edit"  # a sun edit through /growing-areas


class AuthProvider(str, Enum):
    apple = "apple"
    google = "google"


class WaterRegime(str, Enum):
    """How a species wants its medium managed — the species-level fact.

    This is the unit horticultural authorities actually publish. A day count is
    an estimate over pot, medium and light, which is why it lives beside this
    rather than instead of it (plan 2.1).
    """
    keep_moist = "keep_moist"
    keep_barely_moist = "keep_barely_moist"
    dry_surface_between = "dry_surface_between"
    dry_thoroughly_between = "dry_thoroughly_between"


class HumidityNeed(str, Enum):
    """UGA's bands: below 20% low, 40-50% average, above 50% high.

    A category, not a percentage — sources that publish a per-species number
    disagree by up to 40 points, and no user can act on the difference.
    """
    low = "low"
    average = "average"
    high = "high"


class SoilBase(str, Enum):
    standard_potting = "standard_potting"
    chunky_aroid = "chunky_aroid"
    cactus_succulent = "cactus_succulent"
    ericaceous = "ericaceous"
    orchid_bark = "orchid_bark"
    african_violet = "african_violet"
    semi_hydro = "semi_hydro"
    garden_bed = "garden_bed"


class SoilDrainage(str, Enum):
    fast = "fast"
    moderate = "moderate"
    moisture_retentive = "moisture_retentive"


class FertilizeStrength(str, Enum):
    full = "full"
    half = "half"
    quarter = "quarter"


class CareDataStatus(str, Enum):
    """How well-backed a species' care values are.

    A property of the data, and deliberately not the same thing as
    `ReviewStatus`, which is where a row sits in the operator's workflow. A row
    can be `approved` by validation and still `inferred`.
    """
    sourced = "sourced"      # at least one value cited to this species
    inferred = "inferred"    # has values, but every one is borrowed from genus
    none = "none"            # nothing to say


class OutdoorSunExposure(str, Enum):
    """The outdoor duration scale, kept strictly separate from indoor intensity.

    There is no valid transformation from hours of direct sun to interior light
    level; mapping one onto the other is what made 77% of the imported catalog
    claim `direct`. Stored so it is never mapped inward (plan 2.3).
    """
    full_sun = "full_sun"
    part_sun = "part_sun"
    part_shade = "part_shade"
    full_shade = "full_shade"


class SpeciesSource(str, Enum):
    curated = "curated"            # hand-written original catalog
    perenual = "perenual"          # mapped from the Perenual API
    llm_generated = "llm_generated"  # drafted by /species/generate — heavier review
    claims = "claims"              # minted from the verified claim tranche (ADR 0005)


class ReviewStatus(str, Enum):
    approved = "approved"          # passed automated validation
    needs_review = "needs_review"  # flagged by validation; in the review queue
    verified = "verified"          # manually cross-checked against an authority


class User(SQLModel, table=True):
    """An account holder. Social login only — no password column by design.

    Note: the table is named `user`, a reserved word in Postgres; SQLAlchemy
    quotes identifiers so it works, but consider renaming at the Postgres move.
    """
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    email: Optional[str] = Field(default=None, index=True)
    display_name: Optional[str] = None
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    last_login_at: Optional[datetime] = _utc_naive(default=None)
    # Account deletion is HARD: DELETE /me removes this row and cascades
    # (see auth.delete_me; locked by test_account_deletion). This column is
    # kept as a defensive soft-deactivation guard — get_current_user, sign-in,
    # and the census export already reject/exclude any user whose deleted_at is
    # set — so a future soft-deactivation path would be safe by construction.
    # Nothing sets it today, so it is always None.
    deleted_at: Optional[datetime] = _utc_naive(default=None)
    # Census participation is per-user consent, default OFF (privacy decision
    # 2026-07-15). Export/sync include only opted-in users' data.
    census_opt_in: bool = Field(default=False)

    identities: list["AuthIdentity"] = Relationship(
        back_populates="user", cascade_delete=True)
    refresh_tokens: list["RefreshToken"] = Relationship(
        back_populates="user", cascade_delete=True)
    plants: list["Plant"] = Relationship(back_populates="user")
    growing_areas: list["GrowingArea"] = Relationship(back_populates="user")


class AuthIdentity(SQLModel, table=True):
    """One provider login (apple/google) linked to a User.

    A user may hold several identities (Apple + Google) but each provider
    subject maps to exactly one user — unique(provider, provider_sub)."""
    __table_args__ = (UniqueConstraint("provider", "provider_sub"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    provider: AuthProvider
    provider_sub: str
    email_at_signup: Optional[str] = None
    # Apple refresh token (Fernet-encrypted) — needed only to revoke the
    # user's Apple session on account deletion (App Store 5.1.1(v))
    apple_refresh_token_enc: Optional[str] = None
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    user: Optional[User] = Relationship(back_populates="identities")


class RefreshToken(SQLModel, table=True):
    """Opaque rotating refresh token, stored as a sha256 hash only.

    family_id groups a rotation chain; if a revoked token is presented again
    (reuse detection), the whole family is revoked — see Phase 3."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    token_hash: str = Field(unique=True)
    family_id: str = Field(default_factory=lambda: str(uuid4()), index=True)
    expires_at: datetime = _utc_naive()
    revoked_at: Optional[datetime] = _utc_naive(default=None)
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    user: Optional[User] = Relationship(back_populates="refresh_tokens")


class Species(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    common_name: str = Field(index=True)
    scientific_name: str = Field(index=True)
    # The tranche's accepted name when it differs from `scientific_name`, so
    # that `scientific_name_accepted or scientific_name` is always exactly a
    # `Claim.subject` and the resolver can find a row's evidence. Never a
    # rename: users' plants and toxicity.lookup key on `scientific_name`. Set
    # only by the claim sync (sync.py).
    scientific_name_accepted: Optional[str] = Field(default=None, index=True)

    # The legacy care columns. Nullable since 0015: a row minted from the
    # claim tranche (ADR 0005) has nothing to put here, and a value invented
    # to satisfy NOT NULL would be exactly the synthetic data plan 3.4
    # retires. `toxic_to_pets` null means "no record" -- never "safe"
    # (ADR 0002); the toxicity sentence already says so.
    light_need: Optional[LightNeed] = None
    humidity_pct_min: Optional[int] = None
    humidity_pct_max: Optional[int] = None
    temp_f_min: Optional[int] = None
    temp_f_max: Optional[int] = None
    soil_type: Optional[str] = None
    toxic_to_pets: Optional[bool] = None
    care_notes: str = ""

    # --- Phase 2 care fields (plan 2.1-2.7) ------------------------------
    # Every one is Optional, and that is the point: the tranche fills them
    # sparsely (night_f_max on 3 of 40 researched species) because that is how
    # much the sources actually say. A NOT NULL here would reintroduce exactly
    # the fabrication Phase 1 removed.
    #
    # The legacy columns above (light_need, humidity_pct_*, temp_f_*, soil_type)
    # are deliberately left in place: 1,900 rows carry them and the app reads
    # them today. Retiring them is the catalog-shrink pass, plan 3.4.

    # Light as two independent axes — ambient intensity in footcandles, and
    # direct-beam tolerance. Pothos and Peace Lily share an intensity need and
    # differ on beam hours, and that difference is what scorches leaves.
    light_fc_min: Optional[int] = None
    light_fc_good: Optional[int] = None
    direct_sun_hours_max: Optional[float] = None
    outdoor_sun_exposure: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))

    # Water: the regime is the fact, the day counts are an estimate that
    # carries its own assumptions in water_estimate_basis.
    water_regime: Optional[WaterRegime] = None
    water_dry_down_target: Optional[str] = None
    water_check_depth_cm: Optional[float] = None
    water_growing_days_est: Optional[int] = None
    water_dormant_days_est: Optional[int] = None
    water_estimate_basis: Optional[str] = None

    humidity_need: Optional[HumidityNeed] = None

    # Temperature as four separate concepts. One flat band silently instructs
    # the user to prevent flowering in anything needing a cool rest.
    day_f_min: Optional[int] = None
    day_f_max: Optional[int] = None
    night_f_min: Optional[int] = None
    night_f_max: Optional[int] = None
    chill_damage_f: Optional[int] = None
    cool_rest_note: Optional[str] = None

    soil_base: Optional[SoilBase] = None
    soil_drainage: Optional[SoilDrainage] = None
    soil_ph_min: Optional[float] = None
    soil_ph_max: Optional[float] = None

    # Interval without a season is how a reminder ends up firing in December.
    fertilize_active_months: Optional[list[int]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    fertilize_interval_days: Optional[int] = None
    fertilize_strength: Optional[FertilizeStrength] = None

    # The sentence a person should read. `toxic_to_pets` stays the raw flag.
    toxicity_detail: Optional[str] = None

    # Derived by the recompute, never typed in. `care_provenance` maps each
    # resolved field to "sourced" or "genus_inferred" -- ADR 0002 requires an
    # inherited value to be labelled wherever it is shown. `resolver_version`
    # makes staleness a query when the rules change.
    care_data_status: Optional[CareDataStatus] = None
    care_provenance: Optional[dict] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    resolver_version: Optional[str] = None
    # Who said so: one entry per (authority, page) whose claim won a resolved
    # field -- `{"authority", "url", "fields", "inferred"}` -- materialised by
    # the recompute from the winning claims. Name, link and field names only;
    # the quote stays in `claim` (ADR 0003).
    care_sources: Optional[list] = Field(
        default=None, sa_column=Column(JSON, nullable=True))

    # --- Fit fields (0019) -----------------------------------------------
    # What a growing area is matched against. All nullable, and all but one
    # harmless: a wrong height crowds a border, it does not kill anything, so
    # these resolve by tier through disagreement and may be borrowed from the
    # genus (labelled, ADR 0002) -- which for mature size is the right
    # default, since congeners differ far less in size than in toxicity. The
    # one is `is_edible`: telling someone a plant is food can poison them, so
    # it is harm-capable and never borrowed (ADR 0008).

    # Whether sources describe this as a plant grown indoors. The best-covered
    # thing the catalog knows about where a plant can live: researchers have
    # recorded it since b1, and 0019 promoted it from bookkeeping to a claim.
    is_houseplant: Optional[bool] = None
    # Grown to eat, and recorded as feeding pollinators. Both empty when 0019
    # landed -- nothing in the existing corpus cites either -- and filled in as
    # batches are re-researched.
    is_edible: Optional[bool] = None
    attracts_pollinators: Optional[bool] = None
    # A climber (0020). Where true, the mature height below is the REACH the
    # source publishes -- how far the vine runs given something to climb --
    # not a stature it holds on its own, and everything that shows it says
    # "climbs to" rather than "reaches".
    climbs: Optional[bool] = None

    # Mature size in inches, as a range because that is how sources publish it
    # ("3 to 6 feet"). The max is what decides whether a plant outgrows a
    # space; the min is what says it will not look lost in one. A single
    # number would make the researcher pick an end and hide that they had.
    mature_height_in_min: Optional[float] = None
    mature_height_in_max: Optional[float] = None
    mature_spread_in_min: Optional[float] = None
    mature_spread_in_max: Optional[float] = None

    # The lowest outdoor temperature this species is recorded as tolerating,
    # in degrees F -- what USDA PLANTS publishes as "Temperature, Minimum
    # (°F)", and the one field that authority is scoped to (authorities.py,
    # ADR 0006). A survival floor, not `chill_damage_f`: that is where cold
    # damage begins in cultivation, and the two can sit tens of degrees apart
    # on one plant. Most of the catalog is grown indoors and will carry null
    # here, which is correct -- a windowsill Monstera never faces a winter.
    outdoor_temp_min_f: Optional[float] = None

    # Provenance + review trail for catalog expansion
    source: SpeciesSource = SpeciesSource.curated
    source_ref: str = ""           # e.g. Perenual species id, for traceability
    review_status: ReviewStatus = ReviewStatus.approved
    review_note: str = ""          # citation from manual verification (source + URL)

    plants: list["Plant"] = Relationship(back_populates="species")
    care_schedules: list["CareSchedule"] = Relationship(back_populates="species")
    traits: list["SpeciesTrait"] = Relationship(back_populates="species")

    @property
    def humidity_sourced(self) -> bool:
        """Whether this row's humidity numbers came from a real source.

        The Perenual import had no humidity field; every imported row derives
        its percentages from a watering category and carries a
        `humidity_source` trait saying so (present on all imports, absent on
        all curated rows). Numbers derived that way are not facts, and no
        surface should present them as facts — the advisor omits them, the
        detail screen hides the stat, and the Almanac stops sorting on them.

        Touching `self.traits` lazy-loads when the relation isn't already in
        memory — fine for single-species paths; the list endpoint computes
        this in one query instead (see `list_species`)."""
        return all(t.trait != "humidity_source" for t in self.traits)

    @property
    def toxicity_description(self) -> str:
        """A plain-language toxicity sentence, generated from what we know.

        A property rather than a column: it is derived, so it can improve as the
        nuance table does without a migration, and every endpoint that returns a
        Species picks it up automatically. `toxic_to_pets` stays as the raw flag
        for filtering; this is what a person should actually read.

        It names people whenever a cited passage records a hazard to them, and
        takes how severe it is from the source (toxicity.safety_of). Those
        passages are read through the row's own session; a row built in code
        is described from its columns alone."""
        from app.services.toxicity import describe, safety_of
        return describe(safety_of(self).toxicity, self.common_name)

    @property
    def edibility_note(self) -> Optional[str]:
        """The condition on "grown to eat", in one caretaker sentence, or None.

        Set when an edible plant is also recorded as poisonous, to pets or to
        people, or when its cited edibility passage limits the parts or needs
        preparation. A client shows this in place of "grown to eat" whenever
        it is set, and "grown to eat" only when `is_edible` is true and this
        is None."""
        from app.services.toxicity import edibility_note, safety_of
        if self.is_edible is not True:
            return None
        safety = safety_of(self)
        return edibility_note(self.is_edible, safety.toxicity, safety.evidence)


class CareSchedule(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("species_id", "care_type"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    species_id: int = Field(foreign_key="species.id")
    care_type: CareType
    interval_days_min: int
    interval_days_max: int
    notes: str = ""

    species: Optional[Species] = Relationship(back_populates="care_schedules")


class SpeciesTrait(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("species_id", "trait"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    species_id: int = Field(foreign_key="species.id")
    trait: str = Field(index=True)
    value: str
    unit: str = ""

    species: Optional[Species] = Relationship(back_populates="traits")


class Authority(SQLModel, table=True):
    """An organisation whose publications count as evidence.

    Distinct from `SpeciesSource`, which says which pipeline produced a row and
    nothing about whether anyone checked it. Tier drives precedence when claims
    conflict; licence exists so a source that turns out to be unusable can be
    withdrawn by query rather than by archaeology (ADR 0001).
    """
    __table_args__ = (UniqueConstraint("name"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    tier: int = Field(default=2)
    licence: str = ""
    homepage_url: str = ""
    # Null means unrestricted -- vetted for the whole care schema, like every
    # extension service. A non-null list scopes the authority to exactly those
    # fields (USDA PLANTS Database and ["outdoor_temp_min_f"] is the one that
    # exists today). Set once when the row is minted, from authorities.py's
    # registry, and read from here rather than the registry thereafter -- the
    # same "stored, not recalled" rule tier and licence already follow, so a
    # later registry edit cannot silently change what an existing row may
    # assert.
    allowed_fields: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))

    claims: list["Claim"] = Relationship(back_populates="authority")


class Claim(SQLModel, table=True):
    """One field's value for one subject, as asserted by one citation.

    `subject` is a name, not a foreign key: genus-level claims have no species
    row to point at, and evidence may be collected before the species exists in
    the catalog. Resolution matches on the name (see resolve.py).

    `quote` is audit evidence and never leaves the server — ADR 0003.
    """
    __table_args__ = (UniqueConstraint("subject", "field", "citation_url"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    subject: str = Field(index=True)
    field: str = Field(index=True)
    # JSON-encoded so a bool stays a bool and 100 does not come back "100".
    value_json: str
    authority_id: int = Field(foreign_key="authority.id")
    citation_title: str = ""
    citation_url: str = ""
    quote: str = ""
    collected_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    authority: Optional[Authority] = Relationship(back_populates="claims")


class SyncState(SQLModel, table=True):
    """A key/value row for idempotence gates and catalog bookkeeping.

    `tranche_fingerprint`, written by the claim sync after a successful run so
    the next cold start can tell an unchanged tranche from one that needs
    re-syncing without walking it (sync.py). `synced_through_species_id`,
    the highest species row that sync reached (catalog_state.catalog_status).
    `catalog_generation`, a fresh token on every write to the catalog's
    tables (`stamp_catalog_generation` below).
    """
    __tablename__ = "sync_state"
    key: str = Field(primary_key=True)
    value: str


class GrowingArea(SQLModel, table=True):
    """A physical place where plants are kept and stewarded.

    Separate from stewardship (who cares for the plant) so that the same
    location can host plants across multiple stewards over time, and so
    census queries can index over geography and growing area type
    independently of ownership history."""
    id: Optional[int] = Field(default=None, primary_key=True)
    uuid: str = Field(default_factory=lambda: str(uuid4()), unique=True)
    name: str
    type: GrowingAreaType = GrowingAreaType.home
    # Owner (auth plan decision 1). Schema-nullable only because SQLite can't
    # add NOT NULL to existing rows; backfilled to dev@local in 0004 and
    # required at the application layer from Phase 5 onward.
    user_id: Optional[str] = Field(default=None, foreign_key="user.id", index=True)
    city: str = ""
    region: str = ""
    country: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None
    # Climate characteristics — how much weather reaches plants here.
    shelter: Shelter = Shelter.sheltered
    temp_exposure: TempExposure = TempExposure.indoor
    sun_exposure: SunExposure = SunExposure.partial_sun

    # Real estate — what there is to plant into (0018). Every one is Optional
    # and none is defaulted, because these decide which species get put
    # forward and a guessed dimension is an invented measurement. Null means
    # nobody has said, the fit engine reads that as `unknown`, and `unknown`
    # is never a pass. `goals` distinguishes null (never asked) from [] (asked,
    # nothing in particular).
    surface: Optional[GrowingSurface] = None
    area_sqft: Optional[float] = None
    headroom_in: Optional[float] = None
    soil_depth_in: Optional[float] = None
    goals: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))

    # Indoor climate (0032). Read only when `temp_exposure` is indoor. All
    # nullable and none defaulted: a thermostat nobody set is not 70°F, and
    # `humidifier` distinguishes "no humidifier" (False) from "never asked".
    indoor_setting: Optional[IndoorSetting] = None
    indoor_use: Optional[IndoorUse] = None
    heat_source: Optional[HeatSource] = None
    day_temp_f: Optional[int] = None
    night_temp_f: Optional[int] = None
    humidifier: Optional[bool] = None
    humidifier_target_pct: Optional[int] = None
    window_facing: Optional[WindowFacing] = None

    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    # Zones (0024, PLAN.md D1 and section 5). A zone is a growing area with
    # `property_id` set; every row made before the overhaul, and every row the
    # 1.1.x client creates, leaves all of these null and behaves as before.
    # `property_id` is an indexed integer with no database foreign key (D3).
    # `boundary_geojson` is a GeoJSON Polygon in longitude, latitude order.
    # `sun_source` is "owner" only once the owner has said what the sun is;
    # until then `sun_exposure` above is the column's default, not a fact.
    property_id: Optional[int] = Field(default=None, index=True)
    vegetation_type: Optional[VegetationType] = None
    boundary_geojson: Optional[dict] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    boundary_source: Optional[BoundarySource] = None
    is_whole_lot: bool = Field(default=False)
    leaf_habit: Optional[LeafHabit] = None
    sun_source: Optional[str] = None

    user: Optional[User] = Relationship(back_populates="growing_areas")
    plants: list["Plant"] = Relationship(back_populates="growing_area")


class Property(SQLModel, table=True):
    """A piece of land a person looks after, found by the pin they confirmed.

    No street address and no postal code are stored (PLAN.md D8): the pin is
    the location. `city`, `region`, `country` and `timezone` are filled on the
    server from public data for the pin, never accepted from the client.
    `profile_status` holds the site profile's per-step status, for example
    {"fast": "ready", "background": "pending"}; `lot_contents` the answers to
    "What's on your lot?" (LotContent values; null means skipped). `goals` is
    reserved for Phase 4 and nothing writes it yet."""
    id: Optional[int] = Field(default=None, primary_key=True)
    uuid: str = Field(default_factory=lambda: str(uuid4()), unique=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    name: str = ""
    pin_lat: float
    pin_lng: float
    pin_source: PinSource = PinSource.owner_pin
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    timezone: Optional[str] = None
    lot_contents: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    frost_bias: Optional[FrostBias] = None
    goals: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    profile_status: Optional[dict] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)


class SiteReading(SQLModel, table=True):
    """One reading of one site value from one source (append-only).

    A newer reading of the same field sets `superseded_at` on the older one
    instead of replacing it. `zone_id` is a growing-area id (no database
    foreign key, like `property_id`); null means the whole property.
    `value` and `reason_codes` are JSON; `detail` holds the extra numbers the
    owner-facing sentence needs (app.services.site.types.Reading.detail)."""
    __tablename__ = "site_reading"
    id: Optional[int] = Field(default=None, primary_key=True)
    property_id: int = Field(index=True)
    zone_id: Optional[int] = Field(default=None, index=True)
    field: str
    value: Optional[Any] = Field(default=None, sa_column=Column(JSON, nullable=True))
    level: ReadingLevel
    provenance: ReadingProvenance
    source_key: str
    source_version: str = ""
    method: str = ""
    reason_codes: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    detail: Optional[dict] = Field(
        default=None, sa_column=Column(JSON, nullable=True))
    fetched_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    superseded_at: Optional[datetime] = _utc_naive(default=None)


class ForecastCache(SQLModel, table=True):
    """A short-lived forecast, keyed by a text cell (never floating point).

    Lives 3 hours (PLAN.md section 5). The only Apple WeatherKit data this
    server may keep (D10); nothing here is accumulated into a history."""
    __tablename__ = "forecast_cache"
    __table_args__ = (UniqueConstraint("cell_key", "provider"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    cell_key: str = Field(index=True)
    provider: str
    payload: Optional[Any] = Field(default=None, sa_column=Column(JSON, nullable=True))
    fetched_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    expires_at: datetime = _utc_naive()


class ObservedCellSeason(SQLModel, table=True):
    """Observed freezes and season facts for a cell or a station, from open
    government data only. A database check refuses an Apple source (D10)."""
    __tablename__ = "observed_cell_season"
    __table_args__ = (
        UniqueConstraint("cell_key", "station_id", "source", "season_year"),
        CheckConstraint(
            "lower(source) NOT LIKE '%apple%' AND lower(source) NOT LIKE '%weatherkit%'",
            name="ck_observed_cell_season_not_apple"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    cell_key: Optional[str] = Field(default=None, index=True)
    station_id: Optional[str] = Field(default=None, index=True)
    source: str
    season_year: int
    payload: Optional[Any] = Field(default=None, sa_column=Column(JSON, nullable=True))
    fetched_at: datetime = _utc_naive(default_factory=datetime.utcnow)


class SeasonEventState(SQLModel, table=True):
    """What the owner said about one seasonal event, so "done" and "not
    needed" survive the plan being recomputed on every request.

    `event_key` holds type, season year and stage, for example
    "first_frost:2026:fall". Unique on (property, zone, event), with a null
    zone counted as zone 0, since SQLite treats nulls as distinct."""
    __tablename__ = "season_event_state"
    __table_args__ = (Index("uq_season_event_state_key", "property_id",
                            text("coalesce(zone_id, 0)"), "event_key", unique=True),)
    id: Optional[int] = Field(default=None, primary_key=True)
    property_id: int = Field(index=True)
    zone_id: Optional[int] = Field(default=None)
    event_key: str
    status: str
    band: Optional[str] = None
    provider_name: Optional[str] = None
    observed_on: Optional[date] = None
    first_seen_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    updated_at: datetime = _utc_naive(default_factory=datetime.utcnow)


class ProviderUsage(SQLModel, table=True):
    """Calls made to a metered provider in a month ("2026-11"): the Apple
    WeatherKit quota counter."""
    __tablename__ = "provider_usage"
    __table_args__ = (UniqueConstraint("provider", "month"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    provider: str
    month: str
    calls: int = 0


class GeodataTile(SQLModel, table=True):
    """Public geodata fetched for one grid-snapped block, shared between
    neighbours and holding no user identifier (D7).

    `tile_key` starts with the block key (app.services.site.grid), which is
    how a tile is known to be unused once no property's block maps to it.
    `payload` is zlib-compressed; `bytes` (`size_bytes`) is its uncompressed
    size."""
    __tablename__ = "geodata_tile"
    __table_args__ = (UniqueConstraint("provider", "dataset_version", "tile_key"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    provider: str
    dataset_version: str
    tile_key: str = Field(index=True)
    payload: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    # The column is `bytes` (PLAN.md section 5); the attribute is not, because
    # a class attribute named `bytes` would shadow the type above it.
    size_bytes: int = Field(
        default=0, sa_column=Column("bytes", Integer, nullable=False, default=0))
    fetched_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = _utc_naive(default=None)
    last_used_at: datetime = _utc_naive(default_factory=datetime.utcnow)


class SiteOverride(SQLModel, table=True):
    """An owner's correction of a site value (append-only).

    Retracting one sets `retracted_at`; a refresh never touches this table.
    `zone_id` null means the whole property."""
    __tablename__ = "site_override"
    id: Optional[int] = Field(default=None, primary_key=True)
    property_id: int = Field(index=True)
    zone_id: Optional[int] = Field(default=None)
    field: str
    value: Optional[Any] = Field(default=None, sa_column=Column(JSON, nullable=True))
    method: OverrideMethod
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    retracted_at: Optional[datetime] = _utc_naive(default=None)


class Plant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    # Canonical UUID: never changes, even when the plant is transferred to a
    # new owner or installation. Census aggregators use this to deduplicate.
    plant_uuid: str = Field(default_factory=lambda: str(uuid4()), unique=True)
    nickname: str = ""
    species_id: int = Field(foreign_key="species.id")
    # How many physical plants this row stands for.
    #
    #   quantity == 1  -> an individual. plant_uuid identifies one physical
    #                     plant, and stewardship + census dedup mean exactly
    #                     what they have always meant. Every row that existed
    #                     before this column was added is this case.
    #   quantity  > 1  -> a planting: "twelve tomatoes along the south fence".
    #                     A gardener counts rather than names, and care is
    #                     applied to the group, so care logs and stewardship
    #                     records describe all of them at once.
    #
    # The census must therefore SUM this column rather than count rows; see
    # app/routers/census.py.
    quantity: int = Field(default=1)
    # Set when this row was split off another (see POST /plants/{id}/split).
    # Splitting is the one operation that mints a second plant_uuid for plants
    # that were previously counted under one, so recording the origin is what
    # lets a census aggregator recognise the pair and avoid double-counting.
    split_from_uuid: Optional[str] = Field(default=None, index=True)
    growing_area_id: Optional[int] = Field(default=None, foreign_key="growingarea.id")
    # Owner. Schema-nullable only because SQLite can't add a NOT NULL column
    # to existing rows; the migration backfills every plant to the dev user
    # and Phase 6 enforces presence at the application layer. Make it
    # NOT NULL for real at the Postgres move.
    user_id: Optional[str] = Field(default=None, foreign_key="user.id", index=True)

    location: str = ""
    maturity_stage: MaturityStage = MaturityStage.juvenile
    acquired_on: Optional[date] = None
    created_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    # Intake snapshot — condition captured once at add-time, not a recurring
    # event like CareLog. Surfaced as the plant's first timeline entry.
    soil_moisture_at_acquisition: Optional[SoilMoisture] = None
    leaf_condition_at_acquisition: Optional[LeafCondition] = None
    pest_observed_at_acquisition: bool = False
    intake_notes: str = ""

    species: Optional[Species] = Relationship(back_populates="plants")
    growing_area: Optional[GrowingArea] = Relationship(back_populates="plants")
    user: Optional[User] = Relationship(back_populates="plants")
    # A plant's history is meaningless without the plant; delete it together
    care_logs: list["CareLog"] = Relationship(back_populates="plant", cascade_delete=True)
    stewardship_records: list["StewardshipRecord"] = Relationship(back_populates="plant", cascade_delete=True)


class CareLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id")
    action: CareType
    # Null = the log predates outcomes; the action was done. Never backfilled —
    # we don't invent records about what someone found in the soil.
    outcome: Optional[CareOutcome] = None
    notes: str = ""
    logged_at: datetime = _utc_naive(default_factory=datetime.utcnow)

    plant: Optional[Plant] = Relationship(back_populates="care_logs")


class StewardshipRecord(SQLModel, table=True):
    """Chain-of-custody record: who had a plant, in which growing_area, and when.

    Stewardship (who cares for it) and location (where it lives) are captured
    as separate dimensions so census queries can ask independently: "how many
    stewards has this plant had?" vs "which growing areas has it lived in?"

    ended_at=None means this is the current active stewardship. A plant
    with stewardship_count > 1 has been transferred; its plant_uuid persists
    across transfers so the census never double-counts it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    plant_id: int = Field(foreign_key="plant.id")
    growing_area_id: int = Field(foreign_key="growingarea.id")
    # Which GardenGnome installation holds this stewardship
    installation_uuid: str = Field(default="", index=True)
    started_at: datetime = _utc_naive(default_factory=datetime.utcnow)
    ended_at: Optional[datetime] = _utc_naive(default=None)
    transfer_notes: str = ""

    plant: Optional[Plant] = Relationship(back_populates="stewardship_records")


# --- the catalog's generation ------------------------------------------------
#
# Two caches are built from the catalog once and reused across requests: the
# species list body (routers/species.py) and the parsed safety passages
# (claims/store.py). Counts and highest ids notice rows added, but not rows
# rewritten in place -- a seed or sync run by hand against a live database,
# an authority's claims withdrawn -- and those changes are exactly the ones
# that change what a sentence says. So any flush that writes a catalog row
# stamps a fresh random token in sync_state, in the same transaction, and
# both caches key on it. Random rather than a counter, so a write that is
# rolled back can never be mistaken for a later one that lands. A write made
# with raw SQL bypasses this, and still needs a restart to show.

CATALOG_GENERATION_KEY = "catalog_generation"


#: The tables whose rows decide what the catalog says.
CATALOG_ROWS = (Species, SpeciesTrait, CareSchedule, Claim, Authority)


def stamp_catalog_generation(session, flush_context=None, instances=None) -> None:
    """before_flush: a fresh generation when this flush changes a catalog row."""
    catalog = CATALOG_ROWS
    changed = any(isinstance(obj, catalog) for obj in session.new) \
        or any(isinstance(obj, catalog) for obj in session.deleted) \
        or any(isinstance(obj, catalog) and session.is_modified(obj)
               for obj in session.dirty)
    if not changed:
        return
    with session.no_autoflush:
        state = session.get(SyncState, CATALOG_GENERATION_KEY)
        token = uuid4().hex
        if state is None:
            session.add(SyncState(key=CATALOG_GENERATION_KEY, value=token))
        else:
            state.value = token


def _listen() -> None:
    from sqlalchemy import event
    from sqlalchemy.orm import Session as OrmSession

    if not event.contains(OrmSession, "before_flush", stamp_catalog_generation):
        event.listen(OrmSession, "before_flush", stamp_catalog_generation)


_listen()
