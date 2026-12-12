# AI-napló

Minden szelet végén: kérés, eredmény, hibák, ellenőrzés. Csak valóban megtörtént dolgok.

## 2026-12-07: Spec-áttekintés és M0

**Kérés**
1. A SPEC.md és a CLAUDE.md áttekintése: hiányok, ellentmondások, terjedelem.
2. Eszközellenőrzés az M0-M3-hoz.
3. M0 terv.

Jóváhagyás után az M0 végrehajtása, a nyitott részletek alapértékeinek rögzítése a SPEC-ben.

**Eredmény**
- Spec-áttekintés: a 6 nap kevés az M0-M7-re; nyitott volt, hogy ki frissíti az image tag-et Gitben, hogyan viszonyul a validálási hiba az újrapróbáláshoz, mi történik a hash-duplikációnál, és több CSV- és API-részlet.
- Döntések a felhasználótól:
  - publikus repo és image;
  - CI-s visszacommit hurokvédelemmel;
  - visszafelé kompatibilis migrációk;
  - monitoring Helm nélkül.
- A SPEC.md új 9. fejezete rögzíti az alapértékeket.
- M0:
  - `git init`;
  - uv projekt Python 3.12-vel, pytest és ruff;
  - üres teszt;
  - `scripts/check-tools.sh` mérföldkő-paraméterrel;
  - README, `docs/decisions/0001-python-es-uv.md`, CLAUDE.md parancsok.

- A felhasználó kérésére módosítva a SPEC 9. fejezetében:
  - kikerült a `[skip ci]` hurokvédelmi réteg, mert egy ilyen commitra tett `v*` tag nem indítaná a kiadást;
  - az azonos hash-ű, technikai hiba miatt `failed` feltöltés újrafeltöltéskor visszakerül a sorba, validálási hibánál nem (M2-ben teszttel).

**Hibák**
- A `check-tools.sh` első változata a hiányzó `kubectl`-t „OK”-nak jelezte, mert a `| head` elnyelte a hibakódot. Javítás: `bash -o pipefail`, újrafuttatva helyes.
- Eszközállapot:
  - a `docker` a Windows-os Docker Desktop binárisa, a démon nem érhető el WSL-ből;
  - hiányzik a `kubectl` és a `kind`;
  - a `gh` nincs bejelentkezve.
  
  Ezek M1-hez kellenek.

**Ellenőrzés**
- `uv run pytest`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `scripts/check-tools.sh M0` (exit 0) és `M1` (exit 1, a várt hiányokkal)

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M1 terv és M1/a (health app, Docker image)

**Kérés**
1. Állapot-összefoglaló (SPEC, CLAUDE.md, AI-napló, git), M1 terv a), b), c) szeletekre, ellenőrző parancsokkal és kézi lépésekkel.
2. Jóváhagyás után M1/a: minimális app health végponttal, Docker image.

**Eredmény**
- M1 terv: a) app + image helyben; b) GitHub repo, CI, GHCR; c) kind, bootstrap, Argo CD, dev overlay, CI tag-frissítés.
- A felhasználó kiegészítései: az Argo CD manifest `kubectl apply --server-side`-dal települjön (M1/c); a README-ben legyen megjegyzés a CI visszacommitja utáni `git pull --rebase`-ről (M1/c); a `/health/ready` M1-ben mindig 200, M2-ben pótoljuk.
- M1/a:
  - függőségek: `fastapi`, `uvicorn`; dev: `httpx2`;
  - `src/koltes/api.py`: `GET /health/live`, `GET /health/ready`;
  - `tests/test_health.py`;
  - `Dockerfile` (kétlépcsős, uv a `uv.lock` szerint, UID 10001), `.dockerignore`;
  - `docs/decisions/0002-fastapi-uvicorn-docker.md`, README futtatási rész.
- Eszközállapot: a Docker-démon már elérhető WSL-ből; az M1-hez csak a `kind` hiányzik (M1/c-ben pótoljuk), GitHub remote még nincs (M1/b).

**Hibák**
- Az első tesztfutás `StarletteDeprecationWarning`-ot adott: a Starlette `TestClient` a `httpx` helyett `httpx2`-t vár. Javítás: `httpx` → `httpx2` dev függőség, utána figyelmeztetés nélkül zöld.
- A felhasználó kérésére a `httpx2` hitelességét a commit előtt ellenőriztük:
  - a pontos figyelmeztetés: ``StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.``;
  - ugyanez a szöveg és az `import httpx2` szerepel az upstream `encode/starlette` `starlette/testclient.py` fájljában; a `docs/testclient.md` szerint a `TestClient` a `httpx2`-re épül, a sima `httpx` elavult;
  - a Starlette 1.10.0 PyPI-metaadataiban a `full` extra a `httpx2>=2.0.0`-t tartalmazza;
  - PyPI: szerző Tom Christie, karbantartó Pydantic Services Inc., projektlink `github.com/pydantic/httpx2` (a repó létezik, 2026-05-11 óta, nem archivált); első kiadás 2026-05-11, a 2.18.1 feltöltve 2026-12-07; az elmúlt hónapban kb. 512 millió letöltés (pypistats).
  - Ezért a `httpx2` maradt.

**Ellenőrzés**
- `uv run pytest` (3 passed), `uv run ruff check .`, `uv run ruff format --check .`
- `docker build -t koltes:dev .`, `docker run`, majd `curl` a `/health/live` és `/health/ready` végpontra (`{"status":"ok"}`), `docker exec ... id` (uid=10001), image mérete 136 MB.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: Push előtti ellenőrzés és M1/b (CI, GHCR)

**Kérés**
1. Push előtt: a git log szerzői címeinek ellenőrzése; titokra utaló minták keresése a teljes történetben.
2. M1/b pontos terve (workflow, jobonkénti jogosultságok, rögzített action-verziók), jóváhagyás után a megvalósítás. A `gh repo create` és a `git push` parancsot a felhasználó futtatja.

**Eredmény**
- Szerzői cím: mindkét commit a személyes címmel készült. A felhasználó döntése: noreply címre átírva (`git config user.email` csak ebben a repóban, majd `git rebase -r --root --exec 'git commit --amend --no-edit --reset-author'`). Az új hash-ek: M0 `5a2e81d` (korábban `f940ce5`), M1/a `e96a86e` (korábban `deb71e4`). A `--reset-author` miatt a két commit dátuma az átírás időpontja lett. A repó fájljaiban nem volt hivatkozás a régi hash-ekre.
- Titok-keresés (a teljes történetben, kézi `git grep` mintákkal): nincs `.env` vagy kulcsfájl, nincs token- vagy kulcsminta; csak ártalmatlan találatok (`.gitignore`, `.dockerignore`, SPEC szöveg). A gitleaks az M3-ban jön.
- M1/b:
  - `.github/workflows/ci.yml`: `test` job (push és PR), `image` job (csak main push) a GHCR-be `sha-<teljes SHA>` taggel; workflow szinten `permissions: {}`, jobonként a szükséges; `paths-ignore` a hurokvédelemhez; `concurrency`.
  - Action-ök commit SHA-ra rögzítve. A felhasználó kérése: legalább 7 napos kiadás. A `setup-uv` v10.4.2 (2026-12-03) túl friss volt, helyette v10.4.1 (2026-12-01); a v10.4.2 egy általunk nem használt beállítás hibáját javítja.
  - `docs/decisions/0003-github-actions-ghcr.md`, README: CI-badge, image neve, hibaelhárítás (`gh auth refresh -s workflow`, privát GHCR-csomag).
  - A korábbi terv „Workflow permissions: Read and write” kézi lépése elmaradt: a jobonkénti `permissions` ezt felülírja.

**Hibák**
- Nem volt.

**Ellenőrzés**
- Helyben: `uv run pytest` (3 passed), `uv run ruff check .`, `uv run ruff format --check .`; a workflow YAML-t PyYAML-lel beolvastuk, és ellenőriztük, hogy minden `uses` 40 jegyű SHA-ra mutat.
- A felhasználó létrehozta a publikus repót (`gh repo create ... --public`), és pusholta a main-t.
- CI (`gh run watch 48364675582 --exit-status`): `test` 17 mp, `image` 33 mp, mindkettő zöld, exit 0.
- `docker logout ghcr.io` után `docker pull ghcr.io/bencebenko21/koltes-elemzo:sha-8cdf930…` sikeres (a csomag külön beállítás nélkül publikus lett); a konténer `/health/live` válasza `{"status":"ok"}`, UID 10001.
- A csomag láthatóságát az API-n nem kérdeztük le (a `gh` tokenből hiányzik a `read:packages`); a bejelentkezés nélküli pull ezt igazolja.
- Próba-PR: ez a naplóbejegyzés egy külön ágon, PR-ként; elvárás: csak a `test` job fut, az `image` kimarad.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M1/c1 (kind, Argo CD, dev környezet)

**Kérés**
- M1/c terve, majd jóváhagyás után az M1/c1 megvalósítása. A felhasználó kiegészítései: `readOnlyRootFilesystem` mellé `emptyDir` a `/tmp`-re, ha kell (ellenőrizve); az Argo CD admin jelszava sehova nem kerül, csak a lekérdezés módja a README-be; a `GIT_SHA` build-arg (c2) a Dockerfile végére megy. A bootstrapet Claude futtatja, de csak a scriptek átnézése, a commit és a push után.

**Eredmény**
- A PR #1 merge-e után a main CI-je zöld (`test`, `image`), az image `sha-def80b3…` létezik.
- A GitHub webes merge commitja (`def80b3`) a felhasználó személyes címével készült (a committer `GitHub <noreply@github.com>`). Döntés: a commit marad, a felhasználó bekapcsolja a GitHubon az e-mail-cím elrejtését.
- Az M1/c két commitra bontva: c1 (fürt, Argo CD, manifestek, kézi kezdő tag) és c2 (CI visszacommit, látható próbaváltozás).
- Rögzített verziók (mind legalább 7 napos): kind v0.33.0 (2026-08-26), node `kindest/node:v1.37.0` digesttel, kubectl v1.37.3 (2026-11-25; a v1.37.4 aznapi volt), Argo CD v3.6.4 (2026-12-02). Checksumok a hivatalos forrásokból a `scripts/versions.env`-ben.
- `/tmp`-ellenőrzés: `docker run --read-only` mellett az app elindul és válaszol, de a Python `tempfile` hibát ad (`No usable temporary directory`). Ezért a Deploymentben `emptyDir` (64 Mi) van a `/tmp`-re.
- Új fájlok: `scripts/versions.env`, `scripts/install-tools.sh`, `scripts/bootstrap.sh`, `deploy/kind-config.yaml`, `deploy/base/`, `deploy/overlays/dev/`, `deploy/argocd/app-dev.yaml`, döntés 0004; README Kubernetes rész; `check-tools.sh` a `.tools/bin`-t is nézi.

**Hibák**
- Nem volt (a bootstrap elsőre lefutott, lásd az M1/c2 bejegyzést).

**Ellenőrzés**
- `bash -n` mindhárom scriptre; `kubectl kustomize deploy/overlays/dev` (namespace `dev`, image `sha-def80b3…`). A `shellcheck` nincs telepítve, azzal nem ellenőriztük.
- A push utáni ellenőrzés (bootstrap, Argo CD szinkron) eredményei: lásd az M1/c2 bejegyzést.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M1/c2 (CI visszacommit, automatikus telepítés devbe)

**Kérés**
- M1/c2: CI `deploy-dev` job (visszacommit a dev overlayba), `GIT_SHA` build-arg a Dockerfile végén, `commit` mező a `/health/live`-ban. A felhasználó kiegészítései: a végső próba kimenetei a `docs/evidence/m1-gitops.md`-be is kerüljenek; ebben a bejegyzésben legyen rögzítve a c1 push utáni ellenőrzés; commit előtt helyi ellenőrzés, a pusht a felhasználó futtatja.

**A c1 push utáni ellenőrzés (elvégezve, a c2 előtt)**
- A c1 push után (a felhasználó pusholta) a CI zöld (`test`, `image`).
- `scripts/bootstrap.sh` első futás: kind és kubectl letöltve és checksummal ellenőrizve, fürt létrehozva, Argo CD telepítve, `koltes-dev` létrehozva; 1 perc 55 mp.
- Második futás: letöltés nélkül (`checksum egyezik`), `namespace/argocd unchanged`, `application.argoproj.io/koltes-dev unchanged`; 2 mp, exit 0.
- `kubectl -n argocd get application koltes-dev`: `Synced`, `Healthy`, revízió `25c4991…` (a c1 commit).
- A `dev` namespace-ben az `api` Deployment 1/1, image `sha-def80b3…`; port-forwarddal `/health/live` és `/health/ready`: `{"status":"ok"}`.
- A podban: uid 10001, a gyökér csak olvasható (`Read-only file system`), a `/tmp` írható (emptyDir).
- `scripts/check-tools.sh M1`: exit 0 (a kind a `.tools/bin`-ből).

**Eredmény**
- `Dockerfile` vége: `ARG GIT_SHA=unknown`, `ENV GIT_SHA=$GIT_SHA`; a CI `build-args: GIT_SHA=${{ github.sha }}`.
- `/health/live`: `{"status":"ok","commit":"<GIT_SHA>"}`; két új teszt (beállított és hiányzó `GIT_SHA`).
- CI `deploy-dev` job (csak main push, `contents: write`): `sed` cseréli a `newTag`-et, `grep` ellenőrzi, commit a `github-actions[bot]` noreply címével, `git pull --rebase`, push.
- `docs/decisions/0005-gitops-argocd.md`; README: „Munkafolyamat (GitOps)” rész és hibaelhárítás a `git pull --rebase`-ről.

**Hibák**
- Nem volt. A próba elsőre sikerült; az Argo CD kézi frissítés nélkül, a bot commitja után 41 mp-cel telepített.

**Ellenőrzés**
- Helyben: lásd a commit előtti kimeneteket (pytest, ruff, docker build a `GIT_SHA`-val, cache-próba); a `sed` lépést egy másolaton szimuláltuk (helyes csere, és rossz formátumú sornál a `grep` miatt exit 1).
- Végső próba (a felhasználó pusholta a `3e33c15`-öt), részletes kimenetek: `docs/evidence/m1-gitops.md`.
  - `gh run watch 48369551063 --exit-status`: `test` 12 mp, `image` 32 mp, `deploy-dev` 7 mp, exit 0.
  - `git pull --rebase` után a `git log`: `9986ea6 github-actions[bot] … deploy(dev): sha-3e33c15`; a diff csak a `newTag` sor (`sha-def80b3…` → `sha-3e33c15…`).
  - `gh run list --commit 9986ea6…`: 0 futás (a hurokvédelem működik).
  - `koltes-dev`: `Synced`, `Healthy`, revízió `9986ea6…`; a szinkron-történet szerint 18:07:00Z-kor, kézi frissítés nélkül.
  - `curl /health/live`: `{"status":"ok","commit":"3e33c1570fe12e381c5f560dd0849f149c4fbd9d"}`.
- **Az M1 „Kész, ha” feltétele teljesült.**

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M2 terv és M2/a (CSV-ellenőrzés, kategorizálás, összesítés)

**Kérés**
1. M2 terv legfeljebb 4 szeletben, ellenőrző paranccsal és kézi teendőkkel; különös figyelemmel a SPEC 9. fejezetére és a `/health/ready` DB-ellenőrzésére.
2. Jóváhagyás után M2/a az `m2` ágon.

**Eredmény**
- M2 terv: a) tiszta logika; b) adatbázis, migráció, job-sor, DB a Compose-ban; c) API, worker, teljes Compose, E2E; d) Kubernetes (Postgres, Secret, init container, worker).
- A felhasználó döntései:
  - `m2` ág, szeletenként PR-ellenőrzés, merge csak a d) után (a DB-t ellenőrző `/health/ready` Postgres nélkül elrontaná a devet);
  - DB nélkül a `uv run pytest` egyértelmű üzenettel bukjon; gyors futás: `-m "not integration"` (README-be);
  - d) ellenőrzése a merge előtt: `kind load docker-image`, ideiglenes `m2-test` namespace, E2E ellene, majd a namespace törlése;
  - a `bootstrap.sh` előbb a `dev` namespace-t, utána a `koltes-db` Secretet hozza létre;
  - a CI Postgres jelszava kivételként a döntési dokumentumba.
- Az `m2` ág az `origin/main`-ről indult (`fd4bcf5`, a bot deploy-commitja), hogy a dev overlayben ne legyen ütközés.
- M2/a:
  - `src/koltes/csv_check.py`: a 9.1 szabályai, `{line, message}` hibák fizikai sorszámmal, legfeljebb 100; egy sor több hibája `; `-vel összefűzve;
  - plusz szabály: az összeg legfeljebb 10 egész jegy, mert a `NUMERIC(12,2)` többet nem tárol (a SPEC ezt nem mondja ki, a tárolásból következik);
  - `src/koltes/rules.py` és `rules/categories.toml` (`version = 1`, 13 szabály); `RULES_FILE` környezeti változóval felülírható;
  - `src/koltes/report.py`: havi `income`, `expense`, `net`, `by_category`, 2 tizedesjegyű szövegek;
  - Dockerfile: `WORKDIR /app`, `COPY rules`.

**Hibák**
- Az első tesztfutásban egy teszt elbukott: a feltevés az volt, hogy a `Bo"lt` (idézőjel egy idézetlen mezőben) hibás CSV. A Python `csv` modul `strict` módban is elfogadja. A tesztet két valóban hibás esetre cseréltük (szöveg a záró idézőjel után; le nem zárt idézőjel), és egy külön teszt rögzíti, hogy a `Bo"lt` elfogadott.

**Ellenőrzés**
- `uv run pytest -q`: 73 passed; `uv run ruff check .`, `uv run ruff format --check .`: hibátlan.
- `docker build`, majd `docker run --read-only ... load_rules()`: `version 1 szabály 13`.

**Átnézés után**
- A felhasználó döntése: a 10 egész jegyes korlát marad, és bekerült a SPEC 9.1-be a hibaüzenettel együtt; a teszt most a pontos üzenetet ellenőrzi.
- A `Bo"lt` elfogadása marad (a Python `csv` modul dokumentált viselkedése); egy mondatban a SPEC 9.1-be került.
- A SPEC 9.1 összeg-mintája `\d` helyett `[0-9]` (csak ASCII számjegy), a kóddal egyezően (a Python `\d` más írásrendszerek számjegyeit is elfogadná).
- `uv run pytest -q`: 73 passed; ruff hibátlan.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M2/b (adatbázis, migráció, job-sor, DB a Compose-ban)

**Kérés**
- Az M2/b a jóváhagyott terv szerint, a függőségek és a postgres image kiadási dátumainak bemutatásával kezdve. A felhasználó pontosításai a terv jóváhagyásakor:
  - a „DB nélkül is zöld” próba valóban leállított adatbázissal fusson;
  - a CI Postgres service kapjon `health-cmd`/`interval`/`retries` beállítást;
  - a `uv add` után listázzuk az újonnan lockolt csomagokat, és jelezzük, ha a várt hatnál több van.

**Eredmény**
- Függőségek (legalább 7 napos kiadás, határ 2026-12-02): SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg[binary] 3.3.9; a SQLAlchemy 2.1.10 és a psycopg 3.3.10 túl friss volt. Image: `postgres:18.7-trixie`, digestre rögzítve (a 19.0 és a friss alpine digest kimaradt).
- A `uv add` után 7 új csomag került a lockba, a várt 6 helyett: a `tzdata` a psycopg Windows-only függősége, Linuxon nem települ. A felhasználó jóváhagyta.
- `src/koltes/db.py`: kapcsolat a szabványos libpq változókból (`PGHOST` … `PGPASSWORD`).
- `src/koltes/models.py`: `uploads` (a job is ez), `transactions`; egységes constraint-nevek.
- `src/koltes/jobs.py`:
  - `submit` (duplikáció, 9.3), `claim_next` (`FOR UPDATE SKIP LOCKED`), `requeue_stale` (60 mp, 3 próbálkozás);
  - `complete`, `fail_validation`, `retry_or_fail`: feltételes írással, hogy egy lassú worker ne írja felül az újra felvett jobot.
- Alembic: `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_initial.py` (csak új táblák és indexek); a Dockerfile bemásolja őket (az M2/d init containeréhez).
- `compose.yaml` (csak `db`, `127.0.0.1:5432`, healthcheck), `.env.example` (jelszó nélkül); a helyi `.env` jelszava kiírás nélkül generálva.
- CI: a `test` job Postgres service-t kap healthcheckkel és `PG*` env-vel; rögzített, nem titkos jelszó (kivétel a 0006-ban).
- `tests/conftest.py`: külön `koltes_test` adatbázis, minden futáskor üres sémára migrálva; DB nélkül egyértelmű leállás.
- `docs/decisions/0006-postgres-sqlalchemy-alembic.md`: a választások, a `tzdata`, a dátumkorlát és frissítése, a `--frozen` mód, a CI-jelszó kivétel. README, CLAUDE.md tesztparancs.

**Hibák**
- A `uv add --exclude-newer-package` csak a `uv.lock`-ba írta a dátumkorlátot. Az első `uv run --env-file .env pytest` kiírta: „Resolving despite existing lockfile due to removal of exclude newer for package `psycopg`”, és kivette a korlátot a lockból (a verziók nem változtak). Javítás: a korlát a `pyproject.toml` `[tool.uv.exclude-newer-package]` részébe került, onnan a lockba is; utána a `uv run` már nem oldott újra.
- A 0006 első változata tévesen azt állította, hogy a `--frozen` elbuktatja a buildet, ha a lock nem egyezik a `pyproject.toml`-lal; ezt a `--locked` tenné. Javítva a commit előtt.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 93 passed (73 korábbi + 20 integrációs).
- Leállított DB-vel (`docker compose stop db`): `uv run pytest -q -m "not integration"`: 73 passed, 20 deselected, exit 0; `uv run pytest -q`: „Nincs elérhető PostgreSQL az integrációs tesztekhez (… Connection refused / … No such file or directory)” útmutatással, exit 1.
- `uv run ruff check .`, `uv run ruff format --check .`: hibátlan; `uv sync --frozen`: rendben.
- `docker compose config -q`; a `db` konténer `healthy`.
- `docker build`, majd `docker run --read-only --network host --env-file .env koltes:dev`: `alembic heads` → `0001 (head)`, `alembic upgrade head` lefut, `alembic current` → `0001 (head)`.
- `scripts/check-tools.sh M2`: exit 0.
- CI (a felhasználó pusholta a `6492bd8`-at; PR-futás `48380081504`): `test` 26 mp, zöld; a log szerint „postgres service is healthy.”, `93 passed`, ruff hibátlan; az `image` és a `deploy-dev` kimaradt (PR).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M2/c terv és M2/c1 (API, worker)

**Kérés**
- Az M2/c terve a korábban jóváhagyott irány szerint, a python-multipart kiadási dátumával; szeletenként jóváhagyás.
- A felhasználó döntései: a c) két commitban (c1: API + worker + tesztek; c2: teljes Compose, E2E, CI); kiegészítés a c1-be: a `POST /api/uploads` előtt `Content-Length`-ellenőrzés (1 MiB + kis tűrés felett azonnal 413, a törzs feldolgozása nélkül), teszttel; fejléc nélkül maradjon a `read(1 048 577)` ellenőrzés.

**Eredmény**
- Függőség: `python-multipart` 0.0.34 (2026-11-16, a legfrissebb, 23 napos). A lockba pontosan 1 új csomag került (régi és új névlista `comm`-különbsége).
- `src/koltes/api.py`:
  - `GET /` feltöltő űrlap;
  - `POST /api/uploads`: 202 / 200 (9.3), 400, 413; a `Content-Length` előszűrés tűrése 16 KiB;
  - `GET /api/uploads/{id}`, `/report` (404, 409);
  - `/health/ready`: `SELECT 1`, hibánál 503.
- A nem UUID formájú azonosító is 404 (nem 422).
- `src/koltes/worker.py`: `process_one` (felvétel és eredmény külön tranzakcióban, váratlan hibánál `retry_or_fail`), `run()` 1 mp-es lekérdezéssel, SIGTERM/SIGINT-re a folyamatban lévő job után leáll.
- Tesztek: `tests/test_api.py` (16), `tests/test_worker.py` (6); a `tests/test_health.py` mindig-200-as `ready` tesztje helyett egy 503-as (DB nélkül) és egy 200-as (DB-vel, a `test_api.py`-ban). Ez az M1-ben jelzett ideiglenes állapot pótlása, nem lazítás.
- `docs/decisions/0007-api-worker-compose.md`, README „Futtatás helyben”, CLAUDE.md „Futtatás”.
- A munkafában maradt M2/b-naplósor (a zöld CI-futás) is ebbe a commitba kerül.

**Hibák**
- Az első ruff-futás 4 hibát adott (3 túl hosszú sor; B008: `File(None)` alapértékként). Javítás: sortörések, `Annotated[UploadFile | None, File()] = None`.
- A kézi próbánál a `pkill -f` a saját shellt is leállította (a minta a parancssorban is szerepelt), ezért a kimenet megszakadt. Az API-t utána PID alapján állítottuk le; a worker naplója szerint a SIGTERM rendben lefutott.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 115 passed.
- A `Content-Length` teszt valóban a middleware-t méri: a feltételt ideiglenesen `False`-ra cserélve a teszt elbukott (`assert [True] == []`, a törzs beolvasódott), visszaállítva zöld.
- Leállított DB-vel: `uv run pytest -q -m "not integration"`: 73 passed, 42 deselected, exit 0 (benne az 503-as teszt); a sima `uv run pytest` egyértelmű üzenettel leáll.
- `uv run ruff check .`, `uv run ruff format --check .`: hibátlan.
- Kézi próba (uvicorn és worker helyben, curl):
  - ready 200;
  - helyes CSV: 202, majd `done`, a riport helyes;
  - hibás CSV: `failed`, `[{"line":2,"message":"érvénytelen összeg: 'abc' (pl. -1234.50)"}]`, a riport 409;
  - fájl nélkül 400; 1,1 MB: 413;
  - a worker SIGTERM után: „leállás a folyamatban lévő job után”, „worker leállt”.
- `docker build`, majd `docker run --read-only --tmpfs /tmp --network host --env-file .env koltes:dev python -m koltes.worker`: elindul (szabályverzió 1), SIGTERM-re leáll; az image-ben `python_multipart 0.0.34`.
- CI-ban még nem futott: a push után derül ki.

**Átnézés után** (a felhasználó három pontja)
1. *A Content-Length szűrés csak a `POST /api/uploads`-ra vonatkozzon, érvénytelen fejlécre ne legyen 500.*
   - A middleware minden kérésen lefutott (belül szűrt az útvonalra), és két esetben 500-at adott volna:
     - a `²` latin-1 fejlécnél, mert az `isdigit()` igaz, az `int()` hibát dob;
     - 4300 jegynél hosszabb számnál.
   - Javítás: a middleware helyett a feltöltési útvonal saját route-osztálya (`UploadLimitRoute`). A `check_content_length` csak ASCII számjegyet fogad el; érvénytelen fejlécre `400` („érvénytelen Content-Length fejléc”), 18 jegy felett `413`.
2. *A hibaválaszban ne legyen belső részlet.* A saját hibák rögzített szövegűek. Új teszt: egy SQL-szöveget és paramétert hordozó kivételnél a válasz csak `Internal Server Error`.
3. *A worker naplója ne írja ki a CSV tartalmát.*
   - A normál naplósorok eddig is csak azonosítót és darabszámot írtak. A `log.exception` viszont a teljes tracebacket kiírta a kivétel szövegével, és a SQLAlchemy hibaszövege alapból tartalmazza az SQL-paramétereket, vagyis mentéskor a leírásokat is.
   - Javítás: a worker kivételnél csak a típust naplózza; az engine `hide_parameters=True`.
- Hibák:
  - A hibás `Content-Length` első tesztjei rossz okból voltak zöldek: a httpx a `\xb2` bájtot `Â²`-ként adta tovább, a régi middleware ezt figyelmen kívül hagyta, és a végpont „hiányzik a fájl” 400-zal válaszolt.
  - Javítás: a teszt a pontos hibaüzenetet is ellenőrzi; a `²` és a `١` esetet a `check_content_length` egységtesztje (`tests/test_upload_limit.py`) fedi.
- Ellenőrzés:
  - Az új tesztek a javítás előtt elbuktak: a 5000 jegyű fejléc 500-at adott; a naplóban szerepelt a CSV leírása; a `hide_parameters` hamis volt.
  - Javítás után `uv run --env-file .env pytest -q`: 144 passed; ruff hibátlan.
  - Valódi uvicorn ellen, nyers sockettel: `abc`, `²` és 5000 jegy → a uvicorn maga ad 400-at („Invalid HTTP request received.”), az app kódja el sem indul; `2000000` → 413 a mi üzenetünkkel; `GET /health/live` `2000000`-es fejléccel → 200. A szerver naplójában nincs traceback.
  - Az útvonal-hatókör tesztje a régi middleware-rel is zöld lett volna (az is csak erre az útvonalra szűrt); a jövőbeli regressziót védi.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M2/c2 (teljes Compose, E2E teszt, CI e2e job)

**Kérés**
- Az M2/c2 a jóváhagyott terv szerint: teljes Compose, E2E teszt külön mappában (`e2e/`) megadható URL ellen (a d) szeletben a Kubernetes-példány ellen is), CI `e2e` job.
- A felhasználó kiegészítése: a 0007 rögzítse egy mondatban, hogy az E2E a helyben épített image-et teszteli, az `image` job ugyanabból a Dockerfile-ból és ugyanazon a commiton épít, ezért a kettő egyezik.

**Eredmény**
- `compose.yaml`: `db`, `migrate` (egyszeri `alembic upgrade head`), `api` (healthcheck a `/health/ready`-re, `127.0.0.1:8000`), `worker`; csak olvasható gyökér, `tmpfs` `/tmp`; `PGHOST: db`.
- `e2e/`: `conftest.py` (`E2E_BASE_URL`, legfeljebb 60 mp várakozás a ready-re), `helpers.py` (feltöltés, várakozás `done`/`failed`-ig `E2E_TIMEOUT`, alap 30 mp), `test_flows.py` (a SPEC 2. fejezetének három folyamata; futásonként egyedi tartalom a hash-duplikáció miatt). `.dockerignore`: `e2e`.
- CI: új `e2e` job (push és PR; `docker compose build`, majd `docker compose up -d --wait`, `uv run pytest e2e`, hibánál konténernaplók, végén `down -v`); az `image` job `needs: [test, e2e]`. Új action nincs, a meglévő rögzített SHA-k.
- 0007 kiegészítve (Compose, E2E, CI-job, a helyben épített és a GHCR-image egyezése); README „Futtatás Compose-zal és E2E teszt”; CLAUDE.md E2E parancs.

**Hibák**
- Az első `docker compose up --build` ugyanazt a `koltes:dev` image-et háromszor építette párhuzamosan (minden app-szolgáltatásnak volt `build: .`-je). Javítás: csak a `migrate` épít, a többi `pull_policy: never`-rel ugyanazt a taget használja. Törölt image-ből indítva is egyszer épül, és elindul.
- Az első változatban a tesztek a `conftest`-ből importálták a segédfüggvényeket; ez a `tests/conftest.py`-jal ütközhetett volna, ezért külön `e2e/helpers.py`-ba kerültek.
- Az első ruff-futás 4 túl hosszú docstring-sort jelzett; rövidítve.
- A CI-szerű próba első változatát (`.env` áthelyezése, `docker compose down -v` a fő projekten) a gépi jóváhagyás leállította, mert a fejlesztői adatbázis kötetét törölte volna. Helyette külön projektnévvel (`-p koltes-ci --env-file /dev/null`) futott; csak a `koltes-ci_pgdata` törlődött, a `koltes_pgdata` megmaradt.

**Ellenőrzés**
- `docker compose config -q`; `docker compose up -d --build --wait` (a végleges változatban külön `build`, lásd lent): exit 0, kb. 8 mp; `docker compose ps -a`: `api` healthy, `migrate` Exited (0), `worker` Up. A `--wait` az egyszeri `migrate` mellett helyben (Compose v5.7.1) működik.
- `uv run pytest e2e -v`: 3 passed (4,15 mp); azonnal újra: 3 passed.
- Negatív próbák: leállított workerrel (`E2E_TIMEOUT=5`) mindhárom teszt „A job 5 mp alatt nem fejeződött be (utolsó állapot: queued). Fut a worker?” üzenettel bukik; rossz címmel (`:8999`) 60 mp után „A példány nem ready … (ConnectError, 60 mp)”, exit 1.
- CI-szerű futás `.env` nélkül, csak környezeti változókkal (a CI-jelszóval), külön projektként: `up` exit 0, `uv run pytest e2e`: 3 passed.
- A workflow YAML beolvasva: jobok `test, e2e, image, deploy-dev`; `image.needs = [test, e2e]`; minden `uses` 40 jegyű SHA.
- `uv run --env-file .env pytest -q`: 144 passed; `uv run pytest -q -m "not integration"`: 90 passed, 54 deselected; `uv run ruff check .`, `uv run ruff format --check .`: hibátlan.
- CI-ban még nem futott (a GitHub runner Compose-verziója és a `--wait` viselkedése a push után derül ki).

**Átnézés után**
- A felhasználó kérése: a CI `e2e` jobban és a README-ben az `up` előtt explicit `docker compose build` lépés legyen, hogy az image létezése ne függjön a Compose-verzió indítási sorrendjétől. Átírva a CI-ban, a README-ben, a CLAUDE.md-ben, a `compose.yaml` fejlécében, az E2E üzeneteiben és a 0007-ben.
- Közben kiderült: a `migrate` `pull_policy: build` beállítása miatt az `up` a külön build után is újraépített (a kimenetben „Building”). Kivettük; az `up` most csak hiányzó image-nél épít.
- Hiba: az első ismételt próbánál nem állítottam le a fő `db`-t, ezért a `koltes-ci` adatbázisa nem kapta meg az 5432-es portot (`port is already allocated`). Leállítás után megismételve.
- Ellenőrzés (`-p koltes-ci --env-file /dev/null`, törölt image-ből):
  - `docker compose build`: exit 0; utána `docker compose up -d --wait`: exit 0, „Building” nélkül; `uv run pytest e2e -q`: 3 passed;
  - `build` nélkül, hiányzó image-nél az `up` egyszer épít, exit 0;
  - `uv run --env-file .env pytest -q`: 144 passed; ruff hibátlan; a `koltes_pgdata` kötet megmaradt.
- CI (a felhasználó pusholta a `953b309`-et; PR-futás `48390695485`, `gh run watch --exit-status`: exit 0): `test` 24 mp, `e2e` 44 mp, zöld; az `image` és a `deploy-dev` kimaradt (PR). A runneren Docker Compose v2.38.2; a `--wait` az egyszeri `migrate` mellett ott is működött (`migrate` Exited, `api` Healthy), `3 passed`.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M2/d terv és M2/d1 (Kubernetes: Postgres, Secret, init container, worker)

**Kérés**
- Az M2/d terve a korábban jóváhagyott irány szerint; két szelet: d1 (manifestek, Secret-script, bootstrap, próba az ideiglenes `m2-test` namespace-ben), d2 (merge, ellenőrzés a dev ellen, bizonyíték).
- A felhasználó kiegészítései a jóváhagyáskor:
  - a `db` StatefulSet és a `worker` is kapjon erőforrás-kérést és -korlátot;
  - PVC-jogosultsági hibánál `fsGroup: 999` mehet, a csak olvasható gyökér nem lazítható;
  - a fast-forward merge előtt ellenőrizni kell, hogy az `origin/main` nem lépett-e előre az `fd4bcf5` óta; ha igen, megállás.
- A megállás után: a d1 a frissített mainre épüljön; a `bootstrap.sh` pipefail-hibájának javítása; az idő előtti merge naplózása; a bizonyíték a dev helyreállását is mutassa.

**Az idő előtti merge**
- A d1 próbája után a dev Application revíziója `1eb7cd3` volt. A `git fetch` szerint a PR #2-t a d) előtt a GitHub webes felületén merge-elték: `ea09b84 Merge pull request #2 from bencebenko21/m2` (20:58 +0100), utána a CI visszacommitolt (`1eb7cd3 deploy(dev): sha-ea09b84`).
- A merge commit a felhasználó személyes e-mail-címével készült (mint az M1-ben a `def80b3`), és már publikus.
- Hatás a devben: az új, adatbázist igénylő image Postgres nélkül került ki. Az új `api` pod `/health/ready`-je 503 volt, ezért soha nem lett ready (0/1); a rollout beragadt, az Application `Synced`, `Progressing`, kb. 10 perc után `Degraded`. A régi (M1-es) pod (1/1) végig szolgált, adat nem veszett el.
- A megállási szabály (az `origin/main` ellenőrzése a merge előtt) ezt jelezte, mielőtt a d1 commitolódott vagy a merge megtörtént volna. Ezt a fürt állapota vetette fel (a vártnál újabb revízió), a `git fetch` igazolta.
- Döntés: nincs revert. Az `m2` fast-forwarddal az `origin/main`-re lépett, a d1 erre épül, és a d1 helyi fast-forward merge-e állítja helyre a devet.

**Eredmény**
- `deploy/base/`:
  - `db-config.yaml`: ConfigMap a nem titkos libpq változókkal;
  - `postgres.yaml`: headless Service és StatefulSet `db`, 1 Gi PVC, `pg_isready` próbák, uid 999, csak olvasható gyökér `emptyDir`-rel a `/var/run/postgresql` és `/tmp` alatt, erőforrás-korlát;
  - `deployment.yaml`: `migrate` init container (`alembic upgrade head`), `envFrom` a ConfigMapből és a `koltes-db` Secretből;
  - `worker.yaml`: worker Deployment, ugyanaz a securityContext, erőforrás-korlát.
- `scripts/db-secret.sh <namespace>`: a `koltes-db` Secret (`PGPASSWORD`) véletlen jelszóval, csak ha még nincs; a jelszó nem kerül kimenetbe, fájlba vagy argumentumba.
- `scripts/bootstrap.sh`: az Application előtt a `dev` namespace és a Secret; a `kind get clusters | grep -qx` cső helyett folyamat-behelyettesítés (pipefail mellett a `grep -q` korai kilépése miatt a feltétel tévesen hamis lehetett; a shellcheck SC2337 jelezte).
- `docs/decisions/0008-kubernetes-postgres.md`, README (Kubernetes rész, hibaelhárítás).

**Hibák**
- Az ideiglenes overlay első változata abszolút úttal hivatkozott a `deploy/base`-re; a Kustomize ezt elutasítja („new root … cannot be absolute”). Relatív úttal működött.
- A worker SIGTERM-naplóját először a pod törlése után akartam lekérni, akkor már nem volt elérhető; másodszor a leállítás közben követve (`logs -f`) sikerült.

**Ellenőrzés**
- `m2-test` namespace (helyben épített `koltes:m2-test` image, `kind load docker-image`, ideiglenes overlay a scratchpadben, Argo CD nélkül):
  - `scripts/db-secret.sh m2-test` kétszer: „létrehozva”, majd „már létezik, változatlan”; a Secret kulcsai: `['PGPASSWORD']`;
  - `kubectl apply -k`, a három rollout 26 mp alatt kész; az init container kétszer újraindult, amíg a DB elindult, utána a migráció lefutott („Running upgrade -> 0001”); a worker addig `OperationalError`-t naplózott, de nem állt le;
  - `fsGroup` nem kellett; uid: api és worker 10001, db 999; mindhárom podban `touch /probe`: „Read-only file system”;
  - port-forward után `/health/live` (`commit` 953b309…), `/health/ready` `{"status":"ok"}`; `E2E_BASE_URL=http://localhost:8001 uv run pytest e2e -v`: 3 passed;
  - PVC: egy `done` feltöltés a `db-0` törlése és újraindulása után is `done`, ugyanazzal a PVC-vel;
  - worker `rollout restart`: „SIGTERM: leállás a folyamatban lévő job után”, „worker leállt”;
  - az újraindítások után az E2E újra 3 passed; végül `kubectl delete namespace m2-test` (15 mp), a PV is törlődött.
- `scripts/bootstrap.sh` (a dev Secret létrehozása): exit 0, 2,8 mp; második futás: „már létezik (dev), változatlan”, exit 0.
- `kubectl kustomize deploy/overlays/dev`: a három app-konténer (az init container is) `sha-ea09b84…`, a Postgres a rögzített digest.
- `uv run --env-file .env pytest -q`: 144 passed; `uv run ruff check .`, `uv run ruff format --check .`: hibátlan.
- A dev helyreállítása a merge után: lásd az M2/d2 bejegyzést.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->
- A PR #2-t én merge-eltem véletlenül a webes felületen.
- A GitHubon bekapcsoltam az e-mail-cím elrejtését („Keep my email addresses private”).

## 2026-12-09: M2/d2 (merge, a dev helyreállása, M2 lezárása)

**Kérés**
- A PR #3 CI-jának ellenőrzése, a merge előtti `origin/main`-ellenőrzés, majd a felhasználó fast-forward merge-e után a dev ellenőrzése, a bizonyíték (`docs/evidence/m2-kubernetes.md`) és a napló lezárása.

**Eredmény**
- PR #3 CI (`48396011591`, `0974ff5`): `test` és `e2e` zöld, az `image` és a `deploy-dev` kimaradt.
- A merge előtt az `origin/main` még az `1eb7cd3`-n volt, és a `0974ff5` őse volt (`git merge-base --is-ancestor`).
- A felhasználó fast-forwarddal pusholta a main-t (20:21:40Z); merge commit nem készült, a PR #3 „merged” lett.
- Main CI (`48396758118`): `test` (144 passed), `e2e` (3 passed), `image`, `deploy-dev` zöld; a bot commitja `3132a9f`, rá 0 futás.
- Az Argo CD 20:24:32Z-kor magától telepítette a `3132a9f`-et: `Synced`, `Healthy`; a `db-0`, az `api` és a `worker` Running, mind a `sha-0974ff5…` image-dzsel (az init container is). A `0974ff5`-öt külön nem telepítette, ezért átmeneti hibás állapot most nem volt.
- `docs/evidence/m2-kubernetes.md`; README állapotsor: „M2 kész”.

**Hibák**
- A hurokvédelem első ellenőrzésénél elrontottam a `gh run list --commit` argumentumát (a SHA-t hibásan fűztem össze), ezért a 0 találat értelmetlen volt. A teljes SHA-val újrafuttatva: 0 futás.

**Ellenőrzés**
- `kubectl -n argocd get application koltes-dev`: `Synced Healthy 3132a9f…`; a szinkron-történetben `1eb7cd3` (20:00:19Z), majd `3132a9f` (20:24:32Z).
- `kubectl -n dev logs deploy/api -c migrate`: „Running upgrade -> 0001”; az init container egyszer indult újra a DB indulásáig.
- Port-forward után `/health/live`: `commit` `0974ff5…`; `/health/ready`: `{"status":"ok"}`; `E2E_BASE_URL=http://localhost:8000 uv run pytest e2e -v`: 3 passed.
- **Az M2 „Kész, ha” feltétele teljesült** (a három folyamat teszttel igazolt helyben, CI-ban és a dev környezetben).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M3 terv és M3/a (eszközök, gitleaks, titokkezelés)

**Kérés**
- Az M2 lezárása (lásd M2/d2), majd az M3 terve szeletekben, rögzített, legalább 7 napos eszközverziókkal.
- A felhasználó döntései:
  - wrapper action-ök helyett checksummal ellenőrzött hivatalos binárisok, a checksum forrása a 0009-ben;
  - a base image-ek digestre rögzítve, a frissítés módjával (M3/b);
  - minta-SBOM a `docs/evidence/` alá is (M3/b);
  - GHCR-login és push csak main-en, PR-on csak build és vizsgálat (M3/b);
  - az M3 külön `m3` ágon, egy PR-ral, a végén fast-forward merge.

**Eredmény**
- `m3` ág az `origin/main`-ről (`043f15e`, a bot deploy-commitja az M2 lezárása után).
- Verziók (határ: 2026-12-02): Trivy v0.77.0 (2026-12-01), Syft v1.57.2 (2026-11-16), gitleaks v8.30.1 (2026-03-21), mind a legfrissebb. A checksumok a kiadások hivatalos `*_checksums.txt` fájljából (`scripts/versions.env`).
- `scripts/install-tools.sh`:
  - választható eszközlista (alap: mind);
  - `tar.gz` kezelés: az archívum checksumja után bontja ki a binárist;
  - ismeretlen eszköznél exit 2;
  - a bootstrap csak a `kind kubectl`-t kéri.
- `.github/workflows/secrets.yml`: gitleaks minden pushnál (bármely ág és tag) és PR-nél, teljes történettel, `--redact`, `contents: read`.
- `check-tools.sh`: a trivy, a syft és a gitleaks M3-tól kötelező.
- `docs/decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md` (első rész); README „Biztonság és titkok”; CLAUDE.md titokkeresés-parancs.

**Hibák**
- A syft verziósora először `… | grep -m1` csővel készült; a shellcheck SC2337-et jelzett (pipefail mellett a `grep` korai kilépése). Javítva `<<<`-ra.
- A CI-szimuláció első változata egy friss klónban futott, de a klón a commitolt, régi `install-tools.sh`-t tartalmazta, ezért a gitleaks nem települt (exit 127). A munkafa scriptjeit a klónba másolva megismételtem.

**Ellenőrzés**
- `scripts/install-tools.sh`: első futás 3,1 mp, a három archívum „checksum egyezik”; második futás: mind „már letöltve, checksum egyezik”; `install-tools.sh foo`: exit 2.
- Negatív checksum-próba (a scripts másolata, nullás `GITLEAKS_SHA256`): „HIBA: a checksum nem egyezik, nem telepítem”, exit 1, a `.tools/bin` és a `.tools/dl` üres maradt.
- `gitleaks git --redact -v .` a teljes történetre: 18 commit, „no leaks found”, exit 0. A 20 commitból a két merge commit (`def80b3`, `ea09b84`) nincs benne; saját tartalmat nem visznek be (`git show --cc`: 0 sor).
- Negatív gitleaks-próba egy scratchpad-repóban, véletlenszerűen generált, `ghp_` formájú, nem valódi tokennel: `RuleID: github-pat`, `Secret: REDACTED`, „leaks found: 1”, exit 1.
- CI-szimuláció friss klónban (a munkafa scriptjeivel): `install-tools.sh gitleaks`, majd `gitleaks git`: „no leaks found”, exit 0.
- Titokkezelés:
  - `git check-ignore -v .env` → `.gitignore:11`;
  - Gitben követett `.env*`: csak a `.env.example`, abban `PGPASSWORD=` üres;
  - `.env` a teljes történetben soha nem volt;
  - `kind: Secret` a `deploy/` alatt nincs;
  - az Argo CD a devben csak ConfigMapet, Service-eket, Deploymenteket és StatefulSetet kezel, Secretet nem.
- `scripts/check-tools.sh M3`: exit 0; `M2`: exit 0. A workflow YAML beolvasva (`on: push, pull_request`, `permissions: {}`, a jobé `contents: read`), a `uses` 40 jegyű SHA.
- CI (a felhasználó pusholta a `4667787`-et, draft PR #4): `secrets` push-futás (`48400141510`) és PR-futás (`48400170966`) zöld, 7-7 mp; a naplóban „gitleaks archívum, checksum egyezik”, `gitleaks 8.30.1`, „19 commits scanned”, „no leaks found”. `ci` PR-futás (`48400170977`): `test` és `e2e` zöld, az `image` és a `deploy-dev` kimaradt.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M3/b (Trivy, SBOM, digestre rögzített base image-ek)

**Kérés**
- Az M3/b a jóváhagyott terv szerint. A felhasználó kiegészítései:
  - a 0009 rögzítse a PR-en is megmaradó `packages: write` kompromisszumát és az indoklását;
  - Trivy-kivétel (`.trivyignore`) csak a felhasználó jóváhagyásával; kritikus hibánál először a base image digestjének frissítése (legalább 7 napos kiadásra);
  - az `upload-artifact` SHA-ja a kiadási dátumával.

**Eredmény**
- Dockerfile: `python:3.12.16-slim-trixie@sha256:5b5fe805…` (2026-11-28) mindkét lépcsőben, `ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0…` (2026-11-17). A Python-digest megegyezik az előző `3.12-slim` taggel.
- `ci.yml` `image` job: push és PR esetén is fut. Lépései: `docker build`, `install-tools.sh trivy syft`, Trivy (`CRITICAL`, `--ignore-unfixed`, `--exit-code 1`), Syft SPDX JSON, `actions/upload-artifact` v7.0.2 (`cf430e030ddbb5b0abf93d22962f4752f3646cd9`, 2026-10-07), artifact `sbom-<SHA>`. A GHCR-login és a `docker push` csak main-pushnál fut. A `docker/setup-buildx-action` és a `docker/build-push-action` kikerült.
- 0009 kiegészítve: image-vizsgálat és SBOM, a `packages: write` kompromisszum, a Trivy-kivétel szabálya, a base image-ek és a frissítés módja. 0003-ban hivatkozás a változásra. README „CI és image”.

**Hibák**
- A változott fájlokra futtatott `gitleaks dir` több útvonalat kapott, de csak egyet fogad, ezért a teljes munkakönyvtárat vizsgálta, és a helyi, gitignore-olt `.env` jelszavát jelezte (`generic-api-key`, kitakarva). Ez nincs Gitben. Mappánként újrafuttatva: nincs találat.

**Ellenőrzés**
- `docker build` a rögzített digestekkel: cache-ből (0,45 mp), vagyis ugyanaz a base; 180 MB, a source label megvan. A konténer `--read-only` mellett elindul, `/health/live` `{"status":"ok",…}`; a worker modul betölthető (szabályverzió 1).
- Trivy (a CI parancsával) a saját image-re: exit 0. Tájékoztatásul az előzetes próbában 56 HIGH (47 javítás nélküli, 9 javítható); a küszöb a SPEC szerint csak a kritikus.
- Negatív Trivy-próba: `python:3.12.10-slim-bookworm` (2025-05-22, `--image-src remote`): „Total: 7 (CRITICAL: 7)”, exit 1.
- Syft: SPDX-2.3, 118 csomag, köztük `fastapi 0.166.0`, `psycopg 3.3.9`, `python 3.12.16`; 2,4 MB.
- A workflow YAML beolvasva: jobok `test, e2e, image, deploy-dev`; az `image`-nek nincs job-feltétele, a login lépésé és a push lépésé `github.event_name == 'push' && github.ref == 'refs/heads/main'`; a `deploy-dev` változatlan; minden `uses` 40 jegyű SHA.
- `uv run --env-file .env pytest -q`: 144 passed; ruff hibátlan; `gitleaks git`: no leaks found.
- CI (a felhasználó pusholta a `4618633`-at; PR #4):
  - `secrets` push (`48404789073`) és PR (`48404802411`): zöld;
  - `ci` PR-futás (`48404802409`): `test`, `e2e`, `image` zöld (az `image` 52 mp); a lépések: build, `install-tools.sh trivy syft` („checksum egyezik”), Trivy (debian 13.8 és 24 python-pkg cél, mind 0 kritikus), Syft, `upload-artifact`; a `docker/login-action` és a „push (csak main)” lépés `skipped`; a `deploy-dev` kimaradt.
  - Artifact: `sbom-e78fdb0…` (PR-futásban a `github.sha` a PR merge commitja), 331 730 bájt tömörítve, lejár 2027-03-09. `gh run download 48404802409 -n sbom-e78fdb0…`: `sbom.spdx.json`, 2,49 MB, SPDX-2.3, 118 csomag, `Tool: syft-1.57.2`.
  - `docker manifest inspect …:sha-e78fdb0…`: exit 1, a PR-image nem került a GHCR-be; kontrollként a main `sha-579957c…` image-e: exit 0.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-09: M3/c (merge, bizonyíték, M3 lezárása)

**Kérés**
- A merge előtti ellenőrzés, a felhasználó fast-forward pusha után a main-futás, a dev és az SBOM ellenőrzése, a minta-SBOM a `docs/evidence/` alá, a bizonyíték és a napló lezárása.

**Eredmény**
- A merge előtt: az `origin/main` a `043f15e`-n, az `m3` őse; a PR #4 ready, MERGEABLE, minden ellenőrzés zöld. A munkafában lévő naplósor miatt a `git checkout main` hibát adott volna, ezért checkout nélküli pusht javasoltam: a felhasználó `git push origin m3:main`-t futtatott. Merge commit nincs, a PR #4 „merged” (21:15:21Z).
- Main `ci` (`48407002864`): mind a négy job zöld; az `image` jobban most a login és a push is lefutott (`digest: sha256:7bed65d0…`). `secrets` (`48407002722`): 20 commit, „no leaks found”.
- A bot commitja `4c6838b` (rá 0 futás); az Argo CD 21:22:13Z-kor telepítette, `Synced Healthy`.
- `docs/evidence/m3-sbom.spdx.json`: a main-futás artifactja változatlanul (2,49 MB, a sha256 egyezik a letöltöttel). A gitleaks nem talál benne semmit, ezért a `secrets` workflow nem fog rá jelezni.
- `docs/evidence/m3-security.md`; README állapot „M3 kész”.

**Hibák**
- A dev ellenőrzésénél a 8000-es port foglalt volt („bind: address already in use”), a port-forward elindulás után leállt, ezért az első curl és E2E nem érte el az API-t. WSL-ben nem futott ilyen folyamat (valószínűleg a Windows oldalon vagy a felhasználó munkamenetében foglalt); nem nyúltam hozzá, a 8002-es porttal megismételtem.
- Az Argo-várakozó ciklus a podok indulásakor még `Progressing`-et látott; 15 mp-cel később `Synced Healthy`.

**Ellenőrzés**
- `gh run watch 48407002864 --exit-status`: exit 0.
- `docker manifest inspect …:sha-4618633…`: exit 0 (a GHCR-en van).
- `kubectl -n argocd get application koltes-dev`: `Synced Healthy 4c6838b…`; podok: `api`, `worker` (új), `db-0` Running.
- Port-forward (8002) után `/health/live`: `commit` `4618633…`; `/health/ready`: ok; `uv run pytest e2e -v`: 3 passed.
- `gh run download 48407002864 -n sbom-4618633…`: SPDX-2.3, 118 csomag, `Tool: syft-1.57.2`.
- **Az M3 „Kész, ha” feltétele teljesült** (zöld pipeline, letölthető SBOM).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-10: M4 terv és M4/a (prod környezet)

**Kérés**
- Az M4 terve szeletekben (prod környezet, `v*` tag a prod overlayhez, rollback `git revert`-tel, kipróbálva), külön namespace-ben, saját Postgres-sel és Secrettel, idempotens bootstrappal.
- A felhasználó döntései:
  - a prod overlay `newTag`-je a verziótag (`vX.Y.Z`);
  - rollback-próba két ép verzió között (`v0.2.0` → `v0.1.0`); a hibás verzió visszaállítása az M6-ban;
  - `m4` ág, PR, fast-forward merge; a bootstrap az M4/a merge-e után fusson;
  - M4/b: tagnél nincs újraépítés, csak egy `vX.Y.Z` címke a meglévő `sha-<SHA>` image digestjére (a teszt kapuőrként futhat);
  - M4/b: a `deploy-dev` és a `deploy-prod` külön `concurrency` csoportban, mindkettő `git pull --rebase` után pusholjon.

**Eredmény**
- `m4` ág a `da5cd1b`-ről.
- `deploy/overlays/prod/kustomization.yaml`: `namespace: prod`, `../../base`. Az induló `newTag` a dev már a GHCR-en lévő `sha-9eb130f…` image-e.
- `deploy/argocd/app-prod.yaml` (`koltes-prod`): a dev Applicationnel azonos, csak a név, az útvonal és a cél-namespace más.
- `scripts/bootstrap.sh`: a namespace, a `db-secret.sh` és az Application ciklusban fut a `dev prod` környezetekre, ebben a sorrendben.
- `docs/decisions/0010-prod-kiadas-rollback.md` (első rész), 0008-ban hivatkozás, README a prodról.

**Hibák**
- Nem volt.

**Ellenőrzés (merge előtt)**
- `kubectl kustomize deploy/overlays/dev` és `…/prod` diffje: csak 6 `namespace: dev` → `namespace: prod` sor. Az erőforrások a prodban: 1 ConfigMap, 2 Deployment, 2 Service, 1 StatefulSet.
- `bash -n scripts/bootstrap.sh`: hibátlan. `shellcheck` nincs telepítve, nem futott.
- A fürtön a merge előtt nem próbáltam ki, mert az Argo a main-ről olvas. A bootstrap kétszeri futtatása, az Argo-állapot, a Secret-elkülönítés és az E2E a prod ellen a merge után jön, és az M4/b bejegyzésében rögzítem.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-10: M4/a merge utáni ellenőrzés és M4/b (kiadás `v*` tagre)

**Kérés**
- Az M4/a merge-e után: bootstrap kétszer és a prod-ellenőrzések.
- M4/b a jóváhagyott terv szerint. A felhasználó kiegészítései:
  - tagnél ne legyen újraépítés: a meglévő `sha-<SHA>` digestje kapjon `vX.Y.Z` címkét, a teszt kapuőrként fusson;
  - a `deploy-dev` és a `deploy-prod` külön `concurrency` csoportban, mindkettő `git pull --rebase` után pusholjon;
  - a `release` checkoutja `fetch-depth: 0`;
  - a helyi `registry:2` próba eredményét a továbblépés előtt mutassam meg;
  - a mellékhatás (a régebbi várakozó prod-deploy törlődik), a mérés és a félreolvasásom kerüljön a 0010-be.

**Eredmény (M4/a, merge után)**
- A felhasználó fast-forwarddal pusholta a main-t (`ea65e32`). Main `ci` (`48628179434`): mind a négy job zöld; a bot commitja `f527851`, rá 0 futás.
- Az Argo: `koltes-dev` és `koltes-prod` `Synced Healthy` (`f527851`).
- A prod saját `db-0`-val és saját `data-db-0` PVC-vel fut (más PV, mint a devé); a migrációt az init container futtatta („Running upgrade -> 0001”).

**Eredmény (M4/b)**
- `scripts/release.sh`:
  - `check`: tagforma, a commit a main őse, a `vX.Y.Z` még nincs, a `sha-<SHA>` létezik; bot-commitra tagelésnél a hibaüzenet megnevezi a tagelendő commitot és a javító parancsokat;
  - `promote`: `imagetools create --prefer-index=false`, majd a digestek összevetése.
- `ci.yml`:
  - `tags: ["v*"]`;
  - az `e2e` és az `image` tagnél kimarad;
  - új `release` (`needs: test`) és `deploy-prod` job;
  - a `deploy-dev` és a `deploy-prod` saját `concurrency` csoportban.
- 0010: kiadás, mérés, a kapcsoló indoklása, mellékhatás, alternatívák. README „Kiadás a prodba”.
- Az `m4` ágat fast-forwarddal az `origin/main`-re (`f527851`) hoztam.

**Hibák**
- A Docker Desktop nem futott a Windows oldalon, ezért a fürt nem volt elérhető. A felhasználó elindította; a dev `api` pod előbb `Unknown` volt, az Argo szinkronja után új podok jöttek.
- A `registry:2` próbánál először félreolvastam az eredményt:
  - a saját digest-kiolvasásom az új index digestjét (`a930cb0d…`) adta;
  - egy csak `v2`-t elfogadó curl-lekérés az indexen belüli eredeti manifestet (`87fa3103…`);
  - ebből először azt hittem, hogy már a másolás is megváltoztatja a manifestet.
  
  A `{{json .Manifest}}` kiírása mutatta meg, hogy az alapbeállítás egy manifest listát hoz létre. Ezután mértem le a `--prefer-index=false` változatot.
- A `deploy-prod` tagforma-ellenőrzésének első próbája hibás volt: a `bash -c` nem kapta meg a `TAG` változót (nem exportáltam), ezért a `v0.1.0` is elbukott, és a naplósort már ezelőtt, a próba eredményét meg sem nézve commitoltam. A próbát `TAG=… bash -c`-vel megismételtem (`v0.1.0` exit 0; `v1.0;rm`, `v0.1.0/x`, üres: exit 1), és a még nem pusholt commitot javítottam.
- A `release` job első változatában a `check` kimenetét `| tee -a "$GITHUB_OUTPUT"`-tal írtam. A lépés alapból `bash -e`, `pipefail` nélkül, így a `tee` elnyelte volna a hibát. Futtatás előtt vettem észre, átírva pipe nélkülire.

**Ellenőrzés**
- Bootstrap kétszer, mindkettő exit 0:
  - 1. futás: dev `unchanged` / Secret „már létezik”; prod `namespace/prod created`, „koltes-db Secret létrehozva (prod)”, `koltes-prod created`;
  - 2. futás: minden `unchanged` / „már létezik, változatlan”.
  - A Secretek `uid`-ja és `resourceVersion`-je azonos maradt (dev `rv=12510`, prod `rv=27968`).
  - A dev és a prod jelszava eltér (`cmp -s` kilépési kóddal, a jelszó nem jelent meg).
- Prod port-forwarddal: `/health/live` commit `9eb130f…`, `/health/ready` ok. Egy prodba feltöltött fájl `done`, ugyanerre az azonosítóra a dev HTTP 404. `E2E_BASE_URL=http://localhost:8011 uv run pytest e2e`: 3 passed.
- `registry:2` mérés a GHCR `sha-ea65e32…` image-ével (`87fa3103…`):
  - alapbeállítással a tag digestje `a930cb0d…` (manifest lista);
  - `--prefer-index=false`-szal `87fa3103…`, `docker v2` manifest.
- `release.sh` egy eldobható klónban, helyi registry ellen:
  1. `v1.0`: „a tag formája vX.Y.Z kell legyen”, exit 1;
  2. mellékágon lévő commit: „nem a main egy commitjára mutat”, exit 1;
  3. annotált tag az `f527851` bot-commitra: „nincs … sha-f527851… image. … Tageld azt a commitot, amit telepített: ea65e32…”, a javító parancsokkal, exit 1;
  4. `v0.0.1` az `ea65e32`-re: a `check` `sha=` és `digest=87fa…` sort ad; a `promote` „OK … = 87fa…”;
  5. ugyanaz a verzió újra: „már létezik”, exit 1;
  6. leállított registry: „a registry nem válaszolt értelmezhetően”, exit 1.
- Negatív digest-próba: a script `--prefer-index=false` nélküli másolata: „a v0.0.1 digestje (…a930…) eltér …(…87fa…)”, exit 1.
- A prod `sed` a fájl másolatán: `sha-…` → `v0.1.0` → `v0.2.0`, más sor nem változott.
- Trivy a CI parancsával (`--image-src remote`, a `87fa…` digestre): 0 kritikus, exit 0.
- A workflow YAML beolvasva: a jobok feltételei, jogai és `concurrency` csoportjai a terv szerint; minden `uses` 40 jegyű SHA.
- A `deploy-prod` a felhasználó kérésére (a tag csak `env`-en át, idézőjelezve kerülhet a szkriptbe) maga is ellenőrzi a tag formáját a `sed` előtt; kipróbálva: `v0.1.0` elfogadva, `v1.0;rm` és `v0.1.0/x` exit 1. A `github.ref_name` csak `env: TAG:`-ként szerepel.
- Nem próbáltam ki: a valódi tag-futást a GitHubon (M4/c), a GHCR-re írást a `release` jobból, és a `deploy-prod` pushát. A `shellcheck` nincs telepítve.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-10: M4/c1 (első kiadás: `v0.1.0`)

**Kérés**
- Az M4/b merge-e után a main-futás és a bot-commit ellenőrzése, majd a `v0.1.0` tag parancsa arra a commitra, amit a bot-commit megnevez.
- A tag-futás ellenőrzése.
- Az M4/c1 commit az `m4c1` ágra, nem a main-re (a main-re léptetést a felhasználó végzi):
  - a bizonyíték első fele a `v0.1.0` adataival, a második fele jelölt placeholder;
  - a naplóba és a 0010-be: rollback után a következő kiadás `v0.2.1`, nem a `v0.2.0` újratagelése.

**Eredmény**
- Main `ci` (`48633096117`): `test`, `e2e`, `image`, `deploy-dev` zöld; `release`, `deploy-prod` kimaradt. A bot commitja `57d71c2 deploy(dev): sha-ed194b8`, rá 0 futás; a dev `Synced Healthy 57d71c2`.
- A felhasználó a `v0.1.0`-t (annotált) az `ed194b8`-ra tette és pusholta.
- Tag-futás (`48633936421`): `test`, `release`, `deploy-prod` zöld; `e2e`, `image`, `deploy-dev` kimaradt. A `v0.1.0` digestje a GHCR-en `sha256:0e8dfa5e…`, ugyanaz, mint a `sha-ed194b8…`-é. Bot-commit: `07ce5fb deploy(prod): v0.1.0`, rá 0 futás.
- A prod `Synced Healthy 07ce5fb`, `:v0.1.0` image-dzsel.
- A `v0.2.0`-hoz új, image-dzsel rendelkező main-commit kell, mert a main HEAD bot-commit, az `ed194b8` pedig már `v0.1.0`. Ez a commit lesz az.
- `docs/evidence/m4-release-rollback.md` (1–2. rész; a 3–5. rész placeholder). 0010: „Rollback (`git revert`)” rész, benne a verziószám-szabály: rollback után a következő kiadás `v0.2.1`, nem a `v0.2.0` újratagelése.

**Hibák**
- A Trivy-összesítő első kiszűrése a futás naplójából üres volt (rossz `grep`-minta); a lépés kimenetét külön kiszűrve megvan.

**Ellenőrzés**
- `gh run view 48633936421`: a jobok állapota fent; a `release` naplójában a `check`, a Trivy (debian 13.8: 0, 23 python-pkg: 0) és a „OK …:v0.1.0 = …:sha-ed194b8… = sha256:0e8dfa5e…” sor.
- `docker buildx imagetools inspect …:v0.1.0`: `docker v2` manifest, `sha256:0e8dfa5e…`.
- `git show 07ce5fb`: csak a prod `newTag` (`sha-9eb130f…` → `v0.1.0`); `gh run list --commit 07ce5fb…`: 0.
- Prod port-forwarddal: `/health/live` commit `ed194b8…`, `/health/ready` ok, E2E 3 passed; jelölő feltöltés `ecda1754-…` `done`.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-10: M4/c2 (`v0.2.0`, rollback, M4 lezárása)

**Kérés**
- A `v0.2.0` tag helye a bot-commit üzenetéből, a parancsok a felhasználónak.
- A `v0.2.0` ellenőrzése: Argo, `/health/live` (`e27173b…`), a digest eltér a `v0.1.0`-étól, a jelölő feltöltés `done` és ugyanaz a riport, prod E2E; az evidence 3. része; a rollback parancsa (futtatás nélkül).
- A rollback után: Argo, `/health/live` (`ed194b8…`), jelölő, E2E, 0 `ci` futás a revertre; az evidence 4–5. része a visszaállítási idővel.
- Az M4/c2 commit előtt az `m4c1` ág az `origin/main`-re, a módosítások arra.

**Eredmény**
- A felhasználó az `e27173b`-t a main-re léptette. Main `ci` (`48635988534`) zöld, bot-commit `e96ce75 deploy(dev): sha-e27173b`.
- `v0.2.0` (annotált) az `e27173b`-re. Tag-futás (`48637011453`) zöld; a `v0.2.0` digestje `af586c2a…` (= `sha-e27173b…`, ≠ `v0.1.0` `0e8dfa5e…`); bot-commit `c967134 deploy(prod): v0.2.0`, rá 0 futás.
- Rollback: a felhasználó a `c967134` revertjét (`4209078`) pusholta 20:19:19Z-kor. Az Argo 20:22:29Z-kor szinkronizált; az `api` 20:22:32Z-kor Ready, vagyis 3 perc 13 mp alatt állt vissza a `v0.1.0`.
- Az evidence 3–5. része kitöltve, placeholder nem maradt. A 0010 lezárva a mért idővel; README: „Rollback (`git revert`)” rész és „M4 kész” állapot.
- Az `m4c1` ág fast-forwarddal az `origin/main`-re (`4209078`) került; a nem commitolt evidence-módosítás érintetlen maradt.

**Hibák**
- A felhasználó üzenetében a push időpontja helyén a sablonszöveg maradt („<ide az UTC idő>”). Az időpontot a GitHub repository activity API-ból vettem (`push c967134->4209078`, 20:19:19Z); a `secrets` futás 20:19:22Z-kor indult, ez megerősíti.
- A 0010-be először ellenőrzés nélkül írtam be egy kézi Argo-frissítési parancsot a gyorsabb rollbackhez; kiegészítettem azzal, hogy nem próbáltuk ki.

**Ellenőrzés**
- `v0.2.0` után: `koltes-prod` `Synced Healthy c967134`; `/health/live` commit `e27173b…`; a jelölő `ecda1754-…` `done`, a riport income `250000.00`, expense `4321.00`; E2E 3 passed. `docker buildx imagetools inspect`: `v0.1.0` `0e8dfa5e…`, `v0.2.0` és `sha-e27173b…` `af586c2a…`, mind `docker v2` manifest.
- A revert előtt egy eldobható klónban: a `git revert --no-edit c967134` tisztán alkalmazható, csak a prod `newTag` (`v0.2.0` → `v0.1.0`).
- A rollback után:
  - `gh run list --workflow ci.yml --commit 4209078…`: 0; csak a `secrets` futott, zöld;
  - `koltes-prod` `Synced Healthy 4209078`, szinkron-történet 3: `4209078` 20:22:29Z; `api`, `worker` `:v0.1.0`, a `v0.1.0` korábbi ReplicaSetje (`api-6b56d65bf8`) állt vissza;
  - `/health/live` commit `ed194b8…`; `/health/ready` ok;
  - a jelölő `done`, `attempts` 1; a riport bájtra azonos a `v0.2.0` alattival (`cmp -s`);
  - E2E 3 passed; a dev változatlan (`sha-e27173b…`).
- **Az M4 „Kész, ha” feltétele teljesült** (dev és prod fut Gitből, a visszaállítás kipróbálva).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/a (alkalmazás-instrumentáció: JSON-napló, metrikák)

**Kérés**
- Az M5 terve; jóváhagyás után az m5/a auto módban, csak erre a szeletre.
- A tervhez öt kiegészítés:
  1. a nem illeszkedő útvonal fix `route` címkét kap, teszttel;
  2. a Prometheus és a Grafana podja `fsGroup`-ot kap (m5/b, m5/c);
  3. ellenőrizni, hogy az API egy uvicorn-folyamat-e;
  4. a külső image-ek Trivy-vizsgálata külön, nem blokkoló job, az okát az ADR írja le (m5/b);
  5. az evidence-ben egy `kubectl logs | jq` minta a `request_id` és a `job_id` összekötésére (m5/d).

**Eredmény**
- Új függőség: `prometheus-client` 0.26.0 (PyPI: 2026-07-24, nincs kötelező függősége).
- `src/koltes/logs.py`: JSON formatter (`ts`, `level`, `logger`, `msg`, `request_id`, `job_id`). Kivételnél csak az `exc_type`. `setup_logging()`; a uvicorn sorai is JSON-ok.
- API:
  - middleware: `X-Request-ID` (`[A-Za-z0-9-]{1,64}`, egyébként új UUID), JSON hozzáférési sor, `koltes_http_requests_total{method,route,status}`, `koltes_http_request_duration_seconds`;
  - `/metrics`; a feltöltésnél egy `request_id` + `job_id` sor;
  - indítás: `python -m koltes.api` (Dockerfile CMD, `API_HOST=0.0.0.0` az image-ben; helyben alapból `127.0.0.1`). README és CLAUDE.md futtatási parancsa ehhez igazítva.
- Worker: metrikák a 9100-as porton (`processed{outcome}`, `failed`, `retried`, `job_duration`, `job_completion{outcome}` az adatbázis órájával, `queued` gauge 5 mp-enként). A ciklus egy köre `tick()` lett, hogy tesztelhető legyen.
- `jobs.age_seconds`, `jobs.queued_count`; Compose: a worker `127.0.0.1:9100` portja.
- (3) Az API egy folyamat: az image CMD-je `--workers` nélkül indult, a Deployment `replicas: 1`. Multiprocess-mód nem kell; a 0011 leírja, mikor kellene.
- Tesztek: `tests/test_logs.py` (5), `tests/test_metrics.py` (6, ebből 2 integrációs), `tests/test_log_privacy.py` (3, integrációs: CSV- és jelszójelölő, kérés–job összekötés).
- ADR: `docs/decisions/0011-metrikak-es-json-naplo.md`.

**Hibák**
- A route-sablont először a `app.router.routes` bejárásával kerestem. A FastAPI 0.166 az `include_router`-rel egy belső `_IncludedRouter` objektumot tesz a listába, amelynek nincs `path` mezője: a feltöltési útvonal így `unmatched` címkét kapott volna. Ezt az első teszt kivételrész-takarítása buktatta ki (`AttributeError`). Javítás: a middleware a kiszolgálás után a router által beírt `scope["route"]`-ot olvassa. A `POST /api/uploads` sablon-címkéje külön teszt lett.
- A meglévő `test_worker.py` naplótesztjei a `job <id>: …` üzenetszöveget keresik. A tesztek változatlanok maradtak, az üzenetek tartják az előtagot, a `job_id` emellett külön mező.
- A tesztkliens nem küld nem ASCII fejlécet; a hibás `X-Request-ID` teszt bájtként küldi.
- Az első mutációs próba (a kivétel szövege a típus helyett) nem a jelölőn bukott, hanem a `"ValueError" in out` soron; a második próbával (típus + szöveg) igazoltam, hogy a jelölőn bukik.
- A `jq` nincs telepítve; a naplósorokat Pythonnal ellenőriztem. Az m5/d `kubectl logs | jq` mintájához telepíteni kell.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 158 passed (korábban 144).
- `uv run ruff check . && uv run ruff format --check .`: rendben.
- `.tools/bin/gitleaks git --redact .`: no leaks found. (A `gitleaks dir` a gitignore-olt `.env`-ben jelez, az nincs a Gitben.)
- Mutációs próba: ha a worker a kivétel szövegét is naplózza, a `test_csv_content_never_logged` elbukik a CSV-jelölőn; visszaállítás után zöld.
- Compose (`docker compose build && docker compose up -d --wait`):
  - `uv run pytest e2e`: 3 passed.
  - `curl localhost:8000/metrics`: sablonos címkék (`/api/uploads/{upload_id}`, `/api/uploads/{upload_id}/report`), `route="unmatched"` a `/nincs`-re.
  - `curl localhost:9100/metrics`: `processed{done}` 4, `{validation_failed}` 1, `job_completion_seconds_bucket{le="30.0",outcome="done"}` 4, `koltes_jobs_queued` 0.
  - `docker compose logs api`: 46 sor, mind JSON; `worker`: 11 sor, mind JSON.
  - `X-Request-ID: m5a-kezi-1` feltöltés: az API-sorban `request_id` `m5a-kezi-1` és `job_id` `6926b995-…`; a worker két sora (`felvéve`, `done, 1 tétel`) ugyanezzel a `job_id`-vel.
  - `docker compose stop worker`: 0,4 mp, exit 0, „SIGTERM: leállás …”, „worker leállt” (a metrika-szerver szála nem tartja vissza).
- Nem ellenőriztem: a Kubernetesben futást (a 9100-as port és Service az m5/b-ben jön), a CI-futást (push előtt).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/b (Prometheus, külső image-ek vizsgálata)

**Kérés**
- Az m5/a után: van-e a `deploy/base` alatt saját `command`/`args` az api-nál és a workernél, és összefér-e a `python -m koltes.api` indítással. A `jq`-t nem telepítjük; a naplóminta Python-egysorossal készül.
- A main-re léptetés és a bot-commit után az `m5` rebase-e az `origin/main`-re, majd az m5/b terve, aztán a megvalósítása.
- Kiegészítések az m5/b-hez:
  1. a scrape-célok teljes DNS-névvel;
  2. az ADR írja le, hogy a prod worker a `v0.1.0`-val rolling-újraindul, és utána prod E2E fut;
  3. a dev `db-0` újraindulásának oka.
- `.trivyignore`-t ne vezessek be (jóváhagyás nélkül), az engedélyeket ne szélesítsem; a pusht és a léptetést a felhasználó végzi.

**Eredmény**
- **Az m5/a indítása a fürtben:**
  - az `api` konténernek nincs saját `command`/`args`-a, az image CMD-jét futtatja; ez a régi és az új image-nél is helyes;
  - a `worker` `command`-ja `python -m koltes.worker` (változatlan), a `migrate` initContainer-é `alembic upgrade head`;
  - az `API_HOST=0.0.0.0` az image `ENV`-jéből jön.

  Main `ci` `48856788277`: minden job zöld; bot-commit `4e8df87 deploy(dev): sha-32fbe54`. A dev `Synced Healthy 4e8df87`, az api és a worker a `sha-32fbe54…` image-dzsel fut, 0 újraindulással, JSON-naplóval („Uvicorn running on http://0.0.0.0:8000”).
- **A dev `db-0` újraindulása** (`restartCount` 2): a Docker Desktop leállása volt.
  - `lastState.terminated`: `Unknown`, exit 255, `finishedAt` 2026-12-11T19:04:54Z;
  - a kind node-konténer (`koltes-control-plane`) előző futása 2026-12-10T20:29:24Z-kor ért véget, és 2026-12-11T19:04:52Z-kor indult újra (Docker `RestartCount` 0, tehát nem a Docker indította újra hiba miatt);
  - a `docker info` szerint Docker Desktop; a WSL 2026-12-11-én 20:04:37 (helyi idő) óta fut;
  - a Postgres előző naplója: „received smart shutdown request” 2026-12-10 20:29:21 UTC, majd rendezett leállás;
  - a prod `db-0` ugyanekkor indult újra (1).

  A korábbi újraindulás (a `lastState.startedAt` 2026-12-10T19:35:43Z) okát a Kubernetes már nem tárolja.
- **Prometheus:**
  - `deploy/monitoring/` (`prometheus.yaml`, `prometheus/prometheus.yml`, `kustomization.yaml` `configMapGenerator`-ral);
  - image `prom/prometheus:v3.16.0@sha256:e0498764…` (GitHub: 2026-11-05; a v3.13.6 nincs a Docker Hubon);
  - PVC 2Gi, 7 nap / 1500 MB megőrzés, `Recreate`;
  - uid/gid/`fsGroup` 65534, `automountServiceAccountToken: false`;
  - statikus célok `….svc.cluster.local` névvel, `env` és `namespace` címkével.
- `deploy/base/worker.yaml`: `containerPort: 9100`; új `deploy/base/worker-metrics-service.yaml`.
- `deploy/argocd/app-monitoring.yaml` (`ServerSideApply=true`); a bootstrap 5. lépése; a `versions.env` `PROMETHEUS_*` soraira a `tests/test_deploy_versions.py`.
- `scripts/scan-external-images.sh` és a `ci.yml` `external-images` jobja (nem blokkoló, egy job sem függ tőle).
- **A Postgres image kritikus CVE-je** (CVE-2025-68121, a `gosu` Go 1.24.6 stdlibje, `crypto/tls`, javítva az 1.24.13-ban):
  - a `18.7-trixie` (2026-11-26) a legfrissebb 18-as trixie tag, javított image nincs;
  - megálltam és megkérdeztem; a felhasználó a szűk, lejáró kivételt választotta;
  - `.trivyignore.yaml`: egy CVE, egy útvonal (`usr/local/bin/gosu`), lejárat 2027-01-31; csak a külső image-ek scriptje használja.
- ADR 0012; a 0009-ben hivatkozás az első jóváhagyott kivételre.

**Hibák**
- A pytest első futása leállt („Nincs elérhető PostgreSQL”), mert a Compose-stack közben le volt állítva; a `docker compose up -d --wait db` után lefutott.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 159 passed; ruff rendben; `gitleaks git`: no leaks found; `bash -n` a két scriptre.
- `promtool check config` (`docker run` a rögzített image-ből): SUCCESS.
- `docker run --read-only --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges`, névvel ellátott kötettel: „Prometheus Server is Ready.”, a `/prometheus` alatt `wal`, `chunks_head`, `lock`.
- `kubectl kustomize` (`monitoring`, dev, prod): rendben. `kubectl apply --dry-run=server`: a monitoring erőforrásai és az Application létrejönnének, a deven és a prodon a `worker-metrics` is. A `monitoring` namespace-t a bootstrap parancsával létrehoztam (üres).
- `kubectl diff -k deploy/overlays/prod`: valódi változás csak a worker pod-sablonjának 9100-as portja és az új `worker-metrics` Service; a többi eltérés az Argo tracking-annotációja.
- `scripts/scan-external-images.sh`:
  - a kivétel előtt exit 1 (a Postgres `gosu` CRITICAL: 1; a Prometheus 0);
  - a kivétellel: „OK 2 külső image”;
  - ellenpróba: más útvonallal és lejárt dátummal (`2026-12-01`) a kivétel nem hat, exit 1.
- A `ci.yml` YAML-ként betölthető (pyyaml), a jobok listája helyes.
- Nem ellenőriztem:
  - az Argo szinkronját a merge előtt (az Argo a main-ről olvas);
  - az `external-images` jobot a GitHubon;
  - a Prometheus futását a fürtben.

  Ezek a léptetés után jönnek: bootstrap, `Synced Healthy`, targets, a prod worker újraindulása, prod E2E.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/b léptetés utáni ellenőrzés

**Kérés**
- A felhasználó az `ac29183`-at a main-re léptette. A bootstrap futtatása, majd: `koltes-monitoring` `Synced Healthy`, Prometheus targets (dev `up`, prod `down`), a prod worker újraindulása, prod E2E, az `external-images` eredménye.

**Eredmény**
- A `scripts/bootstrap.sh` idempotensen futott: a dev és a prod namespace, Secret és Application `unchanged`, illetve „már létezik”; a `koltes-monitoring` Application `created`.
- 19:36:03Z: a `koltes-dev`, a `koltes-prod` és a `koltes-monitoring` `Synced Healthy` az `ac29183`-on. A `prometheus` pod `1/1 Running`, 0 újraindulással; a `prometheus-data` PVC `Bound` (2Gi, `standard`).
- Prometheus `/api/v1/targets` (port-forwarddal):
  - `api` és `worker` dev: `up`;
  - `api` prod: `down`, „server returned HTTP status 404 Not Found” (a `v0.1.0`-ban nincs `/metrics`);
  - `worker` prod: `down`, „dial …” (a `v0.1.0` worker nem figyel a 9100-on).

  A prod állapota a `v0.3.0`-ig várható (0012).
- Lekérdezés `sum by (env, route, status) (koltes_http_requests_total)`: dev `/health/ready` 200: 149, `/health/live` 200: 74, `/metrics` 200: 4.
- A prod worker 19:36:02Z-kor rolling-újraindult a `v0.1.0`-val (új ReplicaSet `worker-6778dbf998`, `containerPort 9100 metrics`); a `worker-metrics` Service létrejött. A worker naplója a régi szöveges formátum („worker indul, szabályverzió 1”), mert ez a `v0.1.0` kódja.
- Prod E2E (port-forward `svc/api 18080:80`, `/health/live` commit `ed194b8…`): `E2E_BASE_URL=http://localhost:18080 uv run pytest e2e -q` → 3 passed.
- Main `ci` `48859631950`: minden job zöld (`release`, `deploy-prod` kimaradt). Az `external-images` naplója: a Postgres-nél „Some vulnerabilities have been ignored/suppressed”, majd „OK 2 külső image”. Bot-commit: `14d7c9c deploy(dev): sha-ac29183`.
- Az `m5` ág rebase-elve az `origin/main`-re (`14d7c9c`).

**Hibák**
- A felhasználó üzenete szerint a main-futás és a bot-commit már kész volt, de a futás még ment, bot-commit pedig nem volt. A bootstrapet és az Argo-ellenőrzést ettől függetlenül elvégeztem, az `external-images` eredményét a futás végén néztem meg.

**Ellenőrzés**
- `kubectl -n argocd get applications`, `kubectl -n monitoring get pods,pvc`, `kubectl -n prod get pods,rs,svc`, a Prometheus HTTP API (`/api/v1/targets`, `/api/v1/query`), prod E2E, `gh run view 48859631950` és a job naplója.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/c (Grafana és dashboard)

**Kérés**
- A Grafana a terv szerint:
  - digesttel rögzített, legalább 7 napos image, a verzió és a digest a registryből, a dátum a GitHubról; a külső Trivy-job tőle se bukjon el, `.trivyignore`-bővítés nélkül;
  - `fsGroup` 472, `readOnlyRootFilesystem`, `emptyDir` a `/var/lib/grafana` és a `/tmp` alá, seccomp, drop ALL, `automountServiceAccountToken: false`;
  - a jelszó a `scripts/grafana-secret.sh`-ból, a bootstrap az Application előtt hívja; anonim hozzáférés nincs;
  - dashboard Gitben, `$env` változóval és a kért panelekkel; ellenőrzés a Grafana API-n, nyers kimenettel az evidence-ben.
- Kiegészítések:
  1. `GF_PLUGINS_PREINSTALL_DISABLED=true`, és ellenőrizni, hogy nincs kifelé irányuló hívás;
  2. a memóriát mérni (`docker stats`), és 300 Mi fölött 768 Mi limitet adni;
  3. a Grafana jelszava semmilyen kimenetben ne jelenjen meg.

**Eredmény**
- Image: `grafana/grafana:13.3.2@sha256:81556409…`.
  - GitHub `v13.3.2`: 2026-11-24; Docker Hub `last_updated` 2026-11-24T16:02Z, ugyanazzal a digesttel (manifest list, amd64 `1b8b4d34…`).
  - A 2026-12-08-i 13.4.0 és 13.3.3 túl friss volt.
  - Alpine 3.24.4, Trivy CRITICAL: 0; az image felhasználója 472.
- `deploy/monitoring/grafana.yaml` (Deployment és Service), `grafana/datasources.yaml`, `grafana/dashboards.yaml`, `dashboards/koltes.json` (`configMapGenerator`).
- `scripts/grafana-secret.sh`; a bootstrap 5. lépése: namespace → Secret → Application. `versions.env` `GRAFANA_*`; `tests/test_dashboard.py` (4 teszt).
- README: „Megfigyelhetőség” rész (port-forward, a jelszó lekérdezésének módja). ADR 0012: „Grafana” rész. Evidence: `docs/evidence/m5-observability.md`, 1. rész.
- A memória kb. 278 MiB (a 300 Mi-s határ alatt), ezért a limit 512Mi maradt.
- A bootstrap a léptetés előtt lefutott: „grafana-admin Secret létrehozva (monitoring)”, minden más `unchanged`. Második `grafana-secret.sh`: „már létezik, változatlan”. A Secretből csak a kulcs nevét (`password`) írattam ki.
- A post-promotion m5/b-ellenőrzés naplóbejegyzése (fent) ezzel a commitmal kerül be.

**Hibák**
- A dashboard-teszt első változatába egy nem létező `yaml_free_check` importot írtam (helyőrző). Lefuttatás előtt felülírtam a végleges tesztfájllal.
- A `promtool` első futása „permission denied” volt: a konténer 65534-es felhasználója nem olvashatta a privát scratch mappát. `--user $(id -u):$(id -g)`-vel lefutott.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 163 passed; ruff rendben; `gitleaks git`: no leaks found; `bash -n` a scriptekre.
- A dashboard 13 lekérdezése (`$env`→`dev`, `$__rate_interval`→`1m`) recording rule-ként: `promtool check rules` → „SUCCESS: 13 rules found”.
- Helyi Grafana-próba (`--read-only --user 472:472 --cap-drop ALL`, tmpfs, kijárat nélküli `--internal` hálózat):
  - `/api/health` 200 (13.3.2); anonim `/api/search` 401;
  - hitelesítve a `/api/search`-ben ott a `koltes` dashboard, a `/api/datasources`-ban a `prometheus` (`readOnly: true`).

  A nyers kimenet az evidence 1. részében van.
- Kimenő hívás: a naplóban nincs `error`, `dial tcp` vagy `lookup`. Ellenpróba a kapcsolók nélkül: a `plugin.backgroundinstaller`, a `grafana.update.checker` és a `plugin.angulardetectorsprovider` hibát naplózott, mert a grafana.com-ot nem érte el. Megjegyzés: a mi próbánk kb. 50 mp-ig futott, az ellenpróba 45 mp-ig.
- `kubectl kustomize deploy/monitoring`: 4 ConfigMap, 2 Deployment, 2 Service, 1 PVC. `--dry-run=server`: a Grafana erőforrásai `created`; a figyelmeztetések csak az apply-annotációról szólnak.
- `scripts/scan-external-images.sh`: „OK 3 külső image”.
- Nem ellenőriztem még: az Argo szinkronját és a fürtbeli Grafanát (a léptetés után; evidence 2. rész), és az `external-images` jobot a GitHubon.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/c léptetés utáni ellenőrzés

**Kérés**
- A felhasználó az `f581c1d`-t a main-re léptette, és belépett a Grafanába. A fürtbeli ellenőrzések: Argo, a `grafana` pod, `/api/health`, anonim és hitelesített `/api/search`, `/api/datasources`, `/api/ds/query`; a nyers, jelszómentes kimenet az evidence 2. részébe; a main és az `external-images` futás. Utána az m5/d terve.

**Eredmény**
- 19:56:20Z: a `koltes-dev`, a `koltes-prod` és a `koltes-monitoring` `Synced Healthy` az `ed5a23e`-n (bot-commit `deploy(dev): sha-f581c1d`). A `grafana` pod Ready, 0 újraindulással (indult 19:49:50Z); a `prometheus` változatlan.
- Grafana API (port-forward):
  - `/api/health` 200 (13.3.2); anonim `/api/search` 401;
  - `/api/search` 200: a `koltes` dashboard; `/api/datasources` 200: `prometheus`, `readOnly: true`;
  - `/api/ds/query` 200: a 2-es panel lekérdezése (`$env`=dev), a Grafana a `$__rate_interval`-t `1m15s`-ra helyettesítette; 6 pont, kb. 0,37 kérés/s, `status="200"`.

  A nyers kimenet az evidence 2. részében van.
- Main `ci` `48862144003` zöld, benne az `external-images`: „OK 3 külső image”, a Postgresnél az egyetlen kivétel elnyomva.
- Az `m5` rebase-elve az `origin/main`-re (`ed5a23e`).

**Hibák**
- Nem volt.

**Ellenőrzés**
- `kubectl -n argocd get applications`, `kubectl -n monitoring get pods`, a Grafana API Python-scripttel. A jelszó a Secretből egy környezeti változóba került, onnan a Basic auth fejlécbe; nem írtam ki. `gh run view 48862144003` és a job naplója.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/d1 (SLO-szabályok, dashboard SLO-sor, terheléses script)

**Kérés**
- Az m5/d első fele a jóváhagyott terv szerint, a kiegészítéssel:
  - a hiányzó idősorokra (nincs 5xx, nincs technikai hiba) `or vector(0)` mindkét SLI-ben és a dashboard stat-paneljeiben;
  - a promtool rule-tesztben külön nulla-hibás eset (1000/0 → 1,0; 100 done / 0 failed → 1,0).
- A d2 előtt a `/api/v1/rules`-on ellenőrizni, hogy a rule-ok betöltöttek és értéket adnak; a futás előtt és után a dev DB mérete.

**Eredmény**
- `deploy/monitoring/prometheus/rules.yml`: 8 recording rule, `koltes-slo` csoport, 5 perc, env-enként. A `prometheus.yml` `rule_files`-szal, a kustomization a ConfigMapbe teszi.
- **Eltérés a kéréstől:** a rule-okban a `vector(0)` helyett `or 0 * sum by (env) (<összes>)` szerepel. A rule-ok env-enként csoportosítanak, a `vector(0)`-nak nincs címkéje, így nem illeszkedne a `dev`/`prod` sorokhoz. A dashboard stat-paneljeiben és a terheléses scriptben (egy env-re szűrve) az `or vector(0)` maradt. A 0013 leírja.
- `tests/prometheus/rules_test.yml`, 4 eset:
  - 1000 kérés, 5 darab 5xx → 0,995, keret 0,5;
  - nulla 5xx → 1, keret 0;
  - 95/100 (dev) és 10/10 (prod);
  - nulla technikai hiba → 1, keret 0.
- Dashboard: új „SLO” sor felül (panel-id 10–16), a meglévő panelek azonosítója nem változott.
  - SLI stat-panelek `$__range`-re, a cél a címben és küszöbként (99%, 95%);
  - hibakeret-felhasználás %-ban;
  - két idősor a rule-okból, a cél vonalával.

  A `tests/test_dashboard.py` új tesztje ezeket ellenőrzi.
- `scripts/check-monitoring.sh`: `promtool check config`, `test rules` és a dashboard-lekérdezések ellenőrzése. A CI `test` jobjának új lépése.
- `scripts/loadtest.py` (`httpx2`) és `scripts/loadtest.sh` (újrainduló port-forwardok). ADR 0013. README: két sor a „Megfigyelhetőség” részben.
- Ebben a commitban van még az evidence 2. része és az M5/b, M5/c léptetés utáni naplóbejegyzése.

**Hibák**
- A `promtool test rules` első futása elbukott: a 95/100 lebegőpontosan `0.9500000000000001`, a promtool pedig pontos egyezést vár. A dev-esetet `abs(sli - 0.95) < bool 1e-9` → 1 formában ellenőrzöm; a pontosan 1-es eseteket változatlanul.

**Ellenőrzés**
- `scripts/check-monitoring.sh`: config SUCCESS (1 rule file, 8 rules); test rules SUCCESS; dashboard: „SUCCESS: 19 rules found”.
- Mutációs próba: a rules.yml-ből mindkét `or` ágat kivéve a nulla-hibás esetek elbuknak (`got: nil` négyszer); visszaállítva zöld.
- Helyi próbafutás Compose-zal és egy ideiglenes Prometheusszal (`env=dev` címke, ugyanaz a rules.yml):
  - `loadtest.py --duration 90 --rate 2`: 180 feltöltés, mind 202; végállapot 151 done és 29 failed; 0 eltérés a helyes/hibás szándéktól;
  - Prometheus: mindkét SLI 1,0 (az 5xx-sorozat nem létezett, az `or vector(0)` adott 0-t); `requests_total` 182,25, `jobs_validation_failed` 25,875 (az `increase` extrapolációja a 135 mp-es ablak szélein); done p95 0,98 mp; legnagyobb sorhossz 2;
  - `/api/v1/rules`: mind a 8 rule `ok`, és mind ad értéket.

  A konténert és a Compose-stacket utána leállítottam.
- `uv run --env-file .env pytest -q`: 164 passed; ruff rendben; `gitleaks git`: no leaks found; `bash -n` minden scriptre.
- `kubectl apply --dry-run=server -k deploy/monitoring`: a Prometheus és a Grafana dashboard-ConfigMapjének új hash-e van, ezért a léptetéskor mindkét pod újraindul. A Prometheus adatai a PVC-n maradnak.
- Nem ellenőriztem: a rule-ok fürtbeli betöltését (léptetés után, `/api/v1/rules`) és a CI új lépését a GitHubon.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: CI-javítás (a check-monitoring.sh image-lehúzása újrapróbálkozik)

**Kérés**
- A PR CI `test` jobja kétszer is elbukott a `check-monitoring.sh`-ban a Docker Hub átmeneti hibái miatt: egyszer 500-as válasz, egyszer az `auth.docker.io` tokenkérésének időtúllépése.
- A pull legfeljebb 4-szer próbálkozzon, növekvő várakozással; a `docker run` csak sikeres pull után fusson; a promtool-hibát ne ismételje.
- Maradjon a rögzített digest; ne legyen új jogosultság, külső szolgáltatás vagy tükör. Kipróbálni elrontott pull-lal és valódi promtool-hibával. Külön commit.

**Eredmény**
- `scripts/check-monitoring.sh`:
  - `pull_image`: `docker pull` legfeljebb 4-szer, a próbálkozások között 5, 15 és 30 mp; minden hibánál egy sor a stderr-re, a 4. után „HIBA: … 4 próbálkozás után sem sikerült.”, exit 1;
  - a `docker run` `--pull never` kapcsolót kapott, így maga nem húz image-et. A promtool-lépések egyszer futnak.
- A digest, a jogosultságok és a CI-workflow nem változott.

**Hibák**
- Nem volt.

**Ellenőrzés** (egy teszt-shimmel a `PATH` elején: ez a megadott számú `docker pull`-t „500 Internal Server Error (szimulált)” hibával elrontja, minden más hívást a valódi dockernek ad tovább, és naplózza az alparancsokat):
1. 2 hibás pull, utána siker: „sikertelen (1.) … 5 mp”, „(2.) … 15 mp”; mind a három promtool-lépés SUCCESS; exit 0, 22 mp; hívások: 3 pull, 3 run.
2. Minden pull hibás: három „sikertelen” sor (5, 15, 30 mp), majd „HIBA: … 4 próbálkozás után sem sikerült.”; exit 1, 50 mp; hívások: 4 pull, 0 run.
3. Valódi promtool-hiba (a `rules_test.yml` egyik várt értéke ideiglenesen 0,9): `check config` SUCCESS, `test rules` FAILED; exit 1; hívások: 1 pull, 2 run, nincs újrapróbálkozás. A fájl visszaállítva (`git diff` üres), a script utána exit 0.
- `bash -n`, `gitleaks git`.
- Nem ellenőriztem: a GitHub-futást (push után).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/d2 (terhelésteszt a deven, SLO-mérés)

**Kérés**
- A d1 léptetése után:
  - az Argo szinkronja, a Prometheus újraindulása, a rule-ok a `/api/v1/rules`-on, a `koltes-monitoring` állapota;
  - a dev DB mérete;
  - a 35 perces terhelés a háttérben, közben semmi más a deven;
  - utána a DB újra, a `request_id` → `job_id` naplóminta Python-egysorossal, az evidence 3–4. része és a 0013 lezárása.
- Ha egy SLO nem teljesül, a cél nem változik. Commit az `m5` ágra.

**Eredmény**
- A main `ci` `48874322177` zöld; bot-commit `029d92c deploy(dev): sha-a7e1687`.
- 21:03:56Z: mindhárom Application `Synced Healthy` az `029d92c`-n; a Prometheus és a Grafana 21:03:06Z-kor újraindult.
  - A felhasználó közben kétszer is rákérdezett a szinkronra. Az ok: az Argo Applicationönként kb. 3 percenként kérdezi le a Gitet, webhook nincs. A dev 21:01:27-kor, a monitoring és a prod 21:03 körül váltott; hiba nem volt.
- `/api/v1/rules` (21:04:13Z): 8 rule `ok`. A terhelés előtt a ráták 0-t, az SLI-k `NaN`-t adtak (nem volt forgalom); 21:39:00Z-kor mind számot adott, az SLI-k 1-et.
- Dev DB: 7998 kB előtte → 77 MB utána (`transactions` 441 215 sor, 58 MB; `uploads` 2112, 11 MB).
- Terhelés: 21:04:29Z – 21:39:28Z, ablak 2144 s.
  - Kliens: 2100 feltöltés, mind 202; 1684 `done`, 416 `failed`, 0 eltérés a szándéktól.
  - Prometheus: (a) SLI 1,0, (b) SLI 1,0, mindkét keretfelhasználás 0; done p95 0,97 s; legnagyobb sorhossz 2; technikai hiba és újrapróbálás 0.
  - **Mindkét SLO teljesült.**
- Naplóminta: `X-Request-ID: m5-naplominta-1` → `job_id` `d3891c8b-…`. Az API-sor mindkettőt tartalmazza, a worker két sora (`felvéve`, `done, 2 tétel`) ugyanazt a `job_id`-t.
- Evidence 3–4. rész, a nyers lekérdezések a `docs/evidence/m5-loadtest/` alatt (18 JSON, 76K). A 0013 „Mérési eredmény” résszel lezárva.

**Hibák**
- A rule-ok értékének „kb. 5 perc múlva” ígért köztes ellenőrzése nem a futás közben történt, hanem utólag, a 21:39:00Z-s időpontra lekérdezve.
- A futás neve (`lt-rdkoo3`) a rögzített véletlenszám-mag miatt megegyezik a helyi próbáéval, így a `X-Request-ID`-k is. Más környezet, a mérést nem érinti.
- A Prometheus port-forwardja induláskor egyszer újraindult (21:04:27Z); a futás alatt nem.

**Ellenőrzés**
- `scripts/loadtest.sh docs/evidence/m5-loadtest`, a háttérben; exit 0; a log a 300-as lépésekkel és az összesítővel.
- `kubectl exec db-0 -- psql …` előtte és utána; a darabszámok egyeznek a kliensével (`uploads` +2100; `done` +1684; `failed` +416).
- A Prometheus HTTP API: `/api/v1/rules`, `/api/v1/query` (`time=21:39:00Z`), `query_range` a `min_over_time`-ra.
- A naplóminta: `kubectl logs` és Python-szűrés (az evidence 4. részében, nyersen).
- Nem ellenőriztem: a képernyőmentést (a felhasználó adja hozzá); a (b) SLO határát emelt ütemen.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/e1 (5xx-panel javítása, README, a v0.3.0 előtt)

**Kérés**
- A képernyőmentés `m5-dashboard.png` néven, külön commitban, az evidence 3. részéből hivatkozva, azzal a jelzéssel, hogy a „Last 1 hour” ablakban, a terhelés közben készült.
- Az 5xx-arány panel `or vector(0)` hiányának javítása; a `tests/test_dashboard.py` ellenőrizze, hogy minden hányados-panelen ott van az `or vector(0)`.
- A README-vázlat az e1-be. Az m6/b2 (a (b) SLO negatív bizonyítéka) az M6 tervébe; az m5/e terve. A d2 két commitja és az e1 egy PR-ben menjen.

**Eredmény**
- `063f675` (a rebase előtt `aadfb33`): a felhasználó képe (`Stress Test.png` → `docs/evidence/m5-dashboard.png`, 2332×1260). Az evidence 3. része leírja: kb. 21:33-kor készült, „Last 1 hour” UTC, a látott értékek, és az 5xx-panel „No data” hibája.
- Dashboard: az „5xx-arány” (id 3) számlálója `(… or vector(0))`; a diff csak ezt a lekérdezést és a panel leírását érinti.
- Új teszt `test_every_ratio_numerator_defaults_to_zero`: minden `/`-t tartalmazó, nem `histogram_quantile` lekérdezés számlálójában `or vector(0)` kell.
- README: a „Használat a fürtben (port-forward)” rész (táblázat, minta-feltöltés, naplókövetés Python-egysorossal) és az átrendezett „Megfigyelhetőség” rész, a mért SLI-kkel és a képre mutató hivatkozással.

**Hibák**
- Nem volt.

**Ellenőrzés**
- Az új teszt a javítás előtt elbukott, pontosan az „5xx-arány” panelen; a javítás után 6 passed.
- A fürtbeli Prometheuson (csak olvasás): a régi lekérdezés `[]`-t adott, a javított `0`-t.
- `uv run --env-file .env pytest -q`: 165 passed; ruff rendben; `gitleaks git`: no leaks found.
- `scripts/check-monitoring.sh`: config, `test rules` és 19 dashboard-lekérdezés SUCCESS.
- `kubectl apply --dry-run=server -k deploy/monitoring`: új `grafana-dashboards-…` ConfigMap; a léptetéskor a Grafana újraindul.
- Nem ellenőriztem: a PR CI-futását (push után).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M5/e2 (`v0.3.0` kiadás, prod-ellenőrzés, az M5 lezárása)

**Kérés**
- A tag után a prod-ellenőrzések a terv szerint:
  - Argo, image-digest, `/health/live` és `/health/ready`;
  - Prometheus targets, Grafana `env=prod`;
  - prod E2E, a korábbi jelölő feltöltés;
  - JSON-napló, egyetlen, nyilvánvalóan fiktív teszt-feltöltés (engedélyezve, az evidence-ben jelölve).
- Az evidence 5. része, a README és a 0012 frissítése, az M5 lezárása.

**Eredmény**
- **Kiadás:**
  - Main CI `48884801111` zöld (az `external-images` is), bot-commit `16f22c0 deploy(dev): sha-3934538`.
  - A felhasználó a `v0.3.0`-t a `3934538`-ra tette.
  - Tag-futás `48886824573` zöld. A Trivy 0 CRITICAL-t talált, a `v0.3.0` = `sha-3934538…` = `sha256:7e87bdb6…`. Bot-commit `aeac6f8 deploy(prod): v0.3.0`.
- **Prod:**
  - A podok 22:17:08Z-kor indultak, a futó image-digest egyezik.
  - A `/health/live` commitja `3934538…`.
  - Mind az öt Prometheus-target `up`. A prod 22:17:15Z és 22:17:30Z között lett `up`, ezzel a 0012-ben jelzett `down` időszak lezárult.
  - A prod SLO-szabályok értéke 1, a hibakeret-felhasználás 0.
- **Korábbi adat:** az M4-es jelölő (`ecda1754-…`) `done`, a riport mezőnként egyezik az M4 értékeivel.
- **Szándékos teszt-feltöltés:** `d1c2e858-bc9a-4301-aa65-a82e44538b7b`, `X-Request-ID: m5-prod-tesztfeltoltes-1`, `done`. Az API és a worker naplója a `job_id`-n keresztül összeköthető.
- **Grafana `env=prod`:** a `ds/query` 200-at ad, valós adattal. Ezzel teljesül az M5 „Kész, ha” feltétele.
- **Dokumentáció:** README állapot „M5 kész”, a prod-célok sora frissítve, a 0012 down-megjegyzése lezárva.

**Hibák**
- Az evidence első változatában két pontatlan mondatot írtam, ezeket a commit előtt javítottam:
  - **A 409-es hívás forrása:** először duplikált feltöltésnek írtam. Az `e2e/test_flows.py` szerint valójában a hibás feltöltés riportjának lekérése.
  - **A 409 0-s értéke:** először kerekítéssel magyaráztam. Valójában az új idősor kezdő értékét a `rate` nem látja.
- **A Grafana-ellenőrző scratch-script:** a `panels[1]` az SLO-sor óta nem a 2-es id-jű panel. Id szerint keresésre írtam át; a 2. pont mérése (M5/c) még az SLO-sor előtt készült, akkor helyes volt.
- **Az M4-es riport bájtra egyezése:** nem ellenőriztem, mert a korábbi bájtsorozat nincs elmentve. Csak mezőnként hasonlítottam.

**Ellenőrzés**
- `gh run view` a két futásra; `kubectl get applications` és pods.
- `curl` a prod API-ra (port-forward).
- A Prometheus `/api/v1/targets`, `query_range` és `query` végpontja.
- `E2E_BASE_URL=http://localhost:18011 uv run pytest e2e -q`: 3 passed.
- A prod napló Python-egysorossal: api 73 sor, worker 11 sor, mind JSON, CSV-szöveg nincs benne.
- A Grafana-kimenetben Python-ellenőrzés szerint nincs benne a jelszó (`False`).
- A port-forwardjaimat a végén leállítottam.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M6/a (mentés-, visszaállító és ellenőrző scriptek)

**Kérés**
- Az M6 első szelete új `m6` ágon, az `origin/main`-ről.
- A visszaállításnál a worker álljon. A mentéskor, a törlés után és a visszaállítás után legyen darabszám és ellenőrzőösszeg.
- Az adatvesztés `TRUNCATE` lesz, nem PVC-törlés (ez az m6/c).

**Eredmény**
- `scripts/db-backup.sh <ns> [fájl]`:
  - `pg_dump -Fc` a `db-0` podban, a kimenet helyi fájlba streamelve (alapból `backups/<ns>-<UTC>.dump`);
  - a fájl `600`-as jogú, a `backups/` gitignore-olt;
  - előbb `.part` fájlba ír; a végén `pg_restore --list` ellenőrzi, és kiírja a méretet és a sha256-ot.
- `scripts/db-restore.sh <ns> <fájl> [--verify-only]`:
  - **`--verify-only`:** ideiglenes adatbázisba (`koltes_restore_check`) tölt vissza, kiírja a mentés és az élő DB statisztikáját, a végén (hibánál is) törli az ideiglenes DB-t.
  - **Kapcsoló nélkül, romboló:** csak akkor indul, ha nem fut api- vagy worker-pod, és a namespace nevét beírva megerősítik. `--clean --if-exists --single-transaction`, utána kiírja a statisztikát.
- `scripts/db-stats.sh <ns> [db]`: táblánként sorszám és ellenőrzőösszeg (md5 a sorok md5-jeiből, id szerinti sorrendben), és a legutóbbi feltöltés ideje. Csak olvas.
- Jelszó nem kell: a podon belül a helyi socket `trust` (a `pg_hba.conf` szerint).

**Hibák**
- **Az első `db-backup.sh` futás:** a `pg_restore --list` csak a tartalomjegyzéket olvasta be, a 16 MB-os bemenet többi részét nem. A kubectl stdin-folyama 60 mp után `i/o timeout` hibával zárult.
  - A hibát a `grep … || true` elnyelte, és a script „OK”-t írt ki.
  - Javítás: a podban `pg_restore --list && cat >/dev/null`, és a lista hibája leállítja a scriptet. Utána 2,3 mp, hibaüzenet nélkül.
  - Az elsőként készült mentést töröltem.
- Az egyik ellenőrző `psql`-parancsomat rosszul idéztem; újrafuttattam.

**Ellenőrzés** (mind a deven, nem rombolóan; a deven közben más kísérlet nem futott)
- `bash -n` mindhárom scripten.
- `db-stats.sh dev`: uploads 2113, transactions 441217, alembic_version 1; 1,2 mp.
- `db-backup.sh dev`: 15 971 184 bájt, jogosultság 600, 3 táblaadat-bejegyzés.
- `db-restore.sh dev <mentés> --verify-only`: a mentés és az élő DB mindhárom táblája sorszámban és ellenőrzőösszegben egyezik. Az ideiglenes DB utána nincs meg; 6,1 mp.
- **Negatív próbák:**
  - egy ideiglenes DB-ben egy tétel összegét +0,01-gyel módosítva a `transactions` ellenőrzőösszege megváltozik (`d09ad0f8…` → `3a01e8d4…`), az `uploads`-é nem;
  - csonka mentésre a `--verify-only` 1-gyel lép ki, és az ideiglenes DB nem marad meg;
  - a romboló ág futó api/worker mellett 1-gyel kilép, és kiírja a podokat;
  - rossz megerősítésre „Megszakítva, nem történt változás.”, 1-gyel kilép.
- A próbák után a dev DB statisztikája változatlan.
- Nem próbáltam ki: a romboló visszatöltést. Az az m6/c-ben fut, külön jóváhagyással.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-11: M6/b (a worker leállítása feldolgozás közben: SIGKILL és SIGTERM-es kontroll)

**Kérés**
- Az m6 ág rebase-e az `origin/main`-re (az e2 után), az ai-log ütközés feloldásával.
- A mérés előtt hipotézis: a job állapota, az újrapróbálás, az `attempts` és a duplikáció-szűrés a kill után.
- Bizonyítani, hogy a job a SIGKILL pillanatában `processing` volt, és hogy nincs elveszett vagy duplikált tétel (`db-stats` előtte és utána).
- SIGTERM-es kontroll, az időpontokkal a (b) SLI hatásához. Más kísérlet közben nem fut.

**Eredmény**
- **Rebase:** az `origin/main` `04b0c5f`-re. Az ai-log ütközésnél mindkét bejegyzés megmaradt.
- **Hipotézis:** a mérés előtt került a `docs/evidence/m6-recovery.md` 1. részébe.
- **Mérés a deven:** a dev a `04b0c5f`-re (`sha-543b3de`) szinkronizálása után. Előtte egy 24 000 soros fájllal mértem: 0,68 mp/job. Mindkét futásban 10 ilyen fájl ment fel.
- **SIGKILL (22:38:59.722Z):**
  - a job előtte és utána is `processing`, `attempts=1`, ugyanazzal a `started_at`-tel;
  - a konténer `Error`/137, 1 mp múlva újraindult;
  - a 9 másik job 2–7 mp alatt kész;
  - 22:39:59.939Z-kor „1 visszasorolva”, 22:40:00.524Z-kor `done`, `attempts=2`;
  - minden job 24 000 tétel, 24 000 különböző sorszám; uploads +10, transactions +240 000;
  - a régi adatok ellenőrzőösszege változatlan, ismétlődő pár 0;
  - az újrafeltöltésre 200, ugyanaz az `id`.
- **SIGTERM (22:45:39.135Z):**
  - a job befejeződött (`done`, `attempts=1`), visszasorolás nem volt;
  - a konténer `Completed`/0, de 12 mp múlva indult újra (kubelet backoff, mert 10 percen belül a második újraindulás volt);
  - a 9 várakozó job 14–19 mp alatt kész; a tételek és a régi adatok rendben.
- **(b) SLI:**
  - SIGKILL-futás: 9/10 (a megölt job 61,37 mp);
  - SIGTERM-futás: 10/10;
  - a Prometheus rule-idősora a SIGKILL után kb. 0,9 (égés kb. 2), később az 5 perces ablak mellékhatásaként rövid ideig 0, a SIGTERM-futásnál 1,0.
- Egyik futásban sem indult újra a prod worker.

**Hibák**
- **A tervbeli `pkill -9 -f koltes.worker` a prod workert is eltalálta volna** (ugyanazon a node-on fut). Helyette `crictl`-lel csak a dev worker konténerének PID-jét öltem meg, a `cmdline` ellenőrzése után.
- **Az első Prometheus-lekérdezésem a jövőbe nyúlt** (`end` > most), ezért a SIGTERM-ablak számai értelmetlenek voltak. Az `increase` ráadásul nem egész számot ad. Nem használtam fel:
  - a pontos számokat a DB `created_at`-jéből és a worker-napló `done` időbélyegéből számoltam;
  - a rule-idősort 22:52:54Z-kor, csak múltbeli időpontokra kérdeztem le újra.
- **Az evidence első változatában** a SIGTERM utáni konténer-blokkba kézzel rossz prod sort írtam (START 22:45:51Z), zavaros magyarázattal. A commit előtt mindkét konténer-blokkot a nyers kimenetre cseréltem.
- **A WSL helyi órája** a SIGTERM-futásban egy sornál kb. 0,3 mp-et ugrott (`feltöltve` 39.322Z a 39.135Z-s kill előtt). Az idővonal a DB órájára és a worker-naplóra épül; ezt az evidence leírja.
- **Nem jelezte előre a hipotézis:** a 12 mp-es újraindulási várakozást a SIGTERM után.
- **Elveszett megfigyelés:** a SIGTERM-futás első jobjának megfigyelése nem jutott el a Prometheushoz, mert a folyamat 3 ms-mal a `done` után kilépett.

**Ellenőrzés**
- A kísérletek parancsai és nyers kimenetei: `docs/evidence/m6-recovery.md` 1. rész.
- Mindkét futás előtt és után `scripts/db-stats.sh dev`, a régi adatok ellenőrzőösszege, az ismétlődő párok száma és jobonként a tételszám.
- `kubectl get pod` restartCount (dev és prod), `kubectl logs` és `--previous`.
- A Prometheus rule-idősora; a dev Argo a végén `Synced Healthy` a `04b0c5f`-en.
- A port-forwardjaimat a végén leállítottam.
- **Tesztfeltöltések a devre:**
  - 1 mérő- és 20 kísérleti feltöltés, generált adattal;
  - 1 újrafeltöltés a duplikáció-szűrés ellenőrzésére, ez nem hozott létre új sort.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M6/b2 (a (b) SLO negatív bizonyítéka: 2 perces worker-kiesés terhelés alatt)

**Kérés**
- Rögzíteni:
  - a szüneteltetés pontos módját és idejét;
  - a worker leállítását és visszaállítását (UTC);
  - a rule-idősor nyers kimenetét 15 mp-es lépéssel;
  - a (b) SLI-t a teljes 12 perces ablakra, és hogy az (a) SLI változatlan.
- A végén a `koltes-dev` visszaállítása a Gitből, ellenőrzéssel.
- A Grafana-képernyőmentés UTC-ablaka.
- Az ADR-be: a worker-összeomlás a 60 mp-es visszasorolás miatt legalább egy jobot a 30 mp fölé visz.

**Eredmény**
- **Hipotézis:** a mérés előtt került az evidence 2. részébe.
- **Futás:** `lt-jkd5y8`, 10:28:30Z–10:40:25Z terhelés, ablak 10:41:10Z-ig (`[760s]`), 144 feltöltés, mind `202`.
  - 10:31:29Z: Argo-szünet (JSON-patch, `automated` törölve).
  - 10:32:29.5Z: worker scale 0; 10:32:30.3Z-kor a pod megszűnt.
  - 10:34:29.9Z: scale 1; 10:34:30Z-kor ready.
- **(b) SLI az ablakra:** 0,859, a hibakeret-égés 2,81. Pontosan, a DB-ből és a naplóból: 18 késő job, (131 − 18) / 131 = 0,863.
- **(a) SLI:** 1,0, 5xx 0.
- **Állapotok:** minden job `attempts=1`; visszasorolás és technikai hiba nincs.
- **Visszaállítás:** 10:41:21Z `kubectl apply -f deploy/argocd/app-dev.yaml`. 10:41:29Z-kor `automated` `{prune, selfHeal}` és `Synced Healthy`; az élő `spec` mezőről mezőre azonos a Gittel.
- **A rule-idősor nyers JSON-ja:** `docs/evidence/m6-loadtest/rules-range-15s.json`, a táblázat az evidence-ben.
- **Grafana-ablak:** 2026-12-12 10:27:00–10:46:30 UTC, közvetlen hivatkozással.
- **ADR 0014** (új, állapota „folyamatban”): worker-összeomlás, hatás a (b) SLO-ra (a kért megfigyeléssel), kísérleti módszer, Argo-szünet.

**Hibák**
- **A hipotézis eltérései:**
  - 18 rossz esemény a becsült kb. 15 helyett;
  - a rule-idősor csak 2,75 percig volt a cél alatt, nem 5 percig. Az ok: az új pod számlálója 0-ról indult, és a `rate` a kezdő értéket nem számolja. Ezt az evidence és a 0014 leírja.
- **A `queued_max` 0 a terheléses összesítőben félrevezető:** a gauge-ot a kiesett worker adná. Leírtam.
- **A WSL helyi órája** a vezérlő naplójában egyszer kb. 0,4 mp-et ugrott vissza.
- **Elrontott összevetés:** a Git–élő `spec` összevetés első parancsát elrontottam (a YAML-oldalra `x` került); újrafuttattam helyesen.
- **Rossz hivatkozás:** az evidence első változatában a 409-es jelenséget tévesen az M6/b-hez kötöttem; az M5/e2-re javítottam.
- **Nem ellenőrizhető:** a kiesés előtti jobok pontos idejét nem tudtam igazolni, mert a régi pod naplója a scale 0-val elveszett.
- **Nem rögzítettem** az Argo állapotát a kiesés alatt, csak utána.
- **Előzmény:** reggel 10:22:22Z-kor a Docker Desktop újraindult; a podok `Unknown`/255-tel álltak le, és maguktól visszajöttek. Futás előtt minden `Synced Healthy` és `up` volt.

**Ellenőrzés**
- `docs/evidence/m6-loadtest/summary.json` és a Prometheus nyers válaszai.
- A rule-idősor 10:46:52Z-kor, csak múltbeli időpontokra.
- A DB `created_at`-je és az új worker naplója a jobonkénti időkhöz.
- Az Application `spec`-je és állapota a visszaállítás után.
- A port-forwardok a script végén leálltak; a sajátomat (19091) leállítottam.
- **Nem próbáltam ki:** a `selfHeal` működését szándékos eltéréssel.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M6/c (mentés és visszaállítás: `TRUNCATE` a deven, prod `--verify-only`)

**Kérés**
- Mentés, szándékos adatvesztés (`TRUNCATE`, operátori hiba) és visszaállítás a deven, a worker leállítva.
- Darabszám és ellenőrzőösszeg a mentéskor, a törlés után és a visszaállítás után.
- Az evidence pontosan sorolja fel, mi veszett el.
- **Feltételek:**
  - a romboló lépések előtt a kontextus és a névtér kiírása és ellenőrzése, a `TRUNCATE` explicit `-n dev`-vel, és csak 0-nál több sor esetén;
  - a `db-restore.sh` romboló módja a prodot külön kapcsoló nélkül utasítsa vissza (hozzáadni, tesztelni);
  - az Argo állapota a szüneteltetés előtt, közben és után.
- A romboló visszatöltést a felhasználó futtatja. A prodon csak mentés és `--verify-only`.

**Eredmény**
- **`scripts/db-restore.sh`:**
  - kiírja a kontextust, a namespace-t és a módot;
  - a prod romboló visszatöltéséhez `--allow-prod` kell, enélkül 1-gyel kilép, mielőtt bármit csinálna;
  - a hibás vagy túl sok argumentum 2-es kilépés.
- **Dev:**
  - jelölő (`b3b38b81-…`), mentés (`dev-20261212T105444Z.dump`, 27 MB), `--verify-only`: 2279 / `1edb9f65…`, 979 003 / `8e8ef543…`;
  - 2 feltöltés a mentés után; a régi sorok ellenőrzőösszege a kettő nélkül a mentésével azonos;
  - ellenőrzött `TRUNCATE` 10:55:31.7Z-kor → 0 / 0;
  - Argo-szünet, api és worker scale 0;
  - a felhasználó visszatöltése 10:57:23Z–10:57:28Z, kilépési kód 0 → 2279 / `1edb9f65…`, 979 003 / `8e8ef543…`, egyezik;
  - az írók vissza (10:59:18Z ready), `kubectl apply -f deploy/argocd/app-dev.yaml` → `automated` `{prune, selfHeal}`, `Synced Healthy`, az élő `spec` egyezik a Gittel;
  - a jelölő visszajött, a riportja bájtra azonos (`cmp -s`); a két elveszett feltöltés `404`; dev E2E 3 passed.
- **Elveszett:** pontosan `c0331ea4-…` és `3386d854-…`, 2 feltöltés és 2 tétel.
- **RPO és RTO:** RPO kb. 47 mp; az RTO technikai része kb. 10 mp, a teljes idő 3 perc 54 mp (a kézi lépésekkel).
- **Prod:** `prod-20261212T105947Z.dump` (11 276 bájt), `--verify-only`: 27 / `13e8bbfa…`, 83 / `5508b7fc…`, egyezik. Az ideiglenes DB nem maradt meg, a `koltes-prod` `Synced Healthy`.
- Az evidence 3. része és a 0014 „Mentés és visszaállítás” része elkészült.

**Hibák**
- **A WSL helyi órája** a szüneteltetés naplójában kb. 0,4 mp-et ugrott vissza; ezt jeleztem.
- **Előre jelzett hivatkozás:** a 0014 első változata egy még nem létező README-részre hivatkozott, jövő időre javítottam.
- **A visszatöltés naplója** (`backups/m6c-restore.log`) a `tee` miatt 644-es jogú. Csak a kimenetet tartalmazza, adatot nem, és gitignore-olt.

**Ellenőrzés**
- **A védelem tesztje** üres próbafájllal, nem rombolóan:
  - prod kapcsoló nélkül: 1, elutasítva;
  - prod `--allow-prod`: a futó podok miatt 1;
  - dev: a futó podok miatt 1;
  - két kapcsoló vagy rossz kapcsoló: 2.
- `scripts/db-stats.sh dev` a mentéskor (a mentésből), a törlés előtt, a törlés után és a visszatöltés után.
- Az Argo állapota a szüneteltetés előtt, közben (az írók futása alatt és leállítva) és után; a Git–élő `spec` összevetése.
- `E2E_BASE_URL=http://localhost:18001 uv run pytest e2e -q`: 3 passed.
- A port-forwardomat a végén leállítottam.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M6/d (hibás verzió a deven: nem létező image-tag és `git revert`)

**Kérés**
- Hipotézis az api és a worker frissítési stratégiájával, és hogy ez mit jelent a szolgáltatásra.
- A hibás commit pontosan egy fájlt (a dev overlay `kustomization.yaml`-ját) és csak a `newTag`-et módosítsa, nem létező `sha-<40 hexa>`-ra. Ezt és a revertet a felhasználó lépteti fast-forwarddal; a main-re közben más nem kerül.
- Mérni: Argo, pod, `/health/live` commit (változatlan), dev E2E, a helyreállás ideje.
- A `CrashLoopBackOff`-változat kimarad.

**Eredmény**
- **Előtte:** megvártam a main CI-t (`48966772327`, zöld), a `940057d deploy(dev): sha-24f025a` bot-commitot és a dev szinkronját (11:11:31Z); az m6 ágat fast-forwarddal a mainre léptettem.
- **Stratégia (élő):** az api és a worker `RollingUpdate`, 25%/25%, `progressDeadlineSeconds` 600, 1 replika (`maxUnavailable` 0, `maxSurge` 1). Ez a hipotézisben és a 0014-ben szerepel, a `Recreate` összevetésével.
- **`96fa192`:** egy fájl, egy sor, `sha-0000…` (a registryben `not found`, ellenőrizve). A felhasználó 11:15:52Z-kor pusholta.
  - Az Argo-szinkron 11:19:40Z-kor (+3:48): `Synced Progressing`, az új podok `ErrImagePull`, majd `ImagePullBackOff` (`NotFound`).
  - A régi podok újraindulás nélkül szolgáltak; a `/health/live` 139 mintában végig `24f025a…`; dev E2E 3 passed (11:20:44Z).
- **`f03c39e` (revert):** a felhasználó 11:22:20Z-kor pusholta.
  - Argo-szinkron 11:22:46Z (+0:26), az első `Synced Healthy` minta hibás pod nélkül 11:22:49.9Z (+0:30).
  - A hibás ReplicaSetek 0-n; dev E2E 3 passed (11:24:13Z).
- **CI** egyik commitra sem indult, csak a `secrets` workflow.
- Evidence 4. rész; a 0014 „Hibás verzió” része, az ADR állapota „elfogadva”.

**Hibák**
- **Korai léptetés:** a felhasználó szerint a bot-commit kész volt, de akkor a CI még futott. Megvártam; a hibás commit csak a bot-commit és a dev szinkronja után készült.
- **Pontatlan állítások az első változatokban**, a commit előtt javítva:
  - az evidence-ben feltételezés volt, hogy a revert közel esett egy Argo-lekérdezéshez; következtetésként jelöltem;
  - a 0014-ben azt írtam, hogy „az (a) SLO riaszt”, pedig riasztás nincs; dashboardra javítottam.
- **A push időpontja** a `secrets` workflow indulása, mert a GitHub Events API ekkor még nem mutatta a mai pusht.

**Ellenőrzés**
- 5 mp-es figyelés (Argo, podok, `/health/live`), 11:12:06Z–11:23:56Z, 139 minta.
- Az új api-pod eseményei (`kubectl get events`); `rollout status` (megakadt); ReplicaSetek és restartCount.
- `gh run list`: nincs `ci` futás a két commitra.
- Dev E2E háromszor (előtte, a hibás állapotban, utána), mindháromszor 3 passed.
- A figyelőt és a port-forwardot leállítottam.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M6/e (README „Helyreállítás”, összefoglaló, az M6 lezárása)

**Kérés**
- README „Helyreállítás”:
  - a parancsok;
  - a „mikor melyiket” logika (worker-összeomlás, adatvesztés, hibás verzió);
  - a védelmek (`--allow-prod`, Argo-szünet és visszaállítás a Gitből);
  - amit nem próbáltunk ki.
- Az `m6-recovery.md` elején négysoros összefoglaló.
- A b2-képernyőmentés nélkül: nincs kép, nem hivatkozunk rá.
- A `967827a` ezzel a committal egy PR-ben megy. A commit után a dev és a prod végállapotának ellenőrzése.

**Eredmény**
- **README:**
  - az állapot „M6 kész”;
  - új „Helyreállítás” rész: egy „mikor melyiket” táblázat (öt helyzet: jel, teendő), a mentés, az ellenőrzés és a hatlépéses romboló visszatöltés parancsai, a védelmek, az RPO-megjegyzés, a hibás verzió `git revert`-je a `RollingUpdate`-tel, valamint a „mit nem próbáltunk ki” lista.
- **Evidence:** négysoros összefoglaló az `m6-recovery.md` elején. A b2 „Grafana-képernyőmentés” szakaszát (ablak, hivatkozás) kivettem, mert kép nem készül.
- **Végállapot (11:28:30Z):**
  - mindhárom Application `Synced Healthy` a `f03c39e`-n, `automated` `{prune, selfHeal}`;
  - dev: api és worker a `sha-24f025a…` image-dzsel, 1-1 aktív ReplicaSet, restart 0;
  - prod: `v0.3.0`;
  - ideiglenes adatbázis egyikben sincs.
- **A prod restartCountjai** (api 1, worker 1, db-0 2) mind a 10:22:25Z-s Docker Desktop-újraindulásból jönnek (`Unknown`/255). Azóta nincs újraindulás, a kísérletek a prodot nem érintették.

**Hibák**
- A README első változatában azt írtam, hogy a `selfHeal` a 0 replikás workert magától visszaállítja. Ezt nem próbáltuk ki; így pontosítottam.

**Ellenőrzés**
- `kubectl get applications`, `syncPolicy`, deploy, pods, rs és `pg_database` a devben és a prodban.
- `uv run --env-file .env pytest -q`, ruff, gitleaks (lent a válaszban).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/a (repó-higiénia, leadandók és ellenőrzések táblája)
**Kérés**
- Az M7 terve elfogadva.
- A 8. fejezet pipái a README „Leadandók” táblázatába kerüljenek, mellé az automata ellenőrzések áttekintő táblája.
- A repó átnézése: titkok, felesleges fájlok, a `backups/` ne kerüljön be, a `.gitignore` legyen rendben.
- A két merge-commit privát e-mail-címét elfogadjuk; a felhasználó bekapcsolta a két GitHub-beállítást.

**Eredmény**
- **README, új „Leadandók (SPEC 8)” rész:**
  - a hét leadandó állapottal és hellyel;
  - ☐ marad a forráskódnál és a README-nél (a friss klónos próba hátravan), valamint az `architecture.md`-nél.
- **README, „Automata ellenőrzések és bizonyítékuk” tábla:** 12 ellenőrzés, mindegyiknél a CI-job, a futás ideje és a bizonyíték helye.
  - A promtool-ellenőrzés bizonyítéka csak az ai-logban van; a tábla ezt ki is mondja.
- **`.gitignore`:** új sor a `.claude/` mappára. Eddig csak a gép globális ignore-ja tartotta távol a `settings.local.json`-t.
- **Repó-átnézés:**
  - a teljes Git-történetben nincs titok;
  - a `.env`, a `backups/` és a `*.dump` soha nem volt a Gitben;
  - követett, de ignore-olt fájl nincs.
- **Privát e-mail-cím:** két GitHub-webes PR-merge-commit (`def80b3`, `ea09b84`) szerzője a felhasználó privát címe. Elfogadjuk, a történetet nem írjuk át.

**Hibák**
- A tábla első változata a promtool-ellenőrzésnél az M5 evidence-re hivatkozott, pedig ott nincs promtool-kimenet. Javítva: az ai-logra hivatkozik.

**Ellenőrzés**
- `.tools/bin/gitleaks git --redact .`: „no leaks found”.
- `.tools/bin/gitleaks dir --redact .`: 1 találat, a helyi, ignore-olt `.env` 8. sora (a fejlesztői DB-jelszó). Csak a fájlnevet és a szabályt néztem meg.
- `git check-ignore -v`: a `.claude/settings.local.json` és a `backups/` ignore-olt.
- `uv run ruff check . && uv run ruff format --check .`: OK.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/a2 (a README-táblák a feladatkiírás rubrikájához igazítva)
**Kérés**
- A felhasználó megadta a pontozást: 60 pont, legalább 30 kell; 10 szempont; kötelező feltételek; leadandók, köztük a rövid AI-használati dokumentum.
- A két README-tábla mutassa, melyik pontcsoport bizonyítéka hol van, és jelezze a gyenge pontokat is.

**Eredmény**
- **„Leadandók”:** 8 tétel, köztük az AI-használati dokumentum.
  - A forrás és a telepítési konfiguráció ✅, mert maga a kód megvan.
  - A reprodukció a README-nél és a kötelező feltételeknél ☐, amíg a friss klónos próba le nem fut.
- **Új „Kötelező feltételek” tábla:** tiszta környezet ☐; titok és felhasználói folyamat ✅, bizonyítékkal.
- **„Pontozási szempontok és bizonyítékok” tábla:** a 10 szempont pontszámmal, bizonyítékkal és gyenge ponttal. Ez váltja a korábbi ellenőrzéstáblát, a CI-jobok a 3–4. sorba kerültek.
- **Megnevezett gyenge pontok:**
  - nincs `architecture.md`, `ai-hasznalat.md` és friss klónos próba;
  - a több worker csak tesztben igazolt;
  - a promtool-ellenőrzésnek nincs külön bizonyítéka;
  - a Trivy bukása csak helyben volt;
  - a base változása tag nélkül is a prodba kerül;
  - nincs NetworkPolicy;
  - nincs webhook;
  - a selfHeal nincs kipróbálva;
  - egy, régi képernyőkép van;
  - nincs riasztás;
  - a romboló visszatöltés csak a deven volt;
  - nincs ütemezett mentés.

**Hibák**
- Nem volt.

**Ellenőrzés**
- A hivatkozott tesztnevek (`tests/test_jobs.py`), az E2E-folyamatok (`e2e/test_flows.py`), a tesztszám (`pytest --collect-only`: 165) és a NetworkPolicy hiánya (`grep -r NetworkPolicy deploy`: nincs találat) grep-pel ellenőrizve.
- A linkelt fájlok létezése: lent a válaszban.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7, a b2-képernyőkép és a monitoring-vakfolt
**Kérés**
- A felhasználó a b2 Grafana-képernyőképét bemásolta a `docs/evidence/` mappába.
- Ha a neve ékezetes vagy szóközös, legyen `m6-dashboard-worker-kieses.png`. Az `m6-recovery.md` b2 része hivatkozzon rá, és ez külön, kis commitban menjen.
- Az evidence szövege legyen összhangban a képpel (a Sorhossz panel adathiánya).
- A monitoring-vakfolt kerüljön a README és az `architecture.md` ismert korlátai közé.

**Eredmény**
- **A fájl:** a neve már `m6-dashboard-worker-kieses.png` volt, átnevezés nem kellett.
  - A PNG-ben nincs szöveges metaadat, a gitleaks a stage-elt változásra „no leaks found”.
  - Commit: `00d728e`, csak a kép és az `m6-recovery.md`.
- **Evidence, új „Grafana-képernyőkép” alszakasz:**
  - A (b) 86,26% és 274,81% a dashboard 19,5 perces tartományára vonatkozik, ezért tér el a 760 mp-es ablak 0,859 / 2,81 értékétől.
  - A Sorhossz panelen kb. 10:33 és 10:34:45 között nincs adat.
  - A „feltöltéstől done-ig p95” vonal a visszaállás után kb. 1 mp-et mutat, a 18 késő job nem látszik rajta.
  - A „Célok állapota” `up`-ot mutat, mert `lastNotNull`.
- **README, új „Ismert korlátok” rész:** az első pont a monitoring-vakfolt, utána a többi ismert korlát. A pontozási tábla 8. sora erre hivatkozik.
- **Az `architecture.md`** még nem létezik; az M7/b-ben kerül bele ugyanez.

**Hibák**
- Először azt hittem, hogy a „feltöltéstől done-ig p95” vonal hibás adatot mutat a képen. Prometheus-lekérdezéssel kiderült, hogy a számláló-nullázódás hatása: az új pod első mintájában a +Inf bucket már 26, és a `rate` a kezdő értéket nem számolja.

**Ellenőrzés**
- **Prometheus `query_range`** (port-forward, utána leállítva), 10:32–10:37:30:
  - `histogram_quantile(0.95, … koltes_job_completion_seconds_bucket{outcome="done"}[1m])`: 0,95 mp 10:35 és 10:36:45 között;
  - `koltes_jobs_queued`: 10:32:45 és 10:34:30 között nincs minta, az első új minta 0.
- Gitleaks a stage-elt változásra; a README-linkek létezése (lent a válaszban).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/d (próba friss klónból, a README javításai)
**Kérés**
- Előfeltételek, ebben a sorrendben:
  1. a képernyőkép;
  2. a dev és a prod mentése;
  3. zöld Docker Hub;
  4. csak utána `kind delete cluster --name koltes` és `docker compose down -v`.
- Ha a próba külső okból akad el, ne rögtönözzek, hanem jelezzem.
- Az idővonal kerüljön az evidence-be, jelszó nélkül.
- Négy README-javítás.
- A merge után az érintett lépések újrafuttatása új klónból.
- A CLAUDE.md-be egy sor: minden válasz magyarul.

**Eredmény**
- **Előkészítés:**
  - a mentések a `--verify-only`-val egyeztek;
  - a dockerstatus zöld, a 6 image manifestje elérhető, a pull-limit 100/100;
  - a két romboló parancs exit 0-val futott.
- **Friss klón** (`~/m7-friss`, `main` `31359af`): a README szerint 6 perc 55 mp alatt minden fut.
  - 165 teszt, Compose E2E, `bootstrap.sh` (124,5 mp);
  - az Argo első szinkronja 2 perc 56 mp;
  - dev és prod E2E 3 + 3;
  - 5/5 target `up`;
  - Grafana-belépés, `check-monitoring.sh`, mentés és `--verify-only`.
- **Négy eltérés a README-től:**
  1. A `check-tools.sh M7` a telepítés előtt exit 1.
  2. Az `adat.csv` nem létezik (a `curl` exit 26).
  3. Nem szerepelt a 3 perces várakozás és a `koltes-monitoring`.
  4. A `minta.csv` a repóban maradt.
- A README-ben mind a négy javítva. Evidence: `docs/evidence/m7-fresh-clone.md`, a nyers idővonal: `m7-fresh-clone-timeline.txt`.
- A CLAUDE.md Munkamód részében új sor a magyar nyelvű válaszokról.

**Hibák**
- Nem jelentős: a `kind` nincs a PATH-on, ezért első hívásra „command not found” jött. A `.tools/bin/kind` működött.
- **A közös Compose-projektnév (`koltes`) miatt** a friss klón újra létrehozta a `koltes_pgdata` volume-ot a saját `.env`-jelszavával. Az eredeti repó `.env`-je ehhez nem illik. A tervezett megoldás az M7/d végén: `down -v`, majd az eredeti repóban a db újraindítása.

**Ellenőrzés**
- A lépések kilépési kódja és ideje az idővonalban.
- Az idővonal-fájlra a gitleaks „no leaks found”, 32 hexás érték nincs benne.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/d2 (újrafuttatás a merge után, az eredeti teszt-DB helyreállítása)
**Kérés**
- A merge után az érintett lépések újrafuttatása új klónból: `check-tools.sh M7` a telepítés után, `/tmp/minta.csv`, `get applications`, a fürtös minta, a `git status` tisztasága.
- Az eredmény az evidence-be kerüljön, külön kis commitban.
- A végén a friss klón Compose-a `down -v`, az eredeti repóban `up -d db` és pytest.

**Eredmény**
- **Előtte:** a main `ci` (`48989084680`) zöld, a bot-commit `0f02845` megérkezett, és az Argo 15:05:34Z-kor `Synced/Healthy` a `sha-62f715b`-n.
- **A négy javítás működik:**
  - a `check-tools.sh M7` exit 0 a telepítés után;
  - a `/tmp/minta.csv`: 202, majd `done`;
  - a `get applications` mindhárom Applicationt `Synced/Healthy`-nek mutatja;
  - a `git status` a végén 0 sor.
- **Új, ötödik eltérés:**
  - A `docker compose up -d db` után azonnal futó pytest exit 1, mert a db még nem fogadott kapcsolatot. Pár mp múlva 165 passed.
  - Javaslat: `--wait`. Nincs megcsinálva, jóváhagyásra vár.
- **Compose:**
  - Az első klón Compose-a a közös `koltes` projektnév miatt az újrafuttatás elején állt le `down -v`-vel, a második klóné a végén.
  - Az eredeti repóban a db új volume-on fut, a pytest 165 passed.

**Hibák**
- Nem volt.
- Az eltérést (versenyhelyzet) a próba találta, nem a kód hibája.

**Ellenőrzés**
- A kilépési kódok és idők a nyers idővonal második részében.
- Az idővonal-fájlra a gitleaks: „no leaks found”, és 32 hexás érték sincs benne.
- Az eredeti repó: `uv run --env-file .env pytest -q`, 165 passed.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/b (docs/architecture.md)
**Kérés**
- Az M7-tervben elfogadott vázlat szerinti architektúra-dokumentum.
- Rövid, az ADR-ekre épül, új tartalmat nem talál ki.
- A monitoring-vakfolt is kerüljön az ismert korlátok közé.

**Eredmény**
- **`docs/architecture.md`, nyolc rész:**
  1. Cél és határok.
  2. Komponensek és adatfolyam (Mermaid-ábra).
  3. A job életciklusa (állapotábra).
  4. Szállítási lánc (CI és GitOps, ábra).
  5. Környezetek (namespace-tábla).
  6. Biztonság, megfigyelhetőség, helyreállítás.
  7. Ismert korlátok, köztük a monitoring-vakfolt.
  8. ADR-tábla, soronként egy mondat.
- **README:**
  - a „Leadandók” táblában az architektúra ✅;
  - a pontozási tábla 1. sora a dokumentumra hivatkozik;
  - a „Dokumentáció” részben link.

**Hibák**
- Az első változat szerint a job-sor azért van adatbázisban, mert „a feltöltés és a job egy tranzakcióban jön létre”. A 0006 indoklása más: a SPEC előírja, eggyel kevesebb a szolgáltatás, és a feltöltés sora egyben a job. Javítva.

**Ellenőrzés**
- A dokumentum 36 linkje létező fájlra mutat.
- Az állítások forrása:
  - a `drop: ["ALL"]`, a `runAsNonRoot`, a `readOnlyRootFilesystem` és a próbák a `deploy/base`-ből, grep-pel;
  - a job-sor indoklása a 0006-ból.
- **A Mermaid-ábrák kirajzolását helyben nem ellenőriztem:** nincs hozzá eszköz, és újat nem telepítettem. A push után a GitHubon kell megnézni.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/d3 (ötödik README-javítás: `docker compose up -d --wait db`)
**Kérés**
- A `docker compose up -d db` helyett `docker compose up -d --wait db` minden előfordulásnál, ne csak a „Futtatás helyben” részben.
- Előtte grep az egész repóban (README, docs, scripts).
- Az ötödik eltérés kerüljön az evidence újrafuttatási részébe.

**Eredmény**
- **6 utasítás 5 fájlban:** `README.md` (2), `CLAUDE.md`, `compose.yaml`, `pyproject.toml`, `tests/conftest.py`.
- **Változatlanul maradt:**
  - az ai-log és az evidence korábbi sorai, mert a lefuttatott parancsot rögzítik;
  - a `scripts/` mappa, mert nincs benne találat;
  - a teljes stacket indító `up -d --wait` helyek, mert azokban már benne volt.
- **Evidence:** az ötödik eltérés és a javítása az „Újrafuttatás a merge után” részben.

**Hibák**
- Nem volt.

**Ellenőrzés**
- `git grep 'up -d db'`: az utasításokban nincs találat.
- `docker compose stop db && docker compose up -d --wait db`: exit 0, 2,8 mp. Utána azonnal `uv run --env-file .env pytest -q`: 165 passed.
- `uv run pytest -m "not integration" -q`: 106 passed.
- ruff: OK.
- Új, üres volume-mal (első initdb) nem próbáltam.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/c (docs/ai-hasznalat.md)
**Kérés**
- Rövid AI-használati dokumentum, az M7-tervben elfogadott vázlat szerint.
- Csak az ai-logban rögzített tényekre épül, és a felhasználó nevében nem ír semmit.
- A felhasználói megjegyzések szakaszaira hivatkozik.

**Eredmény**
- **`docs/ai-hasznalat.md`, öt rész:**
  1. Munkarend: a CLAUDE.md szabályai, és mi marad a felhasználónál.
  2. A szakmai ellenőrzés: 10 eset táblában, bejegyzés-hivatkozással.
  3. Amiben az AI tévedett: a „Hibák” szakaszok négy csoportban, 3 + 10 + 7 + 5 bejegyzés, mindegyik felsorolva. Külön szerepel két eset: amit az ellenőrzés sem szűrt ki, és amit a gépi jóváhagyás állított meg.
  4. Hogyan ellenőriztük.
  5. A felhasználói megjegyzések: hivatkozás az ai-log szakaszaira; 1 kitöltött, M2/d.
- **A felhasználó kérésére, a commit előtt:**
  - az 1. részbe egy mondat került: a felhasználó közlése szerint a terveket és a diffeket egy külön Claude-beszélgetésben tanácsadóként is átnézte, de a döntéseket, a jóváhagyást, és minden pusht, léptetést és tagelést ő végezte;
  - a szakmai ellenőrzés táblája „Ki” oszlopot kapott.
- **A „Ki” oszlop története:**
  - Az `f5ddcfa`-ban az ai-log szerinti forrás állt, „tanácsadói felülvizsgálat” jelölés nélkül. Erre a felhasználó „Egyik sem” választ adott.
  - Ezt a felhasználó utána pontosította, mert a „egyik sor sem onnan jött” nem pontos. A beosztása:
    - **tanácsadói felülvizsgálat → a felhasználó döntött:** Trivy-kivétel, `--allow-prod`, 7 napos verziók, a friss klónos próba sorrendje;
    - **közös:** az `or vector(0)`, vagyis a dashboard-hiba;
    - **asszisztens:** `pkill`, `|| true`, a ki nem próbált állítások (`selfHeal`, „riaszt”), a korai „kész” jelzések;
    - **felhasználó:** `httpx2`.
  - A tábla és a jelmagyarázat e szerint javítva.
  - A „nem ellenőrzött állítás” sor korábbi „az ai-log nem rögzíti” értéke „asszisztens” lett.
- **README:**
  - a „Leadandók” táblában az AI-használati dokumentum ✅;
  - a pontozási tábla 10. sora a dokumentumra hivatkozik;
  - a „Dokumentáció” részben link.

**Hibák**
- Az első változat a titokszabályt bővebben írta le, mint ahogy a CLAUDE.md és az ai-log rögzíti („naplóba vagy a chatbe”, „DB-jelszó”). A forrás szerinti szövegre javítva: a CLAUDE.md szabálya, és a felhasználó kiterjesztése az Argo CD és a Grafana jelszavára (M1/c1, M5/c).

**Ellenőrzés**
- A „Hibák” szakaszokat és a kitöltött megjegyzéseket Python-szkript gyűjtötte ki az ai-logból: 1 kitöltött.
- A dokumentum minden bejegyzés-hivatkozásához van ilyen című ai-log-bejegyzés (szkriptes egyeztetés).
- A linkek léteznek.
- A szakmai ellenőrzés táblájának esetei egyenként visszakeresve az ai-logban:
  - a `--allow-prod` (M6/c), az `or vector(0)` (M5/e1) és a Trivy-kivétel (M5/b) kérésként;
  - a 7 napos verziók (M1/b);
  - a `httpx2` (M1/a).

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: M7/e (README „M7 kész”, a leadandók pipái, végső ellenőrzés)
**Kérés**
- Az M7 lezárása:
  - a README állapota;
  - a reprodukció és a kötelező feltétel pipája a friss klónos bizonyítékkal;
  - a pontozási tábla gyenge pontjainak frissítése;
  - végső ellenőrzés, végső PR.

**Eredmény**
- **README:**
  - az állapot „M7 kész”, link az M7 bizonyítékra és a „Leadandók és pontozás” részre;
  - a „README: működés és reprodukció” és a „tiszta környezetből reprodukálható” ✅, a bizonyítékkal;
  - minden leadandó és kötelező feltétel ✅, ☐ nem maradt.
- **A pontozási tábla:**
  - 2. sor: új gyenge pont, hogy a próba nem teljesen új gépen futott (build- és uv-cache), és gépenként egy példány fut;
  - 7. sor: a mért bootstrap-idő (124,5 mp) és az első szinkron (2 perc 56 mp); gyenge pont a rögzített `koltes` név.
- **„Ismert korlátok”** (README és `architecture.md`): új pont, gépenként egy példány. A `CLUSTER_NAME=koltes` és a Compose `name: koltes` miatt egy második klón ugyanazt a fürtöt és volume-ot használja.
- **A prod a végleges kódot futtatja:**
  - `git diff 3934538 HEAD -- src migrations rules Dockerfile uv.lock alembic.ini pyproject.toml .dockerignore`: csak a `pyproject.toml` pytest-marker-leírása változott, futásidejű hatás nincs;
  - új kiadás nem kell.

**Hibák**
- Nem volt.

**Ellenőrzés** (2026-12-12T17:27Z)
- `uv run --env-file .env pytest -q`: 165 passed.
- `uv run ruff check . && uv run ruff format --check .`: OK.
- `.tools/bin/gitleaks git --redact .`: „no leaks found”.
- A linkek ellenőrzése (README, CLAUDE.md, `docs/**/*.md`, horgonyokkal): 26 fájl, 155 link, hibás nincs.
- **Argo CD:** mindhárom Application `Synced/Healthy` a `8db921f`-en, `automated` `{prune, selfHeal}`. Minden pod Running vagy Completed.
- **dev:** api és worker `sha-ed52a5d…`, a `/health/live` commit mezője `ed52a5d…`, E2E 3 passed.
- **prod:** api és worker `v0.3.0`, a `/health/live` commit mezője `3934538…`, E2E 3 passed.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: Mintafájlok a kézi teszthez (examples/)
**Kérés**
- `examples/minta.csv`: kb. 20–30 fiktív, érvényes sor, több kategóriával.
- `examples/hibas.csv`: szándékosan hibás, a hibaág kipróbálásához.
- Feltöltés helyben (Compose) a valódi API-n. Igazolandó: az elsőből `done` és értelmes riport, a másodikból `failed`, érthető hibával.
- A README „Használat” részében hivatkozás, a `/tmp/minta.csv`-s példa cseréje, ahol egyszerűbb.
- Csak dokumentáció és mintafájl, kód nem változik. Külön ág, a push és a léptetés a felhasználóé.

**Eredmény**
- **`examples/minta.csv`:** 26 sor, 2026 november és december.
  - Benne van mind a 7 szabálykategória és az `egyéb`; egy idézőjeles mező vesszővel; egy pozitív visszatérítés.
  - Eredmény `done`. A riport 2026-11-re: bevétel 465000.00, kiadás 290955.50, nettó 174044.50; 2026-12-re: 477990.00, 259870.00, 218120.00; 8 kategória.
- **`examples/hibas.csv`:** 1 helyes és 7 hibás sor. Eredmény `failed`, 7 hibaüzenet a 3–9. sorhoz:
  - nem létező nap;
  - üres leírás;
  - tizedesvessző;
  - 0 összeg;
  - 3 tizedesjegy;
  - `/`-es dátum;
  - szöveges összeg.

  A riportja `409` („a feltöltés állapota failed, nem done”).
- **README:**
  - a „Futtatás helyben” mintája a két fájlt tölti fel;
  - új „Mintafájlok” pont, a várt eredménnyel;
  - megjegyzés a részszöveges kategorizálásról;
  - a „Használat a fürtben” mintája az `examples/minta.csv`-t és a `hibas.csv`-t használja;
  - a `/tmp/minta.csv` kikerült a README-ből.
  - Az M7 evidence korábbi `/tmp/minta.csv`-s sorai maradtak, mert a lefuttatott parancsot rögzítik.

**Hibák**
- A minta első változatában két leírás a részszöveges egyezés miatt rossz kategóriába került:
  - a „Könyvesbolt” a „bolt” miatt `élelmiszer` lett volna;
  - az „Internet előfizetés” a „fizetés” miatt `jövedelem` lett (a feltöltött riportban a jövedelem 458010 volt 465000 helyett).
- A minta szövegét javítottam („Könyvesház”, „Internet havidíj”). A kód és a szabályfájl nem változott; a jelenséget a README leírja.

**Ellenőrzés**
- **Helyben, Compose** (`docker compose build && docker compose up -d --wait`):
  - feltöltés, állapot, riport mindkét fájlra;
  - a `minta.csv` riportja havonta és kategóriánként egyezik egy független Python-számítással (csv, a szabályfájl, Decimal): egyezik.
- **A README új parancsai szó szerint:**
  - helyben a meglévő azonosítókat adják vissza (duplikáció);
  - a dev ellen (port-forward): `done`, riport 200, illetve `failed`, 7 hiba, riport 409.
- `git diff --stat`: csak `README.md`, `docs/ai-log.md` és az `examples/` változott.
- A teljes pytest, a ruff és a gitleaks eredménye: lent a válaszban.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: w/a (webes felület a kézi teszthez: statikus HTML, CSP, tesztek)
**Kérés**
- Egyetlen statikus HTML-fájl (beágyazott CSS és JS) a `/`-en.
  - Nincs új függőség, build-eszköz vagy külső erőforrás.
  - A backend logikája nem változik.
- **Funkciók:** feltöltés, automatikus állapotkövetés, riport, a hibák listája, duplikáció.
- **A terv módosításai:**
  - a kategóriatábla kétoszlopos (kategória, nettó); a bevétel–kiadás bontás csak a havi „összesen” sorban;
  - CSP a megadott fejléccel, és teszt a jelenlétére;
  - új E2E-teszt: `GET /` a Compose-image ellen.
- A felhasználói szöveg csak `textContent`-tel jelenhet meg.
- A kézi próba, a push és a léptetés a felhasználóé. Határidő: vasárnap 16:00-ig zöld main, különben elvetjük.

**Eredmény**
- **`src/koltes/static/index.html`** (9198 karakter):
  - űrlap progresszív bővítéssel;
  - `fetch` + `FormData`;
  - állapotkövetés másodpercenként, legfeljebb 60 mp, utána „Frissítés”;
  - havi tábla (hónap, bevétel, kiadás, nettó) és havonta egy kétoszlopos kategóriatábla;
  - a hibák listája soronként;
  - a duplikáció jelzése a 200-as válasznál.
  - Csak `textContent`/`createElement`, `aria-live` állapotsor.
- **`src/koltes/api.py`:**
  - az `INDEX_HTML` szöveg helyett `importlib.resources`-szal beolvasott fájl;
  - a `/` válasza `Content-Security-Policy` fejlécet kap (`INDEX_CSP`);
  - más végpont nem változott.
- **Tesztek:**
  - `tests/test_index_page.py`, 5 teszt adatbázis nélkül: csomagadat, CSP pontos értéke, űrlap JS nélkül, tiltott HTML-nyelők, külső erőforrás;
  - `e2e/test_flows.py`: `test_4_index_page`;
  - a régi `test_index_page_has_upload_form` változatlan.
- **ADR 0015.**
- A README, az `architecture.md` és az evidence a `v0.4.0` után (w/c) frissül, a terv szerint.

**Hibák**
- A ruff két túl hosszú sort jelzett (egy docstring, egy megjegyzés); rövidítve.
- Node nincs a gépen, ezért a JS szintaxisát géppel nem ellenőriztem. A böngészős kézi próba mutatja meg.

**Ellenőrzés**
- `uv run --env-file .env pytest -q`: 170 passed (165 + 5).
- ruff check és format: OK.
- `docker compose build && docker compose up -d --wait`, majd `uv run pytest e2e -q`: 4 passed.
- **Csomagolás az image-ben, csak olvasható gyökérrel:**
  - `docker run --rm --read-only --tmpfs /tmp --user 10001 koltes:dev python -c …`;
  - a fájl: `/app/.venv/lib/python3.12/site-packages/koltes/static/index.html`, 9198 karakter.
- **A Compose `/` válasza:**
  - `HTTP/1.1 200`, `content-type: text/html; charset=utf-8`;
  - a `content-security-policy` a megadott érték;
  - a törzs bájtra azonos a forrásfájllal (`cmp`).
- **Trivy** (`--scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1`) a `koltes:dev`-en: exit 0, a Debian-rétegben és minden Python-csomagban 0.
- **Böngészős kézi próba** helyben, Compose-ban (`examples/minta.csv`, `hibas.csv`, duplikátum): a felhasználó jelzése szerint rendben. A képernyőkép a w/c-ben kerül az evidence-be.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->

## 2026-12-12: w/c (`v0.4.0` a prodon, ellenőrzés, dokumentáció)
**Kérés**
- **A prod ellenőrzése:**
  - Argo `Synced/Healthy`;
  - a `/health/live` commit mezője;
  - `GET /` a CSP-fejléccel;
  - prod E2E;
  - megvannak-e a jelölő feltöltések.
- Utána a README, az `architecture.md`, a `web-felulet.md` evidence és az ai-log frissítése.
- A képernyőkép útvonalát a felhasználó külön adja.

**Eredmény**
- **A kiadás:**
  - `v0.4.0` a `82b58c9`-on;
  - a tag-futás (`49011172472`) zöld;
  - a release-ben a Trivy újravizsgálata 0, a digest `sha256:a44e805e…`;
  - a `deploy(prod): v0.4.0` (`db0bd56`) 18:39:18Z-kor; az Argo 18:39:29Z-kor telepítette.
- **A prod (18:43–18:44Z):**
  - mindhárom Application `Synced/Healthy`;
  - api és worker `v0.4.0`, a `db-0` nem indult újra;
  - a `/health/live` commit mezője `82b58c9…`;
  - `GET /` 200, a CSP-fejléc pontos, a törzs bájtra azonos a forrással;
  - prod E2E 4 passed.
- **A feltöltések:**
  - a kiadás előtti 9 feltöltés megmaradt, az új API mindegyiknél a DB-vel egyező állapotot és riportkódot ad (200, illetve 409);
  - az M5/e2 jelölő feltöltése nincs a prodban: az M7/d fürttörlésével eltűnt, a próba előtti prod-mentés tartalmazza;
  - egy 18:10:16Z-s prod-feltöltés az `examples/minta.csv` (sha256 és méret egyezik). A felhasználó közlése szerint ő küldte a kézi próbája közben, a prod port-forwardján át; az evidence-ben „felhasználó, kézi próba”.
- **README:**
  - az állapotsorban a prod `v0.4.0` és a bizonyíték;
  - a „Futtatás helyben” és a „Használat a fürtben” részben a böngészős elérés;
  - a pontozási tábla 1., 3. (170 teszt, 4 E2E) és 5. sora.
- **`architecture.md`:** a komponensábrán a böngésző, a „Webes felület” pont, az ADR-táblában a 0015.
- **ADR 0015:** az állapot frissítve. Az evidence a `docs/evidence/web-felulet.md`.
- **Képernyőkép nem készült** (a felhasználó döntése). Az evidence nem hivatkozik rá; a w/a bejegyzés „a w/c-ben kerül az evidence-be” mondata így nem teljesült.

**Hibák**
- Nem volt.
- A 18:10:16Z-s prod-feltöltés eredetét először nem ismertem. Rákérdeztem, a felhasználó válasza szerint ő küldte.

**Ellenőrzés**
- `gh run view` (jobok, release-napló).
- `kubectl get applications` és a szinkron-történet; prod deploy és pods.
- `curl` a `/health/live`-ra és a `/`-re fejlécekkel, `cmp` a forrásfájllal.
- `db-stats.sh prod`; a feltöltések állapota a DB-ből és az API-ból.
- `E2E_BASE_URL=… uv run pytest e2e -q`: 4 passed.
- Linkek, ruff és gitleaks: lent a válaszban.

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->
