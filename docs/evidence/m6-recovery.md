# M6 bizonyíték: helyreállítási próbák

- Mérföldkő: M6 („Kész, ha”: bizonyítékok a `docs/evidence/` alatt; SPEC 6, 7, 9.4, 9.10)
- A kísérletek a deven futnak, egymás után, egyszerre egy. Jelszó, token és CSV-tartalom ebben a fájlban nincs; a tesztfájlokról csak a sorszám és a méret.

## Összefoglaló
1. **Worker-összeomlás feldolgozás közben** (1. rész): a SIGKILL-lel leállított job `processing` maradt, 60 mp után visszasorolódott, és `attempts=2`-vel `done` lett. Nincs elveszett vagy duplikált tétel, a prod érintetlen; a (b) SLO-ban egy rossz esemény (61,4 mp).
2. **A (b) SLO negatív bizonyítéka** (2. rész): 2 perces worker-kiesés 0,2/s terhelés alatt. A (b) SLI a 12 perces ablakra 0,859 (cél 0,95, hibakeret-égés 2,81), az (a) SLI 1,0; a `koltes-dev` a Gitből visszaállítva.
3. **Mentés és visszaállítás** (3. rész): a dev `TRUNCATE` után a visszatöltött adatbázis sorszámban és ellenőrzőösszegben azonos a mentéssel. Pontosan a mentés utáni 2 feltöltés veszett el (RPO kb. 47 mp, a gépi RTO kb. 10 mp); a prod mentése `--verify-only`-val ellenőrizve.
4. **Hibás verzió** (4. rész): a nem létező dev image-tag mellett a régi podok szolgáltak tovább (`/health/live` változatlan, E2E zöld). A `git revert` pushától kb. 30 mp alatt `Synced Healthy`.

## 1. A worker leállása feldolgozás közben (M6/b), 2026-12-11

### Hipotézis (a mérés előtt, a kód alapján)
A forrás: `src/koltes/jobs.py` és `src/koltes/worker.py` (SPEC 9.4).

**A SIGKILL után** (a worker nem tudja befejezni a jobot, nincs takarítás):
1. **A job állapota:** a sor `processing` marad, `attempts=1`, a `started_at` a felvétel ideje.
   - A felvétel (`claim_next`) külön tranzakcióban commitolódik.
   - A végállapot és a tételek mentése (`complete`) egy második tranzakció, ezt a kill nem engedi commitolni.
2. **A konténer:** a worker a konténer 1-es folyamata, így a konténer kilép, és a kubelet ugyanabban a podban újraindítja (`restartCount` +1).
3. **Az újrapróbálás:**
   - Az új folyamat minden kör elején futtatja a `requeue_stale`-t, ami a `started_at` után 60 mp-cel (az adatbázis órája szerint) a jobot visszasorolja: `queued`, az `attempts` 1 marad. A naplóban: „beragadt jobok: 1 visszasorolva, 0 végleg hibás”.
   - A `koltes_jobs_retried_total` 1-gyel nő.
   - Ezután a `claim_next` újra felveszi (`attempts=2`), és `done` lesz.
   - Addig a többi, sorban álló jobot az új worker feldolgozza, mert a `processing` sor nem vehető fel.
4. **A tételek:** a megszakított job tételei egyszer sem kerülnek be a kill előtt, mert nem commitolódtak, és a második próbálkozás után pontosan egyszer kerülnek be.
   - A job tételszáma a CSV sorszámával egyenlő.
   - `(upload_id, line)` szerint nincs ismétlődés.
   - A korábbi adatokhoz semmi nem ér hozzá.
5. **A duplikáció-szűrés** (`sha256`, a feltöltéskor):
   - Az újrapróbálás ugyanazt az `uploads` sort dolgozza fel újra, új feltöltés nem jön létre.
   - Ha a végén ugyanazt a fájlt újra feltöltjük, a válasz `200` és ugyanaz az `id` (`existing`), új job nincs.
6. **A (b) SLI-re hatás:**
   - A megszakított job a feltöltéstől számítva több mint 60 mp alatt lesz `done`, ezért a (b) SLO szerint „rossz” esemény.
   - A többi job 30 mp-en belül marad, ha a konténer újraindulása gyors.
   - A megölt folyamat számlálói elvesznek; ami a legutolsó scrape óta történt, az a Prometheusba nem jut el. A `rate` a nullázódást kezeli.

**A SIGTERM-es kontrollfutásban:**
- a worker befejezi a folyamatban lévő jobot (`done`, `attempts=1`), utána kilép;
- a konténer újraindul;
- nincs visszasorolás, és a job a szokásos időn belül kész.

**Mit tekintek cáfolatnak:**
- a job a kill után `done` vagy `queued` `attempts=1`-gyel a 60 mp letelte előtt;
- hiányzó vagy dupla tétel;
- új `uploads` sor az újrapróbálásból;
- `failed` állapot;
- a prod worker újraindulása.

### Módszer
- **Állapot a kísérletek előtt:**
  - a `koltes-dev` 22:38:04Z-kor `Synced Healthy` volt a `04b0c5f`-en (`deploy(dev): sha-543b3de`);
  - az api és a worker 22:37:49Z-kor indult, `restartCount` 0;
  - a sorban nem volt `queued` vagy `processing` job;
  - a kísérletek alatt a deven más nem futott, és a dev Argo-szinkronja sem változott.
- **Feldolgozási idő:** egyetlen 24 000 soros, 962 241 bájtos fájl (`m6b-meres-0`, 22:38:14Z) a worker-napló szerint 0,68 mp alatt lett `done`. Ezért a kísérletben 10 ilyen fájl ment fel egymás után; így a worker kb. 7 mp-ig folyamatosan dolgozott.
- **A tesztfájlok:** generált, érvényes, egyedi tartalmú CSV-k, fájlonként 24 000 sorral és 938 241 bájttal. Valós adatot nem tartalmaznak.
- **Célzott leállítás a kind node-on:**
  - a `crictl ps --name '^worker$' --label io.kubernetes.pod.namespace=dev` adja a dev worker konténerét, a `crictl inspect` a PID-jét;
  - a `/proc/<PID>/cmdline` (`python -m koltes.worker`) ellenőrzése után `docker exec koltes-control-plane kill -<KILL|TERM> <PID>`.
  - A prod worker ugyanezen a node-on fut, ezért nem `pkill`.
- **A pillanat:** a script az adatbázisban figyelte, mikor van `processing` sor, és amint volt, azonnal küldte a jelet. A sort a jel előtt és után is lekérdezte (az adatbázis órája a `clock_timestamp()`).
- **Ellenőrzés:**
  - `scripts/db-stats.sh dev` a futás előtt és a végállapot után;
  - a régi adatok ellenőrzőösszege a 10 új feltöltés nélkül;
  - ismétlődő `(upload_id, line)` párok száma;
  - jobonként a tételszám.
- A script és a nyers kimenetek a munkakönyvtárban maradtak, Gitbe nem kerültek. Itt a releváns részek szerepelnek.

### SIGKILL, 2026-12-11T22:38:59Z
**A job a SIGKILL pillanatában `processing` volt.** A DB-sor a jel előtt és után (`id|status|attempts|started_at|clock_timestamp`, UTC):
```
előtte: a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69|processing|1|2026-12-11 22:38:59.449943|2026-12-11 22:38:59.714334
kill -KILL: 2026-12-11T22:38:59.722Z
utána:  a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69|processing|1|2026-12-11 22:38:59.449943|2026-12-11 22:38:59.913566
```
- A kill után is `processing`, ugyanazzal a `started_at`-tel és `attempts=1`-gyel. Egy `processing` sort csak a futó worker tud lezárni, ezért a job a kill pillanatában feldolgozás alatt állt.
- A megölt folyamat naplójának utolsó sora a felvétel; `done` sor nincs:
  ```
  {"ts": "2026-12-11T22:38:59.496+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69: felvéve (1. próbálkozás)", "request_id": null, "job_id": "a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69"}
  ```

**A konténer** (`kubectl get pod`, utána):
```
dev   worker-65c67ff4b7-b6cxp   1     Error   137   2026-12-11T22:38:59Z   2026-12-11T22:39:00Z
prod   worker-74f9cb48-z9lbj   0     <none>   <none>   <none>   2026-12-11T22:17:11Z
```
(oszlopok: namespace, pod, restartCount, az előző futás oka, kilépési kód, vége, a mostani futás kezdete). A prod worker nem indult újra (restartCount 0, 22:17:11Z óta fut).

**Idővonal** (worker-napló, UTC):
| idő | esemény |
|---|---|
| 22:38:59.157 | a `kill-0` feltöltése (`created_at`) |
| 22:38:59.450 | felvéve, 1. próbálkozás (`started_at`) |
| 22:38:59.722 | SIGKILL |
| 22:39:01.146 | az új folyamat indul |
| 22:39:01.179 – 22:39:06.720 | a többi 9 job felvéve és `done`, mind `attempts=1` |
| 22:39:59.939 | `beragadt jobok: 1 visszasorolva, 0 végleg hibás` (a `started_at` után 60,5 mp) |
| 22:39:59.952 | felvéve, 2. próbálkozás |
| 22:40:00.524 | `done, 24000 tétel` |

```
{"ts": "2026-12-11T22:39:59.939+00:00", "level": "WARNING", "logger": "koltes.worker", "msg": "beragadt jobok: 1 visszasorolva, 0 végleg hibás", "request_id": null, "job_id": null}
{"ts": "2026-12-11T22:39:59.952+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69: felvéve (2. próbálkozás)", "request_id": null, "job_id": "a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69"}
{"ts": "2026-12-11T22:40:00.524+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69: done, 24000 tétel", "request_id": null, "job_id": "a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69"}
```

**Végállapot** (`id|status|attempts|created_at|tételek|különböző sorszámok`):
```
a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69|done|2|2026-12-11 22:38:59.157217|24000|24000
4829d690-2e99-4572-8e5f-f6470c279aa5|done|1|2026-12-11 22:38:59.197093|24000|24000
ad894be0-52c9-4195-8ba1-53bc37fcef45|done|1|2026-12-11 22:38:59.234625|24000|24000
c765b60a-96f8-45ff-b190-83cc8a1665e7|done|1|2026-12-11 22:38:59.273293|24000|24000
d3f3ee09-7717-4eee-91d3-1341320483fb|done|1|2026-12-11 22:38:59.317129|24000|24000
8b848a1d-50a2-46cd-b942-e15a635ec16d|done|1|2026-12-11 22:38:59.361456|24000|24000
e71f6e6a-6978-4be7-8d9d-64b080d0b5d5|done|1|2026-12-11 22:38:59.399742|24000|24000
69d8887b-a801-49ac-b65b-05549b03439e|done|1|2026-12-11 22:38:59.438258|24000|24000
438a29fa-ec56-4b51-a43b-9e2341a1f2d5|done|1|2026-12-11 22:38:59.516106|24000|24000
51778a90-fb2e-4a5b-a2f5-6d03440ab6f3|done|1|2026-12-11 22:38:59.55336|24000|24000
```

**Nincs elveszett vagy duplikált tétel.** A `db-stats.sh dev` a futás előtt és a végállapot után:
```
előtte:
uploads 2114 10828101c6160e69daaf61e891279102
transactions 465217 5f36dcd22b45f13e643d3a56e71bb296
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:38:14.848126Z
utána:
uploads 2124 31816d8a15bfe92b5d73ff82ebb94af2
transactions 705217 95c647e09ddd538706003643afb1a463
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:38:59.553360Z
```
- **Sorszámok:** az uploads +10, a transactions +240 000 = 10 × 24 000.
- **A régi adatok érintetlenek:** a 10 új feltöltés nélkül számolt ellenőrzőösszeg megegyezik a futás előttivel. A második sor a teljes `transactions` táblán nézi az ismétlődő `(upload_id, line)` párokat:
  ```
  uploads_regi 2114 10828101c6160e69daaf61e891279102
  transactions_regi 465217 5f36dcd22b45f13e643d3a56e71bb296
  duplikalt_upload_line_parok 0
  ```

**Duplikáció-szűrés:** a megölt job fájljának újbóli feltöltése (22:40:24Z):
```
$ curl -s -w " HTTP %{http_code}" -F file=@kill-0.csv localhost:18001/api/uploads
{"id":"a9b8bccf-0cc0-4b2d-ab05-bbf2e942db69","status":"done"} HTTP 200
```
Ugyanaz az `id`, új sor nem jött létre: az `uploads` száma 2124 maradt.

### SIGTERM-es kontrollfutás, 2026-12-11T22:45:39Z
A SIGKILL után kb. 6 perc szünet következett, hogy a két futás hatása a (b) SLI 5 perces idősorában elkülönüljön.
```
előtte: c774515d-2596-48bf-afb5-44eb34664ac2|processing|1|2026-12-11 22:45:38.810623|2026-12-11 22:45:39.127406
kill -TERM: 2026-12-11T22:45:39.135Z
utána:  c774515d-2596-48bf-afb5-44eb34664ac2|processing|1|2026-12-11 22:45:38.810623|2026-12-11 22:45:39.326236
```
A worker befejezte a jobot, és utána kilépett:
```
{"ts": "2026-12-11T22:45:38.826+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job c774515d-2596-48bf-afb5-44eb34664ac2: felvéve (1. próbálkozás)", "request_id": null, "job_id": "c774515d-2596-48bf-afb5-44eb34664ac2"}
{"ts": "2026-12-11T22:45:39.196+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "SIGTERM: leállás a folyamatban lévő job után", "request_id": null, "job_id": "c774515d-2596-48bf-afb5-44eb34664ac2"}
{"ts": "2026-12-11T22:45:39.393+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "job c774515d-2596-48bf-afb5-44eb34664ac2: done, 24000 tétel", "request_id": null, "job_id": "c774515d-2596-48bf-afb5-44eb34664ac2"}
{"ts": "2026-12-11T22:45:39.396+00:00", "level": "INFO", "logger": "koltes.worker", "msg": "worker leál**A konténer:**
```
dev   worker-65c67ff4b7-b6cxp   2     Completed   0     2026-12-11T22:45:39Z   2026-12-11T22:45:51Z
prod   worker-74f9cb48-z9lbj   0     <none>   <none>   <none>   2026-12-11T22:17:11Z
```
- A prod worker most sem indult újra (restartCount 0, 22:17:11Z óta fut).
- **Az újraindulás 12 mp-et várt** (22:45:39 → 22:45:51), a SIGKILL-nél csak kb. 1 mp-et. Ez a kubelet újraindítási várakozása: a második újraindulás a 10 percen belüli előző után 10 mp-es backoffal jön. Ez a Kubernetes dokumentált viselkedése, itt csak az időpontokból következtetek rá.
  - Közben a többi 9 job várt; 22:45:52.189 és 22:45:57.544 között lettek `done`, mind `attempts=1`.
  - Egy rendes leállításnál (rolling update, pod törlése) új pod indul, ott ez a várakozás nincs.

**Végállapot:**
```
c774515d-2596-48bf-afb5-44eb34664ac2|done|1|2026-12-11 22:45:38.641681|24000|24000
525624af-a37a-4069-b10d-58be70646bce|done|1|2026-12-11 22:45:38.684121|24000|24000
7fbda89d-6e9b-4bf2-b709-1800cd2cce47|done|1|2026-12-11 22:45:38.722207|24000|24000
8527d2d8-683d-4c7a-9143-52c61f9269f1|done|1|2026-12-11 22:45:38.757217|24000|24000
4a067421-00a9-4441-b03f-9dfbeb58e343|done|1|2026-12-11 22:45:38.794416|24000|24000
3f12e3e6-2c5d-4697-bf78-e28401d4b8bb|done|1|2026-12-11 22:45:38.829323|24000|24000
bd8e7929-5146-48ac-b1d6-78b1bca28f51|done|1|2026-12-11 22:45:38.864187|24000|24000
0e65d20d-baa2-4e6b-9a1e-c383194e16ef|done|1|2026-12-11 22:45:38.901638|24000|24000
eb86dddd-53c6-4500-bbb9-b02fbed6a4da|done|1|2026-12-11 22:45:38.93726|24000|24000
10bc3b9a-be49-48a3-9f19-789ab528caa4|done|1|2026-12-11 22:45:38.976084|24000|24000
előtte:
uploads 2124 31816d8a15bfe92b5d73ff82ebb94af2
transactions 705217 95c647e09ddd538706003643afb1a463
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:38:59.553360Z
utána:
uploads 2134 7d8d7d4e8130204b7b44e99d30e119cb
transactions 945217 e8d969d88b8cb42ebe126f00ca98aa52
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:45:38.976084Z
régi adatok (a 10 új feltöltés nélkül) és ismétlődő párok:
uploads_regi 2124 31816d8a15bfe92b5d73ff82ebb94af2
transactions_regi 705217 95c647e09ddd538706003643afb1a463
duplikalt_upload_line_parok 0
```
Az uploads +10, a transactions +240 000. A régi adatok ellenőrzőösszege változatlan, ismétlődő pár nincs.

### Hatás a (b) SLI-re
**Pontosan, a DB `created_at`-jéből és a worker-napló `done` időbélyegéből** (feltöltéstől `done`-ig, mp):
```
## kill: 10 job, feltöltéstől done-ig (mp): 61.37 2.52 3.03 3.57 4.13 4.68 5.26 5.80 6.58 7.17
   ≤30 mp: 9, >30 mp: 1
## term: 10 job, feltöltéstől done-ig (mp): 0.75 14.11 14.62 15.20 15.77 16.28 16.86 17.47 18.00 18.57
   ≤30 mp: 10, >30 mp: 0
```
- **SIGKILL-futás:** egyetlen „rossz” esemény van, a megölt job (61,37 mp). A futásra számolt (b) SLI 9/10 = 0,9, a 0,95-ös cél alatt.
- **SIGTERM-futás:** 10/10 a 30 mp-en belül. A 9 várakozó job 14–19 mp-et kapott a 12 mp-es újraindulási várakozás miatt; nagyobb sor vagy hosszabb backoff mellett ez is a 30 mp fölé mehet.

**A Prometheus rule-idősora** (22:52:54Z-kor lekérdezve, csak múltbeli időpontokra):
```
## koltes:sli_jobs_30s:ratio_rate5m{env="dev"}, 22:38:00–22:52:00, 30 mp-es lépés
  22:38:00=nan  22:38:30=nan  22:39:00=1.000  22:39:30=1.000  22:40:00=1.000  22:40:30=0.900
  22:41:00=0.900  22:41:30=0.900  22:42:00=0.900  22:42:30=0.900  22:43:00=0.900  22:43:30=0.889
  22:44:00=0.889  22:44:30=0.000  22:45:00=0.000  22:45:30=nan  22:46:00=nan  22:46:30=1.000
  22:47:00=1.000  22:47:30=1.000  22:48:00=1.000  22:48:30=1.000  22:49:00=1.000  22:49:30=1.000
  22:50:00=1.000  22:50:30=1.000  22:51:00=1.000  22:51:30=nan  22:52:00=nan
## koltes:error_budget_burn_jobs_30s:rate5m{env="dev"}, 22:38:00–22:52:00, 30 mp-es lépés
  22:38:00=nan  22:38:30=nan  22:39:00=0.000  22:39:30=0.000  22:40:00=0.000  22:40:30=2.000
  22:41:00=2.000  22:41:30=2.000  22:42:00=2.000  22:42:30=2.000  22:43:00=2.000  22:43:30=2.222
  22:44:00=2.222  22:44:30=20.000  22:45:00=20.000  22:45:30=nan  22:46:00=nan  22:46:30=0.000
  22:47:00=0.000  22:47:30=0.000  22:48:00=0.000  22:48:30=0.000  22:49:00=0.000  22:49:30=0.000
  22:50:00=0.000  22:50:30=0.000  22:51:00=0.000  22:51:30=nan  22:52:00=nan
```
Így olvasható:
- **22:40:30-tól:** a megölt job `done`-ja után az SLI kb. 0,9, a hibakeret-égés kb. 2. Ez nem pontosan 9/10, mert a `rate` extrapolál.
- **22:44:30–22:45:00 között 0, égés 20:** a 9 jó job már kiesett az 5 perces ablakból, csak a rossz maradt benne (0/1). Ez a kis mintás `rate5m` mellékhatása, nem új hiba.
- **Ahol `nan`:** az ablakban nem volt esemény (0/0).
- **22:46:30–22:51:00 között 1,0:** a SIGTERM-futás.
- **A SIGTERM-futás első jobja nem került be a metrikákba.** A leálló folyamat a `done` után 3 ms-mal kilépett, így a megfigyelését a Prometheus nem kérte le. A worker számlálói folyamatonként élnek; ezt a 0011 is leírja.

### Összevetés a hipotézissel
Mind a 6 pont teljesült, cáfolat nincs.
1. A kill után a job `processing`, `attempts=1` maradt.
2. A konténer ugyanabban a podban újraindult, a prod worker nem.
3. 60 mp után visszasorolódott (`retried`), majd `attempts=2`-vel `done` lett; közben a többi job feldolgozódott.
4. A tételek pontosan egyszer kerültek be; a régi adatok érintetlenek.
5. Új `uploads` sor nem keletkezett; az újrafeltöltés 200, `existing`.
6. A (b) SLI-ben egy rossz esemény jelent meg.

A SIGTERM-es kontroll is a várt módon zárult: a job befejeződött, visszasorolás nem volt. Egy eltérés a hipotézishez képest: a konténer újraindulása 12 mp-et várt, ezt a hipotézis nem jelezte előre.

**Mérési megjegyzés:** a kísérleti script `feltöltve` sorának helyi időbélyege (22:45:39.322Z) kb. 0,3 mp-cel későbbi, mint a közvetlenül utána mért kill-időpont (22:45:39.135Z). A helyi (WSL) óra itt nem volt monoton. Az idővonal ezért az adatbázis órájára (`clock_timestamp`, `created_at`, `started_at`) és a worker-naplóra épül; ezek egymással összhangban vannak (a kill 39.135Z, a SIGTERM a naplóban 39.196Z).

## 2. A (b) SLO negatív bizonyítéka: a worker 2 percig nem fut (M6/b2), 2026-12-12

### Hipotézis (a mérés előtt)
- **Mi történik:** a terhelés (0,2 feltöltés/s, 12 perc) a 4. percben kezdődő 2 perces worker-kiesésen keresztül fut. Közben az API fogad (`202`), a jobok `queued` állapotban várnak.
- **A worker visszajötte után:**
  - a sor néhány mp alatt kiürül, mert egy kis job kb. 10–100 ms;
  - nincs visszasorolás, mert a scale 0 SIGTERM-et küld, és a worker befejezi a folyamatban lévő jobot;
  - minden job `done` vagy validálási `failed` lesz, ahogy szántuk.
- **A (b) SLI-re hatás:**
  - „Rossz” lesz minden helyes job, amelyet a kiesés alatt vagy kevéssel előtte töltöttek fel, és a worker visszajötte után több mint 30 mp-cel a feltöltése után végez. Ez durván a kiesés első 90 mp-ében és a pod indulása alatt feltöltött helyes jobok: kb. (90 + indulás) × 0,2 × 0,8 ≈ 15 darab.
  - A teljes ablakban kb. 12 × 60 × 0,2 × 0,8 ≈ 115 helyes job van, így a (b) SLI kb. 0,85–0,9 lesz. Ez a 0,95-ös cél alatt van, a hibakeret-égés kb. 2–3.
  - A rule-idősor (`ratio_rate5m`) a worker visszajötte után esik, majd 5 perc múlva, a rossz események kiesésével visszaáll 1-re.
- **Az (a) SLI változatlan, 1,0:** az API a worker nélkül is kiszolgál, 5xx nem keletkezik.
- **Cáfolat:**
  - a (b) SLI a 0,95-ös cél fölött marad;
  - az (a) SLI 1 alatt;
  - elveszett vagy `failed` (technikai) job;
  - az Argo a szünet alatt visszaállítja a worker replikaszámát.

### Előzmény
- **Újraindulás reggel:** 2026-12-12T10:22:22Z-kor a Docker Desktop újraindult (a kind node konténere ekkor indult). A dev podjai `Unknown`/255-tel álltak le, és 10:22:39Z–10:23:32Z között újraindultak.
- **Állapot a futás előtt (10:27:59Z):**
  - a `koltes-dev` `Synced Healthy` volt a `04b0c5f`-en;
  - a sorban nem volt `queued` vagy `processing` job;
  - mind az öt Prometheus-target `up`.

### Lépések és időpontok (UTC)
A vezérlő script naplója:
```
2026-12-12T10:28:29.120Z vezérlő indul
2026-12-12T10:31:29.576Z Argo szünet: kubectl -n argocd patch application koltes-dev --type json -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'
application.argoproj.io/koltes-dev patched
2026-12-12T10:31:29.208Z syncPolicy utána: {"syncOptions":["CreateNamespace=true"]}
2026-12-12T10:32:29.526Z worker leállítása: kubectl -n dev scale deploy/worker --replicas=0
deployment.apps/worker scaled
pod/worker-65c67ff4b7-b6cxp condition met
2026-12-12T10:32:30.312Z worker pod megszűnt; replicas=0
2026-12-12T10:34:29.924Z worker visszaállítása: kubectl -n dev scale deploy/worker --replicas=1
deployment.apps/worker scaled
Waiting for deployment "worker" rollout to finish: 0 of 1 updated replicas are available...
deployment "worker" successfully rolled out
2026-12-12T10:34:30.798Z worker ready: worker-65c67ff4b7-rbngc 2026-12-12T10:34:30Z
2026-12-12T10:34:30.868Z Argo a szünet alatt: Synced Healthy replicas={"syncOptions":["CreateNamespace=true"]}
2026-12-12T10:41:10.881Z loadtest vége, kilépési kód 0
2026-12-12T10:41:10.884Z kész
```
- **Szüneteltetés:** a `koltes-dev` `spec.syncPolicy.automated` mezőjét JSON-patch törölte. Ezzel az automatikus szinkron és a `selfHeal` kikapcsolt; a `syncOptions` maradt, a Git nem változott.
- **A worker kiesése:**
  - Leállítás: `kubectl -n dev scale deploy/worker --replicas=0`, 10:32:29.5Z. A pod 10:32:30.3Z-kor megszűnt; a SIGTERM-re a worker azonnal kilépett, mert nem volt folyamatban job.
  - Visszaállítás: `--replicas=1`, 10:34:29.9Z. Az új pod (`worker-65c67ff4b7-rbngc`) 10:34:30Z-kor indult.
  - A kiesés kb. 2 perc volt.
- **A helyi óra ugrása:** a második és a harmadik sor sorrendje fordított (10:31:29.576Z, majd 10:31:29.208Z). A helyi (WSL) óra itt kb. 0,4 mp-et ugrott vissza, ahogy az M6/b-ben is. A lépések sorrendje a napló sorrendje.
- **Az Argo a szünet alatt:** a worker visszaállítása után (10:34:30.868Z) `Synced Healthy`, `automated` nélkül, és nem állította vissza a 0 replikát. A kiesés alatti Argo-állapotot nem rögzítettem.

### A visszaállítás a Gitből
10:41:21Z-kor, a terhelés ablakának vége (10:41:10Z) után:
```
$ kubectl apply -f deploy/argocd/app-dev.yaml
application.argoproj.io/koltes-dev configured

$ kubectl -n argocd get application koltes-dev -o jsonpath='{.spec.syncPolicy}'     # 10:41:29Z
{"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      1     1
worker   1     1
```
- Az élő Application `spec`-je mezőről mezőre megegyezik a `deploy/argocd/app-dev.yaml`-lal (Python-összevetés: `élő spec = Git`).
- A `selfHeal` és az automatikus szinkron a beállítás szintjén visszakapcsolt; működés közben (szándékos eltéréssel) nem próbáltam ki.

### Eredmény a teljes ablakra
A `scripts/loadtest.sh` összesítője (`docs/evidence/m6-loadtest/summary.json`):
- **Ablak:** 10:28:30.46Z – 10:41:10.47Z, `[760s]`.
- **Forgalom:** 144 feltöltés, mind `202`; a végállapotok 131 `done` és 13 validálási `failed`, eltérés a szándékolttól 0.

| SLI (Prometheus, az ablakra) | érték | cél | hibakeret-felhasználás |
|---|---|---|---|
| (a) nem 5xx | **1,0** (5xx: 0, 143,9 kérés) | 0,99 | 0 |
| (b) `done` 30 mp-en belül | **0,859** (113,7 / 132,4) | 0,95 | **2,81** |

- **A (b) SLO erre az ablakra elbukik, az (a) változatlan.** Ez a kísérlet célja: a (b) SLI-t valóban mozgatja a worker kiesése.
- **Egyéb értékek:**
  - `jobs_retried` 0, `jobs_failed_technical` 0;
  - `job_completion_done_p95` 93 mp;
  - `targets_up_min` 0: a worker targetje a kiesés alatt `down` volt.
- **A `queued_max` 0 itt félrevezető.** A sorhossz-gauge-ot a worker adja, és a kiesés alatt nem volt mit lekérni. Az új worker a felgyűlt sort az első gauge-frissítés és scrape előtt feldolgozta.

**Pontosan, a DB-ből és az új worker naplójából:**
```
állapotok (status, attempts, failure_kind): {('done', '1', ''): 131, ('failed', '1', 'validation'): 13}
az új worker (10:34:30-tól) által lezárt jobok: 96; a régi worker naplója a pod törlésével elveszett
  ebből done: 88, >30 mp: 18; validálási failed: 8
  feltöltéstől done-ig (mp), a 30 mp felettiek: 120.7 115.7 110.7 105.8 100.8 95.8 90.8 85.8 80.8 75.8 70.8 65.9 60.9 55.9 50.9 45.9 40.9 31.0
  legkorábbi/legkésőbbi >30 mp-es feltöltés: 2026-12-12T10:32:30.464646Z / 2026-12-12T10:34:00.464494Z
  done ≤30 mp az új workernél: 70
```
- Mind a 144 feltöltés `attempts=1`. Visszasorolás és technikai hiba nem volt.
- **A 18 rossz esemény:** a 10:32:30.46Z és 10:34:00.46Z között feltöltött helyes jobok, vagyis a kiesés első kb. 90 mp-ében érkezettek. Ezek mind 30 mp-nél később lettek `done`.
- **A pontos SLI** a 131 `done` jobra: (131 − 18) / 131 = **0,863**. Ez a kiesés előtt lezárt 43 jobot 30 mp-en belülinek veszi.
  - A régi pod naplója a scale 0 miatt a poddal együtt elveszett, ezért ezt közvetlenül nem igazoltam.
  - A Prometheus ablakszámítása (0,859) ezzel összhangban van; a kis eltérés az `increase` extrapolációja.

### A rule-idősor, 15 mp-es lépéssel
Nyers JSON: `docs/evidence/m6-loadtest/rules-range-15s.json` (10:27:00Z – 10:46:30Z, 10:46:52Z-kor lekérdezve). Táblázatban:
```
idő (UTC)  sli_b    burn_b   sli_a    burn_a   up_worker
10:27:00     NaN      NaN        -        -    1.000
10:27:15     NaN      NaN        -        -    1.000
10:27:30     NaN      NaN        -        -    1.000
10:27:45     NaN      NaN        -        -    1.000
10:28:00     NaN      NaN        -        -    1.000
10:28:15     NaN      NaN        -        -    1.000
10:28:30     NaN      NaN        -        -    1.000
10:28:45     NaN      NaN        -        -    1.000
10:29:00   1.000    0.000        -        -    1.000
10:29:15   1.000    0.000    1.000    0.000    1.000
10:29:30   1.000    0.000    1.000    0.000    1.000
10:29:45   1.000    0.000    1.000    0.000    1.000
10:30:00   1.000    0.000    1.000    0.000    1.000
10:30:15   1.000    0.000    1.000    0.000    1.000
10:30:30   1.000    0.000    1.000    0.000    1.000
10:30:45   1.000    0.000    1.000    0.000    1.000
10:31:00   1.000    0.000    1.000    0.000    1.000
10:31:15   1.000    0.000    1.000    0.000    1.000
10:31:30   1.000    0.000    1.000    0.000    1.000
10:31:45   1.000    0.000    1.000    0.000    1.000
10:32:00   1.000    0.000    1.000    0.000    1.000
10:32:15   1.000    0.000    1.000    0.000    1.000
10:32:30   1.000    0.000    1.000    0.000    1.000
10:32:45   1.000    0.000    1.000    0.000    0.000
10:33:00   1.000    0.000    1.000    0.000    0.000
10:33:15   1.000    0.000    1.000    0.000    0.000
10:33:30   1.000    0.000    1.000    0.000    0.000
10:33:45   1.000    0.000    1.000    0.000    0.000
10:34:00   1.000    0.000    1.000    0.000    0.000
10:34:15   1.000    0.000    1.000    0.000    0.000
10:34:30   1.000    0.000    1.000    0.000    0.000
10:34:45   1.000    0.000    1.000    0.000    1.000
10:35:00   0.667    6.667    1.000    0.000    1.000
10:35:15   0.667    6.667    1.000    0.000    1.000
10:35:30   0.667    6.667    1.000    0.000    1.000
10:35:45   0.660    6.792    1.000    0.000    1.000
10:36:00   0.667    6.667    1.000    0.000    1.000
10:36:15   0.660    6.792    1.000    0.000    1.000
10:36:30   0.654    6.923    1.000    0.000    1.000
10:36:45   0.660    6.792    1.000    0.000    1.000
10:37:00   0.660    6.792    1.000    0.000    1.000
10:37:15   0.667    6.667    1.000    0.000    1.000
10:37:30   0.667    6.667    1.000    0.000    1.000
10:37:45   1.000    0.000    1.000    0.000    1.000
10:38:00   1.000    0.000    1.000    0.000    1.000
10:38:15   1.000    0.000    1.000    0.000    1.000
10:38:30   1.000    0.000    1.000    0.000    1.000
10:38:45   1.000    0.000    1.000    0.000    1.000
10:39:00   1.000    0.000    1.000    0.000    1.000
10:39:15   1.000    0.000    1.000    0.000    1.000
10:39:30   1.000    0.000    1.000    0.000    1.000
10:39:45   1.000    0.000    1.000    0.000    1.000
10:40:00   1.000    0.000    1.000    0.000    1.000
10:40:15   1.000    0.000    1.000    0.000    1.000
10:40:30   1.000    0.000    1.000    0.000    1.000
10:40:45   1.000    0.000    1.000    0.000    1.000
10:41:00   1.000    0.000    1.000    0.000    1.000
10:41:15   1.000    0.000    1.000    0.000    1.000
10:41:30   1.000    0.000    1.000    0.000    1.000
10:41:45   1.000    0.000    1.000    0.000    1.000
10:42:00   1.000    0.000    1.000    0.000    1.000
10:42:15   1.000    0.000    1.000    0.000    1.000
10:42:30   1.000    0.000    1.000    0.000    1.000
10:42:45   1.000    0.000    1.000    0.000    1.000
10:43:00   1.000    0.000    1.000    0.000    1.000
10:43:15   1.000    0.000    1.000    0.000    1.000
10:43:30   1.000    0.000    1.000    0.000    1.000
10:43:45   1.000    0.000    1.000    0.000    1.000
10:44:00   1.000    0.000    1.000    0.000    1.000
10:44:15   1.000    0.000    1.000    0.000    1.000
10:44:30   1.000    0.000    1.000    0.000    1.000
10:44:45   1.000    0.000    1.000    0.000    1.000
10:45:00   1.000    0.000    1.000    0.000    1.000
10:45:15   1.000    0.000    1.000    0.000    1.000
10:45:30     NaN      NaN    1.000    0.000    1.000
10:45:45     NaN      NaN      NaN      NaN    1.000
10:46:00     NaN      NaN      NaN      NaN    1.000
10:46:15     NaN      NaN      NaN      NaN    1.000
10:46:30     NaN      NaN      NaN      NaN    1.000
```
Így olvasható:
- **`up_worker`:** 10:32:45Z és 10:34:30Z között 0, ez a kiesés.
- **A (b) SLI (`sli_b`)** 10:35:00Z-tól 0,654–0,667, a hibakeret-égés kb. 6,7. Ez az első scrape a visszajött workertől, amelyben a 18 késő `done` megjelenik.
- **10:37:45Z-kor már 1,0, nem 5 perccel később, ahogy a hipotézis várta.** A worker új podban indult, a számlálói 0-ról.
  - Az első mintájában a 18 rossz esemény már benne volt.
  - Amíg a régi pod utolsó mintája az 5 perces ablakban volt (kb. 10:37:30Z-ig), a `rate` a nullázódást látta és számolt vele.
  - Utána az ablakban csak az új sorozat mintái maradtak, és a `rate` a sorozat kezdő értékét nem számolja.
  - A rule-idősor tehát a romlás tartamát alábecsüli. A teljes ablakra számolt SLI (0,859) helyes, mert abban a régi minták is benne vannak.
  - Ugyanez a `rate`-tulajdonság magyarázta az M5/e2-ben a prod 409-es sorozat 0 értékét ([m5-observability.md](m5-observability.md), 5. rész).
- **Az (a) SLI (`sli_a`)** a teljes ablakban 1,000, az égés 0. 10:29:15Z előtt nincs sorozat, mert a gépi forgalmon kívül nem volt kérés. A végén NaN, mert a terhelés után nincs ilyen kérés.
- **A `sli_b` NaN** az elején és a végén: az ablakban nem volt lezárt job (0/0).

### Grafana-képernyőkép
A felhasználó készítette, `env=dev`, 2026-12-12 10:27:00 – 10:46:30 UTC:

![Dashboard a worker kiesése alatt](m6-dashboard-worker-kieses.png)

Összevetés a fenti adatokkal:
- **SLO-sor:**
  - (a) 100,00% és 0,00%; (b) 86,26% és 274,81%.
  - A (b) a dashboard teljes időtartományára (`$__range`, 19,5 perc) vonatkozik, nem a terhelés 760 mp-es ablakára. Ezért tér el a 0,859-től és a 2,81-től; a DB-ből számolt 0,863-mal összhangban van.
  - A (b) idősora kb. 10:35 és 10:37:30 között kb. 66%, ahogy a rule-idősor fent.
- **Kérés/s:** a `202` kb. 0,2/s 10:29 és 10:41 között, a kiesés alatt is. Az API a worker nélkül is fogadott.
- **Monitoring-vakfolt.** A worker-sor paneljeinek adatát maga a worker adja. Ahol hiba volt, ott nincs adat, vagy félrevezető:
  - **Sorhossz (queued jobok):** kb. 10:33 és 10:34:45 között **nincs adat**, mert a gauge-ot a worker adja. Ami előtte és utána látszik, mind 0.
    - Prometheus-lekérdezés: a `koltes_jobs_queued{env="dev"}`-nek 10:32:45Z és 10:34:30Z között nincs mintája, és az új pod első mintája (10:34:45Z) már 0.
    - A felgyűlt kb. 24 jobot a panel tehát egyszer sem mutatja.
  - **Jobok percenként és Job-időtartam:** ugyanebben a sávban szakadás.
  - **A „feltöltéstől done-ig p95” vonal kb. 1 mp a visszaállás után is, a 18 késő job nem látszik rajta.**
    - Az új pod első mintájában (10:34:45Z) a `koltes_job_completion_seconds_bucket{outcome="done",le="+Inf"}` már 26 volt, benne a 18 késő job.
    - A `rate` a sorozat kezdő értékét nem számolja (ugyanaz a hatás, mint a rule-idősornál).
    - Lekérdezve (`[1m]`, 15 mp-es lépés): 10:35 és 10:36:45 között 0,95 mp.
  - **Célok állapota (up):** a worker `up`, mert a panel az utolsó értéket mutatja (`lastNotNull`). A 10:32:45–10:34:30-as `down` itt nem látszik, a fenti `up_worker` sorozatban igen.
- **Következtetés:** a worker kiesése a dashboardon a hiányzó adatból és a (b) SLI-ből látszik. A sorhossz-panelből nem látszik. Ez ismert korlát, a README „Ismert korlátok” része írja le.

### Összevetés a hipotézissel
**Teljesült:**
- a (b) SLI a cél alatt (0,859, becsülve 0,85–0,9);
- az (a) SLI 1,0;
- nincs elveszett, visszasorolt vagy technikai hibás job;
- az Argo a szünet alatt nem állította vissza a replikát.

**Eltérések:**
- **18 rossz esemény, nem kb. 15:** a becslés a pod indulását nem számolta pontosan.
- **A rule-idősor kb. 2,75 percig volt a cél alatt, nem 5 percig.** Az okot fent írtam le.

## 3. Mentés és visszaállítás: szándékos adatvesztés `TRUNCATE`-tel a deven (M6/c), 2026-12-12
- **Forgatókönyv:** operátori hiba, egy véletlen `TRUNCATE uploads CASCADE` a dev adatbázisban, nem PVC-törlés.
- **Engedély:** a felhasználó a romboló lépést jóváhagyta. A romboló visszatöltést ő futtatta, és ő írta be a megerősítést.
- **A prodon** csak mentés és nem romboló `--verify-only` futott.
- **A `scripts/db-restore.sh` romboló módja** (az M6/c-ben bővítve):
  - kiírja a kontextust és a namespace-t;
  - a prod namespace-t csak a külön `--allow-prod` kapcsolóval fogadja el;
  - nem indul, ha api- vagy worker-pod fut;
  - a namespace nevének beírását kéri.
- **A védelem tesztje** üres próbafájllal, nem rombolóan:
  ```
  $ scripts/db-restore.sh prod <üres próbafájl> </dev/null
  HIBA: a prod adatbázis romboló visszatöltéséhez a --allow-prod kapcsoló kell.
  exit=1
  $ scripts/db-restore.sh prod <üres próbafájl> --allow-prod </dev/null
  kontextus: kind-koltes, namespace: prod, mód: --allow-prod
  HIBA: a prod namespace-ben még fut api vagy worker, előbb állítsd le őket: …
  exit=1
  $ scripts/db-restore.sh prod <üres próbafájl> --verify-only --allow-prod
  Használat: scripts/db-restore.sh <namespace> <fájl> [--verify-only | --allow-prod]
  exit=2
  ```

### Lépések, nyers kimenetek (UTC)
**0. Kontextus és Argo a szüneteltetés előtt:**
```
$ kubectl config get-contexts kind-koltes
CURRENT   NAME          CLUSTER       AUTHINFO      NAMESPACE
*         kind-koltes   kind-koltes   kind-koltes   
API szerver: https://127.0.0.1:40699
== Argo és podok (a szüneteltetés előtt), 2026-12-12T10:54:29.486Z
syncPolicy: {"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api-5c6894f6b8-rgkzj      true   1     2026-12-11T22:37:49Z
db-0                      true   3     2026-12-09T20:24:36Z
worker-65c67ff4b7-rbngc   true   0     2026-12-12T10:34:30Z
```
**1. Jelölő feltöltés a mentés előtt** (fiktív, 2 sor):
```
2026-12-12T10:54:38.456Z
{"id":"b3b38b81-a92c-48ab-9faa-8393e734e1e8","status":"queued"}
{"id":"b3b38b81-a92c-48ab-9faa-8393e734e1e8","status":"done","attempts":1,"rules_version":1,"created_at":"2026-12-12T10:54:38.466397+00:00","errors":[]}
{"upload_id":"b3b38b81-a92c-48ab-9faa-8393e734e1e8","rules_version":1,"currency":"HUF","months":[{"month":"2026-12","income":"5000.00","expense":"123.45","net":"4876.55","by_category":{"egyéb":"4876.55"}}]}
riport sha256: 22133cf86ecbb7b61698584f125c6b2a5922678dbf78a61c2d01f3c53440486b
```
**2. Mentés és ellenőrzés.** A mentéskori darabszámokat és ellenőrzőösszegeket a mentésből visszatöltött ideiglenes adatbázis adja:
```
$ scripts/db-backup.sh dev
OK   mentés: /home/bence/Code/koltes-elemzo/backups/dev-20261212T105444Z.dump
     namespace: dev, kezdés: 2026-12-12T10:54:44Z, vége: 2026-12-12T10:54:47Z
     méret: 27075738 bájt, jogosultság: 600
     sha256: 7b02850c6d55f3500c2f612978660900afabd02f2622362133b3777d644d5ddc
     táblaadat-bejegyzések: 3
     a mentés tartalma (sorszám, ellenőrzőösszeg): scripts/db-restore.sh dev /home/bence/Code/koltes-elemzo/backups/dev-20261212T105444Z.dump --verify-only
$ scripts/db-restore.sh dev /home/bence/Code/koltes-elemzo/backups/dev-20261212T105444Z.dump --verify-only
kontextus: kind-koltes, namespace: dev, mód: --verify-only
mentés: /home/bence/Code/koltes-elemzo/backups/dev-20261212T105444Z.dump
sha256: 7b02850c6d55f3500c2f612978660900afabd02f2622362133b3777d644d5ddc
NOTICE:  database "koltes_restore_check" does not exist, skipping
== a mentés tartalma (ideiglenes adatbázis: koltes_restore_check)
uploads 2279 1edb9f65ae488c3bbc19bd192f91f15c
transactions 979003 8e8ef54348ab339a53e51dc1d9bfb356
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-12T10:54:38.466397Z
== az élő adatbázis most
uploads 2279 1edb9f65ae488c3bbc19bd192f91f15c
transactions 979003 8e8ef54348ab339a53e51dc1d9bfb356
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-12T10:54:38.466397Z
OK   a mentés visszatölthető; az ideiglenes adatbázist törlöm
```
**3. A mentés után két új feltöltés.** Ezek a szándékos veszteség:
```
2026-12-12T10:55:05.175Z {"id":"c0331ea4-9492-410b-817c-102c84677487","status":"queued"}
2026-12-12T10:55:05.193Z {"id":"3386d854-2674-47f2-9c5a-fee74521889a","status":"queued"}
== a mentés óta létrejött feltöltések (created_at > a mentés legutóbbi feltöltése, 10:54:38.466397Z)
c0331ea4-9492-410b-817c-102c84677487|done|1|2026-12-12T10:55:05.183777Z|1
3386d854-2674-47f2-9c5a-fee74521889a|done|1|2026-12-12T10:55:05.201139Z|1
== db-stats a törlés előtt
uploads 2281 2d66af704cec78cb5040ef763983be65
transactions 979005 28556b15a670abef88c1bb81af0efdf2
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-12T10:55:05.201139Z
```
A régi sorok a mentés óta nem változtak: a két új feltöltés nélkül az ellenőrzőösszeg megegyezik a mentésével.
```
uploads_a_ket_uj_nelkul 2279 1edb9f65ae488c3bbc19bd192f91f15c
transactions_a_ket_uj_nelkul 979003 8e8ef54348ab339a53e51dc1d9bfb356
```
**4. Ellenőrzött `TRUNCATE`** (explicit `--context kind-koltes -n dev`; csak akkor fut, ha a pod a `dev` namespace-ben van, és az `uploads` sorszáma > 0):
```
== ellenőrzés a TRUNCATE előtt, 2026-12-12T10:55:31.483Z
kontextus: kind-koltes (https://127.0.0.1:40699), namespace: dev
a db-0 pod namespace-e: dev; uploads sorok: 2281
$ kubectl --context kind-koltes -n dev exec db-0 -c postgres -- psql … -c 'TRUNCATE uploads CASCADE'
TRUNCATE indul: 2026-12-12T10:55:31.732Z
NOTICE:  truncate cascades to table "transactions"
TRUNCATE TABLE
TRUNCATE vége: 2026-12-12T10:55:31.869Z
== db-stats a törlés után
uploads 0 -
transactions 0 -
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes -
```
**5. Argo-szünet és az írók leállítása:**
```
$ curl -s -w ' HTTP %{http_code}' localhost:18001/api/uploads/b3b38b81-a92c-48ab-9faa-8393e734e1e8
{"detail":"ismeretlen feltöltés"} HTTP 404
kontextus: kind-koltes, namespace: argocd (Application koltes-dev)
$ kubectl -n argocd patch application koltes-dev --type json -p '[{"op":"remove","path":"/spec/syncPolicy/automated"}]'   # 2026-12-12T10:55:41.575Z
application.argoproj.io/koltes-dev patched
== Argo és podok (szünet, az írók még futnak), 2026-12-12T10:55:41.129Z
syncPolicy: {"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      1     1
worker   1     1
api-5c6894f6b8-rgkzj      true   2026-12-11T22:37:49Z
db-0                      true   2026-12-09T20:24:36Z
worker-65c67ff4b7-rbngc   true   2026-12-12T10:34:30Z
$ kubectl -n dev scale deploy/api deploy/worker --replicas=0   # 2026-12-12T10:55:41.394Z
deployment.apps/api scaled
deployment.apps/worker scaled
pod/api-5c6894f6b8-rgkzj condition met
pod/worker-65c67ff4b7-rbngc condition met
írók leálltak: 2026-12-12T10:55:42.973Z
== Argo és podok (szünet, írók leállítva (20 mp-cel később)), 2026-12-12T10:56:02.978Z
syncPolicy: {"syncOptions":["CreateNamespace=true"]}
koltes-dev   OutOfSync   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      0     <none>
worker   0     <none>
db-0   true   2026-12-09T20:24:36Z
```
- A szüneteltetés alatt a `koltes-dev` `OutOfSync`, de nem állította vissza a replikákat, mert az `automated` (`selfHeal`) ki volt kapcsolva.
- A helyi (WSL) óra itt is kb. 0,4 mp-et ugrott vissza (10:55:41.575Z, majd 10:55:41.129Z); a sorrend a kimenet sorrendje.

**6. Romboló visszatöltés.** A felhasználó futtatta a saját termináljában, a kilépési kód 0. A napló (`backups/m6c-restore.log`, gitignore-olt) tartalma:
```
$ scripts/db-restore.sh dev backups/dev-20261212T105444Z.dump 2>&1 | tee backups/m6c-restore.log
kontextus: kind-koltes, namespace: dev, mód: romboló visszatöltés
mentés: backups/dev-20261212T105444Z.dump
sha256: 7b02850c6d55f3500c2f612978660900afabd02f2622362133b3777d644d5ddc
FIGYELEM: a dev adatbázis tartalma a mentésre cserélődik; ami a mentés után került be, elveszik.
A folytatáshoz írd be a namespace nevét (dev): OK   visszatöltve (dev), kezdés: 2026-12-12T10:57:23Z, vége: 2026-12-12T10:57:28Z
== az élő adatbázis a visszatöltés után
uploads 2279 1edb9f65ae488c3bbc19bd192f91f15c
transactions 979003 8e8ef54348ab339a53e51dc1d9bfb356
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-12T10:54:38.466397Z
```
A megerősítést (`dev`) a felhasználó írta be; a napló a beírt szöveget nem tartalmazza, ezért áll a prompt után közvetlenül az `OK` sor.

**7. Ellenőrzés, az írók visszaállítása, Argo a Gitből:**
```
$ scripts/db-stats.sh dev      # 10:59:03Z
uploads 2279 1edb9f65ae488c3bbc19bd192f91f15c
transactions 979003 8e8ef54348ab339a53e51dc1d9bfb356
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-12T10:54:38.466397Z
== az elveszett feltöltések a visszatöltés után
0
== Argo és podok (szünet, visszatöltés után, írók még állnak), 2026-12-12T10:59:14.879Z
syncPolicy: {"syncOptions":["CreateNamespace=true"]}
koltes-dev   OutOfSync   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      0     <none>
worker   0     <none>
db-0   true   2026-12-09T20:24:36Z
$ kubectl -n dev scale deploy/api deploy/worker --replicas=1   # 2026-12-12T10:59:15.173Z
deployment.apps/api scaled
deployment.apps/worker scaled
Waiting for deployment "api" rollout to finish: 0 of 1 updated replicas are available...
deployment "api" successfully rolled out
deployment "worker" successfully rolled out
írók ready: 2026-12-12T10:59:18.459Z
== Argo és podok (szünet, írók visszaállítva), 2026-12-12T10:59:18.461Z
syncPolicy: {"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      1     1
worker   1     1
api-5c6894f6b8-brjqv      true   2026-12-12T10:59:15Z
db-0                      true   2026-12-09T20:24:36Z
worker-65c67ff4b7-wpzbt   true   2026-12-12T10:59:15Z
$ kubectl apply -f deploy/argocd/app-dev.yaml   # 2026-12-12T10:59:25.700Z
application.argoproj.io/koltes-dev configured
== Argo és podok (a Gitből visszaállítva), 2026-12-12T10:59:25.995Z
syncPolicy: {"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api      1     1
worker   1     1
api-5c6894f6b8-brjqv      true   2026-12-12T10:59:15Z
db-0                      true   2026-12-09T20:24:36Z
worker-65c67ff4b7-wpzbt   true   2026-12-12T10:59:15Z
élő spec = Git (deploy/argocd/app-dev.yaml)
```
**8. A jelölő, az elveszett feltöltések és a dev E2E:**
```
2026-12-12T10:59:34.977Z
$ curl -s localhost:18001/api/uploads/b3b38b81-a92c-48ab-9faa-8393e734e1e8
{"id":"b3b38b81-a92c-48ab-9faa-8393e734e1e8","status":"done","attempts":1,"rules_version":1,"created_at":"2026-12-12T10:54:38.466397+00:00","errors":[]}
riport sha256 előtte: 22133cf86ecbb7b61698584f125c6b2a5922678dbf78a61c2d01f3c53440486b
riport sha256 utána:  22133cf86ecbb7b61698584f125c6b2a5922678dbf78a61c2d01f3c53440486b
a riport bájtra azonos (cmp -s)
$ curl -s -w ' HTTP %{http_code}' localhost:18001/api/uploads/c0331ea4-9492-410b-817c-102c84677487
{"detail":"ismeretlen feltöltés"} HTTP 404
$ curl -s -w ' HTTP %{http_code}' localhost:18001/api/uploads/3386d854-2674-47f2-9c5a-fee74521889a
{"detail":"ismeretlen feltöltés"} HTTP 404
$ curl -s localhost:18001/health/live
{"status":"ok","commit":"543b3ded91df767e07e1584e253125253c7dfe1e"}
$ E2E_BASE_URL=http://localhost:18001 uv run pytest e2e -q
...                                                                      [100%]
3 passed in 4.13s
```

### Számok a három időpontban
| | uploads | ellenőrzőösszeg | transactions | ellenőrzőösszeg |
|---|---|---|---|---|
| mentéskor (10:54:44Z, a mentésből) | 2279 | `1edb9f65…` | 979 003 | `8e8ef543…` |
| a törlés előtt (10:55:05Z után) | 2281 | `2d66af70…` | 979 005 | `28556b15…` |
| a törlés után (10:55:31Z) | 0 | – | 0 | – |
| a visszatöltés után (10:57:28Z) | **2279** | **`1edb9f65…`** | **979 003** | **`8e8ef543…`** |

A visszatöltés után minden tábla sorszáma és ellenőrzőösszege megegyezik a mentéskorival, az `alembic_version` (`3cbb53ae…`) végig változatlan.

### Ami elveszett a mentés és a törlés között
Pontosan két feltöltés a tételeivel. A mentés legutóbbi feltöltése 10:54:38.466397Z, a törlés 10:55:31.732Z:

| id | X-Request-ID | created_at (UTC) | állapot | tételek |
|---|---|---|---|---|
| `c0331ea4-9492-410b-817c-102c84677487` | `m6c-elveszo-1` | 2026-12-12T10:55:05.183777Z | `done`, attempts 1 | 1 |
| `3386d854-2674-47f2-9c5a-fee74521889a` | `m6c-elveszo-2` | 2026-12-12T10:55:05.201139Z | `done`, attempts 1 | 1 |

- Összesen 2 `uploads` sor és 2 `transactions` sor. Ez pontosan a különbség: 2281 − 2279 és 979 005 − 979 003.
- Más nem veszett el és nem változott: a régi sorok ellenőrzőösszege a két feltöltés nélkül a mentésével azonos.
- A visszatöltés után mindkettő `404` az API-n, és 0 sor a DB-ben.
- A felhasználó ezeket újra feltölthetné: a duplikáció-szűrés (`sha256`) ilyenkor új feltöltést hozna létre, mert a sor már nincs meg.

### RPO és RTO (ebben a próbában)
- **RPO:** a mentés (10:54:44Z) és a törlés (10:55:31.7Z) között eltelt kb. 47 mp, ennyi adat veszett el.
  - Ütemezett mentés nincs: a valós RPO a legutóbbi kézi `db-backup.sh` futás óta eltelt idő.
- **RTO** részletekben:
  - a visszatöltés 5 mp (10:57:23Z–10:57:28Z, másodperces felbontás);
  - az írók indulása 3,3 mp (10:59:15.2Z–10:59:18.5Z);
  - az Argo visszaállítása 1 mp alatt `Synced Healthy`.
  - A törléstől az Argo visszaállításáig 3 perc 54 mp telt el (10:55:31.9Z–10:59:25.7Z), ebben benne van a felhasználóra várakozás is.

### Prod: mentés és `--verify-only` (nem romboló)
```
kontextus: kind-koltes (https://127.0.0.1:40699), namespace: prod, 2026-12-12T10:59:47.744Z
syncPolicy: {"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-prod   Synced   Healthy   04b0c5ff690d076421bd15400da9970f1f81edd1
api-76b64557b6-cjp9p    true   2026-12-11T22:17:08Z
db-0                    true   2026-12-10T19:36:44Z
worker-74f9cb48-z9lbj   true   2026-12-11T22:17:08Z
$ scripts/db-backup.sh prod
OK   mentés: /home/bence/Code/koltes-elemzo/backups/prod-20261212T105947Z.dump
     namespace: prod, kezdés: 2026-12-12T10:59:47Z, vége: 2026-12-12T10:59:47Z
     méret: 11276 bájt, jogosultság: 600
     sha256: 948a6abf31af8badec36c0ec83b8ba61c299acebaf954495b7778ef84691ccc0
     táblaadat-bejegyzések: 3
     a mentés tartalma (sorszám, ellenőrzőösszeg): scripts/db-restore.sh prod /home/bence/Code/koltes-elemzo/backups/prod-20261212T105947Z.dump --verify-only
$ scripts/db-restore.sh prod /home/bence/Code/koltes-elemzo/backups/prod-20261212T105947Z.dump --verify-only
kontextus: kind-koltes, namespace: prod, mód: --verify-only
mentés: /home/bence/Code/koltes-elemzo/backups/prod-20261212T105947Z.dump
sha256: 948a6abf31af8badec36c0ec83b8ba61c299acebaf954495b7778ef84691ccc0
NOTICE:  database "koltes_restore_check" does not exist, skipping
== a mentés tartalma (ideiglenes adatbázis: koltes_restore_check)
uploads 27 13e8bbfa5bc61c99da2f3818c2ab60f5
transactions 83 5508b7fc31b97043fbd61a15972b9876
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:18:31.355342Z
== az élő adatbázis most
uploads 27 13e8bbfa5bc61c99da2f3818c2ab60f5
transactions 83 5508b7fc31b97043fbd61a15972b9876
alembic_version 1 3cbb53ae3485d46443b969ffd1937453
legutobbi_feltoltes 2026-12-11T22:18:31.355342Z
OK   a mentés visszatölthető; az ideiglenes adatbázist törlöm
exit=0
== adatbázisok a prod db-0-ban utána
koltes
postgres
template0
template1
koltes-prod   Synced   Healthy
```
- A prod mentése visszatölthető. Táblánként a sorszám és az ellenőrzőösszeg megegyezik az élő adatbázissal: 27 feltöltés, 83 tétel.
- Az ideiglenes adatbázis a végén nem maradt meg. A `koltes-prod` végig `Synced Healthy` volt, és a podjai nem indultak újra.

A mentésfájlok (`backups/dev-20261212T105444Z.dump`, `backups/prod-20261212T105947Z.dump`, `600`) helyben maradtak, a `backups/` gitignore-olt.

## 4. Hibás verzió a deven: nem létező image-tag és `git revert` (M6/d), 2026-12-12

### Hipotézis (a mérés előtt)
- **A hibás commit** pontosan egy fájlt változtat, a `deploy/overlays/dev/kustomization.yaml`-t, abban is csak a `newTag` sort: `sha-0000000000000000000000000000000000000000`.
  - A tag nem létezik: `docker buildx imagetools inspect …:sha-0000…` → `not found`.
  - A felhasználó fast-forwarddal lépteti a main-re. A `paths-ignore` (`deploy/overlays/*/kustomization.yaml`) miatt CI nem indul, így bot-commit sem írja felül.
- **Frissítési stratégia** (élő `kubectl get deploy`): az api és a worker is `RollingUpdate`, `maxUnavailable: 25%`, `maxSurge: 25%`, `progressDeadlineSeconds: 600`, 1 replika.
  - A Kubernetes 1 replikánál a `maxUnavailable`-t lefelé kerekíti (0), a `maxSurge`-öt felfelé (1).
  - Ezért a rollout előbb egy új podot indít, és a régit csak akkor állítja le, ha az új ready.
- **Mit jelent ez a szolgáltatásra:**
  - Az új podok nem indulnak el. Az api init-konténere (`migrate`) és a worker is ugyanazt az image-et kéri, ezért `ErrImagePull`, majd `ImagePullBackOff` lesz.
  - A régi api- és worker-pod tovább fut és kiszolgál: a `/health/live` `commit` mezője változatlan, a dev E2E zöld, a jobokat a régi worker dolgozza fel.
  - Kiesés nincs. A rollout megakad, és az új kód nem kerül ki.
- **`Recreate` stratégiánál** a régi podok előbb leállnának, és az API és a worker addig nem futna, amíg a hibát vissza nem vonják. Ez teljes kiesés lenne. Itt nem ez a beállítás; a Prometheus és a Grafana `Recreate`-et használ a PVC miatt (0012), de azokat ez a kísérlet nem érinti.
- **Az Argo:**
  - a szinkron után `Synced`, mert a manifest a Gitnek megfelelő;
  - a health `Progressing`, és a `progressDeadlineSeconds` (600 mp) után `Degraded` (`ProgressDeadlineExceeded`), ha addig nem jön revert.
- **A `git revert`** után az Argo a következő pollingnál (kb. 3 perc) visszaállítja a régi taget. Az új ReplicaSet 0-ra skálázódik, a régi podok érintetlenek, így újraindulás sincs; az Application `Synced Healthy`.
  - **A helyreállás ideje:** a revert pushától a `Synced Healthy`-ig, nagyjából az Argo pollingja.
- **Cáfolat:**
  - a régi pod leáll, vagy a `/health/live` commitja változik;
  - E2E-hiba;
  - CI-futás vagy bot-commit a hibás commitra;
  - a revert után a régi pod újraindul.

### Kiinduló állapot (11:11:47Z)
A main a `940057d deploy(dev): sha-24f025a`-n volt, a dev ezen futott:
```
== kiinduló állapot, 2026-12-12T11:11:47.906Z
syncPolicy: {"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   940057d397348f35d1fdccd2fcdb1070028ca09a
api-5b7dbfc6f6      1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
worker-589dc7c7c5   1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
api-5b7dbfc6f6-vf9tp      true   0     2026-12-12T11:11:17Z
db-0                      true   3     2026-12-09T20:24:36Z
worker-589dc7c7c5-nnz6m   true   0     2026-12-12T11:11:17Z
$ curl -s localhost:18001/health/live
{"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"}
$ E2E_BASE_URL=http://localhost:18001 uv run pytest e2e -q
3 passed in 4.12s
```

### A hibás commit és a revert
```
$ git show --stat 96fa192
96fa192 M6/d: SZÁNDÉKOSAN HIBÁS dev image-tag (nem létező sha), revert követi
 deploy/overlays/dev/kustomization.yaml | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
-    newTag: sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
+    newTag: sha-0000000000000000000000000000000000000000

$ git show --stat f03c39e
f03c39e Revert "M6/d: SZÁNDÉKOSAN HIBÁS dev image-tag (nem létező sha), revert követi"
 deploy/overlays/dev/kustomization.yaml | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
```
- A revert utáni fa azonos a hibás commit előttivel: `git diff 940057d f03c39e` üres.
- Mindkettőt a felhasználó léptette a main-re fast-forwarddal.
- **CI nem indult, csak a `secrets` (gitleaks) workflow**, amelynek nincs deploy-hatása:
  ```
  secrets main f03c39e push 2026-12-12T11:22:20Z
  secrets main 96fa192 push 2026-12-12T11:15:52Z
  secrets main 24f025a push 2026-12-12T11:06:37Z
  ci      main 24f025a push 2026-12-12T11:06:37Z
  ```
  A push időpontjának a `secrets` futás indulását veszem, mert azt a push indítja; a GitHub Events API ekkor még nem mutatta a mai pusht.

### A hibás állapot (11:20:37Z)
```
== hibás állapot, 2026-12-12T11:20:36.999Z
koltes-dev   Synced   Progressing   96fa19231c1eb0339da364d21f61ad48fc25ffde   2026-12-12T11:19:40Z
api-5b7dbfc6f6      1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
api-658bb58fbb      1     <none>   ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000
worker-589dc7c7c5   1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
worker-5d5b99896b   1     <none>   ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000
api-5b7dbfc6f6-vf9tp 1/1 Running 0 9m20s
api-658bb58fbb-6wzd6 0/1 Init:ErrImagePull 0 58s
db-0 1/1 Running 3 (58m
worker-589dc7c7c5-nnz6m 1/1 Running 0 9m20s
worker-5d5b99896b-kgz8t 0/1 ErrImagePull 0 58s
== az új api-pod eseményei
2026-12-12T11:19:39Z   Scheduled   Successfully assigned dev/api-658bb58fbb-6wzd6 to koltes-control-plane
2026-12-12T11:20:16Z   Pulling     Pulling image "ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000"
2026-12-12T11:20:16Z   Failed      Failed to pull image "ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000": rpc error: code = NotFound desc = failed to pull and unpack image "ghcr.io/bencebenko21/kol
2026-12-12T11:20:16Z   Failed      Error: ErrImagePull
2026-12-12T11:20:28Z   BackOff     Back-off pulling image "ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000"
2026-12-12T11:20:28Z   Failed      Error: ImagePullBackOff
== rollout
error: timed out waiting for the condition
$ curl -s localhost:18001/health/live
{"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"}
$ E2E_BASE_URL=http://localhost:18001 uv run pytest e2e -q
3 passed in 3.62s
E2E vége: 2026-12-12T11:20:44.220Z
```

### Folyamatos figyelés
5 mp-enként, 11:12:06Z–11:23:56Z, 139 minta (`idő | Argo-revízió, sync, health | /health/live | podok`). Az átmenetek környezete:
```
2026-12-12T11:19:39.463Z | 940057d Synced Healthy | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 worker-589dc7c7c5-nnz6m:Running:true::r0 
2026-12-12T11:19:44.618Z | 96fa192 Synced Progressing | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 api-658bb58fbb-6wzd6:Pending:false:PodInitializingErrImagePull:r0 worker-589dc7c7c5-nnz6m:Running:true::r0 worker-5d5b99896b-kgz8t:Pending:false:ErrImagePull:r0 
2026-12-12T11:19:49.765Z | 96fa192 Synced Progressing | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 api-658bb58fbb-6wzd6:Pending:false:PodInitializingErrImagePull:r0 worker-589dc7c7c5-nnz6m:Running:true::r0 worker-5d5b99896b-kgz8t:Pending:false:ErrImagePull:r0 
2026-12-12T11:19:54.908Z | 96fa192 Synced Progressing | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 api-658bb58fbb-6wzd6:Pending:false:PodInitializingImagePullBackOff:r0 worker-589dc7c7c5-nnz6m:Running:true::r0 worker-5d5b99896b-kgz8t:Pending:false:ImagePullBackOff:r0 
…
2026-12-12T11:22:39.647Z | 96fa192 Synced Progressing | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 api-658bb58fbb-6wzd6:Pending:false:PodInitializingImagePullBackOff:r0 worker-589dc7c7c5-nnz6m:Running:true::r0 worker-5d5b99896b-kgz8t:Pending:false:ImagePullBackOff:r0 
2026-12-12T11:22:44.789Z | 96fa192 Synced Progressing | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 api-658bb58fbb-6wzd6:Pending:false:PodInitializingImagePullBackOff:r0 worker-589dc7c7c5-nnz6m:Running:true::r0 worker-5d5b99896b-kgz8t:Pending:false:ImagePullBackOff:r0 
2026-12-12T11:22:49.932Z | f03c39e Synced Healthy | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 worker-589dc7c7c5-nnz6m:Running:true::r0 
2026-12-12T11:22:55.723Z | f03c39e Synced Healthy | {"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"} | api-5b7dbfc6f6-vf9tp:Running:true::r0 worker-589dc7c7c5-nnz6m:Running:true::r0 
```
A `/health/live` válasza mind a 139 mintában ugyanaz volt: `{"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"}`.

### A helyreállás (11:24:09Z)
```
== helyreállt állapot, 2026-12-12T11:24:09.226Z
syncPolicy: {"automated":{"prune":true,"selfHeal":true},"syncOptions":["CreateNamespace=true"]}
koltes-dev   Synced   Healthy   f03c39e415fbb4ebf75207dfccd04e292f49a42a   2026-12-12T11:22:46Z   2026-12-12T11:22:46Z
api-5b7dbfc6f6      1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
api-658bb58fbb      0     <none>   ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000
worker-589dc7c7c5   1     1        ghcr.io/bencebenko21/koltes-elemzo:sha-24f025ac95824a660d3137d61fb8fd1a5e60abd3
worker-5d5b99896b   0     <none>   ghcr.io/bencebenko21/koltes-elemzo:sha-0000000000000000000000000000000000000000
api-5b7dbfc6f6-vf9tp      true   0     2026-12-12T11:11:17Z
db-0                      true   3     2026-12-09T20:24:36Z
worker-589dc7c7c5-nnz6m   true   0     2026-12-12T11:11:17Z
$ curl -s localhost:18001/health/live
{"status":"ok","commit":"24f025ac95824a660d3137d61fb8fd1a5e60abd3"}
$ E2E_BASE_URL=http://localhost:18001 uv run pytest e2e -q
3 passed in 3.62s
E2E vége: 2026-12-12T11:24:13.298Z
```
- A hibás ReplicaSetek (`api-658bb58fbb`, `worker-5d5b99896b`) 0 replikára álltak, a hibás podok megszűntek.
- A régi podok (`api-5b7dbfc6f6-vf9tp`, `worker-589dc7c7c5-nnz6m`) 11:11:17Z óta futnak, `restartCount` 0. A kísérlet alatt egyszer sem indultak újra.

### Idővonal (UTC)
| idő | esemény | eltelt |
|---|---|---|
| 11:15:52 | a hibás commit pusha a main-re | 0 |
| 11:19:39 | az új api-pod ütemezve (Argo-szinkron indul) | +3:47 |
| 11:19:40 | az Argo szinkronja kész: `Synced Progressing` a `96fa192`-n | +3:48 |
| 11:20:16 | `Failed to pull image … NotFound`, `ErrImagePull` | +4:24 |
| 11:20:28 | `ImagePullBackOff` | +4:36 |
| 11:20:44 | dev E2E: 3 passed, a régi podokkal | |
| 11:22:20 | **a revert pusha** a main-re | **0** |
| 11:22:44.8 | az utolsó minta a hibás állapotban | |
| 11:22:46 | az Argo szinkronja a `f03c39e`-n kész (`operationState.finishedAt`) | **+0:26** |
| 11:22:49.9 | az első minta a revert után: `Synced Healthy`, hibás pod nincs, `/health/live` `24f025a…` | **+0:30** |
| 11:24:13 | dev E2E: 3 passed | +1:53 |

- **A helyreállás ideje:** a revert pushától a `Synced Healthy`-ig és a hibás podok eltűnéséig kb. 26–30 mp. A különbség a figyelés 5 mp-es mintavétele.
  - Ez rövidebb a hibás commit kb. 3 perc 48 mp-es szinkronjánál. Az Argo kb. 3 percenként kérdezi le a Gitet (webhook nincs), így a késés attól függ, hol tart a lekérdezési ciklus. A revert pusha valószínűleg közel esett egy lekérdezéshez; ezt nem mértem, csak a két késésből következtetek rá.
  - A legrosszabb eset tehát kb. 3 perc + a szinkron.
- **A hibás állapot** 11:19:40Z-től 11:22:46Z-ig tartott, kb. 3 perc 6 mp. A `progressDeadlineSeconds` (600 mp) addig nem telt le, ezért az Argo `Progressing` maradt, nem `Degraded`.

### Összevetés a hipotézissel
**Teljesült:**
- **Ki nem indult el:** az új podok `ErrImagePull`, majd `ImagePullBackOff` állapotba kerültek (az api-nál már a `migrate` init-konténer).
- **A szolgáltatás nem esett ki:** a régi podok újraindulás nélkül szolgáltak, mert a `RollingUpdate` 1 replikánál `maxUnavailable` 0, `maxSurge` 1. Ezt mutatja a `/health/live` változatlan commitja és a zöld E2E.
- **Az Argo:** `Synced Progressing`, a revert után `Synced Healthy`. A hibás ReplicaSetek 0-ra skálázódtak, a régi podok nem indultak újra.
- **A CI kimaradt:** egyik commitra sem indult CI, bot-commit nem jött.

**Nem mértem:** a `Degraded` állapotot, mert a revert a 600 mp-es határ előtt megtörtént.

**Összevetés az M4-gyel:** a prod `git revert`-es rollbackje ([m4-release-rollback.md](m4-release-rollback.md)) egy működő verzióról működőre váltott, 3 perc 13 mp alatt. Itt egy valóban hibás verzió volt kint, és mivel a régi podok szolgáltak tovább, a revert a felhasználók felé nem okozott változást.
