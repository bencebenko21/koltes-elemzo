# 0012: Prometheus a monitoring namespace-ben, Helm nélkül; külső image-ek vizsgálata

- Dátum: 2026-12-11
- Állapot: elfogadva (M5/b: Prometheus; az M5/c a Grafanával egészíti ki)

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

## Következmények
- A Prometheus elérése: `kubectl -n monitoring port-forward svc/prometheus 9090:9090`. A README az M5/e-ben kapja meg ezt a részt.
- Ha egy célnak egynél több replikája lesz, a statikus célokat felderítésre kell cserélni.
- A kivétel lejárata után az `external-images` job újra piros lesz. Addig a Postgres image frissítését figyelni kell.
