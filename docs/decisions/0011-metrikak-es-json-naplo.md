# 0011: Metrikák és JSON-napló az alkalmazásban

- Dátum: 2026-12-11
- Állapot: elfogadva (M5/a)

## Kontextus
A SPEC 6 és 9.9 JSON-naplót kér job-azonosítóval, valamint kérés-, hiba-, késleltetés- és job-metrikákat. Az API ezeket a `/metrics`-en adja, a worker egy külön, 9100-as porton. A két SLO (SPEC 6: (a) 5xx-arány, (b) 30 mp-en belüli feldolgozás) ezekre a metrikákra épül; az SLO-k leírása az M5/d-ben jön.

## Döntés
- **Metrika-kliens:** `prometheus-client` 0.26.0 (2026-07-24). Ez a hivatalos Python-kliens, kötelező függősége nincs. A JSON-naplóhoz nem kell csomag: egy saját `logging.Formatter` elég (`src/koltes/logs.py`).
- **Egy folyamat:** az API egyetlen uvicorn-folyamat (`python -m koltes.api`, `--workers` nélkül, a Deploymentben `replicas: 1`); a worker szintén egy folyamat. A metrikák a folyamat memóriájában vannak, ezért a multiprocess-mód nem kell. Ha valaki több uvicorn-folyamatot indítana, a számlálók folyamatonként szétesnének: ehhez a `PROMETHEUS_MULTIPROC_DIR`-es multiprocess-mód kellene. A Dockerfile ezt megjegyzésben jelzi.

### Napló
- Minden sor egy JSON-objektum a standard kimeneten. Mezők: `ts` (UTC, ezredmásodperc), `level`, `logger`, `msg`, `request_id`, `job_id`; a hozzáférési sorban még `method`, `route`, `status` és `duration_ms`.
- **`request_id`:** az API middleware-je állítja be egy contextvarban. A bejövő `X-Request-ID` csak akkor marad meg, ha `[A-Za-z0-9-]`, és legfeljebb 64 karakter; egyébként új UUID lesz belőle, mert a kliens által küldött tetszőleges szöveg (sortörés, hosszú érték) ne kerüljön a naplóba. A válasz `X-Request-ID` fejlécben visszakapja.
- **Kérés és job összekötése:** új feltöltésnél az API egy sort ír, amelyben a `request_id` és a `job_id` is benne van. A worker sorainak `job_id` mezője ugyanez, így a kérésből a feldolgozásig követhető. A worker üzenetei a `job <id>:` előtagot is megtartják, olvashatóság miatt.
- **A uvicorn naplója:** a `python -m koltes.api` a uvicornt `log_config=None`, `access_log=False` beállítással indítja, így a uvicorn saját sorai is JSON-ok. A hozzáférési sort a middleware írja, sablonos `route`-tal.
- **Mi nem kerülhet a naplóba:** a CSV tartalma (leírás, összeg), a kivételek szövege és tracebackje (CSV-tartalmat hordozhat), valamint jelszó vagy kapcsolódási adat. Kivételnél csak a típusa kerül a sorba (`exc_type`). A feltöltött fájl neve sem kerül a naplóba. A `tests/test_log_privacy.py` jelölő szöveggel ellenőrzi a CSV-leírásban, a hibás CSV-ben, a kivétel szövegében és egy rossz `PGPASSWORD`-ben, a teljes JSON-kimeneten.

### Metrikák
API (`/metrics`, a 8000-es porton):
- `koltes_http_requests_total{method,route,status}`
- `koltes_http_request_duration_seconds{method,route}` hisztogram (alapértelmezett bucketek)

**`route` címke:** az útvonal sablonja (pl. `/api/uploads/{upload_id}`), a router által a `scope["route"]`-ba írt útvonalból. Így a feltöltés-azonosítók nem szaporítják a sorozatokat. Rossz metódusnál (405) is a sablon a címke; nem illeszkedő útvonalnál a fix `unmatched`, különben bárki tetszőleges számú sorozatot hozhatna létre. A kezeletlen kivétel 500-ként számít.

Worker (a 9100-as porton, `start_http_server`):
- `koltes_jobs_processed_total{outcome="done"|"validation_failed"}`
- `koltes_jobs_failed_total`: technikai hiba miatt véglegesen `failed` (a 3. próbálkozás után, vagy beragadás után)
- `koltes_jobs_retried_total`: újrasorolás váratlan hiba vagy beragadás miatt
- `koltes_job_duration_seconds`: egy feldolgozási kísérlet ideje
- `koltes_job_completion_seconds{outcome="done"|"validation_failed"|"failed"}`: a feltöltéstől a végállapotig eltelt idő. Az adatbázis órájával számolva (`clock_timestamp() - created_at`), a végállapotot író tranzakcióban, így az API és a worker órájának eltérése nem számít. A 30 mp külön bucket-határ, erre épül a (b) SLO.
- `koltes_jobs_queued`: a `queued` jobok száma, `count(*)` lekérdezéssel 5 másodpercenként

A címkék előre létrejönnek, így a `rate()` induláskor 0-t ad, nem üres eredményt.

## Következmények
- A metrikák a pod újraindulásakor nullázódnak; a Prometheus `rate`/`increase` függvényei ezt kezelik.
- A `/metrics` az API portján nyilvános, de a fürtön kívülről csak port-forwarddal érhető el (SPEC 9.7: ingress nincs). Csak összesített számokat tartalmaz, azonosítót nem.
- Helyben a `uvicorn koltes.api:app --reload` továbbra is működik, de akkor a uvicorn sorai nem JSON-ok.
