# CSV költéselemző

Banki kivonatszerű CSV feltöltése, validálása, kategorizálása és havi összesítése.
Követelmények: [SPEC.md](SPEC.md). Állapot: **M0** (váz, eszközellenőrzés).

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

## Dokumentáció
- Döntések: [docs/decisions/](docs/decisions/)
- AI-napló: [docs/ai-log.md](docs/ai-log.md)
