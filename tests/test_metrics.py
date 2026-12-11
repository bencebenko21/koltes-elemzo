"""Metrikák (SPEC 9.9; docs/decisions/0011). Az API-részek adatbázis nélkül, a workeré valódival."""

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from koltes import jobs, worker
from koltes.api import app
from koltes.rules import Rule, Rules

RULES = Rules(version=1, rules=(Rule("bolt", "élelmiszer"),))
GOOD = "date,description,amount\n2026-01-05,Bolt,-100\n"
BAD = "date,description,amount\n2026-13-01,Bolt,-100\n"


def submit(db, content: str) -> None:
    with db.begin() as s:
        jobs.submit(s, content.encode())


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def requests(method: str, route: str, status: str) -> float:
    return sample("koltes_http_requests_total", method=method, route=route, status=status)


def test_metrics_endpoint_counts_requests_by_status():
    client = TestClient(app)
    before = requests("GET", "/health/live", "200")
    client.get("/health/live")
    body = client.get("/metrics").text
    assert requests("GET", "/health/live", "200") == before + 1
    assert 'koltes_http_requests_total{method="GET",route="/health/live",status="200"}' in body
    assert "koltes_http_request_duration_seconds_bucket" in body


def test_method_not_allowed_keeps_route_template():
    before = requests("POST", "/health/live", "405")
    assert TestClient(app).post("/health/live").status_code == 405
    assert requests("POST", "/health/live", "405") == before + 1


def test_unmatched_path_gets_fixed_label():
    """A nem illeszkedő útvonal nem kerül címkébe, különben bárki végtelen sorozatot nyithatna."""
    client = TestClient(app)
    before = requests("GET", "unmatched", "404")
    assert client.get("/nincs-ilyen/xyz-123").status_code == 404
    assert requests("GET", "unmatched", "404") == before + 1
    assert "/nincs-ilyen" not in client.get("/metrics").text


def test_unhandled_exception_counts_as_500():
    async def boom():
        raise RuntimeError("szándékos")

    app.add_api_route("/teszt-kivetel", boom)
    try:
        before = requests("GET", "/teszt-kivetel", "500")
        response = TestClient(app, raise_server_exceptions=False).get("/teszt-kivetel")
        assert response.status_code == 500
        assert requests("GET", "/teszt-kivetel", "500") == before + 1
    finally:
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != "/teszt-kivetel"
        ]


@pytest.mark.integration
def test_upload_route_is_template(db):
    with TestClient(app) as client:
        before = requests("GET", "/api/uploads/{upload_id}", "404")
        unknown = "00000000-0000-4000-8000-000000000000"
        assert client.get(f"/api/uploads/{unknown}").status_code == 404
        assert requests("GET", "/api/uploads/{upload_id}", "404") == before + 1
        assert unknown not in client.get("/metrics").text
        # a feltöltés beágyazott routerben van (include_router): ott is sablon a címke
        before = requests("POST", "/api/uploads", "202")
        files = {"file": ("a.csv", GOOD.encode(), "text/csv")}
        assert client.post("/api/uploads", files=files).status_code == 202
        assert requests("POST", "/api/uploads", "202") == before + 1


@pytest.mark.integration
def test_worker_metrics_after_jobs(db, monkeypatch):
    done = sample("koltes_jobs_processed_total", outcome="done")
    invalid = sample("koltes_jobs_processed_total", outcome="validation_failed")
    within_30 = sample("koltes_job_completion_seconds_bucket", outcome="done", le="30.0")
    durations = sample("koltes_job_duration_seconds_count")
    retried = sample("koltes_jobs_retried_total")
    failed = sample("koltes_jobs_failed_total")
    failed_completions = sample("koltes_job_completion_seconds_count", outcome="failed")

    submit(db, GOOD)
    submit(db, BAD)
    worker.refresh_queue_gauge(db)
    assert sample("koltes_jobs_queued") == 2
    assert worker.process_one(db, RULES) and worker.process_one(db, RULES)
    worker.refresh_queue_gauge(db)
    assert sample("koltes_jobs_queued") == 0

    assert sample("koltes_jobs_processed_total", outcome="done") == done + 1
    assert sample("koltes_jobs_processed_total", outcome="validation_failed") == invalid + 1
    assert sample("koltes_job_completion_seconds_bucket", outcome="done", le="30.0") == (
        within_30 + 1
    )
    assert sample("koltes_job_duration_seconds_count") == durations + 2

    # váratlan hiba: két újrapróbálás, a harmadik után technikai failed (SPEC 9.4)
    def boom(_content):
        raise ValueError("szándékos")

    monkeypatch.setattr(worker, "parse_csv", boom)
    submit(db, GOOD + "2026-03-01,Más,-1\n")
    for _ in range(3):
        assert worker.process_one(db, RULES)
    assert sample("koltes_jobs_retried_total") == retried + 2
    assert sample("koltes_jobs_failed_total") == failed + 1
    assert sample("koltes_job_completion_seconds_count", outcome="failed") == failed_completions + 1
