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
