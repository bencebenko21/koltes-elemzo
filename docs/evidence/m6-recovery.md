# M6 bizonyíték: helyreállítási próbák

- Mérföldkő: M6 („Kész, ha”: bizonyítékok a `docs/evidence/` alatt; SPEC 6, 7, 9.4, 9.10)
- A kísérletek a deven futnak, egymás után, egyszerre egy. Jelszó, token és CSV-tartalom ebben a fájlban nincs; a tesztfájlokról csak a sorszám és a méret.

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
