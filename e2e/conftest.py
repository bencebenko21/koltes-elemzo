"""Végponttól végpontig tesztek közös előkészítése (SPEC 6).

A tesztek egy futó példány ellen mennek HTTP-n; adatbázishoz nem nyúlnak.
- `E2E_BASE_URL`: a példány címe (alap: http://localhost:8000, a Compose API-ja);
  Kubernetesben a port-forward címe.
- `E2E_TIMEOUT`: legfeljebb ennyi másodpercet várunk egy job befejeződésére (alap: 30, az SLO).

Futtatás: `docker compose build && docker compose up -d --wait`, majd `uv run pytest e2e`.
"""

import os
import time
import uuid

import httpx2
import pytest

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8000").rstrip("/")
READY_TIMEOUT = 60.0


@pytest.fixture(scope="session")
def client() -> httpx2.Client:
    """HTTP-kliens a példányhoz; előbb megvárja, hogy a `/health/ready` 200 legyen."""
    with httpx2.Client(base_url=BASE_URL, timeout=10) as c:
        deadline = time.monotonic() + READY_TIMEOUT
        last = "nincs válasz"
        while time.monotonic() < deadline:
            try:
                r = c.get("/health/ready")
                if r.status_code == 200:
                    break
                last = f"HTTP {r.status_code}"
            except httpx2.HTTPError as e:
                last = type(e).__name__
            time.sleep(1)
        else:
            pytest.exit(
                f"A példány nem ready: {BASE_URL}/health/ready ({last}, {READY_TIMEOUT:.0f} mp).\n"
                "  Helyben: docker compose build && docker compose up -d --wait\n"
                "  Más cím: E2E_BASE_URL=http://... uv run pytest e2e",
                returncode=1,
            )
        yield c


@pytest.fixture
def run_id() -> str:
    """Futásonként egyedi jelölő a leírásokba, hogy a fájl hash-e minden futásban új legyen."""
    return uuid.uuid4().hex[:12]
