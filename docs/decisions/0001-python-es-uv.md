# 0001: Python 3.12 és uv

- Dátum: 2026-12-07
- Állapot: elfogadva

## Kontextus
A SPEC Python 3.12-t ír elő. A gépen a rendszer Pythonja 3.14, `pip` nincs. Reprodukálható, zárolt függőségek kellenek helyben, CI-ban és Docker image-ben is.

## Döntés
A Python verziót és a függőségeket `uv` kezeli: `pyproject.toml` (`requires-python = "==3.12.*"`), `.python-version`, és a Gitben tárolt `uv.lock`.

## Indoklás
- Már telepítve volt, és sudo nélkül letölti a Python 3.12-t.
- Egy eszköz adja a virtuális környezetet, a zárolt függőségeket és a futtatást (`uv run`).
- Van hivatalos GitHub Action és Docker image hozzá, így CI-ban és buildben is ugyanígy használható.

## Alternatívák
- `pip` + `venv` + `requirements.txt`: nincs beépített zárolás a tranzitív függőségekre, és a Python 3.12-t külön kellene telepíteni (sudo).
- Poetry: hasonló tudású, de nincs telepítve, és a Python verziót nem kezeli.
