# M3 bizonyíték: Trivy, SBOM, gitleaks, titokkezelés

- Dátum: 2026-12-09
- Mérföldkő: M3 („Kész, ha”: zöld pipeline, SBOM letölthető)
- Commitok: `4667787` (M3/a), `4618633` (M3/b). Fast-forwarddal kerültek a main-re, a PR #4 „merged”.
- Eszközök (checksummal ellenőrzött hivatalos binárisok, `scripts/versions.env`): Trivy v0.77.0, Syft v1.57.2, gitleaks v8.30.1. Döntés: [0009](../decisions/0009-titokkezeles-es-biztonsagi-vizsgalat.md).

## 1. A main pipeline (`4618633`)
`ci` futás `48407002864`, `gh run watch --exit-status`: exit 0
```
test        success  21:15:24 → 21:15:49
e2e         success  21:15:24 → 21:16:06
image       success  21:16:09 → 21:16:50
  install-tools.sh trivy syft: "ÚJ trivy archívum, checksum egyezik" (0.77.0), "ÚJ syft archívum, checksum egyezik" (1.57.2)
  Trivy (--severity CRITICAL --ignore-unfixed --exit-code 1): success  (debian 13.8 + python-pkg célok, 0 kritikus)
  SBOM (Syft, SPDX JSON): success
  upload-artifact: "Artifact sbom-4618633bdb37586100fd0fb11c493692572a25e7 successfully finalized"
  docker/login-action: "Login Succeeded!"
  push (csak main): "sha-4618633bdb37586100fd0fb11c493692572a25e7: digest: sha256:7bed65d07760c049b09d10d218bb69c2104b038b03243a244a060d3d6b5620cf"
deploy-dev  success  21:16:53 → 21:17:04   → 4c6838b "deploy(dev): sha-4618633" (rá 0 futás)
```
`secrets` futás `48407002722` (push): „20 commits scanned”, „no leaks found”.

A dev: az Argo CD 21:22:13Z-kor magától telepítette a `4c6838b`-t; `Synced Healthy`. Az `api` és a `worker` image-e `sha-4618633…`. A `/health/live` `commit` mezője `4618633bdb37586100fd0fb11c493692572a25e7`. `E2E_BASE_URL=… uv run pytest e2e -v`: 3 passed.

## 2. PR-futás: vizsgálat igen, push nem
`ci` PR-futás `48404802409` (PR #4, `4618633`): `test`, `e2e`, `image` zöld. Az `image` job lépései közül a `docker/login-action` és a „push (csak main)” **skipped**. A PR-image (`sha-e78fdb0…`, a PR merge commitja) nincs a GHCR-en (`docker manifest inspect`: exit 1).

## 3. SBOM letölthető
```
$ gh api repos/{owner}/{repo}/actions/runs/48407002864/artifacts
sbom-4618633bdb37586100fd0fb11c493692572a25e7  331737 bájt (tömörítve), lejár 2027-03-09
$ gh run download 48407002864 -n sbom-4618633bdb37586100fd0fb11c493692572a25e7
sbom.spdx.json  2,49 MB
SPDX-2.3, name ghcr.io/bencebenko21/koltes-elemzo, 118 csomag, created 2026-12-09T21:16:37Z, Tool: syft-1.57.2
(pl. fastapi 0.166.0, psycopg 3.3.9, openssl 3.5.9-1~deb13u1)
```
A letöltött fájl változatlanul: [m3-sbom.spdx.json](m3-sbom.spdx.json). A sha256 egyezik a letöltöttel; a gitleaks nem talál benne semmit.

## 4. Negatív próbák (helyben)
- **Trivy:** `python:3.12.10-slim-bookworm` (2025-05-22) ugyanazzal a paranccsal: „Total: 7 (CRITICAL: 7)”, exit 1. A saját image-en exit 0. Tájékoztatásul: a saját image-ben 56 HIGH van (47 javítás nélküli, 9 javítható); a küszöb a SPEC szerint a kritikus.
- **gitleaks:** egy külön scratchpad-repóban véletlenszerűen generált, `ghp_` formájú, nem valódi token: `RuleID: github-pat`, `Secret: REDACTED`, „leaks found: 1”, exit 1. A projekt repójában a teljes történet: „no leaks found”.
- **Checksum:** nullás `GITLEAKS_SHA256` mellett az `install-tools.sh`: „HIBA: a checksum nem egyezik, nem telepítem”, exit 1, semmi nem települt.

## 5. Titokkezelés (SPEC 6)
- `git check-ignore -v .env` → `.gitignore:11`; a Gitben követett `.env*` csak a `.env.example`, `PGPASSWORD=` üres; `.env` a történetben soha nem volt.
- A `deploy/` alatt nincs `kind: Secret`. A `koltes-db` Secretet a `scripts/db-secret.sh` generálja (a bootstrap hívja); az Argo CD csak ConfigMapet, Service-eket, Deploymenteket és StatefulSetet kezel.
- CI: `permissions: {}` workflow-szinten, jobonként a szükséges; a CI Postgres-jelszava szándékosan nem titok (0006).

**Az M3 „Kész, ha” feltétele teljesült.**
