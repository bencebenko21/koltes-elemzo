#!/usr/bin/env bash
# Egy namespace Postgres-adatbázisának mentése helyi fájlba: pg_dump -Fc a db-0 podban (SPEC 9.10).
# A mentés CSV-tartalmat hordoz: csak a tulajdonos olvashatja (600), és nem kerül Gitbe (.gitignore).
# A podon belül, a helyi socketen csatlakozik, ezért jelszó nem kell.
# Használat: scripts/db-backup.sh <namespace> [fájl]   (alapból backups/<namespace>-<UTC idő>.dump)
set -euo pipefail

ns="${1:?Használat: scripts/db-backup.sh <namespace> [fájl]}"
root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"
out="${2:-$root/backups/$ns-$(date -u +%Y%m%dT%H%M%SZ).dump}"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }

if [ -e "$out" ]; then
  echo "HIBA: $out már létezik, nem írom felül." >&2
  exit 1
fi
umask 077
mkdir -p "$(dirname "$out")"

started="$(date -u +%FT%TZ)"
# előbb ideiglenes fájlba: megszakadt mentés ne maradjon érvényes nevű fájlként
if ! k -n "$ns" exec db-0 -c postgres -- \
  sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' >"$out.part"; then
  rm -f "$out.part"
  echo "HIBA: a pg_dump nem sikerült ($ns)." >&2
  exit 1
fi
mv "$out.part" "$out"
finished="$(date -u +%FT%TZ)"

# olvasható-e: a pg_restore --list a podban a mentés tartalomjegyzékét adja. A --list csak a
# tartalomjegyzéket olvassa be; a maradékot a cat üríti ki, különben a kubectl stdin-folyama
# időtúllépésig várna.
if ! listing="$(k -n "$ns" exec -i db-0 -c postgres -- \
  sh -c 'pg_restore --list && cat >/dev/null' <"$out")"; then
  echo "HIBA: a mentés tartalomjegyzéke nem olvasható ($out)." >&2
  exit 1
fi
entries="$(grep -c ' TABLE DATA ' <<<"$listing" || true)"
if [ "$entries" -lt 1 ]; then
  echo "HIBA: a mentés tartalomjegyzékében nincs táblaadat ($out)." >&2
  exit 1
fi

echo "OK   mentés: $out"
echo "     namespace: $ns, kezdés: $started, vége: $finished"
echo "     méret: $(stat -c %s "$out") bájt, jogosultság: $(stat -c %a "$out")"
echo "     sha256: $(sha256sum "$out" | cut -d' ' -f1)"
echo "     táblaadat-bejegyzések: $entries"
echo "     a mentés tartalma (sorszám, ellenőrzőösszeg): scripts/db-restore.sh $ns $out --verify-only"
