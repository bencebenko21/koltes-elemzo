# M5 bizonyíték: megfigyelhetőség (metrikák, napló, dashboard, SLO)

- Mérföldkő: M5 („Kész, ha”: a dashboard valós adatot mutat; SPEC 7, 9.9)
- Döntések: [0011](../decisions/0011-metrikak-es-json-naplo.md) (metrikák, napló), [0012](../decisions/0012-prometheus-monitoring.md) (Prometheus, Grafana, külső image-ek)
- Jelszó, token és session ebben a fájlban nincs. A Grafana-hívások jelszava egy shellváltozóban maradt, és név szerint (`-e NÉV`) jutott a hívó folyamathoz; a kimenetek a Grafana válaszai, amelyekben jelszó nem szerepel.

## 1. Grafana provisioning, helyi próba (M5/c, a merge előtt), 2026-12-11
Ugyanazokkal a fájlokkal és beállításokkal, mint a `deploy/monitoring/grafana.yaml`:
- `docker run --read-only --user 472:472 --cap-drop ALL --security-opt no-new-privileges`, tmpfs a `/var/lib/grafana` és a `/tmp` alatt;
- a három provisioning-fájl csak olvashatóan csatolva;
- kijárat nélküli `--internal` Docker-hálózat.

Az API-hívások egy, a Grafana hálózati névterében futó Python-konténerből mentek (`--network container:…`). Nyers kimenet:

```
### health GET /api/health -> 200
{
  "database": "ok",
  "version": "13.3.2",
  "commit": "bd754986872f554d30a147ebd605a7fe15881a28"
}

### search anonim GET /api/search -> 401
{"extra":null,"message":"Unauthorized","messageId":"auth.unauthorized","statusCode":401,"traceID":""}


### search GET /api/search -> 200
[{"id":1272107795816448,"uid":"koltes","orgId":1,"title":"Költéselemző","uri":"db/kolteselemzo","url":"/d/koltes/kolteselemzo","slug":"","type":"dash-db","tags":["koltes"],"isStarred":false,"description":"Forrás: deploy/monitoring/dashboards/koltes.json (Git). SPEC 9.9; docs/decisions/0011, 0012.","sortMeta":0,"isDeleted":false}]

### datasources GET /api/datasources -> 200
[{"id":1,"uid":"prometheus","orgId":1,"name":"Prometheus","type":"prometheus","typeName":"Prometheus","typeLogoUrl":"public/plugins/prometheus/img/prometheus_logo.svg","access":"proxy","url":"http://prometheus.monitoring.svc.cluster.local:9090","user":"","database":"","basicAuth":false,"isDefault":true,"jsonData":{},"readOnly":true}]

```

- Memória (`docker stats --no-stream`): induláskor `277.6MiB / 512MiB`, az API-hívások után 5 mp-enként `277.7MiB`, `277.9MiB`, `277.7MiB`. A határ 300 Mi volt, így a limit 512Mi maradt.
- Kimenő hívás: a naplóban (1950 sor) nincs `error` szintű sor, és nincs `dial tcp` vagy `lookup` sem; a `warn` sorok migrációs és belső keresési üzenetek.
- Ellenpróba ugyanazon a hálózaton a kimenő hívásokat tiltó kapcsolók nélkül: a Grafana a grafana.com-ot próbálta elérni, például:
  ```
  logger=grafana.update.checker level=error msg="Update check failed" error="failed to get stable version from grafana.com: Get \"https://grafana.com/api/grafana/versions/stable\": dial tcp: lookup grafana.com on 127.0.0.11:53: serv…
  logger=plugin.backgroundinstaller level=error msg="Failed to get plugin info" pluginId=cloudwatch error="Get \"https://grafana.com/api/plugins/cloudwatch/versions\": dial tcp: lookup grafana.com on 127.0.0.11:53: server misbehavin…
  ```

## 2. Grafana a fürtben (M5/c, a léptetés után), 2026-12-11
- A main: `f581c1d` (M5/c), a bot-commit `ed5a23e deploy(dev): sha-f581c1d`. A main `ci` `48862144003` zöld (`test`, `e2e`, `image`, `deploy-dev`, `external-images`; a `release` és a `deploy-prod` kimaradt).
- `external-images` naplója:
  ```
  == grafana/grafana:13.3.2@sha256:81556409ba48b2b922e0adb69a2511337d8ba7578f11962eefa6149a2d815101
  == postgres:18.7-trixie@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328
  INFO	Some vulnerabilities have been ignored/suppressed. Use the "--show-suppressed" flag to display them.
  == prom/prometheus:v3.16.0@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06
  OK   3 külső image, kritikus javítható sebezhetőség nincs
  ```
  Az elnyomott találat a `.trivyignore.yaml` egyetlen bejegyzése (CVE-2025-68121, Postgres `gosu`, 0012).
- 2026-12-11T19:56:20Z, `kubectl -n argocd get applications`:
  ```
  NAME                SYNC     HEALTH    REV
  koltes-dev          Synced   Healthy   ed5a23e28d42a6ff2580fa0c94c0983b5ed10574
  koltes-monitoring   Synced   Healthy   ed5a23e28d42a6ff2580fa0c94c0983b5ed10574
  koltes-prod         Synced   Healthy   ed5a23e28d42a6ff2580fa0c94c0983b5ed10574
  ```
- `kubectl -n monitoring get pods`:
  ```
  NAME                          READY   RESTARTS   START                  IMG
  grafana-584448b7b4-4t4sg      true    0          2026-12-11T19:49:50Z   grafana/grafana:13.3.2@sha256:81556409ba48b2b922e0adb69a2511337d8ba7578f11962eefa6149a2d815101
  prometheus-54cc7cbcbc-5fc4g   true    0          2026-12-11T19:34:55Z   prom/prometheus:v3.16.0@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06
  ```
- A Grafana API (`kubectl -n monitoring port-forward svc/grafana 13000:3000`), 2026-12-11T19:56:37Z.
  - A jelszó a `grafana-admin` Secretből egy környezeti változóba került, onnan a hívó Python-folyamat Basic auth fejlécébe; nem került kiírásra.
  - A `ds/query` a dashboard „Kérés/s státusz szerint” paneljének (id 2) lekérdezése, `$env`=`dev`; a `$__rate_interval`-t a Grafana helyettesítette (`executedQueryString`).

  Nyers kimenet:

```
### health GET /api/health -> 200
{
  "database": "ok",
  "version": "13.3.2",
  "commit": "bd754986872f554d30a147ebd605a7fe15881a28"
}

### search anonim GET /api/search -> 401
{"extra":null,"message":"Unauthorized","messageId":"auth.unauthorized","statusCode":401,"traceID":""}


### search GET /api/search -> 200
[{"id":1274122392862720,"uid":"koltes","orgId":1,"title":"Költéselemző","uri":"db/kolteselemzo","url":"/d/koltes/kolteselemzo","slug":"","type":"dash-db","tags":["koltes"],"isStarred":false,"description":"Forrás: deploy/monitoring/dashboards/koltes.json (Git). SPEC 9.9; docs/decisions/0011, 0012.","sortMeta":0,"isDeleted":false}]

### datasources GET /api/datasources -> 200
[{"id":1,"uid":"prometheus","orgId":1,"name":"Prometheus","type":"prometheus","typeName":"Prometheus","typeLogoUrl":"public/plugins/prometheus/img/prometheus_logo.svg","access":"proxy","url":"http://prometheus.monitoring.svc.cluster.local:9090","user":"","database":"","basicAuth":false,"isDefault":true,"jsonData":{},"readOnly":true}]

### ds/query POST /api/ds/query
kérés: {"queries": [{"refId": "A", "datasource": {"type": "prometheus", "uid": "prometheus"}, "expr": "sum by (status) (rate(koltes_http_requests_total{env=\"dev\"}[$__rate_interval]))", "range": true, "intervalMs": 60000, "maxDataPoints": 5}], "from": "now-5m", "to": "now"}
-> 200
{"results":{"A":{"status":200,"frames":[{"schema":{"refId":"A","meta":{"type":"timeseries-multi","typeVersion":[0,1],"custom":{"calculatedMinStep":60000,"resultType":"matrix"},"executedQueryString":"Expr: sum by (status) (rate(koltes_http_requests_total{env=\"dev\"}[1m15s]))\nStep: 1m0s"},"fields":[{"name":"Time","type":"time","typeInfo":{"frame":"time.Time"},"config":{"interval":60000}},{"name":"Value","type":"number","typeInfo":{"frame":"float64"},"labels":{"status":"200"},"config":{"displayNameFromDS":"{status=\"200\"}"}}]},"data":{"values":[[1797018660000,1797018720000,1797018780000,1797018840000,1797018900000,1797018960000],[0.3666666666666667,0.3666666666666667,0.3666666666666667,0.3666666666666667,0.35000000000000003,0.3666666666666667]]}}]}}}
```

- A `ds/query` válasza valós adat: a dev API az utolsó 5 percben kb. 0,37 kérés/s-ot kapott, mind `status="200"`. Ez a Kubernetes-probe-ok és a Prometheus scrape-forgalma.

## 3. SLO-mérés terheléssel a deven (M5/d2), 2026-12-11
Definíciók és módszer: [0013](../decisions/0013-slo-sli-meres.md).

**Előkészítés**
- A main: `c462724` (M5/d1) és `a7e1687` (CI-javítás); bot-commit `029d92c deploy(dev): sha-a7e1687`. A main `ci` `48874322177` zöld.
- 21:03:56Z: a `koltes-dev`, `koltes-monitoring` és `koltes-prod` `Synced Healthy` az `029d92c`-n. A Prometheus és a Grafana 21:03:06Z-kor újraindult (új ConfigMap), a dev api és worker 21:01:27Z-kor (`sha-a7e1687…`).
- 21:04:13Z, `/api/v1/rules`: a `koltes-slo` csoport (`/etc/prometheus/rules.yml`), mind a 8 rule `health: ok`, hiba nélkül. A `koltes:*{env="dev"}` sorok léteztek; a ráták 0-t adtak, az SLI- és keretsorok `NaN`-t, mert az újraindulás óta nem volt gépi forgalmon kívüli kérés és job (0/0, 0013).
- A dev DB a terhelés előtt (21:04:21Z, `kubectl exec db-0 -- psql …`):
  ```
 db_meret |  bajt   
----------+---------
 7998 kB  | 8189631
(1 row)

      tabla      | sorok_becsult | meret 
-----------------+---------------+-------
 uploads         |             4 | 64 kB
 transactions    |            13 | 48 kB
 alembic_version |             0 | 24 kB
(3 rows)

 uploads | transactions 
---------+--------------
      12 |           39
(1 row)
  ```

**Futtatás**
```bash
scripts/loadtest.sh docs/evidence/m5-loadtest     # alapértékek: --duration 2100 --rate 1 --invalid-ratio 0.2
```
- A terhelés 21:04:29Z és 21:39:28Z között futott, 1 feltöltés/mp. Az ablak vége 21:40:13Z (+45 mp), a hossza **2144 s**.
- A lekérdezések `time=1797025213.777` (= 21:40:13Z), `[2144s]` paraméterrel mentek.
- A Prometheus port-forwardja induláskor egyszer újraindult (21:04:27Z), a futás alatt egyszer sem. A deven a futás alatt más kísérlet nem volt.
- A nyers Prometheus-válaszok (lekérdezés, idő, válasz) a [m5-loadtest/](m5-loadtest/) alatt vannak, lekérdezésenként egy fájl. A kliens összesítője (`summary.json`):

```json
{
  "run": "lt-rdkoo3",
  "env": "dev",
  "start": "2026-12-11T21:04:29.770571+00:00",
  "end_load": "2026-12-11T21:39:28.776680+00:00",
  "end_window": "2026-12-11T21:40:13.776680+00:00",
  "window": "2144s",
  "rate_per_s": 1.0,
  "uploads_sent": 2100,
  "max_schedule_lag_s": 0.0,
  "http_codes": {
    "202": 2100
  },
  "final_states": {
    "done": 1684,
    "failed": 416
  },
  "valid_invalid_mismatch": 0,
  "prometheus": {
    "sli_a_availability": 1.0,
    "error_budget_a": 0.0,
    "sli_b_done_within_30s": 1.0,
    "error_budget_b": 0.0,
    "requests_total": 2108.769953051643,
    "requests_5xx": 0.0,
    "jobs_done_within_30s": 1686.0093896713613,
    "jobs_done": 1686.0093896713613,
    "jobs_validation_failed": 415.7145539906103,
    "jobs_failed_technical": 0.0,
    "jobs_retried": 0.0,
    "http_p95_seconds": 0.014835168172062452,
    "job_completion_done_p95_seconds": 0.9708663819402074,
    "job_duration_p95_seconds": 0.048309790550414025,
    "queued_max": 2.0,
    "targets_up_min": 1.0
  }
}
```

**Eredmény**

| SLO | SLI az ablakra | Cél | Hibakeret-felhasználás | Teljesül? |
|---|---|---|---|---|
| (a) az API-kérések nem 5xx aránya | **1,0** (0 darab 5xx / 2108,77 kérés) | 99% | **0%** | igen |
| (b) 30 mp-en belül `done` | **1,0** (1686,01 / (1686,01 + 0)) | 95% | **0%** | igen |

- **(a):** 5xx-sorozat nem létezett, ezért a lekérdezés az `or vector(0)` ágon 0-t kapott, nem üres eredményt. A route-onkénti bontás (`requests_by_route_status.json`): `/api/uploads 202` 2107,76; `unmatched 404` 0; `/` 200 1,01.

  Ez az egy `GET /` nem a scripttől jött: a futás alatt valaki megnyitotta a dev főoldalát. Az SLI-be belefér (200).
- **(b):** a done jobok p95 befejezési ideje a feltöltéstől **0,97 s**, a feldolgozásé 0,048 s. A legnagyobb sorhossz 2; technikai hiba és újrapróbálás nem volt; a dev api és worker target végig `up` volt (`min_over_time(up)` = 1).
- **Kliens és szerver összevetése:**
  - a kliens 2100 feltöltést küldött, mind 202;
  - végállapot: 1684 `done` és 416 `failed`; egyetlen fájl sem lett más, mint aminek szántuk (`valid_invalid_mismatch` 0);
  - a Prometheus `increase`-e 2108,77 kérést, 1686,01 done és 415,71 validálási hibát ad. Az eltérés az ablak széleinek extrapolációja (0013); az arányokat nem érinti.
- A recording rule-ok a terhelés alatt számot adtak. 21:39:00Z-kor: `koltes:http_requests:rate5m` 1,0/s, az 5xx-ráta 0, a `koltes:sli_availability:ratio_rate5m` 1, a `koltes:sli_jobs_30s:ratio_rate5m` 1, mindkét keretfelhasználás 0. Az (a) rule minimuma a betöltéstől (21:03) 21:40-ig 1 (`min_over_time(…[1h])` 21:40-kor; a betöltés előtt nincs minta).
- **A dev DB a terhelés után** (21:40:41Z): 7998 kB-ról 77 MB-ra nőtt (+73 MB). Az `uploads` +2100, a `transactions` 441 215 sor; a `df` a node lemezét mutatja, mert a kind `local-path` tárolója a 1Gi-s PVC-t nem kényszeríti ki.
  ```
 db_meret |   bajt   
----------+----------
 77 MB    | 81237695
(1 row)

      tabla      | sorok_becsult | meret 
-----------------+---------------+-------
 transactions    |        441215 | 58 MB
 uploads         |          2112 | 11 MB
 alembic_version |             0 | 24 kB
(3 rows)

 uploads | transactions 
---------+--------------
    2112 |       441215
(1 row)

 status | failure_kind | count 
--------+--------------+-------
 done   |              |  1693
 failed | validation   |   419
(2 rows)
  ```

**Értékelés:** mindkét SLO teljesült, nagy tartalékkal. Ez a terhelés viszont szerény volt: 1 feltöltés/mp, egy worker, a sor legfeljebb 2 job hosszú. A worker egy jobbal kb. 0,05 s alatt végez, így elméletileg nagyságrendekkel nagyobb ütemet is bírna, de a (b) SLO határát ez a mérés nem kereste. Ha a határ is kell, egy későbbi futás emelt `--rate`-tel (pl. 5–10/s) megmutatja, mikor nő a sor a 30 mp-es határ fölé. Javítás nem szükséges.

**Képernyőmentés** (a felhasználó készítette): a Grafana „Költéselemző” dashboardja, `env=dev`.
- **A „Last 1 hour” (UTC) ablakban, a terhelés közben készült**, kb. 21:33-kor. A kép tehát kb. 20:33–21:33-at mutatja, nem a teljes mérési ablakot (21:04:29Z–21:40:13Z). Az SLO-sor stat-paneljei ezért erre az egy órára számolnak; az ablakra vonatkozó, mérvadó értékek a fenti nyers lekérdezésekben vannak.
- **Amit a kép mutat:**
  - az SLO-sor: (a) 100,00%, keret 0,00%; (b) 100,00%, keret 0,00%. Mindkét SLI-idősor végig 100%;
  - kb. 1 kérés/s `202`;
  - a jobok percenként: done kb. 45, validation_failed kb. 10–15;
  - a feltöltéstől done-ig eltelt idő p95-ön kb. 1 s;
  - a sorhossz 1 körül; az `api` és a `worker` `up`.
- **Hiba a dashboardon:** az „5xx-arány” panel „No data”-t mutat, mert a lekérdezéséből kimaradt az `or vector(0)`, így 5xx nélkül üres. 0%-ot kellene mutatnia. Javítás az M5/e-ben.

![A Költéselemző dashboard a terhelés közben (env=dev, Last 1 hour UTC)](m5-dashboard.png)

**Nyers lekérdezés-kimenet, a két SLI:**
```json
{
  "query": "1 - ((sum(increase(koltes_http_requests_total{env=\"dev\",route!~\"/metrics|/health/.*\",status=~\"5..\"}[2144s])) or vector(0)) / sum(increase(koltes_http_requests_total{env=\"dev\",route!~\"/metrics|/health/.*\"}[2144s])))",
  "time": 1797025213.7766805,
  "response": {
    "status": "success",
    "data": {
      "resultType": "vector",
      "result": [
        {
          "metric": {},
          "value": [
            1797025213.777,
            "1"
          ]
        }
      ]
    }
  }
}
```
```json
{
  "query": "(sum(increase(koltes_job_completion_seconds_bucket{env=\"dev\",outcome=\"done\",le=\"30.0\"}[2144s])) or vector(0)) / ((sum(increase(koltes_job_completion_seconds_count{env=\"dev\",outcome=\"done\"}[2144s])) or vector(0)) + (sum(increase(koltes_jobs_failed_total{env=\"dev\"}[2144s])) or vector(0)))",
  "time": 1797025213.7766805,
  "response": {
    "status": "success",
    "data": {
      "resultType": "vector",
      "result": [
        {
          "metric": {},
          "value": [
            1797025213.777,
            "1"
          ]
        }
      ]
    }
  }
}
```

## 4. Kérés és job összekötése a naplóban, 2026-12-11
A terhelés után (21:40:57Z) egy feltöltés a dev ellen saját `X-Request-ID`-vel (port-forward `svc/api 18001:80`). A naplósorok szűrése Python-egysorossal, `jq` nélkül. Az API sora a `request_id` mellett a `job_id`-t is tartalmazza; a worker ugyanezzel a `job_id`-vel naplóz:

```
$ curl -s -H "X-Request-ID: m5-naplominta-1" -F file=@naplominta.csv localhost:18001/api/uploads
{"id":"d3891c8b-85db-4142-8645-d51f93441c5c","status":"queued"}
$ curl -s localhost:18001/api/uploads/d3891c8b-85db-4142-8645-d51f93441c5c
{"id":"d3891c8b-85db-4142-8645-d51f93441c5c","status":"done","attempts":1,"rules_version":1,"created_at":"2026-12-11T21:40:57.194476+00:00","errors":[]}

$ kubectl --context kind-koltes -n dev logs deploy/api -c api | python3 -c 'import json,sys; [print(l,end="") for l in sys.stdin if json.loads(l).get("request_id")=="m5-naplominta-1"]'
{"ts": "2026-12-11T21:40:57.207+00:00", "level": "INFO", "logger": "koltes.api", "msg": "feltöltés: created", "request_id": "m5-naplominta-1", "job_id": "d3891c8b-85db-4142-8645-d51f93441c5c"}
{"ts": "2026-12-11T21:40:57.207+00:00", "level": "INFO", "logger": "koltes.access", "msg": "POST /api/uploads 202", "request_id": "m5-naplominta-1", "job_id": null, "method": "POST", "route": "/api/uploads", "status": 202, "duration_ms": 14.6}

$ kubectl --context kind-koltes -n dev logs deploy/worker | python3 -c 'import json,sys; [print(l,end="") for l in sys.stdin if json.loads(l).get("job_id")=="d3891c8b-85db-4142-8645-d51f93441c5c"]'
{"ts": "2026-12-11T21:40:57.572+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job d3891c8b-85db-4142-8645-d51f93441c5c: felvéve (1. próbálkozás)", "request_id": null, "job_id": "d3891c8b-85db-4142-8645-d51f93441c5c"}
{"ts": "2026-12-11T21:40:57.576+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job d3891c8b-85db-4142-8645-d51f93441c5c: done, 2 tétel", "request_id": null, "job_id": "d3891c8b-85db-4142-8645-d51f93441c5c"}
```
