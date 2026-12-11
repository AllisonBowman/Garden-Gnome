"""Migration 0032: the indoor climate columns arrive empty.

The rule 0018 set for dimensions holds for thermostats: an area that
predates the feature has not been asked how it is kept, so every new column
comes through NULL, with no default, never 70°F.
"""
import sqlite3
from pathlib import Path

from alembic import command

from tests.test_migration_0015 import _config
from tests.test_migrations import _upgrade

PREVIOUS = "0031_site_override"
COLUMNS = ("indoor_setting", "indoor_use", "heat_source", "day_temp_f",
           "night_temp_f", "humidifier", "humidifier_target_pct", "window_facing")


def test_it_follows_0031_and_is_the_one_head():
    from alembic.script import ScriptDirectory
    script = ScriptDirectory.from_config(_config("sqlite://"))
    assert script.get_heads() == ["0032_growing_area_indoor_climate"]
    assert script.get_revision("0032_growing_area_indoor_climate").down_revision == PREVIOUS


def _columns(conn) -> dict:
    return {r[1]: r for r in conn.execute("PRAGMA table_info(growingarea)")}


def test_fresh_db_has_the_columns_nullable_and_undefaulted(tmp_path: Path):
    db = tmp_path / "fresh.db"
    _upgrade(f"sqlite:///{db.as_posix()}")
    conn = sqlite3.connect(db)
    info = _columns(conn)
    for col in COLUMNS:
        assert col in info, f"{col} missing"
        assert info[col][3] == 0 and info[col][4] is None
    conn.close()


def test_an_existing_area_comes_through_unanswered_and_downgrade_drops_them(
        tmp_path: Path, monkeypatch):
    db = tmp_path / "at0031.db"
    url = f"sqlite:///{db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = _config(url)
    command.upgrade(cfg, PREVIOUS)
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO growingarea (uuid, name, type, city, region, country, "
        "shelter, temp_exposure, sun_exposure, created_at, is_whole_lot) VALUES "
        "('u-den', 'Den', 'home', '', '', '', 'sheltered', 'indoor', "
        "'partial_sun', '2026-01-01 00:00:00', 0)")
    conn.commit()
    conn.close()

    command.upgrade(cfg, "0032_growing_area_indoor_climate")
    conn = sqlite3.connect(db)
    row = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM growingarea").fetchone()
    assert row == (None,) * len(COLUMNS)
    conn.close()

    command.downgrade(cfg, PREVIOUS)
    conn = sqlite3.connect(db)
    assert not set(COLUMNS) & set(_columns(conn))
    conn.close()
