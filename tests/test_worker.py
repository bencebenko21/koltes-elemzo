"""Worker (SPEC 9.4), valódi PostgreSQL-lel."""

import logging
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from koltes import jobs, worker
from koltes.models import Transaction, Upload
from koltes.rules import Rule, Rules

pytestmark = pytest.mark.integration

RULES = Rules(version=7, rules=(Rule("bolt", "élelmiszer"), Rule("fizetés", "jövedelem")))

GOOD = (
    "date,description,amount\n"
    "2026-01-05,Fizetés,450000\n"
    "2026-01-06,Bolt,-1200.50\n"
    "2026-01-07,Mozi,-3000\n"
)
BAD = "date,description,amount\n2026-13-01,Bolt,-100\n2026-01-02,,0\n"


def submit(db, content: str | bytes):
    data = content.encode() if isinstance(content, str) else content
    with db.begin() as s:
        upload, _ = jobs.submit(s, data)
    return upload.id


def load(db, upload_id) -> Upload:
    with db() as s:
        return s.get_one(Upload, upload_id)


def test_empty_queue_returns_false(db):
    assert worker.process_one(db, RULES) is False


def test_valid_csv_is_done_with_categories(db):
    upload_id = submit(db, GOOD)
    assert worker.process_one(db, RULES) is True

    after = load(db, upload_id)
    assert (after.status, after.attempts, after.rules_version) == ("done", 1, 7)
    assert after.started_at is None
    with db() as s:
        rows = s.execute(
            select(Transaction.line, Transaction.amount, Transaction.category)
            .where(Transaction.upload_id == upload_id)
            .order_by(Transaction.line)
        ).all()
    assert rows == [
        (2, Decimal("450000.00"), "jövedelem"),
        (3, Decimal("-1200.50"), "élelmiszer"),
        (4, Decimal("-3000.00"), "egyéb"),
    ]
    assert worker.process_one(db, RULES) is False  # a sor kiürült


def test_invalid_csv_fails_with_line_errors(db):
    upload_id = submit(db, BAD)
    assert worker.process_one(db, RULES) is True

    after = load(db, upload_id)
    assert (after.status, after.failure_kind) == ("failed", "validation")
    assert [e["line"] for e in after.errors] == [2, 3]
    assert all(e["message"] for e in after.errors)
    with db() as s:
        assert s.scalar(text("SELECT count(*) FROM transactions")) == 0
    assert worker.process_one(db, RULES) is False  # nincs újrapróbálás


def test_empty_file_fails_no_data_rows(db):
    upload_id = submit(db, b"")
    worker.process_one(db, RULES)
    after = load(db, upload_id)
    assert (after.status, after.failure_kind) == ("failed", "validation")
    assert "nincs adatsor" in after.errors[0]["message"]


def test_unexpected_error_requeues_then_fails_after_third_attempt(db, monkeypatch):
    def boom(_data):
        raise RuntimeError("szimulált hiba")

    monkeypatch.setattr(worker, "parse_csv", boom)
    upload_id = submit(db, GOOD)

    for attempt in (1, 2):
        assert worker.process_one(db, RULES) is True
        after = load(db, upload_id)
        assert (after.status, after.attempts) == ("queued", attempt)

    assert worker.process_one(db, RULES) is True
    after = load(db, upload_id)
    assert (after.status, after.failure_kind, after.attempts) == ("failed", "technical", 3)
    assert after.errors == [{"line": None, "message": jobs.TOO_MANY_ATTEMPTS}]
    assert worker.process_one(db, RULES) is False


def test_stale_job_is_requeued_and_processed(db):
    """A beragadt `processing` jobot a következő kör visszasorolja és fel is dolgozza."""
    upload_id = submit(db, GOOD)
    with db.begin() as s:
        jobs.claim_next(s)  # egy „lefagyott” worker felvette
        s.execute(
            text("UPDATE uploads SET started_at = now() - interval '61 seconds' WHERE id = :i"),
            {"i": upload_id},
        )

    assert worker.process_one(db, RULES) is True
    after = load(db, upload_id)
    assert (after.status, after.attempts) == ("done", 2)


# --- a napló nem tartalmazza a CSV tartalmát ---

SECRET = "Titkos leírás 12345"
SECRET_CSV = f"date,description,amount\n2026-01-05,{SECRET},-100\n"


def test_log_has_no_csv_content_on_success(db, caplog):
    caplog.set_level(logging.DEBUG)
    upload_id = submit(db, SECRET_CSV)
    worker.process_one(db, RULES)
    assert str(upload_id) in caplog.text
    assert SECRET not in caplog.text


def test_log_has_no_csv_content_on_unexpected_error(db, monkeypatch, caplog):
    """A kivétel szövege (pl. SQL-paraméterek) és a traceback sem kerül a naplóba."""

    def boom(_data):
        raise ValueError(f"hibás adat: {SECRET}")

    monkeypatch.setattr(worker, "parse_csv", boom)
    caplog.set_level(logging.DEBUG)
    upload_id = submit(db, SECRET_CSV)
    worker.process_one(db, RULES)
    assert f"job {upload_id}: váratlan hiba (ValueError)" in caplog.text
    assert SECRET not in caplog.text


def test_engine_hides_sql_parameters_in_errors():
    """A SQLAlchemy hibaszövege ne tartalmazza a paramétereket (pl. a CSV leírásait)."""
    from koltes.db import make_engine

    assert make_engine().hide_parameters is True
