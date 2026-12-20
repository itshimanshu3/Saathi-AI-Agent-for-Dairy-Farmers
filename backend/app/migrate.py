"""Bring the database schema up to date, whichever way it was created.

* empty database            -> ``alembic upgrade head``
* tables but no Alembic row -> created by ``create_all`` (dev auto-create): ``alembic stamp head``
* Alembic-managed           -> ``alembic upgrade head``

Usage: ``python -m app.migrate``
"""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect

import app.models  # noqa: F401  (registers the tables on Base.metadata)
from alembic import command
from app import db as dbm
from app.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    return cfg


def ensure_schema() -> str:
    tables = set(inspect(dbm.engine).get_table_names())
    cfg = alembic_config()
    if tables and "alembic_version" not in tables:
        dbm.Base.metadata.create_all(dbm.engine)  # add any table the old auto-create missed
        command.stamp(cfg, "head")
        return "stamped"
    command.upgrade(cfg, "head")
    return "upgraded"


if __name__ == "__main__":  # pragma: no cover - CLI
    print(f"schema {ensure_schema()}")
