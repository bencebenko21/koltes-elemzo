"""Közös tesztelőkészítés.

Az `integration` jelölésű tesztek valódi PostgreSQL-t használnak (SPEC 6). A kapcsolat a libpq
változókból jön (helyben a `.env`: `uv run --env-file .env pytest`, CI-ban a workflow `env`-je).
A tesztek egy külön `<PGDATABASE>_test` adatbázisban futnak, hogy a fejlesztői adatok megmaradjanak.
Ha nincs elérhető adatbázis, a futás egyértelmű üzenettel leáll; DB nélkül: `-m "not integration"`.
"""

import os
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from koltes.db import make_engine, make_sessionmaker

ROOT = Path(__file__).resolve().parent.parent

NO_DB = """
Nincs elérhető PostgreSQL az integrációs tesztekhez ({error}).
  Helyben:   docker compose up -d --wait db,  majd:  uv run --env-file .env pytest
  DB nélkül: uv run pytest -m "not integration"
"""


def _create_test_database() -> str:
    """A `<PGDATABASE>_test` adatbázis létrehozása, ha még nincs; visszaadja a nevét."""
    base = os.environ.get("PGDATABASE", "koltes")
    name = base if base.endswith("_test") else f"{base}_test"
    try:
        with psycopg.connect(dbname=base, autocommit=True, connect_timeout=5) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone()
            if not exists:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    except psycopg.OperationalError as exc:
        error = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        pytest.exit(NO_DB.format(error=error), returncode=1)
    return name


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    return Config(str(ROOT / "alembic.ini"))


@pytest.fixture(scope="session")
def engine(alembic_cfg: Config) -> Engine:
    """Üres sémára migrált tesztadatbázis (az `alembic upgrade head` minden futásnál lefut)."""
    os.environ["PGDATABASE"] = _create_test_database()
    eng = make_engine()
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine):
    """Session gyár üres táblákkal."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE uploads CASCADE"))
    return make_sessionmaker(engine)


@pytest.fixture
def session(db) -> Session:
    with db() as s:
        yield s


@pytest.fixture
def json_logs():
    """A teljes naplókimenet JSON-formában, DEBUG szinttől (ahogy az éles kimenetre kerülne)."""
    import io
    import logging

    from koltes.logs import JsonFormatter

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield stream
    root.removeHandler(handler)
    root.setLevel(old_level)
