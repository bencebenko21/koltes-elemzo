# M2 bizonyíték: a három folyamat teszttel igazolt helyben, CI-ban és Kubernetesben

- Dátum: 2026-12-09
- Mérföldkő: M2 („Kész, ha”: mindhárom folyamat teszttel igazolt helyben és CI-ban)
- A három folyamat (SPEC 2): 1. feltöltés és feldolgozás, 2. riport, 3. hiba és helyreállítás. Mindhármat az `e2e/test_flows.py` egy-egy tesztje fedi, HTTP-n, egy megadott példány ellen.
- Környezet: helyi kind fürt (`kind-koltes`), Argo CD v3.6.4, `koltes-dev` Application.

## 1. Helyben
- Integrációs és egységtesztek valódi PostgreSQL-lel: `uv run --env-file .env pytest -q` → `144 passed`.
- E2E a Compose-stack ellen (`docker compose build && docker compose up -d --wait`, majd `uv run pytest e2e`) → `3 passed` (részletek: ai-log, M2/c2).
- E2E az ideiglenes `m2-test` namespace ellen (helyben épített image, `kind load`) → `3 passed`, a podok újraindítása után is (részletek: ai-log, M2/d1).

## 2. CI: a main-futás (`48396758118`, a `0974ff5` pusha)
```
test        success  20:21:45 → 20:22:07   144 passed; ruff: All checks passed!
e2e         success  20:21:45 → 20:22:28   uv run pytest e2e -v: 3 passed in 4.18s
image       success  20:22:31 → 20:23:02
deploy-dev  success  20:23:05 → 20:23:14
```
A bot commitjára (`3132a9f`) nem indult új futás (`gh run list --commit 3132a9f…`: 0), a hurokvédelem működik.

## 3. Kubernetes: a dev helyreállása a d1 fast-forward merge-e után

### Előzmény
A PR #2 a d) előtt merge-elődött (véletlenül, a webes felületen). Az adatbázist igénylő image Postgres nélkül került a devbe: az új `api` pod 0/1 maradt (a `/health/ready` 503), az Application `Progressing`, majd `Degraded` lett, a régi M1-es pod szolgált tovább. A `koltes-db` Secretet a `scripts/bootstrap.sh` a d1 merge-e előtt hozta létre.

### Idővonal (UTC)
| Idő | Esemény |
|---|---|
| 20:00:19 | az Argo CD telepítette az `1eb7cd3`-at (a PR #2 utáni bot commit): `Progressing`, később `Degraded` |
| 20:21:40 | a felhasználó fast-forwarddal pusholta a `0974ff5`-öt (M2/d1) a main-re; a PR #3 „merged” |
| 20:23:09 | a CI `deploy-dev` jobja pusholta a `3132a9f` „deploy(dev): sha-0974ff5” commitot |
| 20:24:32 | az Argo CD magától telepítette a `3132a9f` revíziót |

A `0974ff5` revíziót az Argo CD külön nem telepítette (a következő lekérdezéskor már a bot commitja volt a main-en), így a 0008-ban leírt átmeneti állapot most nem fordult elő.

### Állapot
```
$ kubectl -n argocd get application koltes-dev   (sync, health, revízió)
Synced Healthy 3132a9f3645ef86456a97b17147e93944b52924c

$ kubectl -n dev get pods,pvc,secret
pod/api-5c8ff4ccb-7knls       1/1     Running   0          2m52s
pod/db-0                      1/1     Running   0          2m52s
pod/worker-645fbdd795-r7dz7   1/1     Running   0          2m52s
persistentvolumeclaim/data-db-0   Bound    pvc-f1558fab-…   1Gi   RWO   standard
secret/koltes-db   Opaque   1      15m

image-ek:
api:    init ghcr.io/bencebenko21/koltes-elemzo:sha-0974ff5767e1433f0429806f408e468052205817
        ghcr.io/bencebenko21/koltes-elemzo:sha-0974ff5767e1433f0429806f408e468052205817
worker: ghcr.io/bencebenko21/koltes-elemzo:sha-0974ff5767e1433f0429806f408e468052205817
db:     postgres:18.7-trixie@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328
```
A régi ReplicaSetek (köztük a beragadt `sha-ea09b84`-es) 0 replikára álltak.

### Migráció (init container)
```
$ kubectl -n dev logs deploy/api -c migrate
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, Kezdő séma: uploads (feltöltés és job), transactions (feldolgozott tételek).
```
Az init container egyszer indult újra, amíg a `db-0` elindult (a 0008 szerint várt viselkedés).

### Végpontok és E2E (`kubectl -n dev port-forward svc/api 8000:80`)
```
$ curl localhost:8000/health/live
{"status":"ok","commit":"0974ff5767e1433f0429806f408e468052205817"}
$ curl localhost:8000/health/ready
{"status":"ok"}
$ E2E_BASE_URL=http://localhost:8000 uv run pytest e2e -v
e2e/test_flows.py::test_1_upload_and_processing PASSED
e2e/test_flows.py::test_2_report PASSED
e2e/test_flows.py::test_3_failure_and_recovery PASSED
3 passed in 4.12s
```

**Az M2 „Kész, ha” feltétele teljesült.**
