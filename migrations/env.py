"""Alembic környezet. Csak online mód: a migráció élő adatbázison fut (init container, tesztek)."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy.pool import NullPool

from koltes.db import make_engine
from koltes.models import Base

config = context.config
if config.config_file_name is not None:
    # a pytest naplózását ne kapcsolja ki
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

if context.is_offline_mode():
    raise SystemExit("Az offline (--sql) mód nem támogatott.")

with make_engine(poolclass=NullPool).connect() as connection:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()
