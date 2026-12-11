# 0012: Prometheus és Grafana a monitoring namespace-ben, Helm nélkül; külső image-ek vizsgálata

- Dátum: 2026-12-11
- Állapot: elfogadva (M5/b: Prometheus; M5/c: Grafana és dashboard)

## Kontextus
A SPEC 9.9 szerint a Prometheus és a Grafana sima manifestből (Helm nélkül) fut, a `monitoring` namespace-ben. Egyetlen példány figyeli a `dev` és a `prod` környezetet. A SPEC 9.7 szerint a verziók a `scripts/versions.env`-ben vannak rögzítve, a SPEC 9.8 szerint pedig kritikus, javítható sebezhetőségnél a CI elbukik. A metrikák leírása: 0011.

## Döntés
- **Manifestek:** `deploy/monitoring/` (Kustomize, `namespace: monitoring`):
  - `prometheus.yaml`: PVC 2Gi, Deployment, Service;
  - a konfiguráció a `prometheus/prometheus.yml` fájlban, `configMapGenerator`-ral. Így a `promtool check config` a nyers fájlt ellenőrzi, és a konfigurációváltozáskor a hash-utótag miatt újraindul a pod.
- **Image:** `prom/prometheus:v3.16.0@sha256:e0498764…` (2026-11-05), a digest a registryből jön (multi-arch index).
  - Ez a legfrissebb, legalább 7 napos stabil kiadás. A v3.17.0 és a v3.13.7 friss; a v3.13.6 nincs a Docker Hubon.
  - A `versions.env` `PROMETHEUS_IMAGE` sora és a manifest egyezését a `tests/test_deploy_versions.py` ellenőrzi.
- **Statikus célok Kubernetes-felderítés helyett:** `api.{dev,prod}.svc.cluster.local:80` és `worker-metrics.{dev,prod}.svc.cluster.local:9100`, `env` és `namespace` címkével.
  - Így nem kell ClusterRole, és a podba nem kerül ServiceAccount-token (`automountServiceAccountToken: false`).
  - Hátrány: több replika esetén a Service mögötti podok egy célba mosódnának össze. Most mindegyikből egy fut. Ha ez változik, át kell térni a `kubernetes_sd_configs`-ra, olvasási jogú Role-lal.
- **Tárolás:**
  - 7 nap és legfeljebb 1500 MB megőrzés a 2Gi-s PVC-n;
  - `Recreate` stratégia, mert a ReadWriteOnce kötetet és a TSDB-zárat egyszerre csak egy pod használhatja.
- **Keményítés, a meglévőkkel azonos:**
  - uid/gid 65534 és `fsGroup: 65534`, `runAsNonRoot`, seccomp RuntimeDefault;
  - `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, drop ALL;
  - requests 100m / 256Mi, memória-limit 1Gi.

  A kind `local-path` tárolója hostPath-alapú, és nem állítja be az `fsGroup` szerinti tulajdonost. A mappa 0777-es, így írható, de az `fsGroup` itt hatástalan; más tárolóosztálynál számít. Helyi `docker run --read-only --user 65534:65534 --cap-drop ALL` próbával a Prometheus elindult, és csak a `/prometheus` alá írt.
- **Argo CD:** `deploy/argocd/app-monitoring.yaml` (`koltes-monitoring`), a dev és a prod Applicationnel azonos beállításokkal, plusz `ServerSideApply=true`. Erre az M5/c nagy dashboard-ConfigMapje miatt van szükség, mert a kliensoldali apply annotációja nem fér el. A bootstrap 5. lépése hozza létre a `monitoring` namespace-t és az Applicationt.
- **A worker metrikaportja:** a base `worker` Deploymentje kap egy `containerPort: 9100` (`metrics`) portot, és létrejön egy `worker-metrics` Service.

### A base változása a prodba is kimegy
A prod overlay a main `deploy/base`-ét használja (0010), ezért a main-re léptetéskor a prodban is két dolog változik:
- **A prod worker rolling-újraindul.** A pod-sablonba bekerül a 9100-as port, és ez új ReplicaSetet hoz létre. A `v0.1.0` image-dzsel indul újra; kód nem változik, mert a kód csak taggel kerül prodba. A worker SIGTERM-re befejezi a folyamatban lévő jobot (SPEC 9.4).
- **Létrejön a prod `worker-metrics` Service.**

`kubectl diff -k deploy/overlays/prod` szerint más valódi változás nincs (az api, a db és a ConfigMap változatlan). A léptetés után lefut a prod E2E; az eredményét az AI-napló rögzíti.

A prod `api` és `worker` célja a `v0.3.0`-ig `down` állapotban lesz. A `v0.1.0`-ban nincs `/metrics` (404), és a 9100-as porton nem figyel semmi. Ez a 0010-ben választott felépítés következménye.

**Lezárva (2026-12-11):** a `v0.3.0` prod podjai 22:17:08Z-kor indultak. Mindkét prod célpont utoljára 22:17:15Z-kor volt `down`, először 22:17:30Z-kor `up` (15 mp-es felbontás; [M5 bizonyíték](../evidence/m5-observability.md), 5. rész).

### Külső image-ek Trivy-vizsgálata külön, nem blokkoló jobban
- A `scripts/scan-external-images.sh` a `deploy/` alatti összes digestre rögzített image-et vizsgálja: `CRITICAL`, `--ignore-unfixed`, `--image-src remote`. Ezek most a Postgres és a Prometheus, az M5/c-től a Grafana is. A CI-ban a `ci.yml` `external-images` jobja futtatja, push-ra és PR-re; tagre nem, mert a kiadás nem változtat a deploy/ image-ein.
- **Miért nem blokkol:** egyetlen job sem függ tőle, ezért a `test → e2e → image → deploy-dev` lánc nélküle is lefut.
  - A saját image-ünket az `image` job továbbra is blokkolóan vizsgálja.
  - Egy külső image-ben bármikor megjelenhet egy új CVE, a mi változásunktól függetlenül. Ha ez blokkolna, egy sürgős saját javítás sem jutna ki, pedig a külső image cseréje külön döntés: legalább 7 napos verzió kell, és vizsgálni kell a kompatibilitást.
  - A piros futás látható jelzés; a teendő a verziócsere vagy egy jóváhagyott, lejáró kivétel.
- **Kivétel (`.trivyignore.yaml`):** csak a fenti script használja (`--ignorefile`), a saját image vizsgálata nem. Minden bejegyzés egy CVE-t, egy útvonalat, egy lejárati dátumot és egy indoklást tartalmaz, és csak a projekt gazdájának jóváhagyásával kerülhet be.
  - **CVE-2025-68121** (Go stdlib `crypto/tls`), `postgres:18.7-trixie`, `usr/local/bin/gosu`, lejárat 2027-01-31, jóváhagyva 2026-12-11-én.
    - A `gosu` Go 1.24.6-tal épült; javítva az 1.24.13-tól.
    - A `gosu` csak jogosultságot ejt el, TLS-t nem használ. A Kubernetesben a pod uid 999-cel fut, így az entrypoint el sem indítja.
    - A `18.7-trixie` (2026-11-26) a legfrissebb 18-as trixie image. Az alpine változatra nem váltunk, mert a musl miatt megváltozhat a meglévő adatok rendezése (collation).
    - Eddig a CI csak a saját image-et vizsgálta, ezért ez most derült ki.
  - Ellenőrizve: más útvonallal és lejárt dátummal a kivétel nem hat, a vizsgálat elbukik.

### Grafana (M5/c)
- **Image:** `grafana/grafana:13.3.2@sha256:81556409…`.
  - GitHub-kiadás `v13.3.2`: 2026-11-24. A Docker Hub tag és a digest ugyanakkori, a registryből ellenőrizve.
  - A 2026-12-08-i kiadások (13.4.0, 13.3.3) 7 napnál frissebbek voltak.
  - Alpine 3.24.4 alapú; Trivy (`CRITICAL --ignore-unfixed`): 0. A `.trivyignore.yaml` nem bővült.
  - A `versions.env` `GRAFANA_*` sorait ugyanaz a teszt veti össze a manifesttel.
- **Keményítés:**
  - uid/gid/`fsGroup` 472, `runAsNonRoot`, seccomp RuntimeDefault;
  - `readOnlyRootFilesystem`, drop ALL, `automountServiceAccountToken: false`;
  - requests 100m / 128Mi, memória-limit 512Mi;
  - `emptyDir` a `/var/lib/grafana` (256Mi) és a `/tmp` alá; `GF_LOG_MODE=console`, így a `/var/log/grafana` alá nem ír.

  Helyi próba (`docker run --read-only --user 472:472 --cap-drop ALL`, tmpfs): elindult, nagyjából 278 MiB memóriával. Ez a megbeszélt 300 Mi-s határ alatt van, ezért a limit 512Mi maradt, nem 768Mi.
- **Minden provisionálva, az adat nem tartós:** a datasource (`grafana/datasources.yaml`, `uid: prometheus`, `editable: false`), a provider (`allowUiUpdates: false`) és a `dashboards/koltes.json` `configMapGenerator`-ral kerül ConfigMapbe.
  - A Grafana saját adatbázisa `emptyDir`-en van, ezért újraindításkor minden a Gitből és a Secretből jön újra.
  - A felületen tett módosítás nem marad meg. Ez szándékos: a dashboard forrása a Git.
- **Admin-jelszó:**
  - a `scripts/grafana-secret.sh` hozza létre a `grafana-admin` Secretet (`openssl rand -hex 16`, a `--from-env-file=<(printf …)` minta, mint a 0008-ban); meglévőt nem ír felül;
  - a bootstrap az Application előtt hívja meg, és a Grafana `GF_SECURITY_ADMIN_PASSWORD`-ként, `secretKeyRef`-fel olvassa;
  - mivel az adatbázis `emptyDir`-en van, a jelszó minden induláskor a Secretből jön. Új jelszó: a Secret törlése, a script újrafuttatása és a pod újraindítása.
- **Hozzáférés:** `GF_AUTH_ANONYMOUS_ENABLED=false`, `GF_USERS_ALLOW_SIGN_UP=false`. Helyben ellenőrizve, hogy az anonim `/api/search` 401-et ad.
- **Nincs kifelé irányuló hívás:** `GF_PLUGINS_PREINSTALL_DISABLED=true`, valamint `GF_ANALYTICS_REPORTING_ENABLED`, `GF_ANALYTICS_CHECK_FOR_UPDATES` és `GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES` `false`.
  - Ellenőrzés: kijárat nélküli `--internal` Docker-hálózaton futtatva a naplóban nem volt kimenő kísérletre utaló hiba.
  - Ellenpróba ugyanott a kapcsolók nélkül: a `plugin.backgroundinstaller`, a `grafana.update.checker` és a `plugin.angulardetectorsprovider` a grafana.com-ot próbálta elérni (DNS-hiba).
- **Dashboard** (`uid: koltes`):
  - `$env` egyedi lista (`dev`, `prod`), így akkor is választható, ha a prod célok `down` állapotban vannak; minden lekérdezés `env="$env"` és `$__rate_interval`;
  - API-sor: kérés/s státusz szerint, 5xx-arány, p50/p95/p99, célok állapota (`up`);
  - worker-sor: jobok percenként (outcome, technikai failed, újrapróbált), job-időtartam p50/p95 és a feltöltéstől done-ig eltelt idő p95-ön, sorhossz.

  Ellenőrzés: `tests/test_dashboard.py` (szerkezet, datasource, env-szűrő, kötelező metrikák); a 13 lekérdezés `promtool check rules`-szal, a változók helyettesítése után.

## Következmények
- Elérés port-forwarddal (Prometheus 9090, Grafana 3000): README, „Megfigyelhetőség”.
- Ha egy célnak egynél több replikája lesz, a statikus célokat felderítésre kell cserélni.
- A kivétel lejárata után az `external-images` job újra piros lesz. Addig a Postgres image frissítését figyelni kell.
