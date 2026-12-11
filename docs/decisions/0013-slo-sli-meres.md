# 0013: SLO-k, SLI-definíciók, mérési módszer, hibakeret

- Dátum: 2026-12-11
- Állapot: elfogadva (M5/d1: definíciók, szabályok, dashboard, terheléses script; M5/d2: mérés, [bizonyíték](../evidence/m5-observability.md))

## Kontextus
A SPEC 6 két SLO-t ír elő: (a) az API-kérések 99%-a nem 5xx; (b) a jobok 95%-a 30 másodpercen belül elkészül. A SPEC 9.9 szerint egy terhelő script legalább 30 percig tölt fel helyes és hibás fájlokat, és az SLO-t a Prometheus lekérdezései igazolják, erre az ablakra számolva. A metrikák leírása: 0011.

## Döntés

### (a) Elérhetőség: az API-kérések 99%-a nem 5xx
- **Jó esemény:** egy kérés, amelynek a státusza nem `5..`. A kezeletlen kivétel 500-ként számít (0011).
- **Nevező:** minden API-kérés, a `/metrics` és a `/health/*` route kivételével (`route!~"/metrics|/health/.*"`). Ezek gépi forgalmak (scrape, probe), és a valódi forgalmat elnyomnák. A nem illeszkedő útvonalak (`unmatched`, 404) benne vannak: az ilyen kérés nem hiba a szolgáltatás oldalán.
- **SLI** = 1 − 5xx / összes.

### (b) Feldolgozási idő: a jobok 95%-a 30 mp-en belül `done`
- **Jó esemény:** a job `done` állapotba jut, legfeljebb 30 mp-cel a feltöltés után. Ezt a `koltes_job_completion_seconds{outcome="done"}` hisztogram méri (0011), az adatbázis órájával, a `le="30.0"` bucketben. A `prometheus_client` így írja ki a határt; a rule-teszt ezt a címkét használja.
- **Nevező:** a `done` jobok és a technikai hiba miatt véglegesen `failed` jobok (`koltes_jobs_failed_total`). A rossz esemény tehát a 30 mp fölötti `done`, vagy a technikai hiba.
- **A validálási hiba (`validation_failed`) nem számít.** Ez a feltöltött fájl hibája, nem a szolgáltatásé, és külön metrikán látszik. (Döntés: 2026-12-10.)
- **SLI** = jó / nevező.

### Hiányzó idősorok
Ha nincs 5xx vagy technikai hiba, a megfelelő sorozat nem létezik, és az osztás üres eredményt adna, nem 1-et.
- A dashboard stat-paneljei és a terheléses script egyetlen `env`-re szűrnek, ezért ott `… or vector(0)` szerepel.
- A recording rule-ok `sum by (env)` szerint csoportosítanak. A címke nélküli `vector(0)` nem illeszkedne az env-es sorokhoz, ezért ott `… or 0 * sum by (env) (<összes>)` szerepel: ez minden forgalmas env-re 0-t ad.
- A `tests/prometheus/rules_test.yml` mindkét SLI-re tartalmaz nulla-hibás esetet (1000 kérés, 0 darab 5xx → 1,0; 100 done, 0 failed → 1,0). Mutációval ellenőrizve: az `or` nélkül ezek üres eredményt adnak.
- Forgalom nélkül (0/0) az SLI nem értelmezett: NaN, illetve „No data”.

### Hibakeret
- **Felhasználás** = (1 − SLI) / (1 − cél), ahol a cél (a) esetén 0,99, (b) esetén 0,95.
- 0% = nem volt rossz esemény; 100% = a keret épp elfogyott; e fölött az SLO nem teljesül az adott ablakban.

### Mérés
- **Recording rule-ok** (`deploy/monitoring/prometheus/rules.yml`, 5 perces ablak, env-enként): a kérés- és 5xx-ráta, a két SLI, a két keretfelhasználás. A dashboard SLO-idősorai ezekből rajzolódnak.
- **Stat-panelek és a terheléses mérés** nyers `increase(…[ablak])`-ot használnak a teljes kiválasztott ablakra (`$__range`), illetve a terhelés ablakára. Így a rule-ok betöltése előtti időszakra is helyesek, és nem 5 perces átlagok átlagát mutatják.
- **`scripts/loadtest.sh` → `scripts/loadtest.py`:**
  - a dev környezeten, port-forwarddal; alapból 1 feltöltés/mp, 35 percig;
  - egyedi CSV-k 20–500 sorral, kb. 20% szándékosan hibás;
  - az ablak a terhelés kezdetétől a vége + 45 mp-ig tart. Ennyi idő kell, hogy a Prometheus begyűjtse az utolsó mintákat (15 mp-es scrape), és a sorban maradt jobok befejeződjenek; ekkor már nincs új feltöltés;
  - a lekérdezések `time=<ablak vége>` és `[<ablak hossza>s]` paraméterrel mennek, a nyers JSON a `docs/evidence/m5-loadtest/` alá kerül;
  - a végállapotok lekérdezése (`GET /api/uploads/{id}`) az ablak után fut, ezért nem számít bele az (a) SLI-be.
- **Az `increase` extrapolál:** a mintavételi pontokból az ablak széleire becsül, ezért a darabszámok nem egészek és kissé eltérhetnek a kliens számaitól. Egy 135 mp-es helyi próbán 180 feltöltésből 182,25 lett. Az arányokra (SLI) ez alig hat; a kliens saját számai (`summary.json`) ellenőrzésként mellettük szerepelnek.
- **Ellenőrzés:** a `scripts/check-monitoring.sh` futtatja a `promtool check config`-ot, a `test rules`-t és a dashboard-lekérdezések ellenőrzését. A CI-ban a `test` job egy lépése.

## Mérési eredmény (M5/d2, 2026-12-11)
A dev környezeten, 2144 s-os ablakban (21:04:29Z – 21:40:13Z), 2100 feltöltéssel (1/s, kb. 20% hibás):

| SLO | SLI | Cél | Hibakeret-felhasználás |
|---|---|---|---|
| (a) nem 5xx | 1,0 (0 darab 5xx / 2108,77 kérés) | 99% | 0% |
| (b) 30 mp-en belül done | 1,0 (1686,01 / 1686,01) | 95% | 0% |

- Mindkét SLO teljesült. A done jobok p95 befejezési ideje 0,97 s, a legnagyobb sorhossz 2.
- A mérés a (b) SLO határát nem kereste; ahhoz emelt ütemű futás kellene.
- Részletek és nyers kimenet: [m5-observability.md, 3. rész](../evidence/m5-observability.md).

## Következmények
- Ha egy SLO a mérésen nem teljesül, a célt nem módosítjuk: a bizonyíték leírja, és javítást javasol.
- Riasztás (burn-rate alert) nincs: Alertmanager nélkül nincs hová küldeni. A keretfelhasználás a dashboardon látszik.
- A recording rule-ok csak a betöltésük után számolnak; a stat-panelek nyers lekérdezése ettől független.
