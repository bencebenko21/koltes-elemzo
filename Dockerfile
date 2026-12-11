# A base image-ek digestre rögzítve, legalább 7 napos kiadás (frissítés: docs/decisions/0009):
# python 3.12.16-slim-trixie (2026-11-28), uv 0.13.9 (2026-11-17)

# 1. lépcső: függőségek és a csomag telepítése uv-vel, a uv.lock szerint
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# előbb csak a függőségek, hogy a kódváltozás ne érvénytelenítse ezt a réteget
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# 2. lépcső: futtatás, uv és build eszközök nélkül, nem-root felhasználóval
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=build /app/.venv /app/.venv
# a kategóriaszabályok (SPEC 9.2); a RULES_FILE alapértéke a WORKDIR-hez képest rules/categories.toml
WORKDIR /app
COPY rules ./rules
# adatbázis-migrációk (SPEC 9.6); a Kubernetes init container futtatja: alembic upgrade head
COPY alembic.ini ./
COPY migrations ./migrations
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 API_HOST=0.0.0.0
USER 10001
EXPOSE 8000
# egyetlen uvicorn-folyamat JSON-naplóval; a metrikák miatt ne legyen több worker-folyamat
# (docs/decisions/0011)
CMD ["python", "-m", "koltes.api"]

# a futó commit azonosítója (a CI adja: --build-arg GIT_SHA=<sha>);
# a fájl végén, hogy a változó érték csak az utolsó réteget érvénytelenítse
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
