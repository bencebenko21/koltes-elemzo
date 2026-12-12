# CLAUDE.md

A követelmények a `SPEC.md`-ben vannak. Ha valami ütközik vele vagy hiányzik belőle, kérdezz.

## Környezet
WSL2 (Linux). A repo a Linux fájlrendszerben van, nem a `/mnt/c` alatt.

## Munkamód
- A felhasználó nem ír kódot, de minden változtatást átnéz. Magyarul, röviden magyarázz.
- Minden válasz magyar nyelvű; a kód, a parancsok és a fájlnevek maradhatnak eredetiben.
- Egyszerre egy mérföldkő egy kis szelete. Előbb terv, jóváhagyás után kód.
- A legegyszerűbb megoldást válaszd. Új függőség vagy eszköz csak indoklással.
- "Kész" csak lefuttatott ellenőrzés után: mutasd a parancsot és a kimenetét.
- Ha valamit nem tudtál kipróbálni, mondd ki.
- Tesztet ne törölj és ne lazíts azért, hogy zöld legyen.
- Szeletenként egy commit, jóváhagyás után.
- Valódi titok soha nem kerülhet fájlba vagy commitba.
- `sudo`-t igénylő vagy romboló parancs előtt szólj.

## Napló
Minden szelet végén egészítsd ki a `docs/ai-log.md`-t: a kérés, az eredmény, a hibák, és hogy mivel ellenőriztük. Csak valóban megtörtént dolgot írj bele. A felhasználó saját észrevételeinek hagyj helyet.

## Parancsok
- Eszközök: `scripts/check-tools.sh M<n>` (hibával lép ki, ha M<n>-ig kötelező eszköz hiányzik)
- Telepítés: `uv python install 3.12 && uv sync`
- Teszt: `docker compose up -d --wait db`, majd `uv run --env-file .env pytest`; DB nélkül: `uv run pytest -m "not integration"`
- E2E: `docker compose build && docker compose up -d --wait`, majd `uv run pytest e2e` (más példány: `E2E_BASE_URL=...`)
- Lint: `uv run ruff check . && uv run ruff format --check .`
- Titokkeresés: `.tools/bin/gitleaks git --redact .` (telepítés: `scripts/install-tools.sh gitleaks`)
- Futtatás: `uv run --env-file .env python -m koltes.api` (API, JSON-naplóval) és `uv run --env-file .env python -m koltes.worker` (worker)
