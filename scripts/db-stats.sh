#!/usr/bin/env bash
# Táblánkénti sorszám és ellenőrzőösszeg egy namespace Postgres-adatbázisában (SPEC 6, 9.10).
# Az ellenőrzőösszeg: md5 a sorok szöveges alakjának md5-jeiből, id szerinti sorrendben.
# Két adatbázis tartalma akkor azonos, ha minden sora egyezik.
# Csak olvas. A podon belül, a helyi socketen csatlakozik, ezért jelszó nem kell.
# Használat: scripts/db-stats.sh <namespace> [adatbázis]   (alapból a pod POSTGRES_DB-je)
set -euo pipefail

ns="${1:?Használat: scripts/db-stats.sh <namespace> [adatbázis]}"
db="${2:-}"
root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
export PATH="$root/.tools/bin:$PATH"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }

# az adatbázis neve argumentumként megy a pod shelljének ($1), nem a parancs szövegébe
k -n "$ns" exec -i db-0 -c postgres -- \
  sh -c 'psql -X -q -v ON_ERROR_STOP=1 -At -F " " -U "$POSTGRES_USER" -d "${1:-$POSTGRES_DB}"' sh "$db" <<'SQL'
SELECT 'uploads', count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY t.id)), '-')
  FROM uploads t
UNION ALL
SELECT 'transactions', count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY t.id)), '-')
  FROM transactions t
UNION ALL
SELECT 'alembic_version', count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY t.version_num)), '-')
  FROM alembic_version t;
SELECT 'legutobbi_feltoltes', coalesce(to_char(max(created_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), '-')
  FROM uploads;
SQL
