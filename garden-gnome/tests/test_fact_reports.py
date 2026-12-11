"""Report a fact: a reader's report is recorded, and it changes nothing.

The guardrails as tests. A report is stored with what the page said and what
the reader says instead. It never reaches the catalog: no species column, no
claim and no catalog generation moves, on a harm-capable field least of all
(ADR 0007, ADR 0008). A field only the server holds cannot be named, and what
the page said never carries a passage (ADR 0003). One account can file only
so many; the operator reads them without learning who filed them; and they
go with the account.
"""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import func
from sqlmodel import Session, create_engine, select

from app.data.claims.recompute import SERVER_ONLY_FIELDS
from app.data.claims.resolve import HARM_CAPABLE
from app.models.models import (
    CATALOG_GENERATION_KEY, Claim, FactReport, Species, SyncState, User,
)
from app.models.schemas import (
    FACT_REPORT_OTHER, MAX_CLAIMED_VALUE, MAX_REPORT_NOTE, REPORTABLE_FIELDS,
)
from app.rate_limit import FACT_REPORT_LIMIT, limiter
from app.routers import fact_reports
from app.routers.fact_reports import SAID_IN_WORDS
from app.services import tokens
from tests import census_operator
from tests.test_migration_0015 import _config

PASSAGE = "A verbatim passage the publisher wrote, kept on the server only."


@pytest.fixture()
def fr(migrated_db_url):
    """A species with a harm-capable value set, two signed-in readers, and a
    client. The test database is shared by the session, so every lookup here
    is by the rows this fixture made."""
    from fastapi.testclient import TestClient

    from app.db.database import get_session
    from app.main import app

    engine = create_engine(
        migrated_db_url, connect_args={"check_same_thread": False})

    def override():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = override
    client = TestClient(app)

    with Session(engine) as s:
        species = Species(
            common_name="Report Lily", scientific_name="Reportus wrongii",
            light_need="medium", humidity_pct_min=40, humidity_pct_max=60,
            temp_f_min=60, temp_f_max=80, soil_type="mix",
            toxic_to_pets=True, toxicity_detail=PASSAGE,
            water_regime="dry_thoroughly_between", humidity_need="average")
        s.add(species)
        readers = {}
        for label in ("a", "b"):
            user = User(email=f"fact-reader-{label}@example.com")
            s.add(user)
            s.flush()
            readers[label] = {
                "user_id": user.id,
                "headers": {"Authorization":
                            f"Bearer {tokens.issue_access_token(user.id)}"},
            }
        s.commit()
        species_id = species.id

    class Fr:
        def __init__(self):
            self.client = client
            self.engine = engine
            self.species_id = species_id
            self.a = readers["a"]
            self.b = readers["b"]

        def db(self):
            return Session(self.engine)

        def report(self, reader=None, species_id=None, **body):
            reader = reader or self.a
            return self.client.post(
                f"/species/{species_id or self.species_id}/fact-reports",
                json=body, headers=reader["headers"])

        def rows(self, reader=None):
            with self.db() as s:
                q = select(FactReport).where(FactReport.species_id == self.species_id)
                if reader is not None:
                    q = q.where(FactReport.user_id == reader["user_id"])
                return s.exec(q.order_by(FactReport.id)).all()

    yield Fr()
    app.dependency_overrides.clear()
    # The database is shared by every test after this one: take back the
    # species, the readers and their reports.
    with Session(engine) as s:
        for report in s.exec(select(FactReport).where(
                FactReport.species_id == species_id)).all():
            s.delete(report)
        for reader in readers.values():
            user = s.get(User, reader["user_id"])
            if user is not None:
                s.delete(user)
        species = s.get(Species, species_id)
        if species is not None:
            s.delete(species)
        s.commit()
    engine.dispose()


# --- filing a report -------------------------------------------------------------


def test_the_sentences_name_harm_capable_fields_the_page_shows():
    for sentence, flag in SAID_IN_WORDS.items():
        assert sentence in REPORTABLE_FIELDS and flag in REPORTABLE_FIELDS
        assert flag in HARM_CAPABLE


def test_signed_out_cannot_report(fr):
    r = fr.client.post(f"/species/{fr.species_id}/fact-reports",
                       json={"field": "water_regime", "note": "too dry"})
    assert r.status_code == 401
    assert fr.rows() == []


def test_a_report_is_recorded_with_what_the_page_said(fr):
    r = fr.report(field="water_regime", claimed_value="  keep evenly moist ",
                  note="The RHS page says it should never dry out.")
    assert r.status_code == 201, r.text
    receipt = r.json()
    # The reader's own words are not echoed back, nor whose report it is.
    assert set(receipt) == {"id", "species_id", "field", "created_at"}
    assert receipt["species_id"] == fr.species_id
    assert receipt["field"] == "water_regime"

    [row] = fr.rows()
    assert row.id == receipt["id"]
    assert row.user_id == fr.a["user_id"]
    assert row.scientific_name == "Reportus wrongii"
    # What the client was being served, taken by the server, not the client.
    assert row.shown_value == "dry_thoroughly_between"
    assert row.claimed_value == "keep evenly moist"
    assert row.note == "The RHS page says it should never dry out."
    assert row.harm_capable is True


def test_a_report_changes_nothing_the_app_says(fr):
    """A reader's "not toxic" on a toxic plant is a lead, not a value: the
    species, its claims and the catalog's generation are untouched."""
    before_page = fr.client.get(f"/species/{fr.species_id}",
                                headers=fr.a["headers"]).json()
    with fr.db() as s:
        generation = s.get(SyncState, CATALOG_GENERATION_KEY).value
        claims = s.exec(select(func.count()).select_from(Claim)).one()

    r = fr.report(field="toxic_to_pets", claimed_value="false",
                  note="My cat chews it and is fine.")
    assert r.status_code == 201, r.text
    r = fr.report(field="water_regime", claimed_value="keep_moist")
    assert r.status_code == 201, r.text

    after_page = fr.client.get(f"/species/{fr.species_id}",
                               headers=fr.a["headers"]).json()
    assert after_page == before_page
    with fr.db() as s:
        assert s.get(SyncState, CATALOG_GENERATION_KEY).value == generation
        assert s.exec(select(func.count()).select_from(Claim)).one() == claims
        species = s.get(Species, fr.species_id)
        assert species.toxic_to_pets is True
        assert species.water_regime == "dry_thoroughly_between"


@pytest.mark.parametrize("field,harm", [
    ("humidity_need", False),
    ("light_need", False),
    ("care_notes", False),
    (FACT_REPORT_OTHER, False),
    # The sentences a page shows for toxicity and edibility are those
    # harm-capable values in words.
    ("toxicity_description", True),
    ("edibility_note", True),
    *[(f, True) for f in sorted(HARM_CAPABLE)],
])
def test_harm_capable_is_the_resolvers_set(fr, field, harm):
    assert field in REPORTABLE_FIELDS
    r = fr.report(field=field, note="looks wrong")
    assert r.status_code == 201, r.text
    [row] = [x for x in fr.rows() if x.id == r.json()["id"]]
    assert row.harm_capable is harm


def test_a_field_the_page_does_not_show_cannot_be_named(fr):
    """Server-only passages (ADR 0003), operator state and bookkeeping are
    not facts a reader saw; nor is a made-up name."""
    for field in sorted(SERVER_ONLY_FIELDS) + [
            "review_status", "source_ref", "resolver_version", "id",
            "care_provenance", "care_data_status", "humidity_sourced",
            "Water_Regime", "", "nonsense"]:
        r = fr.report(field=field, note="looks wrong")
        assert r.status_code == 422, (field, r.text)
    assert fr.rows() == []


def test_what_the_page_said_never_carries_a_passage(fr):
    for field in ("toxicity_description", "toxic_to_pets", FACT_REPORT_OTHER):
        assert fr.report(field=field, note="check this").status_code == 201
    for row in fr.rows():
        assert PASSAGE not in repr(row.shown_value)
    shown = {row.field: row.shown_value for row in fr.rows()}
    assert shown["toxic_to_pets"] is True
    assert shown[FACT_REPORT_OTHER] is None
    # The sentence the page shows, which is the server's own words.
    assert isinstance(shown["toxicity_description"], str)
    assert shown["toxicity_description"]


def test_a_report_must_say_something(fr):
    for body in ({}, {"claimed_value": "   "}, {"note": "  \n "},
                 {"claimed_value": "", "note": ""}):
        r = fr.report(field="light_need", **body)
        assert r.status_code == 422, (body, r.text)
    assert fr.report(field="light_need", claimed_value=None, note=None
                     ).status_code == 422
    assert fr.report(field="light_need", claimed_value="bright", note=None
                     ).status_code == 201
    assert fr.report(field="light_need", note="it scorched in a south window"
                     ).status_code == 201
    claimed = [(row.claimed_value, row.note) for row in fr.rows()]
    assert claimed == [("bright", ""), (None, "it scorched in a south window")]


def test_overlong_text_is_refused(fr):
    r = fr.report(field="light_need", claimed_value="x" * (MAX_CLAIMED_VALUE + 1))
    assert r.status_code == 422
    r = fr.report(field="light_need", note="x" * (MAX_REPORT_NOTE + 1))
    assert r.status_code == 422
    r = fr.report(field="light_need", claimed_value="x" * MAX_CLAIMED_VALUE,
                  note="x" * MAX_REPORT_NOTE)
    assert r.status_code == 201


def test_a_missing_species_is_404(fr):
    r = fr.report(species_id=10_000_000, field="light_need", note="?")
    assert r.status_code == 404


def test_one_account_files_only_so_many_a_day(fr, monkeypatch):
    monkeypatch.setattr(fact_reports, "MAX_REPORTS_PER_ACCOUNT_PER_DAY", 3)
    # A report from more than a day ago no longer counts.
    with fr.db() as s:
        s.add(FactReport(
            user_id=fr.a["user_id"], species_id=fr.species_id,
            scientific_name="Reportus wrongii", field="light_need", note="old",
            created_at=datetime.utcnow() - timedelta(days=1, minutes=5)))
        s.commit()
    for _ in range(3):
        assert fr.report(field="light_need", note="again").status_code == 201
    r = fr.report(field="light_need", note="one too many")
    assert r.status_code == 429
    assert len(fr.rows(fr.a)) == 4  # the old one and today's three
    # Another account's budget is its own.
    assert fr.report(fr.b, field="light_need", note="mine").status_code == 201


def test_the_per_client_rate_limit_applies(fr, monkeypatch):
    monkeypatch.setattr(fact_reports, "MAX_REPORTS_PER_ACCOUNT_PER_DAY", 1000)
    budget = int(FACT_REPORT_LIMIT.split("/")[0])
    limiter.reset()
    limiter.enabled = True
    try:
        statuses = [fr.report(field="light_need", note="n").status_code
                    for _ in range(budget + 1)]
    finally:
        limiter.enabled = False
        limiter.reset()
    assert statuses[:budget] == [201] * budget
    assert statuses[-1] == 429
    assert len(fr.rows()) == budget


# --- reading them ----------------------------------------------------------------


def test_the_operator_reads_reports_without_the_account(fr, monkeypatch):
    first = fr.report(field="water_regime", claimed_value="keep_moist").json()
    second = fr.report(fr.b, field=FACT_REPORT_OTHER,
                       note="The check schedule says weekly; mine needs less.").json()

    monkeypatch.delenv(census_operator.census.OPERATOR_TOKEN_ENV, raising=False)
    assert fr.client.get("/fact-reports").status_code == 404
    headers = census_operator.as_operator(monkeypatch)
    assert fr.client.get("/fact-reports",
                         headers={"X-Operator-Token": "wrong" * 8}).status_code == 401
    # A reader's sign-in is not the operator's credential.
    assert fr.client.get("/fact-reports", headers=fr.a["headers"]).status_code == 401

    r = fr.client.get("/fact-reports", headers=headers, params={"limit": 500})
    assert r.status_code == 200, r.text
    listed = r.json()
    assert all("user_id" not in item for item in listed)
    mine = [item for item in listed if item["id"] in (first["id"], second["id"])]
    # Newest first.
    assert [item["id"] for item in mine] == [second["id"], first["id"]]
    assert mine[1]["shown_value"] == "dry_thoroughly_between"
    assert mine[1]["claimed_value"] == "keep_moist"
    assert mine[1]["harm_capable"] is True
    assert mine[0]["field"] == FACT_REPORT_OTHER and mine[0]["shown_value"] is None
    assert fr.client.get("/fact-reports", headers=headers,
                         params={"limit": 501}).status_code == 422


def test_only_the_reader_route_is_published(fr):
    paths = fr.client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/species/{species_id}/fact-reports"]
    assert "/fact-reports" not in paths


def test_account_deletion_takes_the_accounts_reports(fr):
    assert fr.report(field="light_need", note="a's").status_code == 201
    assert fr.report(fr.b, field="light_need", note="b's").status_code == 201
    r = fr.client.delete("/me", headers=fr.a["headers"])
    assert r.status_code == 204, r.text
    assert fr.rows(fr.a) == []
    assert [row.note for row in fr.rows(fr.b)] == ["b's"]
    # And no table that files rows by account kept one of this account's
    # (AUDIT.md 3.3: a table delete_me does not reach survives silently).
    with fr.engine.connect() as conn:
        raw = conn.connection.dbapi_connection
        tables = [r[0] for r in raw.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            columns = {r[1] for r in raw.execute(f'PRAGMA table_info("{table}")')}
            if "user_id" in columns:
                left = raw.execute(f'SELECT count(*) FROM "{table}" WHERE user_id = ?',
                                   (fr.a["user_id"],)).fetchone()[0]
                assert left == 0, table


# --- the migration ---------------------------------------------------------------


def test_the_table_goes_down_and_up_and_matches_the_model(tmp_path: Path,
                                                          monkeypatch):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine as sa_engine
    from sqlmodel import SQLModel

    db = tmp_path / "fact_report.db"
    url = f"sqlite:///{db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = _config(url)
    before = ScriptDirectory.from_config(cfg).get_revision(
        "0032_fact_report").down_revision
    assert before == "0031_site_override"

    command.upgrade(cfg, "head")
    conn = sqlite3.connect(db)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(fact_report)")}
    assert columns == {"id", "user_id", "species_id", "scientific_name", "field",
                       "harm_capable", "shown_value", "claimed_value", "note",
                       "created_at"}
    # No database foreign key, as on the land tables (PLAN.md D3).
    assert conn.execute("PRAGMA foreign_key_list(fact_report)").fetchall() == []
    conn.close()

    engine = sa_engine(url)
    with engine.connect() as c:
        diff = compare_metadata(MigrationContext.configure(c), SQLModel.metadata)
    engine.dispose()
    assert [d for d in diff if "fact_report" in repr(d)] == []

    command.downgrade(cfg, before)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name='fact_report'").fetchall() == []
    conn.close()
    command.upgrade(cfg, "head")
