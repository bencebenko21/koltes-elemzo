"""Adatbázis-kapcsolat (SPEC 9.6).

A kapcsolat paramétereit a szabványos libpq környezeti változókból veszi a psycopg:
`PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`. Ezért itt nincs URL-összerakás,
és a jelszó nem jelenik meg a kódban vagy a konfigurációban.
"""

from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

URL = "postgresql+psycopg://"


def make_engine(**kwargs: Any) -> Engine:
    """Engine a libpq környezeti változók alapján.

    `hide_parameters`: a hibaszövegekben és naplókban nem jelennek meg az SQL-paraméterek
    (pl. a feltöltött CSV leírásai).
    """
    return create_engine(URL, pool_pre_ping=True, hide_parameters=True, **kwargs)


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    """Session gyár. A tranzakciót a hívó zárja le (`with factory.begin(): ...`)."""
    return sessionmaker(engine, expire_on_commit=False)
