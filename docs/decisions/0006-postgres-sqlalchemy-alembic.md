# 0006: PostgreSQL 18, SQLAlchemy 2, psycopg 3, Alembic; job-sor az adatbázisban

- Dátum: 2026-12-09
- Állapot: elfogadva

## Kontextus
A SPEC PostgreSQL-t, SQLAlchemy-t és Alembicet ír elő, és a job-sornak is PostgreSQL-ben kell lennie
(`SELECT ... FOR UPDATE SKIP LOCKED`). Ki kellett választani a drivert, a verziókat, a kapcsolódási
adatok átadását és a CI adatbázisát. Ellátási lánc szabály: csak legalább 7 napos kiadás.

## Döntés
- **Verziók** (a határ 2026-12-02, mert a döntés napja 2026-12-09):

  | Csomag | Verzió | Kiadva | Megjegyzés |
  |---|---|---|---|
  | SQLAlchemy | 2.1.9 | 2026-11-16 | a 2.1.10 (12-04) túl friss volt |
  | Alembic | 1.20.1 | 2026-10-22 | |
  | psycopg[binary] | 3.3.9 | 2026-11-12 | a 3.3.10 (12-08) túl friss volt |
  | Mako, MarkupSafe | 1.4.3, 3.0.4 | 2026-09-22, 2026-10-02 | az Alembic függőségei |
  | tzdata | 2026.6 | 2026-10-28 | lásd lent |
  | PostgreSQL image | `postgres:18.7-trixie@sha256:64c8b0d3…` | 2026-11-26 | Compose, CI; a K8s-ben is ez lesz |

- **Driver:** psycopg 3 a `binary` wheellel (nem kell fordítani); a SQLAlchemy 2 ajánlott PostgreSQL-drivere.
- **PostgreSQL 18**, nem 19: a 19.0 egy új főverzió első kiadása, a 18-as ág érettebb. Az alpine változat
  kimaradt, mert a tag 2026-12-08-án újraépült (túl friss digest).
- **Kapcsolódás:** a szabványos libpq változók (`PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`).
  A psycopg magától olvassa, így nincs saját URL-összerakás, és a jelszó csak a környezetben van.
  Helyben a gitignore-olt `.env` adja (a `.env.example` jelszó nélkül van a Gitben), a Kubernetesben (M2/d)
  a bootstrap által generált Secret.
- **Job-sor:** az `uploads` tábla egy sora egyben a job. Felvétel `FOR UPDATE SKIP LOCKED`-del, utána azonnali
  commit; beragadás a `started_at` és az adatbázis órája alapján (60 mp). A befejező írás feltételes
  (`status = 'processing'` és a felvételkori próbálkozásszám), hogy egy lassú worker ne írja felül a már
  visszasorolt és újra felvett jobot. Külön sorkezelő (Redis, RabbitMQ) nem kell.
- **Migráció:** Alembic, kézzel átnézett revíziók; a tesztek `alembic check`-kel igazolják, hogy a modellek és
  a migrált séma egyeznek.

## A `tzdata` függőség
A `uv.lock` minden platformra érvényes, ezért bekerült a `tzdata`. Csak Windowson kell
(`psycopg` → `tzdata; sys_platform == 'win32'`): Linuxon, így a venv-ben, a CI-ban és a Docker image-ben
nem települ.

## A dátumkorlát és a frissítés módja
- A korlát a `pyproject.toml` `[tool.uv.exclude-newer-package]` részében van, és a uv innen a `uv.lock`
  `[options.exclude-newer-package]` részébe is beírja. Csomagonként van megadva, mert a már lockolt
  `httpx2` 2.18.1 (2026-12-07) frissebb a határnál, így egy globális `exclude-newer` azt visszaléptetné.
- Eredetileg csak a `uv add --exclude-newer-package` parancssori kapcsolójával adtuk meg. Ez csak a lockba
  került, és a következő sima `uv run` kivette onnan (a verziók nem változtak). Ezért került a korlát a
  `pyproject.toml`-ba, ahonnan tartósan érvényes.
- **Frissítés:** a dátumot a `pyproject.toml`-ban egy legalább 7 nappal korábbi napra kell átírni, majd
  `uv lock --upgrade-package <csomag>`, és ellenőrizni a `uv.lock` diffjét (verziók és kiadási dátumok).
- A CI és a Dockerfile `uv sync --frozen`-nel telepít: pontosan a `uv.lock`-ban rögzített verziókat,
  újraoldás nélkül. Ott tehát a dátumkorlát nem is számít; az új verzió csak egy szándékos, átnézett
  lock-frissítéssel kerülhet be. (A `--frozen` nem ellenőrzi, hogy a lock egyezik-e a `pyproject.toml`-lal;
  azt a `--locked` tenné.)

## Kivétel: a CI adatbázis-jelszava
A CI `test` jobjának Postgres service-e rögzített jelszót kap a workflow-ban (`ci-only-not-a-secret`).
Ez nem titok: egy eldobható, csak a futás idejére létező, kívülről nem elérhető konténer jelszava, és
máshol nem használjuk. Így a CI-hoz nem kell GitHub Secret. Ha az M3-ban a gitleaks jelzi, ezt a
sort kell kivételként felvenni.

## Alternatívák
- psycopg2: régebbi API, a psycopg 3 az utódja.
- asyncpg és async SQLAlchemy: a worker és az API is egyszerű, szinkron kód elég.
- Egy `DATABASE_URL` változó: a jelszó is az URL-be kerülne, és a különleges karaktereket kódolni kellene.
- Redis vagy RabbitMQ a sorhoz: a SPEC PostgreSQL-t ír elő, és egy szolgáltatással kevesebb.
