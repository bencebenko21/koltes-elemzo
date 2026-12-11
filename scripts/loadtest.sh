#!/usr/bin/env bash
# Terhelésteszt a dev környezeten (SPEC 9.9; docs/decisions/0013): port-forward a dev API-ra és a
# Prometheusra (megszakadáskor újraindul), majd scripts/loadtest.py. Az SLI-ket a szerveroldali
# metrikák adják, ezért a port-forward egy-egy megszakadása nem torzítja őket (a kliens hibaként
# számolja). Kimenet: <out>/summary.json és a lekérdezések nyers JSON-ja.
# Használat: scripts/loadtest.sh [out-könyvtár] [további loadtest.py kapcsolók, pl. --duration 2100]
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"
out="${1:-$root/docs/evidence/m5-loadtest}"
shift || true

api_port=18000
prom_port=19090

# port-forward, ami megszakadás után 1 mp múlva újraindul
forward() {
  local ns="$1" target="$2" ports="$3"
  while true; do
    kubectl --context "kind-$CLUSTER_NAME" -n "$ns" port-forward "$target" "$ports" >/dev/null 2>&1 || true
    echo "port-forward újraindul: $ns $target ($(date -u +%FT%TZ))" >&2
    sleep 1
  done
}

cleanup() {
  # a ciklusok és a bennük futó kubectl-ek leállítása
  for pid in $(jobs -p); do
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT

forward dev svc/api "$api_port:80" &
forward monitoring svc/prometheus "$prom_port:9090" &

# mindkét port-forward él
for _ in $(seq 30); do
  if curl -sf "http://localhost:$api_port/health/ready" >/dev/null &&
    curl -sf "http://localhost:$prom_port/-/ready" >/dev/null; then
    break
  fi
  sleep 1
done
curl -sf "http://localhost:$api_port/health/live"
echo

cd "$root"
uv run python scripts/loadtest.py --api "http://localhost:$api_port" \
  --prometheus "http://localhost:$prom_port" --out "$out" "$@"
