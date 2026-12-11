"""Job-sor PostgreSQL-ben (SPEC 3, 9.3, 9.4).

Az `uploads` tábla egy sora egyben egy job. A függvények nem commitolnak: a tranzakciót
a hívó zárja le. A felvétel (`claim_next`) után a hívó azonnal commitoljon, hogy a zár ne
maradjon meg a feldolgozás alatt; a beragadást a `started_at` alapján a `requeue_stale` kezeli.

A befejező függvények (`complete`, `fail_validation`, `retry_or_fail`) csak akkor írnak, ha a job
még `processing` és a próbálkozásszám a felvételkorinak felel meg. Így egy közben visszasorolt
és másik worker által felvett jobot a lassú worker nem ír felül; ilyenkor `False`/`None` a válasz.
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Iterable
from enum import StrEnum
from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from koltes.csv_check import LineError, Row
from koltes.models import Transaction, Upload

MAX_ATTEMPTS = 3
STALE_AFTER = dt.timedelta(seconds=60)
TOO_MANY_ATTEMPTS = "túl sok próbálkozás"


class Outcome(StrEnum):
    CREATED = "created"  # új feltöltés (API: 202)
    REQUEUED = "requeued"  # technikai hiba után újra a sorban (API: 202)
    EXISTING = "existing"  # változatlan meglévő feltöltés (API: 200)


# technikai végleges hiba (SPEC 9.4); a `line` null, mert nem egy CSV-sorhoz tartozik
_TOO_MANY: dict[str, Any] = {
    "status": "failed",
    "failure_kind": "technical",
    "errors": [{"line": None, "message": TOO_MANY_ATTEMPTS}],
    "started_at": None,
}


def submit(session: Session, content: bytes) -> tuple[Upload, Outcome]:
    """Új feltöltés, vagy a meglévő azonos hash-ű (SPEC 9.3)."""
    digest = hashlib.sha256(content).hexdigest()
    new_id = session.execute(
        pg_insert(Upload)
        .values(id=uuid.uuid4(), sha256=digest, content=content)
        .on_conflict_do_nothing(index_elements=["sha256"])
        .returning(Upload.id)
    ).scalar_one_or_none()
    if new_id is not None:
        return session.get_one(Upload, new_id), Outcome.CREATED

    upload = session.execute(
        select(Upload).where(Upload.sha256 == digest).with_for_update()
    ).scalar_one()
    if upload.status == "failed" and upload.failure_kind == "technical":
        upload.status = "queued"
        upload.attempts = 0
        upload.failure_kind = None
        upload.errors = []
        upload.started_at = None
        session.flush()
        return upload, Outcome.REQUEUED
    return upload, Outcome.EXISTING


def requeue_stale(session: Session, stale_after: dt.timedelta = STALE_AFTER) -> tuple[int, int]:
    """A beragadt `processing` jobok visszasorolása; a 3. próbálkozás után `failed`.

    Az időt az adatbázis órája adja (`now()`), így a workerek órája nem számít.
    Visszaad: (visszasorolt, véglegesen hibás) darabszám.
    """
    stale = (Upload.status == "processing", Upload.started_at < func.now() - stale_after)
    failed = session.execute(
        update(Upload).where(*stale, Upload.attempts >= MAX_ATTEMPTS).values(**_TOO_MANY)
    ).rowcount
    requeued = session.execute(
        update(Upload)
        .where(*stale, Upload.attempts < MAX_ATTEMPTS)
        .values(status="queued", started_at=None)
    ).rowcount
    return requeued, failed


def claim_next(session: Session) -> Upload | None:
    """A legrégebbi várakozó job felvétele (`FOR UPDATE SKIP LOCKED`, SPEC 3)."""
    upload = session.execute(
        select(Upload)
        .where(Upload.status == "queued")
        .order_by(Upload.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if upload is None:
        return None
    upload.status = "processing"
    upload.attempts += 1
    upload.started_at = func.now()
    session.flush()
    session.refresh(upload)
    return upload


def _finish(session: Session, upload_id: uuid.UUID, attempt: int, **values: Any) -> bool:
    """Feltételes állapotváltás: csak a még általunk feldolgozott jobot írja."""
    result = session.execute(
        update(Upload)
        .where(
            Upload.id == upload_id,
            Upload.status == "processing",
            Upload.attempts == attempt,
        )
        .values(**values)
    )
    return result.rowcount == 1


def complete(
    session: Session,
    upload_id: uuid.UUID,
    attempt: int,
    rules_version: int,
    items: Iterable[tuple[Row, str]],
) -> bool:
    """Sikeres feldolgozás: a tételek (sor, kategória) mentése, állapot `done`."""
    if not _finish(
        session, upload_id, attempt, status="done", rules_version=rules_version, started_at=None
    ):
        return False
    rows = [
        {
            "upload_id": upload_id,
            "line": row.line,
            "date": row.date,
            "description": row.description,
            "amount": row.amount,
            "category": category,
        }
        for row, category in items
    ]
    if rows:
        session.execute(insert(Transaction), rows)
    return True


def fail_validation(
    session: Session, upload_id: uuid.UUID, attempt: int, errors: Iterable[LineError]
) -> bool:
    """Validálási hiba: végleges `failed`, újrapróbálás nélkül (SPEC 9.4)."""
    return _finish(
        session,
        upload_id,
        attempt,
        status="failed",
        failure_kind="validation",
        errors=[{"line": e.line, "message": e.message} for e in errors],
        started_at=None,
    )


def retry_or_fail(session: Session, upload_id: uuid.UUID, attempt: int) -> str | None:
    """Váratlan hiba: vissza a sorba, a 3. próbálkozás után `failed` (SPEC 9.4).

    Visszaad: az új állapot, vagy `None`, ha a job már nem a miénk.
    """
    if attempt >= MAX_ATTEMPTS:
        return "failed" if _finish(session, upload_id, attempt, **_TOO_MANY) else None
    ok = _finish(session, upload_id, attempt, status="queued", started_at=None)
    return "queued" if ok else None


def age_seconds(session: Session, upload_id: uuid.UUID) -> float:
    """A feltöltés óta eltelt idő másodpercben, az adatbázis órája szerint (a (b) SLO alapja)."""
    age = session.execute(
        select(func.extract("epoch", func.clock_timestamp() - Upload.created_at)).where(
            Upload.id == upload_id
        )
    ).scalar_one()
    return float(age)


def queued_count(session: Session) -> int:
    """A sorban álló (`queued`) jobok száma."""
    return session.scalar(select(func.count()).where(Upload.status == "queued")) or 0
