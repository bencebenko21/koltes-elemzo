"""HTTP API (SPEC 4, 9.3, 9.5) és metrikái (SPEC 9.9).

Futtatás: `python -m koltes.api` (JSON-naplóval, lásd `main`). Egyetlen uvicorn-folyamat: a
metrikák a folyamat memóriájában vannak, ezért több worker-folyamathoz a prometheus-client
multiprocess-módja kellene (docs/decisions/0011).
"""

import logging
import os
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from contextlib import asynccontextmanager
from importlib import resources
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import Scope

from koltes import jobs
from koltes.db import make_engine, make_sessionmaker
from koltes.logs import request_id_var, setup_logging
from koltes.models import Transaction, Upload
from koltes.report import monthly_summary

MAX_UPLOAD_BYTES = 1_048_576  # 1 MiB (SPEC 9.1)
# a Content-Length a teljes multipart törzs: a fájl mellett határolók és részfejlécek is vannak
MULTIPART_OVERHEAD = 16_384
UPLOADS_PATH = "/api/uploads"

log = logging.getLogger("koltes.api")
access_log = logging.getLogger("koltes.access")

# a `route` címke az útvonal sablonja (pl. /api/uploads/{upload_id}), hogy a feltöltés-azonosítók
# ne szaporítsák a címkéket; a nem illeszkedő útvonal fix értéket kap
UNMATCHED = "unmatched"
HTTP_REQUESTS = Counter(
    "koltes_http_requests_total", "HTTP-kérések száma", ["method", "route", "status"]
)
HTTP_DURATION = Histogram(
    "koltes_http_request_duration_seconds", "HTTP-kérések kiszolgálási ideje", ["method", "route"]
)
# a bejövő X-Request-ID csak ilyen formában fogadható el, egyébként újat generálunk
_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # a kapcsolat a libpq környezeti változókból (db.py);
    # a connect_timeout miatt elérhetetlen DB-nél a ready gyorsan 503
    engine = make_engine(connect_args={"connect_timeout": 3})
    app.state.sessions = make_sessionmaker(engine)
    yield
    engine.dispose()


app = FastAPI(title="CSV költéselemző", lifespan=lifespan)


def route_template(scope: Scope) -> str:
    """Az illeszkedő útvonal sablonja a kiszolgálás után.

    A router a `scope["route"]`-ba írja az illeszkedő útvonalat, rossz metódusnál (405) is;
    ha semmi nem illeszkedett, nincs ilyen kulcs.
    """
    return getattr(scope.get("route"), "path", None) or UNMATCHED


@app.middleware("http")
async def observe(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Kérés-azonosító, metrikák és egy JSON hozzáférési sor minden kérésről."""
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _REQUEST_ID.fullmatch(incoming) else str(uuid.uuid4())
    token = request_id_var.set(request_id)
    method = request.method
    start = time.perf_counter()
    status = 500  # kezeletlen kivételnél ez marad
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        elapsed = time.perf_counter() - start
        route = route_template(request.scope)
        HTTP_REQUESTS.labels(method, route, str(status)).inc()
        HTTP_DURATION.labels(method, route).observe(elapsed)
        access_log.info(
            "%s %s %d",
            method,
            route,
            status,
            extra={
                "fields": {
                    "method": method,
                    "route": route,
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 1),
                }
            },
        )
        request_id_var.reset(token)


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


# A kézi teszt oldala: egyetlen statikus fájl a csomagban (docs/decisions/0015). Induláskor egyszer
# olvassuk be; a csomag a telepített site-packages-ben van, csak olvasható fájlrendszeren is megy.
INDEX_HTML = resources.files("koltes").joinpath("static/index.html").read_text(encoding="utf-8")
# Külső erőforrás nincs; a böngésző is tiltja. A beágyazott JS és CSS miatt 'unsafe-inline' kell.
INDEX_CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(INDEX_HTML, headers={"Content-Security-Policy": INDEX_CSP})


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
    # a kérés és a job összekötése: ebben a sorban a request_id és a job_id is szerepel
    log.info("feltöltés: %s", outcome.value, extra={"job_id": body["id"]})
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


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Prometheus-metrikák (SPEC 9.9)."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def main() -> None:
    """Indítás JSON-naplóval. A cím az `API_HOST` változóból (alapból csak helyi)."""
    import uvicorn

    setup_logging()
    host = os.environ.get("API_HOST", "127.0.0.1")
    uvicorn.run(app, host=host, port=8000, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
