"""HTTP API (SPEC 4, 9.1, 9.3, 9.5), valódi PostgreSQL-lel."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from koltes.api import BAD_CONTENT_LENGTH, MAX_UPLOAD_BYTES, MULTIPART_OVERHEAD, app
from koltes.models import Upload
from koltes.rules import load_rules
from koltes.worker import process_one

pytestmark = pytest.mark.integration

CSV = (
    "date,description,amount\n"
    "2026-01-05,Fizetés január,450000\n"
    "2026-01-10,Bolt,-12345.5\n"
    "2026-01-15,Valami,-1000\n"
    "2026-02-01,Albérlet,-150000\n"
).encode()

BOUNDARY = "teszthatarolo"


@pytest.fixture
def client(db):
    """Üres táblák (a `db` fixture), az app a teszt-adatbázisra csatlakozik."""
    with TestClient(app) as c:
        yield c


def upload(client, content=CSV):
    return client.post("/api/uploads", files={"file": ("adat.csv", content, "text/csv")})


def count_uploads(db) -> int:
    with db() as s:
        return s.scalar(select(func.count()).select_from(Upload))


def set_state(db, upload_id, **values):
    with db.begin() as s:
        row = s.get_one(Upload, uuid.UUID(upload_id))
        for key, value in values.items():
            setattr(row, key, value)


def multipart_body(content: bytes) -> bytes:
    return (
        (
            f"--{BOUNDARY}\r\n"
            'Content-Disposition: form-data; name="file"; filename="adat.csv"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{BOUNDARY}--\r\n".encode()
    )


MULTIPART_TYPE = {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}


# --- feltöltés (SPEC 9.3) ---


def test_new_upload_is_202_queued(client):
    response = upload(client)
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert uuid.UUID(body["id"])


def test_same_content_while_queued_is_200_same_id(client, db):
    first = upload(client).json()
    response = upload(client)
    assert response.status_code == 200
    assert response.json() == first
    assert count_uploads(db) == 1


def test_same_content_after_validation_failure_is_200_unchanged(client, db):
    first = upload(client).json()
    errors = [{"line": 2, "message": "hibás dátum"}]
    set_state(db, first["id"], status="failed", failure_kind="validation", errors=errors)
    response = upload(client)
    assert response.status_code == 200
    assert response.json() == {"id": first["id"], "status": "failed"}
    status = client.get(f"/api/uploads/{first['id']}").json()
    assert status["errors"] == errors


def test_same_content_after_technical_failure_is_requeued_202(client, db):
    first = upload(client).json()
    set_state(
        db,
        first["id"],
        status="failed",
        failure_kind="technical",
        attempts=3,
        errors=[{"line": None, "message": "túl sok próbálkozás"}],
    )
    response = upload(client)
    assert response.status_code == 202
    assert response.json() == {"id": first["id"], "status": "queued"}
    status = client.get(f"/api/uploads/{first['id']}").json()
    assert (status["attempts"], status["errors"]) == (0, [])
    assert count_uploads(db) == 1


def test_missing_file_is_400(client, db):
    response = client.post("/api/uploads")
    assert response.status_code == 400
    assert count_uploads(db) == 0


def test_exactly_max_size_is_accepted(client):
    assert upload(client, b"x" * MAX_UPLOAD_BYTES).status_code == 202


def test_one_byte_over_max_is_413(client, db):
    response = upload(client, b"x" * (MAX_UPLOAD_BYTES + 1))
    assert response.status_code == 413
    assert count_uploads(db) == 0


def test_large_content_length_is_413_without_reading_body(client, db):
    """A middleware a Content-Length alapján dönt; a törzsből egy bájtot sem olvas."""
    body = multipart_body(b"x" * (MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD))
    read = []

    def stream():
        read.append(True)
        yield body

    headers = {**MULTIPART_TYPE, "Content-Length": str(len(body))}
    response = client.post("/api/uploads", content=stream(), headers=headers)
    assert response.status_code == 413
    assert read == []
    assert count_uploads(db) == 0


def test_chunked_upload_without_content_length_is_checked_by_read(client, db):
    """Content-Length nélkül (chunked) a végpont olvasási korlátja dönt."""
    body = multipart_body(b"x" * (MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD + 1))

    def stream():
        yield body

    response = client.post("/api/uploads", content=stream(), headers=MULTIPART_TYPE)
    assert response.status_code == 413
    assert count_uploads(db) == 0


# --- állapot és riport (SPEC 9.5) ---


def test_status_fields(client):
    created = upload(client).json()
    response = client.get(f"/api/uploads/{created['id']}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "status", "attempts", "rules_version", "created_at", "errors"}
    assert (body["id"], body["status"], body["attempts"]) == (created["id"], "queued", 0)
    assert body["rules_version"] is None
    assert body["errors"] == []


@pytest.mark.parametrize("upload_id", [str(uuid.uuid4()), "nem-uuid"])
def test_unknown_upload_is_404(client, upload_id):
    assert client.get(f"/api/uploads/{upload_id}").status_code == 404
    assert client.get(f"/api/uploads/{upload_id}/report").status_code == 404


def test_report_before_done_is_409(client):
    created = upload(client).json()
    assert client.get(f"/api/uploads/{created['id']}/report").status_code == 409


def test_report_after_processing(client, db):
    created = upload(client).json()
    rules = load_rules()
    assert process_one(db, rules) is True

    response = client.get(f"/api/uploads/{created['id']}/report")
    assert response.status_code == 200
    assert response.json() == {
        "upload_id": created["id"],
        "rules_version": rules.version,
        "currency": "HUF",
        "months": [
            {
                "month": "2026-01",
                "income": "450000.00",
                "expense": "13345.50",
                "net": "436654.50",
                "by_category": {
                    "egyéb": "-1000.00",
                    "jövedelem": "450000.00",
                    "élelmiszer": "-12345.50",
                },
            },
            {
                "month": "2026-02",
                "income": "0.00",
                "expense": "150000.00",
                "net": "-150000.00",
                "by_category": {"lakhatás": "-150000.00"},
            },
        ],
    }


# --- oldal és próbák ---


def test_index_page_has_upload_form(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'enctype="multipart/form-data"' in response.text
    assert 'name="file"' in response.text


def test_ready_with_database(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --- Content-Length szűrés hatóköre és hibás fejléc ---


@pytest.mark.parametrize("value", [b"abc", b"-1", b"1e6", b" 10", b"\xb2"])
def test_invalid_content_length_is_400_not_500(client, db, value):
    response = client.post(
        "/api/uploads", content=b"", headers={**MULTIPART_TYPE, "Content-Length": value}
    )
    assert response.status_code == 400
    assert response.json() == {"detail": BAD_CONTENT_LENGTH}
    assert count_uploads(db) == 0


def test_absurdly_long_content_length_is_413_not_500(client, db):
    headers = {**MULTIPART_TYPE, "Content-Length": "9" * 5000}
    response = client.post("/api/uploads", content=b"", headers=headers)
    assert response.status_code == 413
    assert count_uploads(db) == 0


@pytest.mark.parametrize("value", ["abc", str(10 * MAX_UPLOAD_BYTES)])
def test_content_length_check_applies_only_to_upload_route(client, value):
    """Más útvonalon a Content-Length fejléc nem számít (nincs 400/413)."""
    headers = {"Content-Length": value}
    assert client.get("/health/live", headers=headers).status_code == 200
    missing = client.get(f"/api/uploads/{uuid.uuid4()}", headers=headers)
    assert missing.status_code == 404


# --- a hibaválasz nem tartalmaz belső részletet ---


def test_unexpected_error_is_plain_500_without_details(db, monkeypatch):
    from sqlalchemy.exc import OperationalError

    def boom(_session, _content):
        raise OperationalError("SELECT titkos FROM uploads", {"p": "Titkos leírás"}, None)

    monkeypatch.setattr("koltes.api.jobs.submit", boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        response = c.post("/api/uploads", files={"file": ("adat.csv", CSV, "text/csv")})
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
