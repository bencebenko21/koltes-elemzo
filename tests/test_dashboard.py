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


def test_slo_row_shows_sli_target_and_budget():
    """SLO-sor (0013): SLI a választott ablakra, cél a címben és küszöbként, hibakeret, idősor."""
    by_id = {p["id"]: p for p in load()["panels"]}
    sli_a, budget_a, sli_b, budget_b = (by_id[i] for i in (11, 12, 13, 14))
    assert "99%" in sli_a["title"] and "95%" in sli_b["title"]
    for panel, target in ((sli_a, 0.99), (sli_b, 0.95)):
        steps = panel["fieldConfig"]["defaults"]["thresholds"]["steps"]
        assert steps[-1]["value"] == target
    for panel in (sli_a, budget_a, sli_b, budget_b):
        expr = panel["targets"][0]["expr"]
        assert "[$__range]" in expr
        # hiányzó hibasorozat (nincs 5xx / technikai hiba) esetén is legyen érték, ne üres
        assert "or vector(0)" in expr, panel["title"]
    assert 'route!~"/metrics|/health/.*"' in sli_a["targets"][0]["expr"]
    assert 'le="30.0"' in sli_b["targets"][0]["expr"]
    assert "koltes_jobs_failed_total" in sli_b["targets"][0]["expr"]
    assert by_id[15]["targets"][0]["expr"].startswith("koltes:sli_availability:ratio_rate5m")
    assert by_id[16]["targets"][0]["expr"].startswith("koltes:sli_jobs_30s:ratio_rate5m")


def test_every_ratio_numerator_defaults_to_zero():
    """Minden hányados-lekérdezés számlálója kapjon `or vector(0)`-t.

    Ha a számláló sorozata nem létezik (nincs 5xx, nincs technikai hiba), a hányados különben
    üres („No data”) lenne 0 helyett. A histogram_quantile nem hányados, ott a hiány nem jelent 0-t.
    """
    ratios = [
        (p["title"], t["expr"])
        for p in panels(load())
        for t in p["targets"]
        if " / " in t["expr"] and "histogram_quantile" not in t["expr"]
    ]
    assert ratios  # van mit ellenőrizni
    for title, expr in ratios:
        assert "or vector(0)" in expr.split(" / ")[0], (title, expr)
