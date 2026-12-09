# CSV költéselemző

Banki kivonatszerű CSV feltöltése, validálása, kategorizálása és havi összesítése.
Követelmények: [SPEC.md](SPEC.md). Állapot: **M1 folyamatban** (a: health app és Docker image).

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

## Dokumentáció
- Döntések: [docs/decisions/](docs/decisions/)
- AI-napló: [docs/ai-log.md](docs/ai-log.md)
