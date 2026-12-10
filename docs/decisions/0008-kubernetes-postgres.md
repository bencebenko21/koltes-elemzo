# 0008: PostgreSQL, Secret, migráció és worker Kubernetesben

- Dátum: 2026-12-09
- Állapot: elfogadva (M2/d)

## Kontextus
A SPEC 9.7 szerint minden környezet (namespace) saját PostgreSQL-t kap (1 replikás StatefulSet, PVC), mellette API és worker Deploymentet. A 9.6 szerint a migráció az API Deployment init containerében fut. A SPEC 6 szerint valódi titok nem lehet Gitben; Kubernetesben a bootstrap script generál Secretet.

## Döntés
- **PostgreSQL:** `deploy/base/postgres.yaml`, StatefulSet `db`, ugyanaz a digestre rögzített `postgres:18.7-trixie` image, mint a Compose-ban (0006). 1 Gi PVC a kind `standard` StorageClassával, a `/var/lib/postgresql`-re csatolva. Headless Service `db`, így a `PGHOST=db` a `db-0` podra mutat.
  - Nem-root (uid 999), csak olvasható gyökér; írható csak a PVC, valamint `emptyDir` a `/var/run/postgresql` (socket) és a `/tmp` alatt. `fsGroup` nem kellett (kipróbálva).
  - Próba: `pg_isready`.
- **Konfiguráció:** a nem titkos libpq változók (`PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`) a `db-config` ConfigMapben vannak (Gitben), a jelszó (`PGPASSWORD`) a `koltes-db` Secretben. Az app-konténerek mindkettőt `envFrom`-mal kapják, a Postgres `POSTGRES_*` változói ugyanezekből jönnek.
- **Secret:** `scripts/db-secret.sh <namespace>` hozza létre, véletlen jelszóval (`openssl rand -hex 16`), csak ha még nincs. A jelszó nem jelenik meg kimenetben, fájlban vagy parancssori argumentumban. A `bootstrap.sh` előbb a `dev` namespace-t, utána a Secretet, és csak ezután az Argo CD Applicationt hozza létre (M4-től ugyanígy a `prod`-ot is, 0010). Az Argo CD a Secretet nem kezeli (nincs Gitben), ezért a `prune` nem törli.
- **Migráció:** az `api` Deployment `migrate` init containere (`alembic upgrade head`, ugyanaz az image). Ha a DB még nem fogad kapcsolatot, elbukik, és a Kubernetes újraindítja (backoff); saját várakozó ciklus nincs.
- **Worker:** külön Deployment (`python -m koltes.worker`), ugyanaz az image és securityContext. A SIGTERM-kezelés miatt a leállítás megvárja a folyamatban lévő jobot (alap 30 mp türelmi idő). Metrikaport (9100) az M5-ben.
- Minden konténer kap erőforrás-kérést és memóriakorlátot.

## Indoklás
- A libpq változók miatt a Secret egyetlen kulcs, és nincs URL-összerakás (0006).
- Sealed Secrets vagy External Secrets helyett bootstrap-script: a SPEC ezt kéri, és nem kell újabb komponens a fürtbe.
- Init container és nem külön Job: a SPEC 9.6 így írja elő, és az API nem indul el régi sémán.

## Következmények
- **A jelszó nem forgatható egyszerűen:** a Postgres az első induláskor a PVC-be menti. Új jelszóhoz a Secretet és a PVC-t együtt kell törölni (adatvesztéssel), ezért a script meglévő Secretet nem ír felül.
- **Sorrend:** az új manifestek csak akkor kerülhetnek egy namespace-be, ha ott a `koltes-db` Secret már létezik. Különben a podok `CreateContainerConfigError` állapotban várnak, amíg létre nem jön.
- **Kiadási sorrend a merge-nél:** a merge után a dev overlay `newTag`-je a CI visszacommitjáig (1–3 perc) még az előző image-re mutat. Ha az új manifest olyan image-et vár, ami a régiben nincs meg (pl. alembic, worker), az új podok erre az időre elbuknak, a régi API-pod pedig (rolling update) tovább szolgál.
- Az M2/d előtti, idő előtti merge tapasztalata (az ai-logban): az alkalmazás DB-t igénylő változata Postgres nélkül került a devbe. Az új pod soha nem lett ready, a rollout beragadt (`Progressing`), a régi pod szolgált tovább.

## Alternatívák
- Postgres operátor vagy Helm chart: a SPEC Helm nélküli, egyszerű megoldást kér, egy példányhoz fölösleges.
- A jelszó Gitben, titkosítva (SOPS, Sealed Secrets): plusz eszköz és kulcskezelés, a SPEC a bootstrapes Secretet írja elő.
