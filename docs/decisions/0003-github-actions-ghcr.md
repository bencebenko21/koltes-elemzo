# 0003: GitHub Actions és GHCR, rögzített action-verziók

- Dátum: 2026-12-09
- Állapot: elfogadva

## Kontextus
A SPEC GitHub Actions-t és GHCR-t ír elő. A pipeline-nak reprodukálhatónak és a lehető legkisebb jogosultságúnak kell lennie, a repó és az image publikus.

## Döntés
- Egy workflow (`.github/workflows/ci.yml`): `test` job minden pushra és PR-re; `image` job csak main-re pusholáskor, `ghcr.io/<owner>/koltes-elemzo:sha-<teljes commit SHA>` taggel.
  - Módosítva az M3/b-ben ([0009](0009-titokkezeles-es-biztonsagi-vizsgalat.md)): az `image` job PR-en is fut (build, Trivy, SBOM); a GHCR-login és a push csak main-en.
- A GHCR-be a beépített `GITHUB_TOKEN`-nel pusholunk, külön titok nincs.
- Jogosultság: workflow szinten `{}`, jobonként csak a szükséges (`test`: `contents: read`; `image`: `contents: read`, `packages: write`).
- Az action-ök **commit SHA-ra** rögzítve, a megjegyzésben a verzió és a kiadás napja. Csak legalább 7 napos kiadást használunk.
- A CI is az uv 0.13.9-et használja, ugyanazt, mint helyben és a Dockerfile.

## Indoklás
- A tag (pl. `v7`) elmozdítható; a SHA nem, így egy feltört vagy hibás új kiadás nem kerül be észrevétlenül.
- A 7 napos várakozás alatt a friss hibás vagy rosszindulatú kiadások többnyire kiderülnek. Emiatt a `setup-uv` v10.4.1 (2026-12-01) lett, nem a v10.4.2 (2026-12-03); a v10.4.2 csak egy általunk nem használt beállítás hibáját javítja.
- A teljes SHA-s image tag egyértelműen visszavezethető a commitra (rollback, SPEC 9.7).

## Alternatívák
- Docker Hub: külön fiók és titok kellene.
- Mozgó tagek (`@v7`): kényelmesebb frissíteni, de nem reprodukálható.
