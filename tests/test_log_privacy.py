"""A napló nem tartalmaz CSV-tartalmat és jelszót, és a kérés a jobbal összeköthető
(SPEC 9.9; docs/decisions/0011). Valódi PostgreSQL-lel; a teljes JSON-kimenetet vizsgálja."""

import json

import pytest
from fastapi.testclient import TestClient

from koltes import worker
from koltes.api import app
from koltes.db import make_engine, make_sessionmaker
from koltes.rules import Rule, Rules

pytestmark = pytest.mark.integration

RULES = Rules(version=1, rules=(Rule("bolt", "élelmiszer"),))
CSV_MARK = "JELOLO-CSV-7f3a"
PW_MARK = "JELOLO-JELSZO-91c2"


def csv(*rows: str) -> bytes:
    return ("date,description,amount\n" + "".join(r + "\n" for r in rows)).encode()


def post(client, content: bytes, **headers):
    files = {"file": ("adat.csv", content, "text/csv")}
    return client.post("/api/uploads", files=files, headers=headers)


def parsed(stream) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]  # minden sor JSON


def test_request_and_job_are_linked(db, json_logs):
    with TestClient(app) as client:
        job_id = post(client, csv("2026-01-01,Bolt,-1"), **{"X-Request-ID": "kapcsolat-1"}).json()[
            "id"
        ]
    worker.process_one(db, RULES)
    lines = parsed(json_logs)
    assert any(x["request_id"] == "kapcsolat-1" and x["job_id"] == job_id for x in lines)
    assert any(x["logger"] == "koltes.worker" and x["job_id"] == job_id for x in lines)


def test_csv_content_never_logged(db, json_logs, monkeypatch):
    with TestClient(app) as client:
        good = post(client, csv(f"2026-01-01,{CSV_MARK} bolt,-100")).json()["id"]
        bad = post(client, csv(f"2026-13-01,{CSV_MARK},-1", f"nem-datum,{CSV_MARK},x")).json()["id"]
        assert worker.process_one(db, RULES) and worker.process_one(db, RULES)
        assert client.get(f"/api/uploads/{good}/report").status_code == 200
        assert client.get(f"/api/uploads/{bad}").json()["status"] == "failed"

        # váratlan hiba, aminek a szövegében CSV-tartalom van
        def boom(content: bytes):
            raise ValueError(content.decode())

        monkeypatch.setattr(worker, "parse_csv", boom)
        post(client, csv(f"2026-02-01,{CSV_MARK} más,-5"))
        assert worker.process_one(db, RULES)

    out = json_logs.getvalue()
    parsed(json_logs)
    assert good in out and bad in out  # a job-azonosítók igen
    assert "ValueError" in out
    assert CSV_MARK not in out


def test_password_never_logged(db, json_logs, monkeypatch):
    """Rossz jelszóval a kapcsolódási hibák útján sem kerül a jelszó a naplóba."""
    monkeypatch.setenv("PGPASSWORD", PW_MARK)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.get("/health/ready")
        post(client, csv("2026-01-01,Bolt,-1"))
    assert worker.tick(make_sessionmaker(make_engine()), RULES) is False

    out = json_logs.getvalue()
    parsed(json_logs)
    assert any(x["msg"].startswith("hiba a sor feldolgozásakor") for x in parsed(json_logs))
    assert PW_MARK not in out
