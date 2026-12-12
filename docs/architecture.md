# Architektúra

Rövid áttekintés a rendszerről. A részletek és az indoklások a [döntésekben](decisions/) vannak, ez a dokumentum csak összeköti őket. A követelmények: [SPEC.md](../SPEC.md).

## 1. Cél és határok
- **Feladat:**
  - banki kivonatszerű CSV feltöltése;
  - validálás, kategorizálás szabályfájl alapján;
  - havi és kategóriánkénti összesítő.
- Csak kitalált mintaadat.
- **A hangsúly a reprodukálható fejlesztési és üzemeltetési folyamaton van,** az alkalmazás szándékosan egyszerű.
- **Nem része:** felhasználókezelés, bejelentkezés, külső API, frontend keretrendszer, felhőszolgáltató, ingress.

## 2. Komponensek és adatfolyam
```mermaid
flowchart LR
  K[Kliens: böngésző a / oldalon,<br/>vagy curl] -->|POST /api/uploads| A[API<br/>FastAPI, uvicorn]
  K -->|GET állapot, riport| A
  A -->|feltöltés + job: queued| D[(PostgreSQL<br/>uploads, transactions)]
  W[Worker] -->|SELECT … FOR UPDATE SKIP LOCKED| D
  W -->|tételek, done / failed| D
  R[rules/categories.toml<br/>verziózott szabályfájl] --> W
  P[Prometheus] -->|/metrics| A
  P -->|:9100/metrics| W
  G[Grafana] --> P
```
- **API** (`src/koltes/api.py`): fogadja a fájlt (legfeljebb 1 MiB), kiszámolja a SHA-256 hash-t, és feltöltést hoz létre `queued` állapotban.
  - Ugyanazt a tartalmat nem veszi fel kétszer: `200` jön a meglévő azonosítóval.
  - A fájl tartalma `BYTEA`-ként az adatbázisba kerül, külön fájltároló nincs.
- **Webes felület** (`src/koltes/static/index.html`): egyetlen statikus HTML-fájl beágyazott CSS-sel és JS-sel, keretrendszer nélkül.
  - Az API csomagadatként szolgálja ki a `/`-en, CSP-fejléccel.
  - A böngészőből ugyanazokat a végpontokat hívja, mint a curl: feltöltés, állapot, riport.
  - A felhasználói szöveg csak `textContent`-tel kerül az oldalra.
  - Lásd [0015](decisions/0015-webes-felulet.md).
- **Worker** (`src/koltes/worker.py`): másodpercenként kérdezi le a sort.
  - Felvesz egy jobot, validál, kategorizál, és elmenti a tételeket.
  - Bármelyik hibás sornál az egész feltöltés `failed` lesz, soronkénti hibákkal.
- **Miért adatbázis a job-sor, és nem Redis vagy RabbitMQ:**
  - a SPEC PostgreSQL-t ír elő, és így eggyel kevesebb a szolgáltatás;
  - az `uploads` tábla egy sora egyben a job is;
  - a `SKIP LOCKED` miatt több worker is futhatna.
  - Lásd [0006](decisions/0006-postgres-sqlalchemy-alembic.md) és [0007](decisions/0007-api-worker-compose.md).
- **Egy image, két parancs:** ugyanaz a Docker image futtatja az API-t és a workert ([0002](decisions/0002-fastapi-uvicorn-docker.md)).

## 3. A job életciklusa
```mermaid
stateDiagram-v2
  [*] --> queued: új feltöltés (202)
  queued --> processing: worker felveszi
  processing --> done: minden sor helyes
  processing --> failed: validálási hiba (végleges)
  processing --> queued: 60 mp után beragadt, attempts+1
  processing --> failed: 3. sikertelen próbálkozás (technical)
  failed --> queued: azonos fájl újra, ha technical
```
- A validálási hiba végleges. A javított fájlnak más a hash-e, ezért új feltöltés lesz belőle.
- **A worker leállása:**
  - SIGTERM-re befejezi a folyamatban lévő jobot.
  - SIGKILL után a job 60 mp múlva visszakerül a sorba.
  - Mindkét esetet kipróbáltuk: [M6](evidence/m6-recovery.md), 1. rész.

## 4. Szállítási lánc (CI és GitOps)
```mermaid
flowchart LR
  PR[PR / push] --> CI[ci: test, e2e, image<br/>pytest, ruff, promtool,<br/>Trivy, Syft SBOM]
  PR --> S[secrets: gitleaks]
  CI -->|main| GH[GHCR<br/>sha-&lt;SHA&gt;]
  GH --> DD[deploy-dev: bot-commit<br/>dev overlay newTag]
  DD --> AD[Argo CD → dev]
  T[v* tag] --> REL[release: tag a main-en,<br/>image létezik, Trivy újra,<br/>vX.Y.Z = ugyanaz a digest]
  REL --> DP[deploy-prod: bot-commit<br/>prod overlay newTag]
  DP --> AP[Argo CD → prod]
```
- **A prod csak tagelt kiadást kap.** A tag nem épít újra image-et: ugyanaz a digest kap `vX.Y.Z` címkét ([0010](decisions/0010-prod-kiadas-rollback.md)).
- **Commit-hurok ellen:**
  - a bot `GITHUB_TOKEN`-nel pushol;
  - a csak overlayt módosító push `paths-ignore`-ral kimarad;
  - `concurrency` csoport fut ([0005](decisions/0005-gitops-argocd.md)).
- **Rollback:** a bot-commit `git revert`-je. A séma nem áll vissza, mert a migrációk visszafelé kompatibilisek (expand/contract, SPEC 9.6).
- **Kipróbálva:**
  - [M1](evidence/m1-gitops.md);
  - [M4](evidence/m4-release-rollback.md) (prod rollback);
  - [M6](evidence/m6-recovery.md), 4. rész (hibás image-tag és revert).

## 5. Környezetek és infrastruktúra
- **Fürt:** egy node-os kind fürt (`koltes`). Az `scripts/bootstrap.sh` hozza létre idempotensen: kind, Argo CD a rögzített manifestből, namespace-ek, Secretek, Applicationök.
- **Verziók:** az eszközök verziója és checksumja a `scripts/versions.env`-ben van.
- **Miért nem Terraform:** egy helyi fürthöz egy ellenőrzött shell-script egyszerűbb ([0004](decisions/0004-kind-bootstrap-nem-terraform.md)).

| Namespace | Tartalom | Forrás |
|---|---|---|
| `argocd` | Argo CD v3.6.4 | `bootstrap.sh` |
| `dev` | `db` StatefulSet (PostgreSQL 18, 1 Gi PVC), `api` (init container: `alembic upgrade head`), `worker` | `deploy/overlays/dev` (`sha-<SHA>`) |
| `prod` | ugyanez, saját adatbázissal és Secrettel | `deploy/overlays/prod` (`vX.Y.Z`) |
| `monitoring` | Prometheus, Grafana | `deploy/monitoring` |

- **Kustomize:** a `dev` és a `prod` ugyanarra a `deploy/base`-re épül, csak a namespace és az image tag tér el ([0008](decisions/0008-kubernetes-postgres.md), [0010](decisions/0010-prod-kiadas-rollback.md)).
- **Elérés:** `kubectl port-forward`-dal; ingress nincs.
- **Keményítés:** a podok nem rootként futnak, csak olvasható gyökér-fájlrendszerrel, minden capability nélkül. Az API-nak liveness- és readiness-próbája van (`/health/live`, `/health/ready`).

## 6. Biztonság, megfigyelhetőség, helyreállítás
- **Titkok** ([0009](decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md)):
  - a Gitben nincs valódi titok;
  - a DB- és a Grafana-jelszót script generálja közvetlenül Kubernetes Secretbe, és sehova nem írja ki;
  - helyben a `.env` ignore-olt;
  - a gitleaks minden pushnál fut, a Trivy kritikus, javítható hibánál megállítja a buildet, a Syft minden buildhez SBOM-ot készít.
- **Megfigyelhetőség** ([0011](decisions/0011-metrikak-es-json-naplo.md), [0012](decisions/0012-prometheus-monitoring.md)):
  - Prometheus-metrikák az API-ból és a workerből;
  - JSON-napló `request_id`-vel és `job_id`-vel, CSV-tartalom és jelszó nélkül;
  - a Grafana-dashboard a Gitből provisionálva.
- **SLO-k** ([0013](decisions/0013-slo-sli-meres.md)):
  - (a) az API-kérések 99%-a nem 5xx;
  - (b) a jobok 95%-a 30 mp-en belül `done`.
- **Helyreállítás** ([0014](decisions/0014-helyreallitas.md)):
  - `scripts/db-backup.sh` és `scripts/db-restore.sh`, ellenőrző visszatöltéssel és prod-védelemmel;
  - a worker-összeomlás és a hibás verzió kezelése;
  - eljárás: [README, Helyreállítás](../README.md#helyreállítás).

## 7. Ismert korlátok
- **Monitoring-vakfolt a worker kiesésekor:**
  - A sorhossz-gauge és a job-metrikák forrása maga a worker. Ha a worker nem fut, a sorhosszról nincs adat, pont akkor, amikor a sor nő.
  - Az újrainduló pod számlálói 0-ról indulnak. A `rate` ezért nem mutatja azokat a késő jobokat, amelyeket az új pod az első scrape előtt lezárt.
  - A kiesést az `up{job="worker"}` sorozat és a (b) SLI mutatja.
  - Bizonyíték: [M6](evidence/m6-recovery.md), 2. rész, „Grafana-képernyőkép”.
  - Javítási lehetőség: a sorhosszt az API vagy egy DB-exporter adja, és riasztás megy `up == 0`-ra.
- **Riasztás nincs.**
- **Egy replika:** az API-ból és a workerből is 1 fut. Több worker egyidejű futását csak integrációs teszt igazolja.
- **A `deploy/base` változása tag nélkül is a prodba megy:** csak manifest, kód nem ([0012](decisions/0012-prometheus-monitoring.md)).
- **NetworkPolicy nincs:** a környezeteket a namespace, a saját adatbázis és a saját Secret választja el.
- **Mentés:** csak kézi, ütemezett mentés nincs.
- **Az Argo CD kb. 3 percenként kérdezi le a Gitet,** webhook nincs.
- **Gépenként egy példány:** a kind fürt és a Compose-projekt neve rögzített (`koltes`). Egy második klón ugyanazt a fürtöt és teszt-volume-ot használja ([M7](evidence/m7-fresh-clone.md)).

## 8. Döntések
| # | Döntés |
|---|---|
| [0001](decisions/0001-python-es-uv.md) | Python 3.12, a függőségeket az `uv` kezeli, `uv.lock` a Gitben |
| [0002](decisions/0002-fastapi-uvicorn-docker.md) | FastAPI és uvicorn, egy folyamat; kétlépcsős, nem root image |
| [0003](decisions/0003-github-actions-ghcr.md) | GitHub Actions és GHCR, SHA-ra rögzített action-verziók |
| [0004](decisions/0004-kind-bootstrap-nem-terraform.md) | kind és idempotens bootstrap-script Terraform helyett |
| [0005](decisions/0005-gitops-argocd.md) | GitOps Argo CD-vel; az image tagjét a CI commitolja vissza |
| [0006](decisions/0006-postgres-sqlalchemy-alembic.md) | PostgreSQL 18, SQLAlchemy 2, Alembic; job-sor az adatbázisban |
| [0007](decisions/0007-api-worker-compose.md) | API, worker és méretkorlát; Compose helyben |
| [0008](decisions/0008-kubernetes-postgres.md) | PostgreSQL, Secret, migráció és worker Kubernetesben |
| [0009](decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md) | titokkezelés; gitleaks, Trivy, Syft checksummal |
| [0010](decisions/0010-prod-kiadas-rollback.md) | prod környezet, kiadás verziótaggel, rollback `git revert`-tel |
| [0011](decisions/0011-metrikak-es-json-naplo.md) | metrikák és JSON-napló |
| [0012](decisions/0012-prometheus-monitoring.md) | Prometheus és Grafana Helm nélkül; a külső image-ek vizsgálata |
| [0013](decisions/0013-slo-sli-meres.md) | SLO-k, SLI-definíciók, mérés, hibakeret |
| [0014](decisions/0014-helyreallitas.md) | helyreállítás: worker-összeomlás, mentés és visszaállítás, hibás verzió |
| [0015](decisions/0015-webes-felulet.md) | webes felület a kézi teszthez: egyetlen statikus HTML-fájl, CSP |
