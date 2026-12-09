from fastapi.testclient import TestClient

from koltes.api import app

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


def test_ready():
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
