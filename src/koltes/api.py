"""HTTP API (SPEC 4, 9.3, 9.5)."""

import os
import re
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from koltes import jobs
from koltes.db import make_engine, make_sessionmaker
from koltes.models import Transaction, Upload
from koltes.report import monthly_summary

MAX_UPLOAD_BYTES = 1_048_576  # 1 MiB (SPEC 9.1)
# a Content-Length a teljes multipart törzs: a fájl mellett határolók és részfejlécek is vannak
MULTIPART_OVERHEAD = 16_384
UPLOADS_PATH = "/api/uploads"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # a kapcsolat a libpq környezeti változókból (db.py);
    # a connect_timeout miatt elérhetetlen DB-nél a ready gyorsan 503
    engine = make_engine(connect_args={"connect_timeout": 3})
    app.state.sessions = make_sessionmaker(engine)
    yield
    engine.dispose()


app = FastAPI(title="CSV költéselemző", lifespan=lifespan)


def _sessions(request: Request) -> sessionmaker[Session]:
    return request.app.state.sessions


def _too_large() -> str:
    return f"a fájl túl nagy (legfeljebb {MAX_UPLOAD_BYTES} bájt)"


BAD_CONTENT_LENGTH = "érvénytelen Content-Length fejléc"
_DIGITS = re.compile(r"[0-9]+")
# ennél hosszabb számot nem alakítunk int-té (a Python 4300 jegy felett hibát dob); úgyis túl nagy
_MAX_LENGTH_DIGITS = 18


def check_content_length(value: str | None) -> int | None:
    """A Content-Length ellenőrzése. Visszaad: `None` (rendben vagy nincs fejléc), 400 vagy 413.

    Csak ASCII számjegy elfogadott: a `str.isdigit()` pl. a `²`-t is elfogadná, az `int()` nem.
    """
    if value is None:
        return None
    if not _DIGITS.fullmatch(value):
        return 400
    if len(value) > _MAX_LENGTH_DIGITS or int(value) > MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD:
        return 413
    return None


class UploadLimitRoute(APIRoute):
    """Csak a feltöltési útvonalra: a Content-Length ellenőrzése a törzs beolvasása előtt.

    A FastAPI a form-törzset a végpont függvénye előtt dolgozza fel, ezért az ellenőrzés az útvonal
    kezelője elé kerül. Fejléc nélküli (chunked) kérésnél a végpont olvasási korlátja dönt.
    """

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def limited(request: Request) -> Response:
            code = check_content_length(request.headers.get("content-length"))
            if code == 400:
                return JSONResponse({"detail": BAD_CONTENT_LENGTH}, status_code=400)
            if code == 413:
                return JSONResponse({"detail": _too_large()}, status_code=413)
            return await handler(request)

        return limited


uploads = APIRouter(route_class=UploadLimitRoute)


INDEX_HTML = """<!DOCTYPE html>
<html lang="hu">
<head><meta charset="utf-8"><title>CSV költéselemző</title></head>
<body>
<h1>CSV költéselemző</h1>
<p>UTF-8 CSV, fejléc: <code>date,description,amount</code>, legfeljebb 1 MB.</p>
<form action="/api/uploads" method="post" enctype="multipart/form-data">
  <input type="file" name="file" accept=".csv,text/csv" required>
  <button type="submit">Feltöltés</button>
</form>
<p>Állapot: <code>GET /api/uploads/{id}</code>,
   összesítő: <code>GET /api/uploads/{id}/report</code></p>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


@uploads.post(UPLOADS_PATH)
def create_upload(
    request: Request, file: Annotated[UploadFile | None, File()] = None
) -> JSONResponse:
    """CSV feltöltése (SPEC 9.3): új 202, technikai hiba utáni újrasorolás 202, egyébként 200."""
    if file is None:
        raise HTTPException(400, "hiányzik a fájl (multipart/form-data, mező: file)")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, _too_large())

    with _sessions(request).begin() as session:
        upload, outcome = jobs.submit(session, content)
        body = {"id": str(upload.id), "status": upload.status}
    code = 200 if outcome is jobs.Outcome.EXISTING else 202
    return JSONResponse(body, status_code=code)


app.include_router(uploads)


def _get_upload(session: Session, upload_id: str) -> Upload:
    """A feltöltés, vagy 404 (a nem UUID formájú azonosító is ismeretlen)."""
    try:
        key = uuid.UUID(upload_id)
    except ValueError:
        key = None
    upload = session.get(Upload, key) if key else None
    if upload is None:
        raise HTTPException(404, "ismeretlen feltöltés")
    return upload


@app.get(UPLOADS_PATH + "/{upload_id}")
def get_upload(request: Request, upload_id: str) -> dict[str, Any]:
    """Állapot és hibák (SPEC 9.5)."""
    with _sessions(request)() as session:
        upload = _get_upload(session, upload_id)
        return {
            "id": str(upload.id),
            "status": upload.status,
            "attempts": upload.attempts,
            "rules_version": upload.rules_version,
            "created_at": upload.created_at.isoformat(),
            "errors": upload.errors,
        }


@app.get(UPLOADS_PATH + "/{upload_id}/report")
def get_report(request: Request, upload_id: str) -> dict[str, Any]:
    """Havi és kategóriánkénti összesítő; csak `done` állapotban (SPEC 9.5)."""
    with _sessions(request)() as session:
        upload = _get_upload(session, upload_id)
        if upload.status != "done":
            raise HTTPException(409, f"a feltöltés állapota {upload.status}, nem done")
        items = session.execute(
            select(Transaction.date, Transaction.amount, Transaction.category).where(
                Transaction.upload_id == upload.id
            )
        ).all()
        return {
            "upload_id": str(upload.id),
            "rules_version": upload.rules_version,
            "currency": "HUF",
            "months": monthly_summary(items),
        }


@app.get("/health/live")
def live() -> dict[str, str]:
    """A folyamat él. A `commit` mező mutatja, melyik commitból épült az image."""
    return {"status": "ok", "commit": os.environ.get("GIT_SHA", "unknown")}


@app.get("/health/ready")
def ready(request: Request) -> JSONResponse:
    """Kiszolgálásra kész, ha az adatbázis elérhető (SPEC 9.5)."""
    try:
        with _sessions(request)() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok"})
