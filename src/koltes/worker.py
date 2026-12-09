"""Háttér-worker (SPEC 3, 9.4): a job-sorból felvett CSV validálása, kategorizálása, mentése.

A napló csak job-azonosítót, állapotot és darabszámot tartalmaz, a CSV tartalmát soha (a leírások
érzékenyek lehetnek); kivételnél is csak a típusát.

Futtatás: `python -m koltes.worker`. A sort 1 másodpercenként kérdezi le. SIGTERM/SIGINT esetén
a folyamatban lévő jobot befejezi, utána kilép.
"""

import logging
import signal
import threading

from sqlalchemy.orm import Session, sessionmaker

from koltes import jobs
from koltes.csv_check import parse_csv
from koltes.db import make_engine, make_sessionmaker
from koltes.rules import Rules, categorize, load_rules

POLL_INTERVAL = 1.0

log = logging.getLogger("koltes.worker")


def process_one(factory: sessionmaker[Session], rules: Rules) -> bool:
    """Egy job feldolgozása. Visszaad: `True`, ha volt job, `False`, ha üres a sor."""
    # 1. felvétel külön tranzakcióban, hogy a sorzár ne maradjon meg feldolgozás közben
    with factory.begin() as session:
        requeued, failed = jobs.requeue_stale(session)
        if requeued or failed:
            log.warning("beragadt jobok: %d visszasorolva, %d végleg hibás", requeued, failed)
        upload = jobs.claim_next(session)
        if upload is None:
            return False
        job_id, attempt, content = upload.id, upload.attempts, upload.content
    log.info("job %s: felvéve (%d. próbálkozás)", job_id, attempt)

    try:
        result = parse_csv(content)
        with factory.begin() as session:
            if result.ok:
                items = [(row, categorize(row.description, rules)) for row in result.rows]
                ours = jobs.complete(session, job_id, attempt, rules.version, items)
                outcome = f"done, {len(items)} tétel"
            else:
                ours = jobs.fail_validation(session, job_id, attempt, result.errors)
                outcome = f"failed (validálás), {len(result.errors)} hiba"
    except Exception as exc:
        # csak a kivétel típusa: a szövege és a traceback CSV-tartalmat is hordozhat
        log.error("job %s: váratlan hiba (%s)", job_id, type(exc).__name__)
        with factory.begin() as session:
            state = jobs.retry_or_fail(session, job_id, attempt)
        log.warning("job %s: új állapot %s", job_id, state or "(már nem a miénk)")
        return True

    if ours:
        log.info("job %s: %s", job_id, outcome)
    else:
        log.warning("job %s: közben visszasorolták, az eredmény eldobva", job_id)
    return True


def run(poll_interval: float = POLL_INTERVAL) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    rules = load_rules()
    factory = make_sessionmaker(make_engine())
    stop = threading.Event()

    def request_stop(signum: int, _frame: object) -> None:
        log.info("%s: leállás a folyamatban lévő job után", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    log.info("worker indul, szabályverzió %d", rules.version)

    while not stop.is_set():
        try:
            worked = process_one(factory, rules)
        except Exception as exc:
            # pl. elérhetetlen adatbázis: nem állunk le, a következő körben újra próbáljuk.
            # Csak a típus: a láncolt kivétel szövege CSV-tartalmat is hordozhat.
            log.error("hiba a sor feldolgozásakor (%s)", type(exc).__name__)
            worked = False
        if not worked:
            stop.wait(poll_interval)
    log.info("worker leállt")


if __name__ == "__main__":
    run()
