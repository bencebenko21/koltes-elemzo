# AI-napló

Minden szelet végén: kérés, eredmény, hibák, ellenőrzés. Csak valóban megtörtént dolgok.

## 2026-12-07: Spec-áttekintés és M0

**Kérés**
1. A SPEC.md és a CLAUDE.md áttekintése: hiányok, ellentmondások, terjedelem.
2. Eszközellenőrzés az M0-M3-hoz.
3. M0 terv.

Jóváhagyás után az M0 végrehajtása, a nyitott részletek alapértékeinek rögzítése a SPEC-ben.

**Eredmény**
- Spec-áttekintés: a 6 nap kevés az M0-M7-re; nyitott volt, hogy ki frissíti az image tag-et Gitben, hogyan viszonyul a validálási hiba az újrapróbáláshoz, mi történik a hash-duplikációnál, és több CSV- és API-részlet.
- Döntések a felhasználótól:
  - publikus repo és image;
  - CI-s visszacommit hurokvédelemmel;
  - visszafelé kompatibilis migrációk;
  - monitoring Helm nélkül.
- A SPEC.md új 9. fejezete rögzíti az alapértékeket.
- M0:
  - `git init`;
  - uv projekt Python 3.12-vel, pytest és ruff;
  - üres teszt;
  - `scripts/check-tools.sh` mérföldkő-paraméterrel;
  - README, `docs/decisions/0001-python-es-uv.md`, CLAUDE.md parancsok.

- A felhasználó kérésére módosítva a SPEC 9. fejezetében:
  - kikerült a `[skip ci]` hurokvédelmi réteg, mert egy ilyen commitra tett `v*` tag nem indítaná a kiadást;
  - az azonos hash-ű, technikai hiba miatt `failed` feltöltés újrafeltöltéskor visszakerül a sorba, validálási hibánál nem (M2-ben teszttel).

**Hibák**
- A `check-tools.sh` első változata a hiányzó `kubectl`-t „OK”-nak jelezte, mert a `| head` elnyelte a hibakódot. Javítás: `bash -o pipefail`, újrafuttatva helyes.
- Eszközállapot:
  - a `docker` a Windows-os Docker Desktop binárisa, a démon nem érhető el WSL-ből;
  - hiányzik a `kubectl` és a `kind`;
  - a `gh` nincs bejelentkezve.
  
  Ezek M1-hez kellenek.

**Ellenőrzés**
- `uv run pytest`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `scripts/check-tools.sh M0` (exit 0) és `M1` (exit 1, a várt hiányokkal)

**Felhasználói megjegyzések**
<!-- ide jönnek a saját észrevételeid -->
