# CSV költéselemző

[![ci](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml/badge.svg)](https://github.com/bencebenko21/koltes-elemzo/actions/workflows/ci.yml)

Banki kivonatszerű CSV feltöltése, validálása, kategorizálása és havi összesítése.
Követelmények: [SPEC.md](SPEC.md). Állapot: **M1 folyamatban** (a: health app és Docker image; b: CI és GHCR).

## Előfeltételek
- Linux vagy WSL2, `git`, [`uv`](https://docs.astral.sh/uv/)
- A további mérföldkövekhez szükséges eszközök: `scripts/check-tools.sh M7`

## Telepítés és ellenőrzés
```bash
scripts/check-tools.sh M0      # kötelező eszközök M0-ig
uv python install 3.12         # ha a Python 3.12 hiányzik
uv sync                        # virtuális környezet és függőségek (uv.lock szerint)
uv run pytest                  # tesztek
uv run ruff check .            # lint
uv run ruff format --check .   # formázás ellenőrzése
```

## Futtatás helyben
```bash
uv run uvicorn koltes.api:app --reload          # http://localhost:8000/health/live
```
Docker image-ként:
```bash
docker build -t koltes:dev .
docker run --rm -p 8000:8000 koltes:dev
curl localhost:8000/health/live                 # {"status":"ok"}
```
Az M1-ben csak a `/health/live` és a `/health/ready` létezik. A ready az M2-ig mindig 200-at ad, utána az adatbázist is ellenőrzi.

## CI és image
- Workflow: [.github/workflows/ci.yml](.github/workflows/ci.yml). Minden pushra és PR-re teszt és lint; main-en image build és push.
- Image: `ghcr.io/bencebenko21/koltes-elemzo:sha-<teljes commit SHA>` (publikus, bejelentkezés nélkül lehúzható).

## Hibaelhárítás
- **A push elutasítva a workflow-fájl miatt** (`refusing to allow an OAuth App to create or update workflow ... without workflow scope`): a `gh` tokenjéből hiányzik a `workflow` jogosultság. Javítás: `gh auth refresh -s workflow`, majd újra `git push`.
- **A `docker pull` jogosultsági hibát ad a GHCR-ről:** a csomag privát. GitHub → Packages → koltes-elemzo → Package settings → Change visibility → Public.

## Dokumentáció
- Döntések: [docs/decisions/](docs/decisions/)
- AI-napló: [docs/ai-log.md](docs/ai-log.md)
