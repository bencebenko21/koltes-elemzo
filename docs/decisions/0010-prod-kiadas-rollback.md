# 0010: Prod környezet, kiadás verziótaggel, rollback git reverttel

- Dátum: 2026-12-10
- Állapot: elfogadva (M4/a: prod környezet; a kiadás és a rollback az M4/b-ben és az M4/c-ben egészül ki)

## Kontextus
A SPEC 6 és 9.7 szerint a kind fürtben `dev` és `prod` namespace van, mindkettőben saját PostgreSQL, API és worker. A prod overlayt a `v*` tag frissíti, a rollback `git revert`. A Kubernetes Secretet a bootstrap script generálja.

## Döntés
- **Overlay:** `deploy/overlays/prod`, ugyanarra a `deploy/base`-re épül, mint a dev. Csak a `namespace` és az image tag tér el (`kubectl kustomize` diffel ellenőrizve). Külön prod-base nincs.
- **Saját PostgreSQL:** a base `db` StatefulSetje a `prod` namespace-ben külön példány, saját `data-db-0` PVC-vel. Az app a `PGHOST=db` rövid nevet használja, ami mindig a saját namespace `db` szolgáltatására mutat, így a prod a dev adatbázisát nem éri el névfeloldással.
- **Saját Secret:** a `scripts/db-secret.sh prod` külön véletlen jelszóval hozza létre a prod `koltes-db` Secretjét. Meglévőt nem ír felül (0008).
- **Bootstrap:** a 3–4. lépés ciklusban fut a `dev` és a `prod` környezetre. Mindegyiknél előbb a namespace és a Secret jön létre, utána az Application. Idempotens: második futásra a namespace és az Application `unchanged`, a Secret változatlan.
- **Argo CD:** `deploy/argocd/app-prod.yaml` (`koltes-prod`), a devvel azonos beállítások: `main` ág, automatikus szinkron `prune` és `selfHeal` beállítással.
- **Induló image:** a prod overlay `newTag`-je az első kiadásig a dev egy már a GHCR-en lévő `sha-…` image-e. Az első `v*` tag ezt `vX.Y.Z`-re cseréli.

## Indoklás
- Ugyanaz a base mindkét környezetben: a prod pontosan azt a manifestet kapja, amit a dev kipróbált.
- Egy fürt, két namespace: a SPEC 9.7 így írja elő. Az elkülönítés namespace szintű (saját Secret, PVC, szolgáltatásnév). NetworkPolicy nincs, mert a SPEC nem kéri, és a helyi kind fürtben nem ad valódi védelmet egy rendszergazdával szemben.

## Következmények
- Két PostgreSQL fut egy kind node-on. Az erőforrás-kérések kicsik (0008), így elfér.
- A bootstrap az `app-prod.yaml`-t akkor is alkalmazza, ha a `deploy/overlays/prod` még nincs a main-en. Ilyenkor az Application `ComparisonError`-t mutat, amíg az overlay be nem kerül. Ezért az M4/a-ban a bootstrap a merge után futott.
