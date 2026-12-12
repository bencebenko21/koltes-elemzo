# CSV költéselemző

[![ci](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml/badge.svg)](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml)

Banki kivonatszerű CSV feltöltése, validálása, kategorizálása és havi összesítése.
Követelmények: [SPEC.md](SPEC.md). Állapot: **M7 kész**. A README alapján friss klónból, üres fürttel nulláról elindul ([M7 bizonyíték](docs/evidence/m7-fresh-clone.md)). A prodban a `v0.4.0` fut, benne egy webes felülettel a kézi teszthez ([bizonyíték](docs/evidence/web-felulet.md)). A leadandók és a pontozás: [Leadandók és pontozás](#leadandók-és-pontozás). Bizonyítékok: [M6](docs/evidence/m6-recovery.md), [M5](docs/evidence/m5-observability.md), [M4](docs/evidence/m4-release-rollback.md), [M3](docs/evidence/m3-security.md), [M2](docs/evidence/m2-kubernetes.md), [M1](docs/evidence/m1-gitops.md)).

## Előfeltételek
- Linux vagy WSL2, `git`, [`uv`](https://docs.astral.sh/uv/), Docker Compose (a teszt-adatbázishoz), `openssl`
- A további eszközöket (kind, kubectl, trivy, syft, gitleaks) a `scripts/install-tools.sh` telepíti, lásd lent. Ellenőrzés a telepítés után: `scripts/check-tools.sh M7`. Előtte hiányt jelez és 1-gyel lép ki.

## Telepítés és ellenőrzés
```bash
scripts/install-tools.sh       # rögzített kind, kubectl, trivy, syft, gitleaks a .tools/bin alá (checksummal)
scripts/check-tools.sh M7      # minden kötelező eszköz megvan (az install-tools.sh után)
uv python install 3.12         # ha a Python 3.12 hiányzik
uv sync                        # virtuális környezet és függőségek (uv.lock szerint)

# helyi .env véletlen jelszóval (egyszer; a jelszó nem íródik ki, a .env nincs a Gitben)
cp .env.example .env
sed -i "s/^PGPASSWORD=.*/PGPASSWORD=$(openssl rand -hex 16)/" .env

docker compose up -d --wait db # PostgreSQL 18 (127.0.0.1:5432), akkor tér vissza, amikor kész; adat a koltes_pgdata volume-ban
uv run --env-file .env pytest  # minden teszt, az integrációsak valódi PostgreSQL-lel
uv run ruff check .            # lint
uv run ruff format --check .   # formázás ellenőrzése
```
- Gyors futás adatbázis nélkül: `uv run pytest -m "not integration"`. Adatbázis nélkül a sima `uv run pytest` egyértelmű üzenettel leáll.
- A tesztek a külön `koltes_test` adatbázist használják (minden futáskor üres sémára migrálva), a fejlesztői `koltes` adatai megmaradnak.
- Migráció kézzel: `uv run --env-file .env alembic upgrade head`.
- Az adatbázis leállítása: `docker compose stop db`; törlése az adatokkal együtt: `docker compose down -v`.

## Futtatás helyben
Az API és a worker külön folyamat; mindkettő a `.env` szerinti adatbázist használja (előtte: `docker compose up -d --wait db`).
```bash
uv run --env-file .env alembic upgrade head                 # séma
uv run --env-file .env python -m koltes.api                 # API: http://localhost:8000/ (JSON-napló)
uv run --env-file .env python -m koltes.worker              # worker (másik terminálban; Ctrl+C: leáll)
```
- Fejlesztéshez újratöltéssel: `uv run --env-file .env uvicorn koltes.api:app --reload` (a uvicorn saját, nem JSON naplójával).
- Metrikák: `curl localhost:8000/metrics` (API) és `curl localhost:9100/metrics` (worker). A naplósorok JSON-ok; a mezők és a metrikák leírása: `docs/decisions/0011`.
**Böngészőben:** http://localhost:8000/. A felület tudása:
- CSV kiválasztása és feltöltése;
- az állapot automatikus követése;
- `done` esetén a riport táblázatban: havi bevétel, kiadás, nettó, és kategóriánként a nettó;
- `failed` esetén a hibák soronként;
- a duplikáció jelzése.

Egyetlen statikus fájl ([src/koltes/static/index.html](src/koltes/static/index.html)), CSP-fejléccel, külső erőforrás nélkül ([0015](docs/decisions/0015-webes-felulet.md)).

Kipróbálás a repó mintafájljaival, parancssorból:
```bash
curl -F file=@examples/minta.csv localhost:8000/api/uploads # 202 {"id": "...", "status": "queued"}
curl -F file=@examples/hibas.csv localhost:8000/api/uploads # 202; a worker után failed
curl localhost:8000/api/uploads/<id>                        # állapot és soronkénti hibák
curl localhost:8000/api/uploads/<id>/report                 # havi összesítő (csak done állapotban)
curl localhost:8000/health/ready                            # 200, ha az adatbázis elérhető, különben 503
```
- **Mintafájlok** ([examples/](examples/)), fiktív adat:
  - [`minta.csv`](examples/minta.csv): 26 érvényes sor, 2026 november és december, mind a 7 szabálykategória és az `egyéb`. Eredménye `done`, a riport két hónapot és 8 kategóriát mutat (2026-11: bevétel 465000.00, kiadás 290955.50).
  - [`hibas.csv`](examples/hibas.csv): 1 helyes és 7 hibás sor. Eredménye `failed`, a 3–9. sorhoz egy-egy hibaüzenettel: nem létező nap, üres leírás, tizedesvessző, 0 összeg, 3 tizedesjegy, rossz dátumforma, szöveges összeg. A riportja `409`.
- **A kategorizálás részszöveg alapján működik** ([rules/categories.toml](rules/categories.toml)), ezért például az „előfizetés” leírás a „fizetés” kulcsszó miatt `jövedelem` lenne. A minta ezért „Internet havidíj”-at használ.
- Azonos tartalmú fájl újrafeltöltése: `200` a meglévő azonosítóval (technikai hiba után `202`, újra a sorban).
- 1 MiB feletti fájl: `413`; hiányzó fájl: `400`.

Docker image-ként (ugyanaz az image az API-hoz és a workerhez):
```bash
docker build -t koltes:dev .
docker run --rm --network host --env-file .env koltes:dev                          # API
docker run --rm --network host --env-file .env koltes:dev python -m koltes.worker  # worker
```

## Futtatás Compose-zal és E2E teszt
A teljes stack (adatbázis, migráció, API, worker) a helyben épített image-ből; a `.env` kell hozzá (lásd fent).
```bash
docker compose build                  # az image (koltes:dev) előre, az indítási sorrendtől függetlenül
docker compose up -d --wait           # akkor tér vissza, amikor az API ready; API: http://localhost:8000/
uv run pytest e2e                     # a három felhasználói folyamat végponttól végpontig
docker compose stop api worker        # leállítás (a db marad); adatokkal együtt törölni: docker compose down -v
```
- Az E2E egy futó példány ellen megy HTTP-n: más cím `E2E_BASE_URL`-lel (pl. Kubernetesben port-forward után
  `E2E_BASE_URL=http://localhost:8080 uv run pytest e2e`), a job-várakozás felső korlátja `E2E_TIMEOUT` (alap 30 mp).
- Minden futás egyedi tartalmat tölt fel, így ismételten is futtatható ugyanazon az adatbázison.
- Ha a példány 60 mp alatt nem ready, a futás egyértelmű üzenettel leáll; ha a worker nem fut, a tesztek
  „Fut a worker?” üzenettel buknak.
- A sima `uv run pytest` az `e2e/` mappát nem futtatja.

## CI és image
- Workflow: [.github/workflows/ci.yml](.github/workflows/ci.yml). Minden pushra és PR-re teszt, lint, E2E (Compose-stack), majd image build, Trivy-vizsgálat (kritikus, javítható hibánál a CI elbukik) és SBOM. Main-en ezután push a GHCR-be és dev-telepítés.
- SBOM (SPDX JSON): minden futás `sbom-<SHA>` artifactja. Letöltés: `gh run download <futás-azonosító> -n sbom-<SHA>`.
- Titokkeresés: a [.github/workflows/secrets.yml](.github/workflows/secrets.yml) (gitleaks) minden pushnál és PR-nél.
- Helyben ugyanígy (az image neve tetszőleges):
  ```bash
  docker build -t koltes:dev .
  .tools/bin/trivy image --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 koltes:dev
  .tools/bin/syft docker:koltes:dev -o spdx-json=sbom.spdx.json
  ```
- Image: `ghcr.io/bencebenko21/koltes-elemzo:sha-<teljes commit SHA>` (publikus, bejelentkezés nélkül lehúzható).

## Munkafolyamat (GitOps)
- Main-re pusholáskor a CI tesztel, image-et épít, majd **saját commitot pushol a main-re** („deploy(dev): sha-…”), ami a dev overlay image tag-jét frissíti. Az Argo CD ezt kb. 3 percen belül telepíti a `dev` namespace-be.
- Ezért helyben **push előtt mindig `git pull --rebase`**, különben a push elutasítva (non-fast-forward).
- Melyik commit fut a devben: `curl localhost:8000/health/live` → `{"status":"ok","commit":"<SHA>"}`.
- Részletek: [docs/decisions/0005-gitops-argocd.md](docs/decisions/0005-gitops-argocd.md).

## Kiadás a prodba (`v*` tag)
A prodba csak olyan main-commit adható ki, amire a CI már épített image-et (`sha-<SHA>` a GHCR-en). A tag nem épít újra: a teszt után ugyanaz a digest kap `vX.Y.Z` címkét, és a CI a `deploy/overlays/prod` `newTag`-jét `vX.Y.Z`-re állítja (`deploy(prod): vX.Y.Z` commit). Részletek: [docs/decisions/0010-prod-kiadas-rollback.md](docs/decisions/0010-prod-kiadas-rollback.md).
```bash
git fetch origin
git log --oneline -5 origin/main          # a legutóbbi "deploy(dev): sha-xxxxxxx" commit
git tag -a v0.1.0 -m v0.1.0 <xxxxxxx>     # a bot-commit által megnevezett commitra, nem a main HEAD-re
git push origin v0.1.0
```
- Ha a tag rossz commitra került, a `release` job elbukik, és a hibaüzenet megadja a javító parancsokat.
- Kiadott verzió nem írható felül: egy már létező `vX.Y.Z` a GHCR-en hibát ad.

### Rollback (`git revert`)
A rossz kiadás `deploy(prod): vX.Y.Z` bot-commitját kell visszavonni; a prod overlay az előző verzióra áll, CI nem fut, az Argo CD kb. 3 percen belül visszaszinkronizál. A séma nem áll vissza (SPEC 9.6).
```bash
git fetch origin
git log --oneline -10 origin/main                 # a visszavonandó "deploy(prod): vX.Y.Z" commit
git switch --detach origin/main
git revert --no-edit <deploy(prod) commit>
git push origin HEAD:main
curl localhost:8001/health/live                   # port-forward után: a commit mező az előző verzióé
```
- Rollback után a következő kiadás új verziószámot kap (pl. `v0.2.1`), a visszavont `vX.Y.Z` nem tagelhető újra.
- Kipróbálva: [docs/evidence/m4-release-rollback.md](docs/evidence/m4-release-rollback.md) (push után 3 perc 13 mp alatt).


## Helyi Kubernetes (kind + Argo CD)
Kell hozzá: Docker. A `kind` és a `kubectl` rögzített verzióját a script tölti le a `.tools/bin` alá (sudo nélkül).
```bash
scripts/bootstrap.sh            # fürt + Argo CD + dev és prod (namespace, DB-Secret, Application) + monitoring; többször is futtatható
export PATH="$PWD/.tools/bin:$PATH"
# az Argo CD első szinkronja a bootstrap után kb. 3 perc (mért: 2 perc 56 mp); addig Progressing
kubectl --context kind-koltes -n argocd get applications             # koltes-dev, koltes-prod, koltes-monitoring: Synced / Healthy
kubectl --context kind-koltes -n dev get pods                         # db-0, api, worker: Running
kubectl --context kind-koltes -n dev port-forward svc/api 8000:80    # másik terminálban:
curl localhost:8000/health/live
E2E_BASE_URL=http://localhost:8000 uv run pytest e2e                  # a három folyamat a dev ellen
```
- A `dev` és a `prod` namespace-ben külön-külön: PostgreSQL (`db` StatefulSet, 1 Gi PVC), `api` (init containerben `alembic upgrade head`) és `worker`. Részletek: [docs/decisions/0008-kubernetes-postgres.md](docs/decisions/0008-kubernetes-postgres.md).
- A prod ugyanígy érhető el: `kubectl --context kind-koltes -n prod port-forward svc/api 8001:80`. Saját adatbázisa és saját jelszava van ([docs/decisions/0010-prod-kiadas-rollback.md](docs/decisions/0010-prod-kiadas-rollback.md)).
- Az adatbázis jelszavát a `scripts/db-secret.sh <namespace>` generálja a `koltes-db` Secretbe (a bootstrap hívja). Gitben nincs, és a script sehova nem írja ki. Meglévő Secretet nem ír felül.
- Verziók és checksumok: [scripts/versions.env](scripts/versions.env).
- Az Argo CD a GitHubról olvassa a `deploy/overlays/dev`-et és a `deploy/overlays/prod`-ot (kb. 3 percenként), ezért csak a pusholt változás jelenik meg.
- Argo CD felület: `kubectl --context kind-koltes -n argocd port-forward svc/argocd-server 8080:443`, majd `https://localhost:8080`, felhasználó `admin`. A kezdeti jelszó lekérdezése (a jelszót ne írd fájlba):
  ```bash
  kubectl --context kind-koltes -n argocd get secret argocd-initial-admin-secret \
    -o jsonpath='{.data.password}' | base64 -d; echo
  ```
- A fürt törlése: `.tools/bin/kind delete cluster --name koltes`.

## Használat a fürtben (port-forward)
Ingress nincs (SPEC 9.7): minden szolgáltatás `kubectl port-forward`-dal érhető el, egy-egy külön terminálban. A parancsok a `kubectl --context kind-koltes` előtaggal futnak (`export PATH="$PWD/.tools/bin:$PATH"` után).

| Szolgáltatás | Parancs (`kubectl --context kind-koltes …`) | Helyi cím |
|---|---|---|
| dev API | `-n dev port-forward svc/api 8000:80` | http://localhost:8000 |
| prod API | `-n prod port-forward svc/api 8001:80` | http://localhost:8001 |
| dev worker-metrikák | `-n dev port-forward svc/worker-metrics 9100:9100` | http://localhost:9100/metrics |
| Prometheus | `-n monitoring port-forward svc/prometheus 9090:9090` | http://localhost:9090 (célok: `/targets`) |
| Grafana | `-n monitoring port-forward svc/grafana 3000:3000` | http://localhost:3000, felhasználó: `admin` |
| Argo CD | `-n argocd port-forward svc/argocd-server 8080:443` | https://localhost:8080, felhasználó: `admin` |

A port-forward után a webes felület böngészőben is elérhető: http://localhost:8000/ (dev), http://localhost:8001/ (prod).

Minta-feltöltés a dev ellen (a dev API port-forwardja mellett), saját kérés-azonosítóval:
```bash
curl -s -H 'X-Request-ID: readme-minta-1' -F file=@examples/minta.csv localhost:8000/api/uploads
# {"id":"<id>","status":"queued"}   (azonos tartalom újrafeltöltése: 200 a meglévő azonosítóval)
curl -s -F file=@examples/hibas.csv localhost:8000/api/uploads   # a hibaág: failed, soronkénti hibákkal (lásd: Futtatás helyben)
curl -s localhost:8000/api/uploads/<id>          # status: done (vagy failed, soronkénti hibákkal)
curl -s localhost:8000/api/uploads/<id>/report   # havi összesítő, csak done állapotban
```
A kérés a naplóban a `request_id`-vel, a feldolgozás a `job_id`-vel követhető (a naplósorok JSON-ok; `jq` nem kell):
```bash
kubectl --context kind-koltes -n dev logs deploy/api -c api | python3 -c 'import json,sys; [print(l,end="") for l in sys.stdin if json.loads(l).get("request_id")=="readme-minta-1"]'
kubectl --context kind-koltes -n dev logs deploy/worker | python3 -c 'import json,sys; [print(l,end="") for l in sys.stdin if json.loads(l).get("job_id")=="<id>"]'
```

## Megfigyelhetőség (Prometheus, Grafana)
A `monitoring` namespace-ben egy Prometheus és egy Grafana figyeli a devet és a prodot (`koltes-monitoring` Application; [0011](docs/decisions/0011-metrikak-es-json-naplo.md), [0012](docs/decisions/0012-prometheus-monitoring.md)). Elérés: a fenti táblázat.
- **Metrikák:** az API a `/metrics`-en (kérésszám `method`, sablonos `route` és `status` szerint; késleltetés-hisztogram), a worker a 9100-as porton (feldolgozott, hibás, újrapróbált jobok; feldolgozási idő; a feltöltéstől a végállapotig eltelt idő; sorhossz). Részletek: [0011](docs/decisions/0011-metrikak-es-json-naplo.md).
- **Naplók:** JSON-sorok (`ts`, `level`, `logger`, `msg`, `request_id`, `job_id`). CSV-tartalom, kivételszöveg és jelszó nem kerül bele.
- **Grafana:** a „Költéselemző” dashboard (`$env`: dev vagy prod) és a Prometheus datasource Gitből provisionálva ([deploy/monitoring/dashboards/koltes.json](deploy/monitoring/dashboards/koltes.json)); a felületen nem menthető módosítás, a dashboard a fájl szerkesztésével változik. Anonim hozzáférés és regisztráció nincs.
- **Grafana-jelszó:** a `scripts/grafana-secret.sh` generálja a `grafana-admin` Secretbe (a bootstrap hívja); Gitben nincs, a script nem írja ki. Lekérdezés a saját terminálodba (ne írd fájlba):
  ```bash
  kubectl --context kind-koltes -n monitoring get secret grafana-admin \
    -o jsonpath='{.data.password}' | base64 -d; echo
  ```
- **SLO-k:** (a) az API-kérések 99%-a nem 5xx; (b) a jobok 95%-a 30 mp-en belül `done`. A dashboard „SLO” sora mutatja az SLI-t a kiválasztott időablakra, a célt és a hibakeret-felhasználást. Definíciók és mérési módszer: [0013](docs/decisions/0013-slo-sli-meres.md). Mérés a deven (2026-12-11, 35 perc, 2100 feltöltés): (a) 1,0 és (b) 1,0, hibakeret-felhasználás 0% ([docs/evidence/m5-observability.md](docs/evidence/m5-observability.md), 3. rész; dashboard-kép: [m5-dashboard.png](docs/evidence/m5-dashboard.png)).
- **Ellenőrzés:** `scripts/check-monitoring.sh` (Prometheus-konfiguráció, SLO-szabályok tesztjei, dashboard-lekérdezések; Docker kell, a CI is futtatja).
- **Terhelésteszt** a deven (alapból 35 perc, 1 feltöltés/mp; a végén az SLI-ket erre az ablakra a Prometheusból kérdezi le, a nyers választ elmenti): `scripts/loadtest.sh [kimeneti-könyvtár] [--duration MP] [--rate N]`.
- **A prod célok** a `v0.3.0` óta (2026-12-11T22:17:30Z) `up` állapotban vannak; a dashboard `env=prod` mellett is valós adatot mutat ([docs/evidence/m5-observability.md](docs/evidence/m5-observability.md), 5. rész).

## Helyreállítás
Kipróbálva a deven, a prodon csak a nem romboló mentés-ellenőrzés: [docs/evidence/m6-recovery.md](docs/evidence/m6-recovery.md); döntések: [0014](docs/decisions/0014-helyreallitas.md).

### Mikor melyiket
| Helyzet | Jele | Teendő |
|---|---|---|
| **A worker összeomlott** (OOM, kill, node-hiba) | `restartCount` nő; a job `processing` marad | Semmi: a konténer újraindul, a beragadt jobot 60 mp után visszasorolja, és befejezi. A 3. sikertelen próbálkozás után `failed` (SPEC 9.4). |
| **A worker nem fut** (pl. 0 replika) | a sor nő, a `worker` target `down` | A Deployment visszaállítása a Git szerint. Az Argo `selfHeal` ezt elvben magától megteszi; ezt külön nem próbáltuk ki. |
| **Adatvesztés** (operátori hiba, sérült adat) | hiányzó feltöltések, 404 | Visszatöltés a legutóbbi mentésből (lent). Ami a mentés után jött, elveszik. |
| **Hibás verzió** (nem indul) | új pod `ImagePullBackOff`/`CrashLoopBackOff`, Argo `Progressing`/`Degraded` | `git revert` a main-en; a régi pod közben szolgál. |
| **Hibás verzió** (elindul, de rossz) | 5xx, SLI-romlás a dashboardon | `git revert`, mint fent; itt a rolling csere nem véd. |

- **Worker-összeomlás és a (b) SLO:** a 60 mp-es visszasorolás miatt egy összeomlás feldolgozás közben legalább egy jobot a 30 mp-es határ fölé visz. Kis forgalomnál ez egyedül is a cél alá viheti az ablakot (0014).

### Mentés és visszaállítás
```bash
scripts/db-backup.sh dev                                   # backups/dev-<UTC>.dump (600, nincs a Gitben)
scripts/db-restore.sh dev backups/<fájl>.dump --verify-only  # nem romboló: ideiglenes DB-be, összeveti az élővel
scripts/db-stats.sh dev                                    # táblánként sorszám és ellenőrzőösszeg
```
**A romboló visszatöltés lépései:**
1. Az Argo szüneteltetése, mert különben a `selfHeal` visszaindítaná az írókat:
   ```bash
   kubectl --context kind-koltes -n argocd patch application koltes-dev --type json \
     -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'
   ```
2. Az írók leállítása:
   ```bash
   kubectl --context kind-koltes -n dev scale deploy/api deploy/worker --replicas=0
   ```
3. A visszatöltés. Kiírja a kontextust és a namespace-t, és megerősítésként a namespace nevét kéri:
   ```bash
   scripts/db-restore.sh dev backups/<fájl>.dump
   ```
4. A `db-stats.sh` kimenete egyezzen a `--verify-only` mentéskori értékeivel.
5. Az írók visszaállítása:
   ```bash
   kubectl --context kind-koltes -n dev scale deploy/api deploy/worker --replicas=1
   ```
6. Az Argo visszaállítása a Gitből:
   ```bash
   kubectl --context kind-koltes apply -f deploy/argocd/app-dev.yaml
   ```
   Ellenőrizd, hogy a `syncPolicy`-ben visszajött az `automated` (`prune`, `selfHeal`), és az Application `Synced Healthy`.

**Védelmek:**
- A visszatöltés nem indul, ha fut api vagy worker.
- A prod romboló visszatöltéséhez külön `--allow-prod` kapcsoló kell, enélkül a script elutasítja.
- A `--verify-only` a prodon is biztonságos.
- **Mennyi adat veszhet el (RPO):** ami a legutóbbi mentés óta jött. Ütemezett mentés nincs, ezért kockázatos változtatás előtt ments kézzel.

### Hibás verzió
- A dev a main-re léptetett commit image-ét futtatja. A visszavonás a hibás commit `git revert`-je; a prodnál a `deploy(prod)` bot-commité (lásd fent, „Rollback”).
- Ha a revert csak egy `deploy/overlays/*/kustomization.yaml`-t érint, nem indul CI, és az Argo kb. 3 percen belül szinkronizál. Mérve: a push után kb. 30 mp.
- Az api és a worker `RollingUpdate`-tel frissül (1 replikánál `maxUnavailable` 0). Egy el nem induló verzió alatt a régi pod tovább szolgál.

### Amit nem próbáltunk ki
- **A prod romboló visszatöltése** (csak `--verify-only`); és a mentésből visszaállítás egy elveszett PVC vagy fürt után, új adatbázisba.
- **Más sémaverziójú mentés visszatöltése:** a séma visszafelé nem migrál (SPEC 9.6).
- **A `selfHeal` működés közben,** az Argo visszaállítása után (csak a beállítást ellenőriztük).
- **Hibás verzió, amely elindul, de 5xx-et ad,** és a `CrashLoopBackOff`; az Argo `Degraded` állapota (a revert a 600 mp-es határ előtt kiért).
- **A 3. sikertelen próbálkozás utáni `failed`** a fürtben (csak a tesztek fedik: `tests/test_jobs.py`, `tests/test_worker.py`).
- **Riasztás:** nincs. Az SLO-romlás csak a dashboardon látszik.

## Ismert korlátok
- **Monitoring-vakfolt a worker kiesésekor:**
  - A sorhossz (`koltes_jobs_queued`) és a job-metrikák forrása maga a worker. Ha a worker nem fut, a sorhosszról nincs adat, pont akkor, amikor a sor nő.
  - Az újrainduló pod számlálói 0-ról indulnak. A `rate`-alapú panelek (job-időtartam p95, jobok percenként) ezért nem mutatják azokat a késő jobokat, amelyeket az új pod az első scrape előtt lezárt.
  - A kiesést a `up{job="worker"}` sorozat és a (b) SLI mutatja.
  - Bizonyíték: [M6](docs/evidence/m6-recovery.md) 2. rész, „Grafana-képernyőkép”.
  - Javítási lehetőség (nincs megvalósítva): a sorhossz az API-ból vagy egy DB-exporterből, és riasztás a `up == 0`-ra.
- **Riasztás nincs:** az SLO-t a dashboard és a recording rule-ok mutatják, értesítés nem megy.
- **Egy replika:** az API-ból és a workerből is 1 fut. Több worker egyidejű futását (`SKIP LOCKED`) csak integrációs teszt igazolja.
- **A `deploy/base` változása tag nélkül is a prodba megy:** csak manifest, kód nem ([0012](docs/decisions/0012-prometheus-monitoring.md)).
- **Hálózati elkülönítés:** NetworkPolicy nincs. A `dev` és a `prod` a namespace-szel, a saját adatbázissal és a saját Secrettel különül el.
- **Mentés:** csak kézi (`scripts/db-backup.sh`), ütemezett mentés nincs. A romboló visszatöltést csak a deven próbáltuk ki.
- **GitOps:** az Argo CD kb. 3 percenként kérdezi le a Gitet, webhook nincs.
- **Gépenként egy példány:** a kind fürt neve (`CLUSTER_NAME=koltes`, `scripts/versions.env`) és a Compose-projekt neve (`name: koltes`, `compose.yaml`) rögzített.
  - Egy második klón ugyanazt a fürtöt és a `koltes_pgdata` volume-ot használja.
  - A második klón saját `.env`-jelszava ütközik a régi volume-mal. Ilyenkor `docker compose down -v` kell, ami csak a helyi tesztadatot törli.
  - A friss klónos próba ezt találta ([M7 bizonyíték](docs/evidence/m7-fresh-clone.md)).

## Hibaelhárítás
- **A `git push` elutasítva (`rejected … non-fast-forward` / `fetch first`):** közben a CI visszacommitolt a main-re. Javítás: `git pull --rebase`, majd újra `git push`.
- **A push elutasítva a workflow-fájl miatt** (`refusing to allow an OAuth App to create or update workflow ... without workflow scope`): a `gh` tokenjéből hiányzik a `workflow` jogosultság. Javítás: `gh auth refresh -s workflow`, majd újra `git push`.
- **A dev vagy a prod podjai `CreateContainerConfigError` állapotban vannak:** hiányzik a `koltes-db` Secret. Javítás: `scripts/bootstrap.sh` (vagy `scripts/db-secret.sh <namespace>`); a podok utána maguktól elindulnak.
- **Az `api` pod `Init:CrashLoopBackOff`/`Init:Error` állapotban:** a migráció nem éri el az adatbázist. Induláskor ez rövid ideig normális, amíg a `db-0` elindul; ha tartós: `kubectl -n dev logs deploy/api -c migrate`.
- **A `docker pull` jogosultsági hibát ad a GHCR-ről:** a csomag privát. GitHub → Packages → koltes-elemzo → Package settings → Change visibility → Public.

## Biztonság és titkok
- Titkok: Gitben nincs valódi titok. Helyben a `.env` (gitignore-olt), Kubernetesben a `scripts/db-secret.sh` által generált `koltes-db` Secret.
- Titokkeresés a teljes Git-történetre (a CI `secrets` workflow-ja minden pushnál és PR-nél futtatja):
  ```bash
  .tools/bin/gitleaks git --redact --verbose .
  ```
- Az eszközök verziója és checksumja: [scripts/versions.env](scripts/versions.env); döntés: [docs/decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md](docs/decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md).

## Leadandók és pontozás
A feladatkiírás leadandói (a SPEC 8. fejezete és a rövid AI-használati dokumentum). ✅ = kész és bizonyított.

| Leadandó | Állapot | Hol |
|---|---|---|
| forrás és telepítési konfiguráció | ✅ | `src/`, `migrations/`, `rules/`, `Dockerfile`, `compose.yaml`, `deploy/`, `scripts/`, `.github/workflows/` |
| README: működés és reprodukció | ✅ | ez a fájl; a próba friss klónból: [M7 bizonyíték](docs/evidence/m7-fresh-clone.md) |
| architektúra- és döntési dokumentáció | ✅ | [docs/architecture.md](docs/architecture.md), [docs/decisions/](docs/decisions/) (0001–0014) |
| az automata ellenőrzések bizonyítéka | ✅ | lásd a pontozási táblát (3., 4. sor) |
| megfigyelhetőségi eredmények (képernyőképek, SLO-mérés) | ✅ | [M5](docs/evidence/m5-observability.md) 3. és 5. rész, [képernyőkép](docs/evidence/m5-dashboard.png), [m5-loadtest/](docs/evidence/m5-loadtest/), [M6](docs/evidence/m6-recovery.md) 2. rész ([képernyőkép a worker kiesése alatt](docs/evidence/m6-dashboard-worker-kieses.png)) |
| kipróbált helyreállítási eljárás | ✅ | [M6](docs/evidence/m6-recovery.md), [Helyreállítás](#helyreállítás), [M4](docs/evidence/m4-release-rollback.md) 4. rész |
| AI-napló | ✅ | [docs/ai-log.md](docs/ai-log.md) |
| rövid AI-használati dokumentum | ✅ | [docs/ai-hasznalat.md](docs/ai-hasznalat.md) |

**Kötelező feltételek**
| Feltétel | Állapot | Bizonyíték |
|---|---|---|
| tiszta környezetből reprodukálható | ✅ | [M7 bizonyíték](docs/evidence/m7-fresh-clone.md): üres könyvtárba klónozva, törölt fürttel és Compose-volume-mal, a README szerint 6 perc 55 mp alatt minden fut (165 teszt, E2E Compose-ban, a deven és a prodon, 5/5 target `up`). Öt eltérés javítva, és új klónból újrafuttatva. |
| nincs valódi titok | ✅ | `gitleaks git` a teljes történetre: „no leaks found” (`secrets` workflow minden pushnál); [M3](docs/evidence/m3-security.md) 5. rész, [0009](docs/decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md) |
| legalább egy felhasználói folyamat automata ellenőrzéssel | ✅ | [e2e/test_flows.py](e2e/test_flows.py): feltöltés és feldolgozás, riport, hibás fájl és javítás; a CI `e2e` jobja minden pushnál ([M2](docs/evidence/m2-kubernetes.md) 2. rész), a fürt ellen kiadás után ([M4](docs/evidence/m4-release-rollback.md), [M5](docs/evidence/m5-observability.md) 5. rész) |

### Pontozási szempontok és bizonyítékok (60 pont)
| Szempont (pont) | Bizonyíték | Gyenge pont |
|---|---|---|
| 1. skálázott, értelmes rendszer és architektúra (5) | API és worker külön, PostgreSQL-alapú job-sor `SKIP LOCKED`-dal (`tests/test_jobs.py`: `test_claim_skips_locked_rows`, `test_claim_single_job_only_once`), duplikáció-szűrés hash alapján; [architecture.md](docs/architecture.md), [0006](docs/decisions/0006-postgres-sqlalchemy-alembic.md), [0007](docs/decisions/0007-api-worker-compose.md); webes felület a kézi teszthez a `/`-en ([0015](docs/decisions/0015-webes-felulet.md)) | mindenből 1 replika fut, több worker egyidejű futása csak integrációs teszttel igazolt, a fürtben nem |
| 2. reprodukálható helyi környezet és tiszta repó (5) | [Előfeltételek](#előfeltételek), [Telepítés](#telepítés-és-ellenőrzés), `scripts/check-tools.sh`, `scripts/versions.env` (rögzített verziók, checksum), `.env.example`, `.gitignore`; [M7 bizonyíték](docs/evidence/m7-fresh-clone.md) (friss klón) | a próba nem teljesen „új gépen” futott: a Docker build-cache és az uv-cache helyben megvolt; gépenként egy példány ([Ismert korlátok](#ismert-korlátok)) |
| 3. automata tesztek és CI (9) | 170 teszt (unit és integrációs, valódi PostgreSQL) és 4 E2E-teszt (3 folyamat és a webes felület); `ci` → `test` (pytest, ruff, promtool), `e2e`; [M2](docs/evidence/m2-kubernetes.md) 1–2. rész, [M3](docs/evidence/m3-security.md) 1. rész | a promtool-ellenőrzésnek (`scripts/check-monitoring.sh`) nincs külön bizonyítékfájlja, csak az [ai-log](docs/ai-log.md) M5/b–d1 bejegyzései |
| 4. artifact-kezelés, biztonsági vizsgálat, SBOM, titokkezelés (7) | GHCR image `sha-<SHA>` és `vX.Y.Z` taggel (azonos digest); `ci` → `image`: Trivy (kritikus, javítható hibánál bukik), Syft SBOM artifact; `external-images`; `secrets` (gitleaks); checksummal ellenőrzött eszközök; generált Kubernetes Secretek; [M3](docs/evidence/m3-security.md), [minta-SBOM](docs/evidence/m3-sbom.spdx.json), [0009](docs/decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md) | a Trivy bukását helyben mutattuk meg (régi alap-image, exit 1, [M3](docs/evidence/m3-security.md) 4. rész), CI-futásban nem |
| 5. deklaratív telepítés, izolált környezetek, verziózás, rollback (9) | Kustomize base és `dev`/`prod` overlay, külön namespace, saját PostgreSQL és Secret; prod csak `v*` taggel; rollback `git revert`-tel a prodon és a deven; [M2](docs/evidence/m2-kubernetes.md), [M4](docs/evidence/m4-release-rollback.md) 1–4. rész, [M6](docs/evidence/m6-recovery.md) 4. rész, [0008](docs/decisions/0008-kubernetes-postgres.md), [0010](docs/decisions/0010-prod-kiadas-rollback.md); a `v0.4.0` kiadás ([web-felulet](docs/evidence/web-felulet.md)) | a `deploy/base` változása tag nélkül is a prodba megy (csak manifest, kód nem; [0012](docs/decisions/0012-prometheus-monitoring.md)); NetworkPolicy nincs, a környezetek a namespace-szel, a saját adatbázissal és a saját Secrettel különülnek el |
| 6. CD/GitOps (5) | Argo CD, automatikus szinkron `prune`+`selfHeal`; main → CI → bot-commit → dev; tag → `release` → prod; [M1](docs/evidence/m1-gitops.md), [M4](docs/evidence/m4-release-rollback.md), [0005](docs/decisions/0005-gitops-argocd.md) | az Argo kb. 3 percenként kérdezi le a Gitet (webhook nincs); a `selfHeal` magától nem volt kipróbálva |
| 7. IaC és konfigurációs döntések (5) | `scripts/bootstrap.sh` (kind, Argo CD, namespace-ek, Secretek, Applicationök; idempotens újrafuttatás az [ai-log](docs/ai-log.md) M5/b léptetés utáni bejegyzésében), `scripts/versions.env`; [0004](docs/decisions/0004-kind-bootstrap-nem-terraform.md) (miért nem Terraform); a nulláról futás: a `bootstrap.sh` üres gépen 124,5 mp, az első Argo-szinkron 2 perc 56 mp ([M7 bizonyíték](docs/evidence/m7-fresh-clone.md)) | a fürt és a Compose-projekt neve rögzített (`koltes`) ([Ismert korlátok](#ismert-korlátok)) |
| 8. metrikák, logolás, dashboard, SLI/SLO (7) | Prometheus-metrikák, JSON-napló `request_id`/`job_id`-vel, Grafana-dashboard Gitben, két SLO recording rule-lal; 35 perces terheléses mérés; [M5](docs/evidence/m5-observability.md) 3–5. rész, [m5-loadtest/](docs/evidence/m5-loadtest/), [0011](docs/decisions/0011-metrikak-es-json-naplo.md)–[0013](docs/decisions/0013-slo-sli-meres.md) | az M5-ös képernyőkép az 5xx-panel javítása előtti („No data”); monitoring-vakfolt a worker kiesésekor és riasztás nincs ([Ismert korlátok](#ismert-korlátok)) |
| 9. megbízhatóság és helyreállás bizonyítéka (4) | worker SIGKILL/SIGTERM, SLO-romlás workerkiesésnél, TRUNCATE és visszatöltés mentésből, hibás verzió és `git revert`; [M6](docs/evidence/m6-recovery.md), [0014](docs/decisions/0014-helyreallitas.md) | a romboló visszatöltés csak a deven futott (a prodon csak mentés és `--verify-only`); ütemezett mentés nincs |
| 10. az AI-támogatott munkafolyamat szakmai ellenőrzése (4) | [docs/ai-hasznalat.md](docs/ai-hasznalat.md) (munkarend, a szakmai ellenőrzés esetei, az AI hibái csoportosítva); [docs/ai-log.md](docs/ai-log.md): minden szeletnél kérés, eredmény, hibák, ellenőrzés; [CLAUDE.md](CLAUDE.md) munkaszabályai | a felhasználói megjegyzés-szakaszokból 1 kitöltött (a felhasználó tölti ki) |

## Dokumentáció
- Architektúra: [docs/architecture.md](docs/architecture.md)
- Döntések: [docs/decisions/](docs/decisions/)
- AI-használat: [docs/ai-hasznalat.md](docs/ai-hasznalat.md)
- AI-napló: [docs/ai-log.md](docs/ai-log.md)
