# 0010: Prod környezet, kiadás verziótaggel, rollback git reverttel

- Dátum: 2026-12-10
- Állapot: elfogadva (M4/a: prod környezet; M4/b: kiadás `v*` tagre; M4/c: kiadás és rollback kipróbálva, [bizonyíték](../evidence/m4-release-rollback.md))

## Kontextus
A SPEC 6 és 9.7 szerint a kind fürtben `dev` és `prod` namespace van, mindkettőben saját PostgreSQL, API és worker. A prod overlayt a `v*` tag frissíti, a rollback `git revert`. A Kubernetes Secretet a bootstrap script generálja.

## Döntés
- **Overlay:** `deploy/overlays/prod`, ugyanarra a `deploy/base`-re épül, mint a dev. Csak a `namespace` és az image tag tér el (`kubectl kustomize` diffel ellenőrizve). Külön prod-base nincs.
- **Saját PostgreSQL:** a base `db` StatefulSetje a `prod` namespace-ben külön példány, saját `data-db-0` PVC-vel. Az app a `PGHOST=db` rövid nevet használja, ami mindig a saját namespace `db` szolgáltatására mutat, így a prod a dev adatbázisát nem éri el névfeloldással.
- **Saját Secret:** a `scripts/db-secret.sh prod` külön véletlen jelszóval hozza létre a prod `koltes-db` Secretjét. Meglévőt nem ír felül (0008).
- **Bootstrap:** a 3–4. lépés ciklusban fut a `dev` és a `prod` környezetre. Mindegyiknél előbb a namespace és a Secret jön létre, utána az Application. Idempotens: második futásra a namespace és az Application `unchanged`, a Secret változatlan.
- **Argo CD:** `deploy/argocd/app-prod.yaml` (`koltes-prod`), a devvel azonos beállítások: `main` ág, automatikus szinkron `prune` és `selfHeal` beállítással.
- **Induló image:** a prod overlay `newTag`-je az első kiadásig a dev egy már a GHCR-en lévő `sha-…` image-e. Az első `v*` tag ezt `vX.Y.Z`-re cseréli.

### Kiadás `v*` tagre, újraépítés nélkül (M4/b)
- **Indítás:** `ci.yml`, `on.push.tags: ["v*"]`. A `paths-ignore` tag-pushnál nem érvényes.
- **Mi fut tagnél:** a `test` job kapuőrként. Az `e2e` és az `image` kimarad, mert nem épül új image.
- **`release` job** (`contents: read`, `packages: write`, checkout `fetch-depth: 0`). A `scripts/release.sh` végzi:
  1. A tag formája `vX.Y.Z`.
  2. A tagelt commit (`refs/tags/<tag>^{commit}`, annotált tagnél is a commit) a `main` őse (`git merge-base --is-ancestor`, ehhez kell a teljes történet).
  3. A `vX.Y.Z` még nincs a GHCR-en. Kiadott verziót nem írunk felül.
  4. A `sha-<SHA>` image létezik. Ha nincs, és a tag egy `deploy(dev): sha-xxxxxxx` bot-commitra mutat, a hibaüzenet megnevezi a tagelendő commitot, és megadja a javító parancsokat.
  5. A Trivy újravizsgálja a `sha-<SHA>` digestjét (`CRITICAL`, `--ignore-unfixed`): a kiadás óta megjelent, javítható kritikus hibával nem megy prodba.
  6. `docker buildx imagetools create --prefer-index=false --tag …:vX.Y.Z …@<digest>`, majd a két digest összevetése; eltérésnél a job elbukik.

  A „nincs ilyen tag” csak akkor számít, ha a registry „not found”-ot válaszol. Más hiba (hálózat, jogosultság) leállítja a kiadást, hogy egy elérhetetlen registry ne tűnjön nem létező tagnek.
- **`deploy-prod` job** (`contents: write`): a `main`-en a prod overlay `newTag`-jét `vX.Y.Z`-re cseréli (szigorú minta: `sha-` + 40 hexa vagy `vX.Y.Z`; `grep`-pel ellenőrizve), commitol (`deploy(prod): vX.Y.Z`), `git pull --rebase`, push. Hurokvédelem ugyanaz, mint a devnél (0005).
- **Concurrency:** a `deploy-dev` és a `deploy-prod` külön, job szintű csoportban (`cancel-in-progress: false`), hogy egy várakozó prod-deployt ne szorítson ki egy dev-deploy, és fordítva.
- **SBOM:** tagnél nem készül újra; a kiadott digest SBOM-ja a `sha-<SHA>`-t építő main-futás `sbom-<SHA>` artifactja.

### Miért kell a `--prefer-index=false` (mérés, 2026-12-10)
- A CI image-ei a GHCR-en egyetlen `docker v2` manifestként vannak, index nélkül (`sha-ea65e32…`, digest `sha256:87fa3103…`).
- Helyi `registry:2`-ben, ugyanazzal a forrással (buildx v0.38.1):
  - alapbeállítással (`imagetools create --tag …`) a buildx a manifestet egy **új manifest listába** csomagolja: a tag digestje `sha256:a930cb0d…`, a listán belül van az eredeti `87fa3103…`. A pull így is ugyanazokat a rétegeket adja, de a `vX.Y.Z` **nem ugyanarra a digestre** mutat;
  - `--prefer-index=false`-szal bájtra pontos másolat: a `vX.Y.Z` is `docker v2` manifest, `87fa3103…` digesttel, minden `Accept` fejlécre.
- A mérés közben félreolvastam az első eredményt: a saját digest-kiolvasásom az index digestjét (`a930…`) adta, egy csak `v2`-t elfogadó curl-lekérés viszont az indexen belüli manifestet (`87fa…`). Ebből először azt hittem, hogy már a másolás is megváltoztatja a manifestet. A `{{json .Manifest}}` kiírása mutatta meg, hogy egy index jött létre.
- Mivel a viselkedés buildx-verziótól függhet, a `release.sh promote` a címkézés után összeveti a két digestet. A kapcsoló nélküli másolattal kipróbálva: „a v0.0.1 digestje (…a930…) eltér …(…87fa…)”, exit 1.

### Rollback (`git revert`)
- A rossz kiadás `deploy(prod): vX.Y.Z` bot-commitját `git revert`-tel visszavonjuk, és a main-re pusholjuk. A revert csak a prod overlay `newTag` sorát állítja vissza az előző verzióra.
- A revert-commit nem indít CI-t (`paths-ignore`, mert csak a `deploy/overlays/*/kustomization.yaml` változik); az Argo CD a következő lekérdezéskor (kb. 3 perc) visszaszinkronizál.
- Kipróbálva (M4/c): a `v0.2.0` → `v0.1.0` rollback a push után 3 perc 13 másodperc alatt szolgált újra; ennek szinte egésze az Argo CD 3 perces Git-lekérdezése. Gyorsabb visszaálláshoz a revert-push után kézi frissítés kérhető (`kubectl -n argocd annotate application koltes-prod argocd.argoproj.io/refresh=normal`; ezt nem próbáltuk ki).
- Csak az app áll vissza, a séma nem (SPEC 9.6): a migrációk visszafelé kompatibilisek, `alembic downgrade` nincs.
- **Rollback után a következő kiadás új verziószámot kap (pl. `v0.2.0` visszavonása után `v0.2.1`), nem a `v0.2.0` újratagelését.** Indok:
  - a `v0.2.0` image a GHCR-en marad, és a `release.sh` kiadott verziót nem ír felül („már létezik”);
  - egy Git-tag áthelyezése (törlés és újra-push) elrejtené, mi futott a prodban; a klónokban a régi tag megmaradhat, és ugyanaz a név két különböző commitot jelölhetne;
  - így minden verziószám pontosan egy commitot és egy digestet jelöl, a visszavont verzió is visszakereshető.

- Ugyanaz a base mindkét környezetben: a prod pontosan azt a manifestet kapja, amit a dev kipróbált.
- Újraépítés nélküli kiadás: a prodba pontosan az a digest kerül, amit a main-futás tesztelt, átvizsgált, aminek SBOM-ja van, és ami a devben már futott. Egy újraépítés más digestet adna (időbélyegek), és a `sha-<SHA>` címke felülírása a dev image-ét is megváltoztatná.
- `docker buildx imagetools` és nem új eszköz (crane, regctl, skopeo): a runneren a buildx megvan; a registry API curl-lel is működne (kipróbálva: a nyers manifest PUT-ja megőrzi a digestet), de tokenkezelés kellene hozzá.
- Egy fürt, két namespace: a SPEC 9.7 így írja elő. Az elkülönítés namespace szintű (saját Secret, PVC, szolgáltatásnév). NetworkPolicy nincs, mert a SPEC nem kéri, és a helyi kind fürtben nem ad valódi védelmet egy rendszergazdával szemben.

## Következmények
- **Csak image-dzsel rendelkező main-commit tagelhető.** A CI a csak `deploy/overlays/*`-t módosító commitra (bot-commit, revert) nem épít image-et, ezért a main HEAD gyakran nem tagelhető; a deploy-commit üzenete megnevezi a megfelelő commitot.
- **Egy concurrency csoportban legfeljebb egy várakozó futás marad.** Ha egy prod-deploy fut, és közben két újabb tag érkezik, a régebbi várakozó prod-deploy törlődik („canceled”), és csak az újabb verzió kerül ki. A törölt verzió image-e és `vX.Y.Z` címkéje megmarad a GHCR-en, csak a prod overlay nem állt rá. Ugyanez a devre: gyors egymásutáni main pushoknál a köztes dev-deploy kimaradhat. Elfogadjuk, mert mindig a legújabb kért állapot kerül ki, és a kimaradás látszik a futások között.
- Két PostgreSQL fut egy kind node-on. Az erőforrás-kérések kicsik (0008), így elfér.
- A bootstrap az `app-prod.yaml`-t akkor is alkalmazza, ha a `deploy/overlays/prod` még nincs a main-en. Ilyenkor az Application `ComparisonError`-t mutat, amíg az overlay be nem kerül. Ezért az M4/a-ban a bootstrap a merge után futott.

## Alternatívák
- Újraépítés tagre (teszt, build, push `vX.Y.Z` és `sha-<SHA>` címkével): egyszerűbb workflow, de a prod nem a devben kipróbált digestet kapja.
- `vX.Y.Z` helyett `sha-<SHA>` a prod overlayben: egyértelmű, de a revert-commit és az overlay kevésbé olvasható.
