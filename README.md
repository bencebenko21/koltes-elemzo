# CSV költéselemző

[![ci](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml/badge.svg)](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml)

Banki kivonatszerű CSV feltöltése, validálása, kategorizálása és havi összesítése.
Követelmények: [SPEC.md](SPEC.md). Állapot: **M6 kész**: worker-összeomlás, mentés és visszaállítás, hibás verzió visszavonása kipróbálva a deven ([M6 bizonyíték](docs/evidence/m6-recovery.md), [M5](docs/evidence/m5-observability.md), [M4](docs/evidence/m4-release-rollback.md), [M3](docs/evidence/m3-security.md), [M2](docs/evidence/m2-kubernetes.md), [M1](docs/evidence/m1-gitops.md)).

## Előfeltételek
- Linux vagy WSL2, `git`, [`uv`](https://docs.astral.sh/uv/), Docker Compose (a teszt-adatbázishoz), `openssl`
- A további mérföldkövekhez szükséges eszközök: `scripts/check-tools.sh M7`

## Telepítés és ellenőrzés
```bash
scripts/install-tools.sh       # rögzített kind, kubectl, trivy, syft, gitleaks a .tools/bin alá (checksummal)
scripts/check-tools.sh M3      # kötelező eszközök M3-ig
uv python install 3.12         # ha a Python 3.12 hiányzik
uv sync                        # virtuális környezet és függőségek (uv.lock szerint)

# helyi .env véletlen jelszóval (egyszer; a jelszó nem íródik ki, a .env nincs a Gitben)
cp .env.example .env
sed -i "s/^PGPASSWORD=.*/PGPASSWORD=$(openssl rand -hex 16)/" .env

docker compose up -d db        # PostgreSQL 18 (127.0.0.1:5432), adat a koltes_pgdata volume-ban
uv run --env-file .env pytest  # minden teszt, az integrációsak valódi PostgreSQL-lel
uv run ruff check .            # lint
uv run ruff format --check .   # formázás ellenőrzése
```
- Gyors futás adatbázis nélkül: `uv run pytest -m "not integration"`. Adatbázis nélkül a sima `uv run pytest` egyértelmű üzenettel leáll.
- A tesztek a külön `koltes_test` adatbázist használják (minden futáskor üres sémára migrálva), a fejlesztői `koltes` adatai megmaradnak.
- Migráció kézzel: `uv run --env-file .env alembic upgrade head`.
- Az adatbázis leállítása: `docker compose stop db`; törlése az adatokkal együtt: `docker compose down -v`.

## Futtatás helyben
Az API és a worker külön folyamat; mindkettő a `.env` szerinti adatbázist használja (előtte: `docker compose up -d db`).
```bash
uv run --env-file .env alembic upgrade head                 # séma
uv run --env-file .env python -m koltes.api                 # API: http://localhost:8000/ (JSON-napló)
uv run --env-file .env python -m koltes.worker              # worker (másik terminálban; Ctrl+C: leáll)
```
- Fejlesztéshez újratöltéssel: `uv run --env-file .env uvicorn koltes.api:app --reload` (a uvicorn saját, nem JSON naplójával).
- Metrikák: `curl localhost:8000/metrics` (API) és `curl localhost:9100/metrics` (worker). A naplósorok JSON-ok; a mezők és a metrikák leírása: `docs/decisions/0011`.
Kipróbálás (az oldal a `/` címen egy feltöltő űrlap is):
```bash
curl -F file=@adat.csv localhost:8000/api/uploads           # 202 {"id": "...", "status": "queued"}
curl localhost:8000/api/uploads/<id>                        # állapot és soronkénti hibák
curl localhost:8000/api/uploads/<id>/report                 # havi összesítő (csak done állapotban)
curl localhost:8000/health/ready                            # 200, ha az adatbázis elérhető, különben 503
```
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
kubectl --context kind-koltes -n argocd get applications             # koltes-dev, koltes-prod: Synced / Healthy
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

Minta-feltöltés a dev ellen (a dev API port-forwardja mellett), saját kérés-azonosítóval:
```bash
printf 'date,description,amount\n2026-12-01,Fizetés,450000\n2026-12-02,Bolt,-12345.50\n' > minta.csv
curl -s -H 'X-Request-ID: readme-minta-1' -F file=@minta.csv localhost:8000/api/uploads
# {"id":"<id>","status":"queued"}   (azonos tartalom újrafeltöltése: 200 a meglévő azonosítóval)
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

## Leadandók (SPEC 8)
| Leadandó | Állapot | Hol |
|---|---|---|
| forráskód és telepítési konfiguráció | ☐ friss klónos próba hátravan (M7) | `src/`, `migrations/`, `rules/`, `Dockerfile`, `compose.yaml`, `deploy/`, `scripts/`, `.github/workflows/` |
| README: működés és reprodukció | ☐ friss klónos próba hátravan (M7) | ez a fájl |
| `docs/architecture.md` és `docs/decisions/` | ☐ az `architecture.md` hátravan (M7); a döntések megvannak | [docs/decisions/](docs/decisions/) (0001–0014) |
| automata ellenőrzések bizonyítékai | ✅ | lásd az alábbi táblát |
| megfigyelhetőségi eredmények (képernyőképek, SLO mérés) | ✅ | [M5 bizonyíték](docs/evidence/m5-observability.md) 3. és 5. rész, [képernyőkép](docs/evidence/m5-dashboard.png), [m5-loadtest/](docs/evidence/m5-loadtest/), [M6](docs/evidence/m6-recovery.md) 2. rész, [0013](docs/decisions/0013-slo-sli-meres.md) |
| kipróbált helyreállítási eljárás | ✅ | [M6 bizonyíték](docs/evidence/m6-recovery.md), [Helyreállítás](#helyreállítás), [M4 rollback](docs/evidence/m4-release-rollback.md) 4. rész, [0014](docs/decisions/0014-helyreallitas.md) |
| `docs/ai-log.md` | ✅ | [docs/ai-log.md](docs/ai-log.md) |

### Automata ellenőrzések és bizonyítékuk
| Ellenőrzés | Hol fut | Mikor | Bizonyíték |
|---|---|---|---|
| unit- és integrációs tesztek (pytest, valódi PostgreSQL) | `ci` → `test` | minden push és PR | [M2](docs/evidence/m2-kubernetes.md) 1–2. rész, [M3](docs/evidence/m3-security.md) 1. rész |
| lint és formázás (ruff) | `ci` → `test` | minden push és PR | ugyanott |
| Prometheus-konfiguráció, SLO-szabályok, dashboard-lekérdezések (promtool) | `ci` → `test` (`scripts/check-monitoring.sh`) | minden push és PR | [0013](docs/decisions/0013-slo-sli-meres.md); csak az [ai-log](docs/ai-log.md) M5/b–d1 bejegyzéseiben (külön evidence nincs) |
| E2E a Compose-stack ellen | `ci` → `e2e` | minden push és PR | [M2](docs/evidence/m2-kubernetes.md) 2. rész, [M3](docs/evidence/m3-security.md) 1. rész |
| E2E a fürtben futó dev és prod ellen | helyben, `E2E_BASE_URL=… uv run pytest e2e` | kiadás és kísérlet után | [M1](docs/evidence/m1-gitops.md), [M4](docs/evidence/m4-release-rollback.md), [M5](docs/evidence/m5-observability.md) 5. rész, [M6](docs/evidence/m6-recovery.md) |
| Trivy: kritikus, javítható hibánál a build elbukik | `ci` → `image` | minden push és PR | [M3](docs/evidence/m3-security.md) 1. rész; a bukás: 4. rész (régi alap-image, exit 1) |
| SBOM (Syft, SPDX JSON) artifactként | `ci` → `image` | minden push és PR | [M3](docs/evidence/m3-security.md) 3. rész, [minta](docs/evidence/m3-sbom.spdx.json) |
| a külső image-ek (Postgres, Prometheus, Grafana) Trivy-vizsgálata, nem blokkoló | `ci` → `external-images` | push és PR | [M5](docs/evidence/m5-observability.md) 2. rész, [0012](docs/decisions/0012-prometheus-monitoring.md) |
| titokkeresés (gitleaks) | `secrets` | minden push és PR | [M3](docs/evidence/m3-security.md) 1. és 4. rész |
| az eszközök checksum-ellenőrzése | `scripts/install-tools.sh` | minden telepítéskor | [M3](docs/evidence/m3-security.md) 4. rész |
| kiadás: a tag a main-en van, az image létezik, Trivy-újravizsgálat | `ci` → `release` | `v*` tag | [M4](docs/evidence/m4-release-rollback.md) 2–3. rész |
| GitOps: dev-telepítés a main-ről, prod a tagről | `ci` → `deploy-dev`, `deploy-prod`, majd Argo CD | main push, `v*` tag | [M1](docs/evidence/m1-gitops.md), [M4](docs/evidence/m4-release-rollback.md) |

## Dokumentáció
- Döntések: [docs/decisions/](docs/decisions/)
- AI-napló: [docs/ai-log.md](docs/ai-log.md)
