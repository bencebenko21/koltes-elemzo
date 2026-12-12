# 0014: Helyreállítás: worker-összeomlás, mentés és visszaállítás, hibás verzió

- Dátum: 2026-12-12
- Állapot: elfogadva (M6/b, b2, c, d mérve). [Bizonyíték](../evidence/m6-recovery.md).

## Kontextus
A SPEC 6 három kipróbált helyreállítást kér: worker-összeomlás feldolgozás közben, adatbázis-mentés és visszaállítás, hibás verzió visszagörgetése. A job-sor viselkedését a SPEC 9.4 rögzíti: a beragadt job 60 mp után visszakerül a sorba, a 3. sikertelen próbálkozás után `failed` lesz. A mentést a SPEC 9.10 írja elő (`scripts/db-backup.sh`, `scripts/db-restore.sh`). Az SLO-k: 0013.

## Worker-összeomlás

### Viselkedés (mérve, M6/b)
- **Kilépés jelre:**
  - SIGKILL vagy más hirtelen leállás után a felvett job `processing` marad, a tételei nem kerülnek be. A végállapot és a tételek egy tranzakcióban íródnak.
  - Az új workerfolyamat a `started_at` után 60 mp-cel visszasorolja (`koltes_jobs_retried_total` +1), majd `attempts=2`-vel befejezi.
  - Elveszett vagy duplikált tétel nincs, új feltöltés nem keletkezik.
- **SIGTERM** (rendes leállás, rolling update, scale) esetén a worker befejezi a folyamatban lévő jobot, és csak utána lép ki. Visszasorolás nincs.
- **A konténer újraindulása:** ha a worker ugyanabban a podban többször gyorsan kilép, a kubelet újraindítási várakozása (backoff) késlelteti az indulást. Mérve: a második újraindulás 12 mp-et várt, ennyi ideig a sor állt.

### Hatás a (b) SLO-ra
- **Egy worker-összeomlás feldolgozás közben legalább egy jobot a 30 mp-es határ fölé visz.**
  - A visszasorolás csak a `started_at` után 60 mp-cel történik, ezért a megszakított job a feltöltése után legalább kb. 60 mp-cel lesz kész.
  - Mérve: 61,4 mp, a (b) SLI arra a futásra 9/10.
  - Ez a `STALE_AFTER = 60 s` (SPEC 9.4) és a 30 mp-es SLO-határ (SPEC 6) együttes következménye, nem hiba.
  - Kis forgalomnál egyetlen összeomlás is a 0,95-ös cél alá viheti az ablakot.
  - A 60 mp-et nem csökkentjük: egy lassú, de élő worker jobját túl korán visszasorolná. A `_finish` ugyan megakadályozza a dupla írást, de a munka kétszer futna.
- **A worker kiesése** (M6/b2, 2 perc, 0,2 feltöltés/s): minden helyes job, amely a kiesés első kb. 90 mp-ében érkezett, 30 mp fölött lett kész (18 darab).
  - A (b) SLI a 12 perces ablakra 0,859, a hibakeret-égés 2,81.
  - Az (a) SLI 1,0 maradt: az API a worker nélkül is fogad.
- **A rule-idősor (`ratio_rate5m`) új worker-pod után a romlás tartamát alábecsüli.**
  - Az új pod számlálói 0-ról indulnak, és a `rate` a sorozat kezdő értékét nem számolja, ha a régi minták már kiestek az ablakból.
  - Mérve: a cél alatt 2,75 percig, nem 5 percig.
  - A teljes ablakra számolt `increase` (a terheléses script és a dashboard stat-paneljei) helyes.

## Mentés és visszaállítás

### Döntés
- **Mentés:** `scripts/db-backup.sh <ns>`.
  - `pg_dump -Fc` a `db-0` podban, a helyi socketen; jelszó nem kell, mert a podon belül `trust` a hitelesítés.
  - A fájl helyben marad (`backups/`, `600`, gitignore-olt), mert CSV-tartalmat hordoz. Gitbe és naplóba nem kerül.
  - Csak kézi mentés van, ütemezés nincs: egy helyi fürtnél a gép maga sem fut folyamatosan.
- **Ellenőrzés romboló lépés nélkül:** `scripts/db-restore.sh <ns> <fájl> --verify-only`. Ideiglenes adatbázisba tölt vissza, és táblánként összeveti a sorszámot és az ellenőrzőösszeget (`scripts/db-stats.sh`). A prodon is futtatható.
- **Visszatöltés:** `scripts/db-restore.sh <ns> <fájl>`, `pg_restore --clean --if-exists --single-transaction`. Védelmek:
  - nem indul, ha api- vagy worker-pod fut;
  - a namespace nevének beírását kéri;
  - a prodot csak `--allow-prod`-dal fogadja el.
- **A visszatöltés menete:**
  1. Argo-szünet (a „Kísérleti módszer” szerint).
  2. `kubectl -n <ns> scale deploy/api deploy/worker --replicas=0`.
  3. Visszatöltés.
  4. `db-stats` összevetése a mentéskorival.
  5. Az írók vissza.
  6. `kubectl apply -f deploy/argocd/app-<ns>.yaml`, utána `Synced Healthy` és a Gittel egyező `spec` ellenőrzése.

### Mérve (M6/c, dev, `TRUNCATE uploads CASCADE`)
- A visszatöltés után minden tábla sorszáma és ellenőrzőösszege megegyezik a mentéskorival. A mentés előtti jelölő riportja bájtra azonos.
- Elveszett: pontosan a mentés után létrejött 2 feltöltés és a 2 tételük.
- **RPO** = a legutóbbi mentés óta eltelt idő (itt kb. 47 mp).
- **RTO:** a technikai része kb. 10 mp (visszatöltés 5 mp, az írók 3,3 mp, az Argo 1 mp). A teljes idő a kézi lépésektől függ (itt 3 perc 54 mp).
- A prod mentése visszatölthető (`--verify-only`: 27 feltöltés, 83 tétel, egyezik).

## Hibás verzió

### Döntés
- **A visszaállítás módja a `git revert`** a main-en (dev: az overlay `newTag`-je; prod: a 0010 szerint a prod overlay). Az Argo a következő Git-lekérdezésnél szinkronizál. Kézi `kubectl rollout undo` nincs, mert a `selfHeal` úgyis visszaírná a Git állapotát.
- **Az api és a worker frissítési stratégiája az alapértelmezett `RollingUpdate`** (`maxUnavailable` 25%, `maxSurge` 25%), szándékosan, nem `Recreate`.
  - 1 replikánál ez `maxUnavailable` 0 és `maxSurge` 1: a régi pod csak akkor áll le, ha az új ready.
  - Egy el nem induló verzió (hiányzó image, induláskor összeomló kód, sikertelen readiness) így nem okoz kiesést. A rollout megakad, a régi verzió szolgál tovább.
  - `Recreate`-tel ugyanez teljes kiesés lenne, amíg a revert ki nem ér.
  - A worker SIGTERM-re befejezi a jobot (fent), így a rolling csere a feldolgozást sem szakítja meg.

### Mérve (M6/d, dev, nem létező image-tag)
- Az új podok `ErrImagePull`, majd `ImagePullBackOff` állapotba kerültek.
- A régi podok újraindulás nélkül szolgáltak: a `/health/live` commitja 139 mintában változatlan, az E2E zöld a hibás állapotban és utána is.
- Az Argo `Synced Progressing` volt; a 600 mp-es `progressDeadlineSeconds` előtt nem lett `Degraded`.
- **A helyreállás a revert pushától:** kb. 26 mp az Argo szinkronjáig, kb. 30 mp a `Synced Healthy`-ig és a hibás podok eltűnéséig.
- **A hibás commit szinkronja 3 perc 48 mp volt.** A késést az Argo kb. 3 perces Git-lekérdezése határozza meg; a legrosszabb eset kb. 3 perc + a szinkron.
- **A CI nem indult:** egy csak az overlay `kustomization.yaml`-ját érintő push a `paths-ignore` miatt nem indít buildet. Így a revert sem vár a CI-re.
- **Nem fedi le:** ha a hibás verzió elindul, és ready lesz, de rosszul működik (pl. 5xx-et ad), a rolling csere nem véd. Ott az (a) SLI romlása a dashboardon látszik (0013; riasztás nincs), és ugyanígy `git revert` a teendő. Ezt nem próbáltuk ki.

## Kísérleti módszer
- **A worker célzott leállítása:**
  - A kind node-on a dev és a prod worker együtt fut, ezért nem `pkill`.
  - A `crictl ps --label io.kubernetes.pod.namespace=dev` adja a konténert, a `crictl inspect` a PID-et; a `cmdline` ellenőrzése után `kill -KILL`/`-TERM`.
- **Az Argo szüneteltetése** (ha egy kísérlet a Gittől eltérő állapotot kér):
  - `kubectl -n argocd patch application koltes-dev --type json -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'`;
  - a végén a Gitből: `kubectl apply -f deploy/argocd/app-dev.yaml`, ami a `last-applied` alapján visszateszi az `automated`-et (`prune`, `selfHeal`).
  - Tovább csak akkor lépünk, ha az élő `spec` a Gittel egyezik, és az Application `Synced Healthy`.

## Következmények
- **Az RPO-t a kézi mentés gyakorisága szabja meg.** Ütemezett mentés nélkül egy hiba a legutóbbi mentés óta beérkezett összes feltöltést elviszi. Ezt a README „Helyreállítás” része (M6/e) is jelezni fogja.
- **A (b) SLO hibakeretét** egy-egy worker-összeomlás biztosan fogyasztja. Kis forgalomnál ez hamar a cél alá visz; ezt a hibakeret értelmezésénél figyelembe kell venni.
- **A worker számlálói folyamatonként élnek.** A leálló folyamat utolsó scrape utáni megfigyelései elvesznek (mérve: SIGTERM után 1 job). A rövid ablakra számolt rule-idősor ezért pontatlan; a döntéshez a teljes ablakra számolt SLI a mérvadó.
