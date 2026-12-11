"""JSON-napló és kérés-azonosító (SPEC 6, 9.9; docs/decisions/0011). Adatbázis nélkül."""

import json
import logging
import sys

from fastapi.testclient import TestClient

from koltes.api import app
from koltes.logs import JsonFormatter, job_id_var, request_id_var

client = TestClient(app)
FIELDS = {"ts", "level", "logger", "msg", "request_id", "job_id"}


def lines(stream) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_record_is_json_with_fields():
    record = logging.LogRecord("koltes.x", logging.INFO, __file__, 1, "szia %s", ("világ",), None)
    token = job_id_var.set("job-1")
    try:
        out = json.loads(JsonFormatter().format(record))
    finally:
        job_id_var.reset(token)
    assert FIELDS <= out.keys()
    assert (out["level"], out["logger"], out["msg"], out["job_id"]) == (
        "INFO",
        "koltes.x",
        "szia világ",
        "job-1",
    )
    assert out["request_id"] is None
    assert out["ts"].endswith("+00:00")


def test_exception_only_by_type():
    """A kivétel szövege és a traceback CSV-tartalmat hordozhat: csak a típus kerül a sorba."""
    try:
        raise ValueError("TITKOS-SOR")
    except ValueError:
        record = logging.LogRecord(
            "koltes.x", logging.ERROR, __file__, 1, "hiba", (), sys.exc_info()
        )
    text = JsonFormatter().format(record)
    assert json.loads(text)["exc_type"] == "ValueError"
    assert "TITKOS-SOR" not in text


def test_valid_request_id_is_kept_and_logged(json_logs):
    response = client.get("/health/live", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"
    access = [x for x in lines(json_logs) if x["logger"] == "koltes.access"]
    assert len(access) == 1
    assert access[0]["request_id"] == "abc-123"
    assert (access[0]["method"], access[0]["route"], access[0]["status"]) == (
        "GET",
        "/health/live",
        200,
    )
    assert request_id_var.get() is None  # a kérés után nem szivárog tovább


def test_invalid_request_id_is_replaced(json_logs):
    for bad in ("rossz azonosító", "a" * 65, "a;b", "árvíztűrő", ""):
        # bájtként, mert a kliens a nem ASCII szöveget nem küldené el
        response = client.get("/health/live", headers={"X-Request-ID": bad.encode()})
        new = response.headers["X-Request-ID"]
        assert new != bad
        assert len(new) == 36  # uuid4
    assert all(bad not in json_logs.getvalue() for bad in ("rossz azonosító", "a" * 65))


def test_missing_request_id_is_generated():
    first = client.get("/health/live").headers["X-Request-ID"]
    second = client.get("/health/live").headers["X-Request-ID"]
    assert first != second
