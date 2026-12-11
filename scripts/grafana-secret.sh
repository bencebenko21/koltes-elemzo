#!/usr/bin/env bash
# A grafana-admin Secret (password kulcs) a monitoring namespace-ben, véletlen jelszóval (SPEC 9.9;
# docs/decisions/0012). Idempotens: meglévő Secretet nem ír felül. A Grafana adatbázisa emptyDir-en
# van, ezért minden induláskor a Secretből veszi az admin-jelszót.
# A jelszó nem kerül kimenetbe, fájlba vagy parancssori argumentumba.
# Lekérdezés (csak a saját terminálodba): lásd README, „Megfigyelhetőség”.
# Használat: scripts/grafana-secret.sh   (a monitoring namespace-nek léteznie kell)
set -euo pipefail

ns=monitoring
root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }

if k -n "$ns" get secret grafana-admin >/dev/null 2>&1; then
  echo "OK   grafana-admin Secret már létezik ($ns), változatlan"
  exit 0
fi

# a printf beépített shellparancs, ezért a jelszó a folyamatlistában sem látszik
password="$(openssl rand -hex 16)"
k -n "$ns" create secret generic grafana-admin \
  --from-env-file=<(printf 'password=%s\n' "$password") >/dev/null
unset password
echo "OK   grafana-admin Secret létrehozva ($ns)"
