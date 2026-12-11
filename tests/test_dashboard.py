"""A Gitben tárolt Grafana-dashboard (SPEC 9.9; docs/decisions/0012) szerkezete.

A PromQL-szintaxist a promtool ellenőrzi (docs/ai-log.md, M5/c); itt a provisioninghoz szükséges
mezőket és a környezetszűrőt nézzük.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "deploy/monitoring/dashboards/koltes.json"
DATASOURCES = ROOT / "deploy/monitoring/grafana/datasources.yaml"
REQUIRED_METRICS = (
    "koltes_http_requests_total",
    "koltes_http_request_duration_seconds_bucket",
    "koltes_jobs_processed_total",
    "koltes_jobs_failed_total",
    "koltes_jobs_retried_total",
    "koltes_job_duration_seconds_bucket",
    "koltes_jobs_queued",
)


def load() -> dict:
    return json.loads(DASHBOARD.read_text())


def panels(dash: dict) -> list[dict]:
    return [p for p in dash["panels"] if p["type"] != "row"]


def test_identity_and_env_variable():
    dash = load()
    assert dash["uid"] == "koltes"
    (env,) = [v for v in dash["templating"]["list"] if v["name"] == "env"]
    assert [o["value"] for o in env["options"]] == ["dev", "prod"]


def test_every_query_uses_provisioned_datasource_and_env_filter():
    assert "uid: prometheus" in DATASOURCES.read_text()
    for panel in panels(load()):
        assert panel["datasource"]["uid"] == "prometheus", panel["title"]
        assert panel["targets"], panel["title"]
        for target in panel["targets"]:
            assert target["datasource"]["uid"] == "prometheus", panel["title"]
            assert 'env="$env"' in target["expr"], (panel["title"], target["expr"])


def test_required_metrics_have_panels():
    exprs = " ".join(t["expr"] for p in panels(load()) for t in p["targets"])
    for metric in REQUIRED_METRICS:
        assert metric in exprs, metric


def test_unique_panel_ids():
    ids = [p["id"] for p in load()["panels"]]
    assert len(ids) == len(set(ids))
