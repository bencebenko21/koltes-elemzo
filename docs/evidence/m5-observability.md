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

## 2. Grafana a fürtben (M5/c, a léptetés után)
<!-- a léptetés után: /api/health, anonim /api/search, /api/search, /api/datasources, /api/ds/query nyers kimenete -->
