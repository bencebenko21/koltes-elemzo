# SPEC: CSV költéselemző

Egyéni projektmunka, Felhő és DevOps alapok. Beadás: 2026. december 13. 23:59.

## 1. Cél
A felhasználó banki kivonatszerű CSV-t tölt fel. Egy háttér-worker validálja, szabályok alapján kategorizálja a tételeket, és havi összesítőt készít. Csak kitalált mintaadat használható.

A hangsúly a reprodukálható fejlesztési és üzemeltetési folyamaton van. Az alkalmazás maradjon a lehető legegyszerűbb.

Nem cél: felhasználókezelés, bejelentkezés, külső API, frontend keretrendszer, felhőszolgáltató.

## 2. Felhasználói folyamatok
1. **Feltöltés és feldolgozás:** CSV feltöltése, azonosító visszakapása, állapot követése (`queued`, `processing`, `done`, `failed`).
2. **Riport:** kész feltöltés havi és kategóriánkénti összesítőjének lekérése.
3. **Hiba és helyreállítás:** hibás CSV `failed` állapotba kerül soronkénti hibaüzenetekkel; a javított fájl újra feltölthető és sikeresen feldolgozódik.

## 3. Működés
- CSV: UTF-8, fejléc `date,description,amount`; dátum `YYYY-MM-DD`; negatív összeg kiadás. Méretkorlát 1 MB.
- Egyetlen hibás sor esetén az egész feltöltés `failed`.
- Kategóriák: verziózott szabályfájl (kulcsszó -> kategória), ismeretlen tétel: `egyéb`.
- Azonos tartalmú fájl (hash) nem jön létre kétszer.
- A job-sor PostgreSQL-ben van (`SELECT ... FOR UPDATE SKIP LOCKED`).
- A beragadt `processing` job időkorlát után visszakerül a sorba, legfeljebb 3 próbálkozással.

## 4. API
| Végpont | Feladat |
|---|---|
| `GET /` | egyszerű HTML oldal |
| `POST /api/uploads` | CSV feltöltés |
| `GET /api/uploads/{id}` | állapot és hibák |
| `GET /api/uploads/{id}/report` | összesítő |
| `GET /health/live`, `GET /health/ready` | próbák |
| `GET /metrics` | Prometheus metrikák |

## 5. Technológia
Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL, pytest, ruff, Docker Compose, GitHub Actions, GHCR, Trivy, Syft, gitleaks, kind, Kustomize, Argo CD, Prometheus, Grafana.

Minden fontos választáshoz rövid indoklás kerül a `docs/decisions/` alá.

## 6. Üzemeltetési követelmények
- **Tesztek:** egységtesztek (validálás, kategorizálás), integrációs tesztek valódi PostgreSQL-lel, és egy végponttól végpontig teszt a 1-3. folyamatra. Mind fut CI-ban.
- **Artifact és biztonság:** image commit SHA és verziótag szerint; Trivy vizsgálat (kritikus hibánál a CI elbukik), SBOM artifact, gitleaks.
- **Titkok:** semmi valódi titok a Gitben. Helyben `.env` (gitignore, mellette `.env.example`), Kubernetesben a bootstrap script generál Secretet.
- **Környezetek:** `dev` és `prod` namespace, Kustomize base és overlay.
- **Kiadás (GitOps):** a kívánt állapot Gitben van, Argo CD szinkronizál. Main-re merge frissíti a dev overlayt; `v*` tag a prod overlayt. Rollback: `git revert`.
- **IaC:** verziózott kind konfiguráció és egy idempotens bootstrap script, rögzített eszközverziókkal. Az indoklás (miért nem Terraform) döntési dokumentumban.
- **Megfigyelhetőség:** JSON logok job-azonosítóval; kérés-, hiba-, késleltetés- és job-metrikák az API-ból és a workerből; Gitben tárolt Grafana dashboard.
- **SLO:** (a) az API kérések 99%-a nem 5xx; (b) a jobok 95%-a 30 másodpercen belül elkészül.
- **Helyreállítás, kipróbálva és naplózva:** worker leállása feldolgozás közben; hibás verzió visszaállítása; adatbázis mentés és visszaállítás.

## 7. Sorrend
Nincs napi ütemterv. **Minden mérföldkő kötelező:** csak a minden követelményt teljesítő, működő projekt adható be. Részleges megoldás nem cél, a 2-6. fejezet egyik pontja sem hagyható el.

| ID | Tartalom | Kész, ha |
|---|---|---|
| M0 | repo, váz, eszközellenőrzés | üres teszt zöld |
| M1 | teljes lánc minimális appal (csak health végpont): Docker, CI, GHCR, kind, Argo CD | a main-re került változás magától megjelenik a dev környezetben |
| M2 | app, worker, adatbázis, tesztek, Compose | mindhárom folyamat teszttel igazolt helyben és CI-ban |
| M3 | Trivy, SBOM, gitleaks, titokkezelés | zöld pipeline, SBOM letölthető |
| M4 | prod környezet, verziótag, rollback | dev és prod fut Gitből, a visszaállítás kipróbálva |
| M5 | metrikák, logok, dashboard, SLO | a dashboard valós adatot mutat |
| M6 | helyreállítási próbák | bizonyítékok a `docs/evidence/` alatt |
| M7 | dokumentáció lezárása, próba friss klónból, beadás | a README alapján nulláról elindul, a 8. fejezet minden pontja kipipálva |

A README, a döntések, a bizonyítékok és az AI-napló minden mérföldkő végén frissül, nem a végén készül el.

## 8. Beadandók
- [ ] forráskód és telepítési konfiguráció
- [ ] README: működés és reprodukció
- [ ] `docs/architecture.md` és `docs/decisions/`
- [ ] automata ellenőrzések bizonyítékai
- [ ] megfigyelhetőségi eredmények (képernyőképek, SLO mérés)
- [ ] kipróbált helyreállítási eljárás
- [ ] `docs/ai-log.md`

## 9. Rögzített alapértékek
A 2-6. fejezetből hiányzó vagy kétértelmű részletek döntése (2026-12-07). Ütközés esetén ez a fejezet az irányadó.

### 9.1 CSV
- Elválasztó vessző, idézés a szabványos CSV szerint (RFC 4180). UTF-8, az elején álló BOM megengedett. Nem UTF-8 fájl: `failed`.
- A Python `csv` modul viselkedése szerint a nem idézőjeles mezőben álló idézőjel szó szerinti karakter (pl. `Bo"lt`), nem hiba; a záró idézőjel utáni szöveg és a le nem zárt idézőjel hiba.
- A fejléc pontosan `date,description,amount`, ebben a sorrendben. Hiányzó vagy plusz oszlop: `failed`.
- Üres fájl vagy csak fejléc: `failed` („nincs adatsor”).
- `date`: érvényes naptári nap, `YYYY-MM-DD`.
- `description`: szóközök levágása után nem üres, legfeljebb 200 karakter.
- `amount`: tizedespont, legfeljebb 2 tizedesjegy, opcionális `-` előjel (`^-?[0-9]+(\.[0-9]{1,2})?$`, csak ASCII számjegy), nem lehet 0. Egy pénznem (HUF), átváltás nincs. Tárolás: `NUMERIC(12,2)`.
- `amount` abszolút értéke legfeljebb 10 egész jegy (`9999999999.99`), mert a `NUMERIC(12,2)` többet nem tárol; efölött validálási hiba: „az összeg túl nagy (legfeljebb 10 egész jegy)”.
- Hibaüzenet: `{line, message}`, ahol a `line` a fájl fizikai sorszáma (fejléc = 1). Minden hibás sor listázódik, legfeljebb 100.
- 1 MB (1 048 576 bájt) felett, illetve hiányzó fájlnál a feltöltés azonnal elutasítva (413, 400), feltöltés nem jön létre.

### 9.2 Kategorizálás
- Szabályfájl: `rules/categories.toml` (`version` egész szám és `[[rule]] keyword, category` lista). TOML, mert a Python beépítetten olvassa.
- Egyezés: a kulcsszó kis-nagybetűtől függetlenül (`casefold`) részszövegként szerepel a leírásban. A fájlban elsőként egyező szabály nyer; nincs egyezés: `egyéb`.
- A szabályfájl verziója a feltöltéshez tárolódik és a riportban megjelenik.

### 9.3 Feltöltés és duplikáció
- `POST /api/uploads`: `multipart/form-data`, mező neve `file`. Új feltöltés: `202` és `{id, status}`.
- Duplikáció: a nyers bájtok SHA-256 hash-e egyedi, azonos tartalomból nem jön létre második feltöltés. Újrafeltöltéskor:
  - ha a meglévő feltöltés `failed` technikai hiba (kimerült próbálkozások) miatt: visszakerül `queued` állapotba, a próbálkozásszám nullázódik, a hibalista törlődik; válasz `202` a meglévő azonosítóval;
  - minden más esetben (`queued`, `processing`, `done`, vagy `failed` validálási hiba miatt): `200` a meglévő azonosítóval és állapottal, változás nélkül.
- A hiba oka tárolódik (`failure_kind`: `validation` vagy `technical`). Mindkét újrafeltöltési ágra integrációs teszt készül (M2).
- A javított fájl hash-e más, így új feltöltés lesz belőle.
- A fájl tartalma az adatbázisban tárolódik (`BYTEA`), nincs külön fájltároló.

### 9.4 Job-sor és újrapróbálás
- A validálási hiba végleges: azonnal `failed`, újrapróbálás nélkül.
- Váratlan hiba vagy beragadás: a `processing` állapotú job 60 másodperc után visszakerül `queued` állapotba, a próbálkozásszám nő. A 3. sikertelen próbálkozás után `failed` („túl sok próbálkozás”, `failure_kind = technical`).
- A worker 1 másodpercenként kérdezi le a sort.

### 9.5 Válaszok
- `GET /api/uploads/{id}`: `{id, status, attempts, rules_version, created_at, errors[]}`. Ismeretlen azonosító: `404`.
- `GET /api/uploads/{id}/report`: csak `done` állapotban; egyébként `409`, ismeretlen azonosítónál `404`. JSON: `{upload_id, rules_version, currency: "HUF", months: [{month: "YYYY-MM", income, expense, net, by_category: {kategória: összeg}}]}`. Az összegek 2 tizedesjegyű szövegek; az `expense` abszolút értékben szerepel, a `by_category` előjeles összeget ad.
- `GET /health/live`: `200`, ha a folyamat él. `GET /health/ready`: `200`, ha az adatbázis elérhető, különben `503`.

### 9.6 Adatbázis-migrációk
- Alembic, csak visszafelé kompatibilis (expand/contract) változás: egy kiadásban csak új tábla, új nullázható vagy alapértékes oszlop, új index. Törlés vagy átnevezés csak egy későbbi kiadásban, amikor az előző verzió már nem használja.
- Így az előző appverzió az újabb sémán is fut. A rollback csak az appot állítja vissza, a sémát nem; `alembic downgrade` nem része a rollbacknek.
- A migráció az API Deployment init containerében fut (`alembic upgrade head`).

### 9.7 Kubernetes és GitOps
- Egy kind fürt, `dev` és `prod` namespace, mindkettőben saját PostgreSQL (1 replika StatefulSet, PVC), API és worker Deployment. Elérés `kubectl port-forward`-dal, ingress nincs.
- Argo CD a hivatalos, rögzített verziójú manifestből (Helm nélkül), környezetenként egy Application. A repo és a GHCR image publikus, ezért nem kell hozzáférési titok.
- Image tag: main-en `sha-<commit SHA>`, `v*` tagnél a verziótag (pl. `v1.2.0`) és a SHA.
- Main-re push: teszt, build, push, majd a CI a `deploy/overlays/dev` image tag-jét frissítő commitot pushol a main-re. `v*` tag: ugyanez a `deploy/overlays/prod`-ra.
- Commit-hurok ellen:
  1. A visszacommit a beépített `GITHUB_TOKEN`-nel történik, és az ilyen push a GitHub szabálya szerint nem indít új workflow-t.
  2. A workflow `paths-ignore`-ral kihagyja a csak `deploy/overlays/*/kustomization.yaml`-t módosító pusht.
  3. `concurrency` csoport, hogy két futás ne írjon egyszerre.
  
  `[skip ci]` szándékosan nincs: egy ilyen üzenetű commitra tett `v*` tag nem indítaná el a kiadási workflow-t.
  
  A main-en nincs olyan ágvédelem, ami a CI pushát tiltaná.
- Rollback: az image-frissítő commit `git revert`-je; az Argo CD visszaszinkronizál.
- Az eszközverziók (kind, kubectl, Argo CD, Prometheus, Grafana, node image) a `scripts/versions.env`-ben vannak rögzítve.

### 9.8 Biztonság
- Trivy: kritikus sebezhetőségnél a CI elbukik; a javítás nélküli (unfixed) hibák figyelmen kívül maradnak.
- Syft: SPDX JSON SBOM workflow artifactként. gitleaks minden pushnál és PR-nél.

### 9.9 Megfigyelhetőség
- Prometheus és Grafana sima manifestből (Helm nélkül), `monitoring` namespace-ben; a dashboard ConfigMapből provisionálva.
- Az API a `/metrics`-en, a worker egy külön, 9100-as porton adja a metrikákat.
- SLO-mérés: egy terhelő script legalább 30 percig tölt fel helyes és hibás fájlokat; az SLO a Prometheus lekérdezéseivel, erre az ablakra számolva igazolt.

### 9.10 Mentés
- `scripts/db-backup.sh` és `scripts/db-restore.sh`: `pg_dump -Fc` és `pg_restore` a Postgres podban (`kubectl exec`), a mentés helyi fájlba kerül (Gitbe nem).
