"""Segédfüggvények az E2E tesztekhez (külön modul, hogy ne ütközzön a tests/conftest.py-jal)."""

import os
import time
from typing import Any

import httpx2
import pytest

JOB_TIMEOUT = float(os.environ.get("E2E_TIMEOUT", "30"))
FINAL_STATES = {"done", "failed"}


def upload(client: httpx2.Client, content: str) -> httpx2.Response:
    return client.post("/api/uploads", files={"file": ("adat.csv", content.encode(), "text/csv")})


def wait_final(client: httpx2.Client, upload_id: str) -> dict[str, Any]:
    """Lekérdezés `done` vagy `failed` állapotig; időtúllépésnél a teszt elbukik."""
    deadline = time.monotonic() + JOB_TIMEOUT
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        r = client.get(f"/api/uploads/{upload_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        if body["status"] in FINAL_STATES:
            return body
        time.sleep(0.5)
    pytest.fail(
        f"A job {JOB_TIMEOUT:.0f} mp alatt nem fejeződött be (utolsó állapot: "
        f"{body.get('status')}). Fut a worker?"
    )
