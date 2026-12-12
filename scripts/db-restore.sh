#!/usr/bin/env bash
# Mentés visszatöltése egy namespace Postgres-adatbázisába: pg_restore a db-0 podban (SPEC 9.10).
#
#   --verify-only  Nem romboló: ideiglenes adatbázisba (koltes_restore_check) tölti vissza,
#                  kiírja a mentés és az élő adatbázis sorszámait és ellenőrzőösszegeit
#                  (scripts/db-stats.sh), majd az ideiglenes adatbázist törli. A prodon is futtatható.
#   kapcsoló nélkül  ROMBOLÓ: az élő adatbázis tábláit a mentés tartalmára cseréli, egy tranzakcióban.
#                  Csak akkor indul, ha a namespace-ben nem fut api- és worker-pod, és a
#                  namespace nevét beírva megerősítik. A prod namespace-t csak a külön
#                  --allow-prod kapcsolóval fogadja el.
#
# A podon belül, a helyi socketen csatlakozik, ezért jelszó nem kell.
# Használat: scripts/db-restore.sh <namespace> <fájl> [--verify-only | --allow-prod]
set -euo pipefail

usage="Használat: scripts/db-restore.sh <namespace> <fájl> [--verify-only | --allow-prod]"
ns="${1:?$usage}"
file="${2:?$usage}"
mode="${3:-}"
case "$mode" in "" | --verify-only | --allow-prod) ;; *) echo "$usage" >&2; exit 2 ;; esac
[ $# -le 3 ] || { echo "$usage" >&2; exit 2; }
root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }
in_pod() { k -n "$ns" exec -i db-0 -c postgres -- "$@"; }

# a prod romboló visszatöltése csak szándékos, külön kapcsolóval
if [ "$ns" = prod ] && [ "$mode" != --verify-only ] && [ "$mode" != --allow-prod ]; then
  echo "HIBA: a prod adatbázis romboló visszatöltéséhez a --allow-prod kapcsoló kell." >&2
  echo "      Nem romboló ellenőrzés: scripts/db-restore.sh prod <fájl> --verify-only" >&2
  exit 1
fi
echo "kontextus: kind-$CLUSTER_NAME, namespace: $ns, mód: ${mode:-romboló visszatöltés}"

if [ ! -f "$file" ]; then
  echo "HIBA: nincs ilyen mentés: $file" >&2
  exit 1
fi
echo "mentés: $file"
echo "sha256: $(sha256sum "$file" | cut -d' ' -f1)"

if [ "$mode" = --verify-only ]; then
  check_db=koltes_restore_check
  drop_check_db() {
    in_pod sh -c 'dropdb --if-exists -U "$POSTGRES_USER" "$1"' sh "$check_db"
  }
  drop_check_db # egy korábbi, megszakadt próba maradéka
  trap drop_check_db EXIT
  in_pod sh -c 'createdb -U "$POSTGRES_USER" "$1"' sh "$check_db"
  in_pod sh -c 'pg_restore --no-owner --exit-on-error -U "$POSTGRES_USER" -d "$1"' sh "$check_db" <"$file"
  echo "== a mentés tartalma (ideiglenes adatbázis: $check_db)"
  "$root/scripts/db-stats.sh" "$ns" "$check_db"
  echo "== az élő adatbázis most"
  "$root/scripts/db-stats.sh" "$ns"
  echo "OK   a mentés visszatölthető; az ideiglenes adatbázist törlöm"
  exit 0
fi

# romboló visszatöltés: írók nélkül, megerősítéssel
running="$(k -n "$ns" get pods -l 'app.kubernetes.io/name in (koltes-api,koltes-worker)' -o name)"
if [ -n "$running" ]; then
  echo "HIBA: a $ns namespace-ben még fut api vagy worker, előbb állítsd le őket:" >&2
  echo "$running" >&2
  exit 1
fi
echo "FIGYELEM: a $ns adatbázis tartalma a mentésre cserélődik; ami a mentés után került be, elveszik."
read -r -p "A folytatáshoz írd be a namespace nevét ($ns): " answer
if [ "$answer" != "$ns" ]; then
  echo "Megszakítva, nem történt változás."
  exit 1
fi
started="$(date -u +%FT%TZ)"
in_pod sh -c 'pg_restore --clean --if-exists --single-transaction --no-owner --exit-on-error \
  -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <"$file"
finished="$(date -u +%FT%TZ)"
echo "OK   visszatöltve ($ns), kezdés: $started, vége: $finished"
echo "== az élő adatbázis a visszatöltés után"
"$root/scripts/db-stats.sh" "$ns"
