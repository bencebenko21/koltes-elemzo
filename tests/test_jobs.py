"""Job-sor és duplikáció (SPEC 3, 9.3, 9.4), valódi PostgreSQL-lel."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text

from koltes import jobs
from koltes.csv_check import LineError, Row
from koltes.jobs import Outcome
from koltes.models import Transaction, Upload

pytestmark = pytest.mark.integration

CSV = b"date,description,amount\n2026-01-05,Fizetes,450000\n"


def submit(db, content=CSV):
    with db.begin() as s:
        upload, outcome = jobs.submit(s, content)
    return upload, outcome


def claim(db):
    with db.begin() as s:
        return jobs.claim_next(s)


def set_state(db, upload_id, **values):
    with db.begin() as s:
        upload = s.get_one(Upload, upload_id)
        for key, value in values.items():
            setattr(upload, key, value)


def load(db, upload_id):
    with db() as s:
        return s.get_one(Upload, upload_id)


def age_started_at(db, upload_id, seconds=61):
    """A `started_at` visszaállítása, hogy a job beragadtnak látsszon (alvás nélkül)."""
    with db.begin() as s:
        s.execute(
            text("UPDATE uploads SET started_at = now() - make_interval(secs => :s) WHERE id = :i"),
            {"s": seconds, "i": upload_id},
        )


# --- feltöltés és duplikáció (SPEC 9.3) ---


def test_submit_creates_queued_upload(db):
    upload, outcome = submit(db)
    assert outcome is Outcome.CREATED
    assert upload.status == "queued"
    assert upload.attempts == 0
    assert upload.errors == []
    assert upload.content == CSV
    assert len(upload.sha256) == 64


@pytest.mark.parametrize(
    "state",
    [
        {"status": "queued"},
        {"status": "processing", "attempts": 1},
        {"status": "done", "rules_version": 1},
        {
            "status": "failed",
            "failure_kind": "validation",
            "errors": [{"line": 2, "message": "hibás dátum"}],
        },
    ],
    ids=["queued", "processing", "done", "failed-validation"],
)
def test_resubmit_same_content_returns_existing_unchanged(db, state):
    first, _ = submit(db)
    set_state(db, first.id, **state)
    before = load(db, first.id)

    again, outcome = submit(db)

    assert outcome is Outcome.EXISTING
    assert again.id == first.id
    after = load(db, first.id)
    for key in ("status", "attempts", "failure_kind", "errors", "rules_version", "updated_at"):
        assert getattr(after, key) == getattr(before, key)
    with db() as s:
        assert s.scalar(select(func.count()).select_from(Upload)) == 1


def test_resubmit_after_technical_failure_requeues(db):
    first, _ = submit(db)
    set_state(
        db,
        first.id,
        status="failed",
        failure_kind="technical",
        attempts=3,
        errors=[{"line": None, "message": jobs.TOO_MANY_ATTEMPTS}],
    )

    again, outcome = submit(db)

    assert outcome is Outcome.REQUEUED
    assert again.id == first.id
    after = load(db, first.id)
    assert (after.status, after.attempts, after.errors, after.failure_kind) == (
        "queued",
        0,
        [],
        None,
    )


def test_different_content_creates_new_upload(db):
    first, _ = submit(db)
    second, outcome = submit(db, CSV + b"2026-01-06,Bolt,-100\n")
    assert outcome is Outcome.CREATED
    assert second.id != first.id


# --- felvétel (SPEC 3: FOR UPDATE SKIP LOCKED) ---


def test_claim_next_takes_oldest_and_marks_processing(db):
    first, _ = submit(db, CSV)
    submit(db, CSV + b"2026-01-06,Bolt,-100\n")
    claimed = claim(db)
    assert claimed.id == first.id
    assert claimed.status == "processing"
    assert claimed.attempts == 1
    assert claimed.started_at is not None


def test_claim_next_empty_queue(db):
    assert claim(db) is None


def test_claim_skips_locked_rows(db):
    first, _ = submit(db, CSV)
    second, _ = submit(db, CSV + b"2026-01-06,Bolt,-100\n")
    # két párhuzamos tranzakció: az első zárja a sorát, a második átugorja
    with db.begin() as s1, db.begin() as s2:
        a = jobs.claim_next(s1)
        b = jobs.claim_next(s2)
        assert a.id == first.id
        assert b.id == second.id


def test_claim_single_job_only_once(db):
    submit(db)
    with db.begin() as s1, db.begin() as s2:
        assert jobs.claim_next(s1) is not None
        assert jobs.claim_next(s2) is None


# --- befejezés ---


def test_complete_saves_transactions(db):
    upload, _ = submit(db)
    job = claim(db)
    row = Row(line=2, date=dt.date(2026, 1, 5), description="Fizetes", amount=Decimal("450000"))
    with db.begin() as s:
        assert jobs.complete(s, job.id, job.attempts, rules_version=1, items=[(row, "jövedelem")])
    after = load(db, upload.id)
    assert (after.status, after.rules_version, after.started_at) == ("done", 1, None)
    with db() as s:
        saved = s.scalars(select(Transaction)).all()
    assert [(t.line, t.date, t.description, t.amount, t.category) for t in saved] == [
        (2, dt.date(2026, 1, 5), "Fizetes", Decimal("450000.00"), "jövedelem")
    ]


def test_fail_validation_is_final(db):
    upload, _ = submit(db)
    job = claim(db)
    with db.begin() as s:
        assert jobs.fail_validation(s, job.id, job.attempts, [LineError(2, "hibás dátum")])
    after = load(db, upload.id)
    assert (after.status, after.failure_kind) == ("failed", "validation")
    assert after.errors == [{"line": 2, "message": "hibás dátum"}]
    assert claim(db) is None  # nem kerül vissza a sorba


# --- újrapróbálás és beragadás (SPEC 9.4) ---


def test_unexpected_error_retries_then_fails_after_third_attempt(db):
    upload, _ = submit(db)
    for attempt in (1, 2):
        job = claim(db)
        assert job.attempts == attempt
        with db.begin() as s:
            assert jobs.retry_or_fail(s, job.id, job.attempts) == "queued"
    job = claim(db)
    assert job.attempts == 3
    with db.begin() as s:
        assert jobs.retry_or_fail(s, job.id, job.attempts) == "failed"
    after = load(db, upload.id)
    assert (after.status, after.failure_kind) == ("failed", "technical")
    assert after.errors == [{"line": None, "message": "túl sok próbálkozás"}]
    assert claim(db) is None


def test_stale_processing_is_requeued_then_fails_after_third_attempt(db):
    upload, _ = submit(db)
    for attempt in (1, 2, 3):
        job = claim(db)
        assert job.attempts == attempt
        age_started_at(db, job.id)
        with db.begin() as s:
            requeued, failed = jobs.requeue_stale(s)
        assert (requeued, failed) == ((1, 0) if attempt < 3 else (0, 1))
    after = load(db, upload.id)
    assert (after.status, after.failure_kind, after.attempts) == ("failed", "technical", 3)
    assert after.errors == [{"line": None, "message": "túl sok próbálkozás"}]


def test_recent_processing_is_not_requeued(db):
    submit(db)
    job = claim(db)
    age_started_at(db, job.id, seconds=59)
    with db.begin() as s:
        assert jobs.requeue_stale(s) == (0, 0)
    assert load(db, job.id).status == "processing"


def test_slow_worker_cannot_overwrite_requeued_job(db):
    submit(db)
    old = claim(db)
    age_started_at(db, old.id)
    with db.begin() as s:
        jobs.requeue_stale(s)
    new = claim(db)  # egy másik worker felveszi (2. próbálkozás)
    assert new.attempts == 2
    with db.begin() as s:
        assert not jobs.complete(s, old.id, old.attempts, rules_version=1, items=[])
        assert jobs.retry_or_fail(s, old.id, old.attempts) is None
    assert load(db, new.id).status == "processing"
