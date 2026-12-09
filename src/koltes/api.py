"""HTTP API. M1-ben csak a health végpontok."""

import os

from fastapi import FastAPI

app = FastAPI(title="CSV költéselemző")


@app.get("/health/live")
def live() -> dict[str, str]:
    """A folyamat él. A `commit` mező mutatja, melyik commitból épült az image."""
    return {"status": "ok", "commit": os.environ.get("GIT_SHA", "unknown")}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    """Kiszolgálásra kész. M2-től az adatbázis elérhetőségét is ellenőrzi (SPEC 9.5)."""
    return {"status": "ok"}
