"""Terhelésteszt és SLO-mérés (SPEC 9.9; docs/decisions/0013).

Állandó ütemben tölt fel egyedi tartalmú CSV-ket (kb. 80% helyes, 20% hibás, 20–500 sor), majd
a Prometheus HTTP API-n lekérdezi a két SLI-t és a darabszámokat pontosan a terhelés ablakára.
A nyers Prometheus-válaszok a --out könyvtárba kerülnek; jq nem kell.

Ablak: a terhelés kezdetétől a vége + SETTLE másodpercig. A SETTLE alatt nincs új feltöltés: a
Prometheus begyűjti az utolsó mintákat, és a sorban maradt jobok befejeződnek. A végállapotok
lekérdezése (GET /api/uploads/{id}) csak a Prometheus-lekérdezések után fut, az ablakon kívül.

Használat (a loadtest.sh port-forwardokkal hívja):
  uv run python scripts/loadtest.py --api http://localhost:18000 \
      --prometheus http://localhost:19090 --duration 2100 --rate 1 --out docs/evidence/m5-loadtest
"""

import argparse
import datetime as dt
import json
import random
import string
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

import httpx2

SETTLE = 45  # mp a terhelés után: 2-3 scrape (15 mp) és a sor kiürülése
ENV = "dev"
MACHINE = 'route!~"/metrics|/health/.*"'
WORDS = ("Bolt", "Fizetés", "Albérlet", "Mozi", "Benzin", "Étterem", "Gyógyszertár", "Villany")


def csv_content(rng: random.Random, valid: bool) -> bytes:
    """Egyedi CSV 20–500 sorral. Hibás változatban 1–3 sor szabálysértő (SPEC 9.1)."""
    token = uuid.uuid4().hex
    n = rng.randint(20, 500)
    lines = ["date,description,amount"]
    for i in range(n):
        day = dt.date(2026, 1, 1) + dt.timedelta(days=rng.randrange(365))
        word = rng.choice(WORDS)
        amount = rng.choice((-1, 1)) * rng.randint(100, 50_000_000) / 100
        lines.append(f"{day.isoformat()},{word} {token[:8]} {i},{amount:.2f}")
    if not valid:
        for _ in range(rng.randint(1, 3)):
            idx = rng.randint(1, n)
            day, desc, amount = lines[idx].split(",")
            kind = rng.choice(("date", "desc", "amount"))
            if kind == "date":
                day = "2026-13-01"
            elif kind == "desc":
                desc = " "
            else:
                amount = rng.choice(("0", "12,5x", "abc"))
            lines[idx] = f"{day},{desc},{amount}"
    return ("\n".join(lines) + "\n").encode()


def upload(client: httpx2.Client, content: bytes, request_id: str) -> tuple[int | None, str | None]:
    """Egy feltöltés, hálózati hibánál legfeljebb 3 próbálkozással. (HTTP-kód, azonosító)."""
    for attempt in range(3):
        try:
            r = client.post(
                "/api/uploads",
                files={"file": ("terheles.csv", content, "text/csv")},
                headers={"X-Request-ID": request_id},
            )
            upload_id = r.json().get("id") if r.status_code in (200, 202) else None
            return r.status_code, upload_id
        except httpx2.TransportError:
            if attempt == 2:
                return None, None
            time.sleep(1)
    return None, None


def prom_query(client: httpx2.Client, expr: str, at: float) -> dict:
    r = client.get("/api/v1/query", params={"query": expr, "time": f"{at:.3f}"})
    r.raise_for_status()
    return r.json()


def scalar(resp: dict) -> float | None:
    result = resp["data"]["result"]
    return float(result[0]["value"][1]) if result else None


def queries(window: str) -> dict[str, str]:
    e = f'env="{ENV}"'
    a5 = (
        f'sum(increase(koltes_http_requests_total{{{e},{MACHINE},status=~"5.."}}[{window}]))'
        " or vector(0)"
    )
    at = f"sum(increase(koltes_http_requests_total{{{e},{MACHINE}}}[{window}]))"
    good = (
        f'sum(increase(koltes_job_completion_seconds_bucket{{{e},outcome="done",le="30.0"}}'
        f"[{window}])) or vector(0)"
    )
    done = (
        f'sum(increase(koltes_job_completion_seconds_count{{{e},outcome="done"}}[{window}]))'
        " or vector(0)"
    )
    failed = f"sum(increase(koltes_jobs_failed_total{{{e}}}[{window}])) or vector(0)"
    sli_b = f"({good}) / (({done}) + ({failed}))"
    return {
        "sli_a_availability": f"1 - (({a5}) / {at})",
        "error_budget_a": f"(({a5}) / {at}) / (1 - 0.99)",
        "sli_b_done_within_30s": sli_b,
        "error_budget_b": f"(1 - {sli_b}) / (1 - 0.95)",
        "requests_total": at,
        "requests_5xx": a5,
        "requests_by_route_status": (
            f"sum by (route, status) (increase(koltes_http_requests_total{{{e},{MACHINE}}}"
            f"[{window}]))"
        ),
        "jobs_done_within_30s": good,
        "jobs_done": done,
        "jobs_validation_failed": (
            f'sum(increase(koltes_jobs_processed_total{{{e},outcome="validation_failed"}}'
            f"[{window}])) or vector(0)"
        ),
        "jobs_failed_technical": failed,
        "jobs_retried": f"sum(increase(koltes_jobs_retried_total{{{e}}}[{window}])) or vector(0)",
        "http_p95_seconds": (
            "histogram_quantile(0.95, sum by (le) (increase("
            f"koltes_http_request_duration_seconds_bucket{{{e},{MACHINE}}}[{window}])))"
        ),
        "job_completion_done_p95_seconds": (
            "histogram_quantile(0.95, sum by (le) (increase("
            f'koltes_job_completion_seconds_bucket{{{e},outcome="done"}}[{window}])))'
        ),
        "job_duration_p95_seconds": (
            "histogram_quantile(0.95, sum by (le) (increase("
            f"koltes_job_duration_seconds_bucket{{{e}}}[{window}])))"
        ),
        "queued_max": f"max(max_over_time(koltes_jobs_queued{{{e}}}[{window}]))",
        "targets_up_min": f'min(min_over_time(up{{{e},job=~"api|worker"}}[{window}]))',
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", required=True)
    ap.add_argument("--prometheus", required=True)
    ap.add_argument("--duration", type=float, default=2100, help="másodperc (alap: 35 perc)")
    ap.add_argument("--rate", type=float, default=1.0, help="feltöltés/másodperc")
    ap.add_argument("--invalid-ratio", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    run = "lt-" + "".join(rng.choices(string.ascii_lowercase + string.digits, k=6))

    codes: Counter[str] = Counter()
    uploads: list[tuple[str, bool]] = []  # (id, helyesnek szántuk-e)
    late = 0.0  # a legnagyobb lemaradás az ütemtervhez képest (mp)
    api = httpx2.Client(base_url=args.api, timeout=30)
    start = time.time()
    print(f"{run}: indul {dt.datetime.fromtimestamp(start, dt.UTC).isoformat()}", flush=True)
    i = 0
    while True:
        due = start + i / args.rate
        if due - start >= args.duration:
            break
        now = time.time()
        if due > now:
            time.sleep(due - now)
        else:
            late = max(late, now - due)
        valid = rng.random() >= args.invalid_ratio
        code, upload_id = upload(api, csv_content(rng, valid), f"{run}-{i}")
        codes[str(code) if code else "kliens-hiba"] += 1
        if upload_id:
            uploads.append((upload_id, valid))
        i += 1
        if i % 300 == 0:
            print(f"{run}: {i} feltöltés, kódok {dict(codes)}", flush=True)
    end_load = time.time()
    print(f"{run}: terhelés vége, {i} feltöltés; várakozás {SETTLE} mp", flush=True)
    time.sleep(SETTLE)
    end = end_load + SETTLE
    window = f"{round(end - start)}s"

    results: dict[str, float | None] = {}
    with httpx2.Client(base_url=args.prometheus, timeout=30) as prom:
        for name, expr in queries(window).items():
            resp = prom_query(prom, expr, end)
            (args.out / f"{name}.json").write_text(
                json.dumps({"query": expr, "time": end, "response": resp}, indent=2) + "\n"
            )
            if name != "requests_by_route_status":
                results[name] = scalar(resp)

    # végállapotok, az ablakon kívül
    states: Counter[str] = Counter()
    mismatch = 0
    for upload_id, valid in uploads:
        try:
            body = api.get(f"/api/uploads/{upload_id}").json()
        except httpx2.TransportError:
            states["kliens-hiba"] += 1
            continue
        status = body.get("status")
        states[status] += 1
        if status in ("done", "failed") and (status == "done") != valid:
            mismatch += 1
    api.close()

    summary = {
        "run": run,
        "env": ENV,
        "start": dt.datetime.fromtimestamp(start, dt.UTC).isoformat(),
        "end_load": dt.datetime.fromtimestamp(end_load, dt.UTC).isoformat(),
        "end_window": dt.datetime.fromtimestamp(end, dt.UTC).isoformat(),
        "window": window,
        "rate_per_s": args.rate,
        "uploads_sent": i,
        "max_schedule_lag_s": round(late, 3),
        "http_codes": dict(codes),
        "final_states": dict(states),
        "valid_invalid_mismatch": mismatch,
        "prometheus": results,
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
