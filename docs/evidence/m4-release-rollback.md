# M4 bizonyíték: prod környezet, kiadás verziótaggel, rollback

- Dátum: 2026-12-10
- Mérföldkő: M4 („Kész, ha”: dev és prod fut Gitből, a visszaállítás kipróbálva)
- Commitok: `ea65e32` (M4/a, prod környezet), `ed194b8` (M4/b, kiadás `v*` tagre). Fast-forwarddal kerültek a main-re.
- Döntés: [0010](../decisions/0010-prod-kiadas-rollback.md). Titok nincs ebben a fájlban: a jelszavakat csak összehasonlítottuk (`cmp -s` kilépési kód), ki nem írtuk.

## 1. A prod környezet (M4/a)
- `scripts/bootstrap.sh` kétszer, mindkettő exit 0:
  - 1. futás: `namespace/prod created`, „koltes-db Secret létrehozva (prod)”, `application.argoproj.io/koltes-prod created`; a dev minden eleme `unchanged` vagy „már létezik, változatlan”;
  - 2. futás: minden `unchanged` vagy „már létezik, változatlan”; a két Secret `uid`-ja és `resourceVersion`-je változatlan (dev `rv=12510`, prod `rv=27968`).
- A dev és a prod `koltes-db` jelszava eltér.
- A prod saját `db-0` StatefulSettel és saját `data-db-0` PVC-vel fut (`pvc-a46998da…`, a devé `pvc-f1558fab…`).
- Egy prodba feltöltött fájl azonosítójára a dev HTTP 404-et ad.

## 2. Első kiadás: `v0.1.0`
- Tag: `v0.1.0`, annotált (tag-objektum `51c417d…`), a commitja `ed194b830522615135c99bb268a90433da3c180e` (M4/b). Ezt a `57d71c2 deploy(dev): sha-ed194b8` bot-commit nevezte meg.
- `ci` tag-futás `48633936421`, zöld:
  ```
  test         success  19:55:54Z → 19:56:23Z   (kapuőr)
  e2e          skipped
  image        skipped
  deploy-dev   skipped
  release      success  19:56:26Z → 19:56:50Z
    check:   sha=ed194b830522615135c99bb268a90433da3c180e
             digest=sha256:0e8dfa5e587bd71c0829917a71ec7cce69183db87e7c3574395eb480e0ce1bd6
    install-tools.sh trivy: "ÚJ trivy archívum, checksum egyezik", Version: 0.77.0
    Trivy (újravizsgálat, --image-src remote, CRITICAL, --ignore-unfixed): debian 13.8: 0, 23 python-pkg: 0
    promote: "copying sha256:0e8dfa5e… … pushing sha256:0e8dfa5e… to …:v0.1.0"
             "OK   …:v0.1.0 = …:sha-ed194b830522615135c99bb268a90433da3c180e = sha256:0e8dfa5e587bd71c0829917a71ec7cce69183db87e7c3574395eb480e0ce1bd6"
  deploy-prod  success  19:56:53Z → 19:57:07Z   → 07ce5fb "deploy(prod): v0.1.0"
  ```
- A `secrets` futás a tagre (`48633936378`): zöld.
- GHCR: `ghcr.io/bencebenko21/koltes-elemzo:v0.1.0` egy `application/vnd.docker.distribution.manifest.v2+json` manifest, digestje `sha256:0e8dfa5e587bd71c0829917a71ec7cce69183db87e7c3574395eb480e0ce1bd6`. Ez megegyezik a main-futás (`48633096117`) által épített `sha-ed194b8…` image digestjével, vagyis újraépítés nem volt.
- Bot-commit: `07ce5fbbde40d9a4320e533b1a321030ff17a259`, szerző `github-actions[bot]`, csak a `deploy/overlays/prod/kustomization.yaml`:
  ```diff
  -    newTag: sha-9eb130fa29a2babf8ebbe8af313e939a07528311
  +    newTag: v0.1.0
  ```
  Rá 0 futás indult (`gh run list --commit 07ce5fb…`).
- Argo CD: `koltes-prod` `Synced Healthy 07ce5fb…`. Az `api` és a `worker` image-e `ghcr.io/bencebenko21/koltes-elemzo:v0.1.0`, új podokkal; a `db-0` maradt.
- Prod port-forwarddal (`svc/api 8011:80`):
  - `/health/live`: `{"status":"ok","commit":"ed194b830522615135c99bb268a90433da3c180e"}`;
  - `/health/ready`: `{"status":"ok"}`;
  - `E2E_BASE_URL=http://localhost:8011 uv run pytest e2e -q`: **3 passed**;
  - a rollback-próbához egy jelölő feltöltés: `ecda1754-d4c7-449d-be84-cb4ebc25837f`, `done`. Riport: `2026-12`, income `250000.00`, expense `4321.00`, net `245679.00`.

## 3. Második kiadás: `v0.2.0`
- Előzmény: az `e27173b` (M4/c1) a main-re került. A main `ci` futás (`48635988534`) mind a négy jobja zöld (`test`, `e2e`, `image`, `deploy-dev`); a bot-commit `e96ce75 deploy(dev): sha-e27173b`, rá 0 futás.
- Tag: `v0.2.0`, annotált (tag-objektum `154ec2f…`), a commitja `e27173ba3c6138c9437cc3eb9b66b85c167a0797`. Ezt az `e96ce75` bot-commit üzenete nevezte meg.
- `ci` tag-futás `48637011453`, zöld:
  ```
  test         success  20:11:33Z → 20:11:56Z   (kapuőr)
  e2e          skipped
  image        skipped
  deploy-dev   skipped
  release      success  20:11:59Z → 20:12:36Z
    check:   sha=e27173ba3c6138c9437cc3eb9b66b85c167a0797
             digest=sha256:af586c2a14af241ce340aa661b848afcff0013e9330e8403394f7937fd676fdf
    install-tools.sh trivy: "ÚJ trivy archívum, checksum egyezik", Version: 0.77.0
    Trivy (újravizsgálat): debian 13.8: 0, 23 python-pkg: 0
    promote: "OK   …:v0.2.0 = …:sha-e27173ba3c6138c9437cc3eb9b66b85c167a0797 = sha256:af586c2a14af241ce340aa661b848afcff0013e9330e8403394f7937fd676fdf"
  deploy-prod  success  20:12:38Z → 20:12:45Z   → c967134 "deploy(prod): v0.2.0"
  ```
- A `secrets` futás a tagre (`48637011444`): zöld.
- GHCR, `docker buildx imagetools inspect`:
  ```
  v0.1.0                          docker v2 manifest  sha256:0e8dfa5e587bd71c0829917a71ec7cce69183db87e7c3574395eb480e0ce1bd6
  v0.2.0                          docker v2 manifest  sha256:af586c2a14af241ce340aa661b848afcff0013e9330e8403394f7937fd676fdf
  sha-e27173ba3c61…               docker v2 manifest  sha256:af586c2a14af241ce340aa661b848afcff0013e9330e8403394f7937fd676fdf
  ```
  A `v0.2.0` digestje eltér a `v0.1.0`-étól, és megegyezik a main-futás által épített `sha-e27173b…` digestjével.
- Bot-commit: `c96713476c4c28081411f374aa203e20e2fe5a5e`, szerző `github-actions[bot]`, csak a prod overlay:
  ```diff
  -    newTag: v0.1.0
  +    newTag: v0.2.0
  ```
  Rá 0 futás indult.
- Argo CD: `koltes-prod` `Synced Healthy c967134…`. Szinkron-történet:
  ```
  0  f527851…  2026-12-10T19:36:40Z   (M4/a, induló sha-9eb130f image)
  1  07ce5fb…  2026-12-10T20:00:28Z   (v0.1.0)
  2  c967134…  2026-12-10T20:16:28Z   (v0.2.0)
  ```
  Az `api` és a `worker` image-e `…:v0.2.0`, új podokkal; a `db-0` maradt (39 perces).
- Prod port-forwarddal:
  - `/health/live`: `{"status":"ok","commit":"e27173ba3c6138c9437cc3eb9b66b85c167a0797"}`;
  - `/health/ready`: `{"status":"ok"}`;
  - a `v0.1.0` alatt feltöltött jelölő (`ecda1754-…`): `done`, `attempts` 1, `created_at` `2026-12-10T20:00:48Z`; a riport ugyanaz: `2026-12`, income `250000.00`, expense `4321.00`, net `245679.00`, `by_category` `{"egyéb": "245679.00"}`;
  - `E2E_BASE_URL=http://localhost:8011 uv run pytest e2e -q`: **3 passed**.

## 4. Rollback: `git revert` a `v0.2.0` deploy-commitjára
- A felhasználó parancsai (a revert előtt egy eldobható klónban kipróbálva):
  ```bash
  git fetch origin
  git switch --detach origin/main
  git revert --no-edit c96713476c4c28081411f374aa203e20e2fe5a5e
  git push origin HEAD:main
  ```
- Revert-commit: `42090781cf49bec9010a8909150f881598886d3c` `Revert "deploy(prod): v0.2.0"`, szerző a felhasználó, csak a prod overlay:
  ```diff
  -    newTag: v0.2.0
  +    newTag: v0.1.0
  ```
- Push: **2026-12-10T20:19:19Z** (GitHub repository activity API: `push c967134->4209078`).
- CI: a revert-commitra **0 `ci` futás** (`paths-ignore`); csak a `secrets` futott (20:19:22Z, zöld). A `ci` legutóbbi futása a `v0.2.0` tag-futás (20:11:30Z).
- Argo CD: `koltes-prod` `Synced Healthy 4209078…`. A szinkron magától indult, a következő lekérdezéskor:
  ```
  2  c967134…  2026-12-10T20:16:28Z   (v0.2.0)
  3  4209078…  2026-12-10T20:22:29Z   (rollback → v0.1.0)
  ```
  Az `api` és a `worker` image-e újra `…:v0.1.0`. A Deployment a `v0.1.0` korábbi ReplicaSetjére (`api-6b56d65bf8`) állt vissza, a `v0.2.0`-é (`api-667f644cbd`) 0 replikára; a `db-0` végig futott (45 perces).
- Visszaállítási idő:
  ```
  push                         20:19:19Z
  Argo szinkron (op. kezdete)  20:22:29Z   +3:10  (az Argo CD 3 perces Git-lekérdezése)
  worker pod Ready             20:22:30Z   +3:11
  api pod Ready                20:22:32Z   +3:13
  ```
  A push után **3 perc 13 másodperc** múlva szolgált újra a `v0.1.0`. Az idő szinte teljes egészében az Argo CD lekérdezési várakozása; a podcsere 3 másodperc.
- Prod port-forwarddal:
  - `/health/live`: `{"status":"ok","commit":"ed194b830522615135c99bb268a90433da3c180e"}`, vagyis újra a `v0.1.0`;
  - `/health/ready`: `{"status":"ok"}`;
  - a jelölő feltöltés (`ecda1754-…`): `done`, `attempts` 1, `created_at` `2026-12-10T20:00:48Z`; a riport **bájtra azonos** a `v0.2.0` alatt lekérttel (`cmp -s`), és tartalmában egyezik a `v0.1.0` alattival;
  - `E2E_BASE_URL=http://localhost:8011 uv run pytest e2e -q`: **3 passed**.
- A dev nem változott: `koltes-dev` `Synced Healthy 4209078…`, továbbra is `sha-e27173b…`.
- A séma nem állt vissza (SPEC 9.6); a két verzió között nem volt migráció.

## 5. Eredmény
- **Dev és prod fut Gitből:** mindkét Argo CD Application a `main` ág saját overlayjéből szinkronizál (`koltes-dev`, `koltes-prod`, `Synced Healthy`). A dev a main-commitokból (`sha-…`), a prod a `v*` tagekből (`vX.Y.Z`) kap image-et; minden telepítés egy látható bot-commit.
- **Külön namespace, saját Postgres, saját Secret, idempotens bootstrap:** 1. rész.
- **Kiadás újraépítés nélkül:** a `v0.1.0` és a `v0.2.0` digestje megegyezik a main-futás `sha-<SHA>` image-ével (2–3. rész).
- **A visszaállítás kipróbálva:** a `git revert` után CI nélkül, 3 perc 13 másodperc alatt állt vissza a `v0.1.0`; az adat megmaradt, az E2E zöld (4. rész).
- **Az M4 „Kész, ha” feltétele teljesült.**
- A következő kiadás `v0.2.1` lesz, nem a `v0.2.0` újratagelése ([0010](../decisions/0010-prod-kiadas-rollback.md)).
