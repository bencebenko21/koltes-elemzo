"""Migrációk (SPEC 9.6), valódi PostgreSQL-lel."""

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

pytestmark = pytest.mark.integration


def test_upgrade_head_on_empty_database(engine, alembic_cfg):
    # az `engine` fixture üres sémán futtatta az `alembic upgrade head`-et
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    head = ScriptDirectory.from_config(alembic_cfg).get_current_head()
    assert version == head
    assert {"uploads", "transactions"} <= set(inspect(engine).get_table_names())


def test_models_match_migrations(engine, alembic_cfg):
    # `alembic check`: hibát dob, ha a modellek és a migrált séma eltér
    command.check(alembic_cfg)


def test_status_check_constraint(engine):
    with pytest.raises(Exception, match="ck_uploads_status"), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO uploads (id, sha256, content, status) "
                "VALUES (gen_random_uuid(), repeat('a', 64), '', 'ismeretlen')"
            )
        )
