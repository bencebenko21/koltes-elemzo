"""JSON-naplózás (SPEC 6, 9.9; docs/decisions/0011).

Minden naplósor egy JSON-objektum a standard kimeneten: `ts`, `level`, `logger`, `msg`,
`request_id`, `job_id`, és az esetleges `fields` (pl. a hozzáférési sor mezői).

A `request_id` és a `job_id` contextvarból jön (az API middleware-je, illetve a worker állítja be),
vagy a hívás `extra`-jából. Kivételnél csak a típusa kerül a sorba (`exc_type`): a szövege és
a traceback CSV-tartalmat is hordozhat. A CSV tartalma és a jelszó soha nem kerül naplóba.
"""

import datetime as dt
import json
import logging
import sys
from contextvars import ContextVar
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
job_id_var: ContextVar[str | None] = ContextVar("job_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": dt.datetime.fromtimestamp(record.created, dt.UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
            "job_id": getattr(record, "job_id", None) or job_id_var.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            out.update(fields)
        if record.exc_info and record.exc_info[0] is not None:
            out["exc_type"] = record.exc_info[0].__name__
        return json.dumps(out, ensure_ascii=False, default=str)


def setup_logging(level: int = logging.INFO) -> None:
    """A gyökér-logger JSON-ra állítása; a uvicorn loggerei is ide futnak be.

    A uvicorn hozzáférési naplója ki van kapcsolva: helyette az API middleware-je ír JSON-sort.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
