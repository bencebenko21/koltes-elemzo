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
<!-- PLACEHOLDER (M4/c2): tag, commit, tag-futás azonosítója, digest, deploy(prod) bot-commit, prod /health/live commit, E2E -->
_Még nem történt meg._

## 4. Rollback: `git revert` a `v0.2.0` deploy-commitjára
<!-- PLACEHOLDER (M4/c2): revert-commit, 0 CI-futás, Argo-szinkron, /health/live commit visszaállt ed194b8-ra, a jelölő feltöltés megvan, E2E -->
_Még nem történt meg._

## 5. Eredmény
<!-- PLACEHOLDER (M4/c2): az M4 „Kész, ha” feltételének értékelése -->
_Még nem történt meg._
