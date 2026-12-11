#!/usr/bin/env bash
# A Prometheus-konfiguráció, az SLO-szabályok és a dashboard-lekérdezések ellenőrzése a rögzített
# Prometheus image promtooljával (docs/decisions/0012, 0013). Docker kell; más eszköz nem.
#   1. promtool check config  (deploy/monitoring/prometheus/prometheus.yml, a rules.yml-lel)
#   2. promtool test rules    (tests/prometheus/rules_test.yml: SLI-k, nulla-hibás esetek)
#   3. a dashboard minden lekérdezése szintaktikailag helyes ($env, $__rate_interval, $__range
#      helyettesítve, ideiglenes recording rule-ként: promtool check rules)
# Használat: scripts/check-monitoring.sh
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

python3 -I - "$root/deploy/monitoring/dashboards/koltes.json" > "$work/dashboard-rules.yml" <<'PY'
import json, sys
dash = json.load(open(sys.argv[1]))
print("groups:\n  - name: dashboard\n    rules:")
n = 0
for panel in dash["panels"]:
    for target in panel.get("targets", []):
        n += 1
        expr = (target["expr"].replace("$env", "dev").replace("$__rate_interval", "1m")
                .replace("$__range", "1h"))
        print(f"      - record: dashboard:q{n}\n        expr: {json.dumps(expr)}")
if n == 0:
    sys.exit("nincs lekérdezés a dashboardban")
PY

promtool() {
  docker run --rm --user "$(id -u):$(id -g)" \
    -v "$root:/repo:ro" -v "$work:/work:ro" \
    -v "$root/deploy/monitoring/prometheus:/etc/prometheus:ro" \
    --entrypoint /bin/promtool "$PROMETHEUS_IMAGE" "$@"
}

echo "== promtool check config"
promtool check config /etc/prometheus/prometheus.yml
echo "== promtool test rules"
promtool test rules /repo/tests/prometheus/rules_test.yml
echo "== dashboard-lekérdezések"
promtool check rules /work/dashboard-rules.yml
