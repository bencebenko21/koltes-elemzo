"""Háttér-worker (SPEC 3, 9.4): a job-sorból felvett CSV validálása, kategorizálása, mentése.

A napló JSON (koltes.logs): job-azonosító, állapot és darabszám, a CSV tartalma soha (a leírások
érzékenyek lehetnek); kivételnél is csak a típusa.

Metrikák a 9100-as porton (SPEC 9.9; docs/decisions/0011).

Futtatás: `python -m koltes.worker`. A sort 1 másodpercenként kérdezi le. SIGTERM/SIGINT esetén
a folyamatban lévő jobot befejezi, utána kilép.
"""

import logging
import signal
import threading
import time
import uuid

from prometheus_client import Counter, Gauge, Histogram, start_http_server
from sqlalchemy.orm import Session, sessionmaker

from koltes import jobs
from koltes.csv_check import parse_csv
from koltes.db import make_engine, make_sessionmaker
from koltes.logs import job_id_var, setup_logging
from koltes.rules import Rules, categorize, load_rules

POLL_INTERVAL = 1.0
METRICS_PORT = 9100
QUEUE_REFRESH = 5.0  # a sorhossz-gauge frissítése ennyi másodpercenként

log = logging.getLogger("koltes.worker")

JOBS_PROCESSED = Counter(
    "koltes_jobs_processed_total", "Végállapotba jutott jobok (done, validálási hiba)", ["outcome"]
)
JOBS_FAILED = Counter(
    "koltes_jobs_failed_total", "Technikai hiba miatt véglegesen failed jobok (SPEC 9.4)"
)
JOBS_RETRIED = Counter(
    "koltes_jobs_retried_total", "Újra sorba állított jobok (váratlan hiba vagy beragadás)"
)
JOB_DURATION = Histogram(
    "koltes_job_duration_seconds",
    "Egy feldolgozási kísérlet ideje (felvételtől a mentésig)",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
# a feltöltéstől a végállapotig; a 30 mp külön határ, erre épül a (b) SLO
JOB_COMPLETION = Histogram(
    "koltes_job_completion_seconds",
    "A feltöltéstől a végállapotig eltelt idő (az adatbázis órája szerint)",
    ["outcome"],
    buckets=(1, 2, 5, 10, 15, 20, 30, 45, 60, 120, 300, 600),
)
JOBS_QUEUED = Gauge("koltes_jobs_queued", "Sorban álló (queued) jobok száma")

DONE, VALIDATION_FAILED, FAILED = "done", "validation_failed", "failed"
# a címkék előre létrejönnek, így a rate() induláskor is 0-t ad, nem üres eredményt
for _outcome in (DONE, VALIDATION_FAILED):
    JOBS_PROCESSED.labels(_outcome)
for _outcome in (DONE, VALIDATION_FAILED, FAILED):
    JOB_COMPLETION.labels(_outcome)


def process_one(factory: sessionmaker[Session], rules: Rules) -> bool:
    """Egy job feldolgozása. Visszaad: `True`, ha volt job, `False`, ha üres a sor."""
    # 1. felvétel külön tranzakcióban, hogy a sorzár ne maradjon meg feldolgozás közben
    with factory.begin() as session:
        requeued, failed = jobs.requeue_stale(session)
        if requeued or failed:
            log.warning("beragadt jobok: %d visszasorolva, %d végleg hibás", requeued, failed)
            JOBS_RETRIED.inc(requeued)
            JOBS_FAILED.inc(failed)
        upload = jobs.claim_next(session)
        if upload is None:
            return False
        job_id, attempt, content = upload.id, upload.attempts, upload.content
    token = job_id_var.set(str(job_id))
    try:
        log.info("job %s: felvéve (%d. próbálkozás)", job_id, attempt)
        _process(factory, rules, job_id, attempt, content)
    finally:
        job_id_var.reset(token)
    return True


def _process(
    factory: sessionmaker[Session], rules: Rules, job_id: uuid.UUID, attempt: int, content: bytes
) -> None:
    start = time.perf_counter()
    try:
        result = parse_csv(content)
        with factory.begin() as session:
            if result.ok:
                items = [(row, categorize(row.description, rules)) for row in result.rows]
                ours = jobs.complete(session, job_id, attempt, rules.version, items)
                outcome, detail = DONE, f"done, {len(items)} tétel"
            else:
                ours = jobs.fail_validation(session, job_id, attempt, result.errors)
                outcome = VALIDATION_FAILED
                detail = f"failed (validálás), {len(result.errors)} hiba"
            age = jobs.age_seconds(session, job_id) if ours else None
    except Exception as exc:
        # csak a kivétel típusa: a szövege és a traceback CSV-tartalmat is hordozhat
        log.error("job %s: váratlan hiba (%s)", job_id, type(exc).__name__)
        with factory.begin() as session:
            state = jobs.retry_or_fail(session, job_id, attempt)
            age = jobs.age_seconds(session, job_id) if state == FAILED else None
        JOB_DURATION.observe(time.perf_counter() - start)
        if state == "queued":
            JOBS_RETRIED.inc()
        elif state == FAILED:
            JOBS_FAILED.inc()
            JOB_COMPLETION.labels(FAILED).observe(age)
        log.warning("job %s: új állapot %s", job_id, state or "(már nem a miénk)")
        return

    JOB_DURATION.observe(time.perf_counter() - start)
    if ours:
        JOBS_PROCESSED.labels(outcome).inc()
        JOB_COMPLETION.labels(outcome).observe(age)
        log.info("job %s: %s", job_id, detail)
    else:
        log.warning("job %s: közben visszasorolták, az eredmény eldobva", job_id)


def refresh_queue_gauge(factory: sessionmaker[Session]) -> None:
    with factory() as session:
        JOBS_QUEUED.set(jobs.queued_count(session))


def tick(factory: sessionmaker[Session], rules: Rules) -> bool:
    """Egy kör: egy job; hibánál (pl. elérhetetlen adatbázis) napló, és a worker fut tovább."""
    try:
        return process_one(factory, rules)
    except Exception as exc:
        # Csak a típus: a láncolt kivétel szövege CSV-tartalmat is hordozhat.
        log.error("hiba a sor feldolgozásakor (%s)", type(exc).__name__)
        return False


def run(poll_interval: float = POLL_INTERVAL) -> None:
    setup_logging()
    rules = load_rules()
    factory = make_sessionmaker(make_engine())
    stop = threading.Event()

    def request_stop(signum: int, _frame: object) -> None:
        log.info("%s: leállás a folyamatban lévő job után", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    start_http_server(METRICS_PORT)
    log.info("worker indul, szabályverzió %d, metrikák a %d-es porton", rules.version, METRICS_PORT)

    next_refresh = 0.0
    while not stop.is_set():
        if time.monotonic() >= next_refresh:
            try:
                refresh_queue_gauge(factory)
            except Exception as exc:
                log.error("sorhossz lekérdezése sikertelen (%s)", type(exc).__name__)
            next_refresh = time.monotonic() + QUEUE_REFRESH
        if not tick(factory, rules):
            stop.wait(poll_interval)
    log.info("worker leállt")


if __name__ == "__main__":
    run()
