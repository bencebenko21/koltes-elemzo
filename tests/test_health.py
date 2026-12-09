from fastapi.testclient import TestClient

from koltes.api import app

# a live nem használ adatbázist, ezért itt a lifespan (engine) nélkül is működik
client = TestClient(app)


def test_live_reports_commit(monkeypatch):
    monkeypatch.setenv("GIT_SHA", "abc123")
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "commit": "abc123"}


def test_live_without_commit(monkeypatch):
    monkeypatch.delenv("GIT_SHA", raising=False)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "commit": "unknown"}


def test_ready_without_database_is_503(monkeypatch):
    """Elérhetetlen adatbázisnál 503 (SPEC 9.5). A 200-as eset: tests/test_api.py (integration)."""
    monkeypatch.setenv("PGHOST", "127.0.0.1")
    monkeypatch.setenv("PGPORT", "1")  # ezen a porton nem figyel semmi
    with TestClient(app) as c:
        response = c.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
