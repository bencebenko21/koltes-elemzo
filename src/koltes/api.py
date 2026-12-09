"""HTTP API. M1-ben csak a health végpontok."""

from fastapi import FastAPI

app = FastAPI(title="CSV költéselemző")


@app.get("/health/live")
def live() -> dict[str, str]:
    """A folyamat él."""
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    """Kiszolgálásra kész. M2-től az adatbázis elérhetőségét is ellenőrzi (SPEC 9.5)."""
    return {"status": "ok"}
