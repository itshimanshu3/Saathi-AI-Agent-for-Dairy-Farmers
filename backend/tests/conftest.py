"""Test fixtures: an isolated SQLite DB per test (copied from a seeded template), fixed 'today'."""

from __future__ import annotations

import contextlib
import itertools
import os
import sqlite3
import tempfile
from datetime import date

_TMP = tempfile.mkdtemp(prefix="dairy-test-")
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": f"sqlite:///{_TMP}/boot.db",
    "LLM_PROVIDER": "offline",
    "GROQ_BASE_URL": "http://127.0.0.1:9/no-network-in-tests",  # a real key in .env must never reach Groq from a test
    "SCHEDULER_ENABLED": "false",
    "WEATHER_PROVIDER": "mock",
    "RAG_INDEX_DIR": f"{_TMP}/index",
    "VECTOR_STORE": "auto",
    "EMBEDDING_BACKEND": "lsa",
    "TELEGRAM_WEBHOOK_SECRET": "test-telegram-secret",
    "WHATSAPP_VERIFY_TOKEN": "test-wa-verify",
    "DEMO_PASSWORD": "demo-pass-123",
    "SECRET_KEY": "test-secret-key-not-for-production-use-0123456789",
})

import pytest  # noqa: E402

from app import db as dbm  # noqa: E402
from app import seed  # noqa: E402
from app.timeutil import set_today  # noqa: E402

TODAY = date(2026, 12, 8)
TEMPLATE = os.path.join(_TMP, "template.db")
_counter = itertools.count()


def _backup(src_path: str, dst_path: str) -> None:
    src, dst = sqlite3.connect(src_path), sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()


@pytest.fixture(scope="session", autouse=True)
def _template_db():
    set_today(TODAY)
    dbm.rebind(f"sqlite:///{TEMPLATE}")
    res = seed.run(reset=True, t=TODAY)
    assert res["seeded"]
    dbm.engine.dispose()
    yield
    set_today(None)


@pytest.fixture(autouse=True)
def fresh_db(_template_db):
    """Every test gets its own copy of the seeded database."""
    set_today(TODAY)
    path = os.path.join(_TMP, f"t{next(_counter)}.db")
    _backup(TEMPLATE, path)
    dbm.rebind(f"sqlite:///{path}")
    from app.api.auth import reset_rate_limit

    reset_rate_limit()
    yield path
    dbm.engine.dispose()
    with contextlib.suppress(OSError):
        os.remove(path)


@pytest.fixture
def db(fresh_db):
    s = dbm.SessionLocal()
    yield s
    s.rollback()
    s.close()


@pytest.fixture
def farmer(db):
    from app.models import Farmer

    return db.query(Farmer).filter_by(phone=seed.DEMO_PHONE).one()


@pytest.fixture
def other_farmer(db):
    from app.models import Farmer

    return db.query(Farmer).filter_by(phone=seed.OTHER_PHONE).one()


@pytest.fixture
def animal(db, farmer):
    from app.models import Animal

    def get(name: str, f=None):
        return db.query(Animal).filter_by(farmer_id=(f or farmer).id, name=name).one()

    return get


@pytest.fixture
def client(fresh_db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    r = client.post("/api/auth/login", json={"phone": seed.DEMO_PHONE, "password": "demo-pass-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def other_auth(client):
    r = client.post("/api/auth/login", json={"phone": seed.OTHER_PHONE, "password": "demo-pass-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
