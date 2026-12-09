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
