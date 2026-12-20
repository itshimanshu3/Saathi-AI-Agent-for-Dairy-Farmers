"""`python -m app.migrate` must bring any database state to the current schema (setup.sh / run.sh rely on it)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app import db as dbm
from app import migrate
from app.config import get_settings
from app.models import Farmer


@pytest.fixture
def point_at(monkeypatch, tmp_path):
    """Point settings, the global engine and Alembic at a new SQLite file; restore afterwards."""
    original = get_settings().database_url

    def use(name: str) -> str:
        url = f"sqlite:///{tmp_path / name}"
        monkeypatch.setenv("DATABASE_URL", url)
        get_settings.cache_clear()
        dbm.rebind(url)
        return url

    yield use
    dbm.engine.dispose()
    monkeypatch.setenv("DATABASE_URL", original)
    get_settings.cache_clear()
    dbm.rebind(original)


HEAD = "0003"


def _old_farmer(name: str, phone: str, language: str) -> None:
    """Insert a farmer with plain SQL, so it works on an old schema that lacks today's columns."""
    with dbm.engine.begin() as c:
        c.execute(text("INSERT INTO farmers (name, phone, password_hash, state, language, milk_price_mode, price_per_kg_fat, "
                       "price_per_kg_snf, flat_price_per_litre, weather_scenario, created_at) VALUES (:n, :p, 'x', 'MP', :l, "
                       "'fat_snf', 400, 250, 40, 'seasonal', '2026-12-01 00:00:00')"), {"n": name, "p": phone, "l": language})


def _state(url: str) -> tuple[set[str], str | None]:
    eng = create_engine(url)
    try:
        tables = set(inspect(eng).get_table_names())
        with eng.connect() as c:
            version = c.execute(text("SELECT version_num FROM alembic_version")).scalar() if "alembic_version" in tables else None
        return tables, version
    finally:
        eng.dispose()


def test_empty_database_is_upgraded_and_rerun_is_safe(point_at):
    url = point_at("empty.db")
    assert migrate.ensure_schema() == "upgraded"
    tables, version = _state(url)
    assert set(dbm.Base.metadata.tables) <= tables and version
    assert migrate.ensure_schema() == "upgraded"  # idempotent
    assert _state(url) == (tables, version)


def test_database_made_by_create_all_is_stamped_not_recreated(point_at):
    url = point_at("auto.db")
    dbm.Base.metadata.create_all(dbm.engine)
    with dbm.SessionLocal() as s:
        s.add(Farmer(name="Keep Me", phone="9111111111", password_hash="x"))
        s.commit()
    assert migrate.ensure_schema() == "stamped"
    tables, version = _state(url)
    assert version and "alembic_version" in tables
    with dbm.engine.connect() as c:
        assert c.execute(text("SELECT name FROM farmers")).scalar() == "Keep Me"  # data kept
    assert migrate.ensure_schema() == "upgraded"  # from now on it is Alembic-managed


def test_old_hinglish_language_becomes_english(point_at):
    """0002: replies are English or Hindi only; the old 'hinglish' setting becomes English, Hindi stays."""
    from alembic import command

    url = point_at("lang.db")
    command.upgrade(migrate.alembic_config(), "0001")
    _old_farmer("Old", "9222222221", "hinglish")
    _old_farmer("Hindi", "9222222222", "hi")
    assert migrate.ensure_schema() == "upgraded"
    assert _state(url)[1] == HEAD
    with dbm.engine.connect() as c:
        assert dict(c.execute(text("SELECT name, language FROM farmers")).all()) == {"Old": "en", "Hindi": "hi"}


def test_whatsapp_columns_are_added_and_farmers_kept(point_at):
    """0003: farmers get a WhatsApp id (unique) and the time of their latest WhatsApp message."""
    from alembic import command

    url = point_at("wa.db")
    command.upgrade(migrate.alembic_config(), "0002")
    _old_farmer("Before WhatsApp", "9333333331", "en")
    assert migrate.ensure_schema() == "upgraded"
    assert _state(url)[1] == HEAD
    cols = {c["name"] for c in inspect(dbm.engine).get_columns("farmers")}
    assert {"whatsapp_id", "whatsapp_last_inbound_at"} <= cols
    with dbm.SessionLocal() as s:
        f = s.query(Farmer).one()
        assert f.name == "Before WhatsApp" and f.whatsapp_id is None
        f.whatsapp_id = "919333333331"
        s.add(Farmer(name="Twin", phone="9333333332", password_hash="x", whatsapp_id="919333333331"))
        with pytest.raises(IntegrityError):
            s.commit()  # one WhatsApp number belongs to one farmer
    command.downgrade(migrate.alembic_config(), "0002")
    assert "whatsapp_id" not in {c["name"] for c in inspect(dbm.engine).get_columns("farmers")}
