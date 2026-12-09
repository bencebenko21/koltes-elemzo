#!/usr/bin/env bash
# A koltes-db Secret (PGPASSWORD) létrehozása egy namespace-ben, véletlen jelszóval (SPEC 6, 9.7).
# Idempotens: meglévő Secretet nem ír felül, mert a Postgres a jelszót az első induláskor
# a PVC-be menti; új jelszó csak a PVC törlésével együtt lehetséges (docs/decisions/0008).
# A jelszó nem kerül kimenetbe, fájlba vagy parancssori argumentumba.
# Használat: scripts/db-secret.sh <namespace>   (a namespace-nek léteznie kell)
set -euo pipefail

ns="${1:?Használat: scripts/db-secret.sh <namespace>}"
root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }

if k -n "$ns" get secret koltes-db >/dev/null 2>&1; then
  echo "OK   koltes-db Secret már létezik ($ns), változatlan"
  exit 0
fi

# a printf beépített shellparancs, ezért a jelszó a folyamatlistában sem látszik
password="$(openssl rand -hex 16)"
k -n "$ns" create secret generic koltes-db \
  --from-env-file=<(printf 'PGPASSWORD=%s\n' "$password") >/dev/null
unset password
echo "OK   koltes-db Secret létrehozva ($ns)"
