# M7 bizonyíték: próba friss klónból

- **Mérföldkő:** M7 („Kész, ha”: a README alapján nulláról elindul).
- **Feltétel:** a kiírás kötelező feltétele, a tiszta környezetből való reprodukálhatóság.
- **Módszer:**
  - üres könyvtárba klónozás a GitHubról (`main`, `31359af`);
  - a README lépései szó szerint, felülről lefelé;
  - minden lépésnél UTC idő, futásidő és kilépési kód.
- **Nyers idővonal:** [m7-fresh-clone-timeline.txt](m7-fresh-clone-timeline.txt). Benne csak a parancsok szövege van, jelszó nincs.
  - A jelszavas lépések a jelszót változóban tartották; a fájlra a gitleaks: „no leaks found”.

## Előkészítés, 2026-12-12 (UTC)
- **13:56:42–13:56:46Z, mentések:**
  - `scripts/db-backup.sh dev` és `prod`;
  - a `--verify-only` sorszámban és ellenőrzőösszegben egyezett az élő adatbázissal: dev 2295 feltöltés és 979055 tétel, prod 27 és 83.
- **A Docker Hub állapota:**
  - dockerstatus.com: „All Systems Operational”, aktív incidens nincs;
  - mind a 6 szükséges image manifestje elérhető (`docker buildx imagetools inspect`): kindest/node, postgres, prometheus, grafana, quay.io argocd, ghcr `v0.3.0`;
  - a névtelen pull-limit 100/100 volt.
- **13:57:47–13:57:55Z, romboló előkészítés (a felhasználó jóváhagyásával):**
  ```
  $ .tools/bin/kind delete cluster --name koltes
  Deleted nodes: ["koltes-control-plane"]          (exit 0)
  $ docker compose down -v
  Volume koltes_pgdata Removed, Network koltes_default Removed   (exit 0)
  $ .tools/bin/kind get clusters
  No kind clusters found.
  ```

## Eredmény lépésenként
| UTC | README-lépés | Kilépés | Idő | Megjegyzés |
|---|---|---|---|---|
| 13:58:02 | `git clone https://github.com/bencebenko21/koltes-elemzo.git` | 0 | 0,8 mp | `31359af` |
| 13:58:16 | `scripts/check-tools.sh M7` (Előfeltételek) | **1** | 2,7 mp | **eltérés 1:** trivy, syft és gitleaks HIÁNY. Az eszközöket csak a következő rész telepíti. |
| 13:58:20 | `scripts/install-tools.sh` | 0 | 4,5 mp | mind checksummal ellenőrizve |
| 13:58:21 | `scripts/check-tools.sh M3` | 0 | 1,0 mp | |
| 13:58:22 | `uv python install 3.12`, `uv sync` | 0 | 0,5 mp | a Python 3.12 és az uv-cache már a gépen volt |
| 13:58:22 | `cp .env.example .env`, `sed … openssl rand` | 0 | – | a jelszó nem íródott ki |
| 13:58:22 | `docker compose up -d db` | 0 | 0,4 mp | új `koltes_pgdata` |
| 13:58:27 | `uv run --env-file .env pytest` | 0 | 5,1 mp | 165 passed |
| 13:58:28 | `ruff check`, `ruff format --check` | 0 | – | All checks passed, 56 files already formatted |
| 13:58:41 | `alembic upgrade head` | 0 | 0,4 mp | |
| 13:58:42 | API és worker (`python -m koltes.api`, `koltes.worker`) | – | – | ready a 2. próbára |
| 13:58:42 | `curl -F file=@adat.csv …` | **26** | – | **eltérés 2:** az `adat.csv` nem létezik, a README nem mondja meg, hogyan készül. Helyette a README fürtös `minta.csv`-je: 202, `done`, a riport 200. |
| 13:58:44 | `/health/ready`, `/metrics` (API, worker) | 0 | – | 200; 82, illetve 71 `koltes_` sor |
| 13:58:53 | `docker build -t koltes:dev .`, `docker run` (API, worker) | 0 | 1,5 mp | a helyi build-cache-ből; `/health/live` 200 |
| 13:59:03 | `docker compose build`, `up -d --wait` | 0 | 4,9 mp | api, worker, db Healthy |
| 13:59:07 | `uv run pytest e2e` (Compose) | 0 | 4,3 mp | 3 passed |
| 14:01:17 | `scripts/bootstrap.sh` | 0 | 124,5 mp | kind, Argo CD v3.6.4, dev, prod, monitoring; három Secret létrehozva |
| 14:04:20 | `get applications` | 0 | **2 perc 56 mp** várakozás | **eltérés 3:** a README nem írja, hogy az első szinkron kb. 3 perc, és a `koltes-monitoring`-ot sem említi. 14:01:25-kor mindhárom `Synced/Progressing`, 14:04:20-kor `Synced/Healthy`. |
| 14:04:31 | dev és prod `/health/live` | 0 | – | dev `7c355ef…`, prod `3934538…` (`v0.3.0`) |
| 14:04:35 | `E2E_BASE_URL=… pytest e2e` dev és prod ellen | 0 | 4,4 + 4,3 mp | 3 + 3 passed |
| 14:04:40 | minta-feltöltés `X-Request-ID`-vel, napló `request_id` és `job_id` szerint | 0 | – | `done`, 2 tétel; a két naplósor összeköthető. **Eltérés 4:** a `minta.csv` a repóban maradt, nem követett fájlként. |
| 14:04:52 | Prometheus `/api/v1/targets` | 0 | – | 5/5 `up` (api és worker dev/prod, prometheus) |
| 14:04:52 | Grafana-belépés a Secretből vett jelszóval | 0 | – | `/api/search` 200, a „Költéselemző” dashboard megvan |
| 14:04:55 | `scripts/check-monitoring.sh` | 0 | 2,6 mp | SUCCESS, 19 dashboard-lekérdezés |
| 14:04:57 | `db-backup.sh dev`, `db-restore.sh … --verify-only` | 0 | 1,7 mp | egyezik az élő DB-vel (5 feltöltés, 15 tétel) |

**Összesen:** a klónozástól a mentés ellenőrzéséig 6 perc 55 mp. Ebből a bootstrap és az első szinkron kb. 5 perc.

## Amit a próba nem fed le
- **Nem teljesen „új gép”:**
  - a `docker build` a helyi build-cache-t használta;
  - a Python 3.12 és az uv csomag-cache-e már a gépen volt;
  - a `kindest/node` image a helyi Docker-tárból jött;
  - a fürtön belüli image-eket (Argo CD, Postgres, Prometheus, Grafana, az app) viszont az új kind node üres tárral, frissen húzta le.
- **Nem futott:**
  - az Argo CD felületére belépés;
  - a terheléses teszt;
  - a romboló visszatöltés;
  - kiadás (tag).

## A README javításai (M7/d)
1. Az Előfeltételekben a `check-tools.sh M7` a telepítés után szerepel; a Telepítés blokkban `M3` helyett `M7`.
2. A „Futtatás helyben” mintája a `/tmp/minta.csv`-t állítja elő és tölti fel.
3. A Kubernetes-részben: a kb. 3 perces első szinkron, és a `koltes-monitoring` is a várt Applicationök között.
4. A fürtös minta is a `/tmp/minta.csv`-t használja, így a repóban nem marad nem követett fájl.

## Újrafuttatás a merge után
- **Előzmények:**
  - A javítások a main-en vannak: `62f715b`. A `ci` `48989084680` zöld, a bot-commit `0f02845 deploy(dev): sha-62f715b`.
  - Az Argo 15:05:34Z-kor `Synced/Healthy` a `0f02845`-ön, az api és a worker a `sha-62f715b…` image-dzsel fut.
- **A közös Compose-projektnév (`koltes`) miatt** először az első klón Compose-a állt le `docker compose down -v`-vel (csak tesztadat). Utána az új klón (`~/m7-friss2`) saját `.env`-jelszóval indult.
- **A fürtöt nem töröltük újra:** a javítások nem érintik a `bootstrap.sh`-t.
- **Nyers idővonal:** [m7-fresh-clone-timeline.txt](m7-fresh-clone-timeline.txt), második rész.

| UTC | Lépés (a javított README szerint) | Kilépés | Eredmény |
|---|---|---|---|
| 15:05:51 | `git clone`, `scripts/install-tools.sh` | 0 | `0f02845` |
| 15:05:58 | `scripts/check-tools.sh M7` **a telepítés után** | **0** | „minden kötelező eszköz megvan M7-ig” (1. javítás ✅) |
| 15:06:00 | `docker compose up -d db`, majd azonnal `uv run --env-file .env pytest` | **1** | **új eltérés (5.):** a pytest 0,4 mp-cel a db indítása után futott, amikor a PostgreSQL még nem fogadott kapcsolatot; a conftest egyértelmű üzenettel leállt. Néhány mp múlva ugyanez: 165 passed. Az első próbán szerencsés időzítés miatt nem jött elő. |
| 15:06:03 | `printf … > /tmp/minta.csv`, `curl -F file=@/tmp/minta.csv …` | 0 | 202, `done`, a riport 200 (2. javítás ✅) |
| 15:06:28 | `kubectl … get applications` | 0 | `koltes-dev`, `koltes-monitoring`, `koltes-prod`: Synced / Healthy (3. javítás ✅) |
| 15:06:29 | fürtös minta a `/tmp/minta.csv`-vel, `X-Request-ID: readme-minta-1` | 0 | 200, a meglévő azonosító. Ugyanez a tartalom már az első próbán feltöltődött; a README szerint ez a várt válasz. Az API-napló `request_id` szerint 2 sor („feltöltés: existing”). A `job_id` szerinti worker-napló üres: a job 14:04:40Z-kor futott, az a pod a `sha-62f715b` rolloutjával megszűnt. |
| 15:06:31 | `git status --short` | 0 | **0 sor** (4. javítás ✅); csak ignore-olt fájlok (`.venv/`, `.tools/`, `.env`, cache-ek) |

**Helyreállítás a végén:**
- Az új klón Compose-a `docker compose down -v`-vel leállt (exit 0).
- Az eredeti repóban `docker compose up -d db`, a healthcheck `healthy`-ig várva, majd `uv run --env-file .env pytest -q`: **165 passed**.
- Az eredeti repó helyi `koltes` adatbázisa így üres, új volume-on van; csak tesztadat volt benne.

**Eredmény:**
- A négy javítás működik.
- **Új, ötödik eltérés:** a `docker compose up -d db` nem várja meg, hogy a db kész legyen.

**Az ötödik eltérés javítása (M7/d3):**
- Minden utasításban `docker compose up -d --wait db` lett. A `--wait` a db healthcheckjéig (`pg_isready`) vár.
- Érintett helyek (`git grep 'up -d db'` az egész repóban): `README.md` (2 hely), `CLAUDE.md`, `compose.yaml` (megjegyzés), `pyproject.toml` (a pytest-marker leírása), `tests/conftest.py` (a hibaüzenet).
- **Nem változott:**
  - az `ai-log.md` és ez az evidence, mert a ténylegesen lefuttatott parancsot rögzítik;
  - a `scripts/` mappa, mert nincs benne ilyen hívás;
  - a CI, mert a GitHub Actions `services`-t használ.
- **Ellenőrzés az eredeti repóban:**
  - `docker compose stop db`, majd `docker compose up -d --wait db`: exit 0, 2,8 mp, „Healthy”;
  - utána azonnal `uv run --env-file .env pytest -q`: 165 passed.
- **Nem próbáltam ki:** a legrosszabb esetet, az új, üres volume első inicializálását. Ehhez újabb `down -v` kellene az eredeti repóban.
