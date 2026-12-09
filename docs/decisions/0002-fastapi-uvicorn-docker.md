# 0002: FastAPI + uvicorn, többlépcsős Docker image

- Dátum: 2026-12-09
- Állapot: elfogadva

## Kontextus
A SPEC FastAPI-t ír elő. Kell hozzá ASGI szerver, és egy kicsi, reprodukálható image, ami Kubernetesben nem rootként fut.

## Döntés
- Szerver: `uvicorn`, egy folyamat (a skálázás Kubernetesben replikával történik, nem workerekkel).
- Tesztekhez `httpx2` (a FastAPI `TestClient` igényli; a régi `httpx` a Starlette-ben elavult), csak dev függőség.
- Image: kétlépcsős, `python:3.12-slim` alapon. Az első lépcső a rögzített verziójú `uv`-vel a `uv.lock` szerint telepít (`--frozen --no-dev`), a második csak a kész `.venv`-et másolja át, és 10001-es UID-del fut.

## Indoklás
- A `uv.lock` ugyanaz helyben, CI-ban és az image-ben.
- A futtató image-ben nincs `uv` és fejlesztői függőség: kisebb, kevesebb sebezhetőség (M3 Trivy).
- Nem-root UID: a Kubernetes `runAsNonRoot` beállítással ellenőrizhető.

## Alternatívák
- `gunicorn` + uvicorn workerek: itt felesleges réteg.
- Egylépcsős image: egyszerűbb, de benne marad a `uv` és a build gyorsítótár.
- Distroless alap: kisebb, de shell nélkül nehezebb hibát keresni; most a `slim` elég.
