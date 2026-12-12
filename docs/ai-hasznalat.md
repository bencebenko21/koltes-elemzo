# AI-használat

A projekt az elejétől a végéig egy AI-kódolóasszisztenssel (Claude Code) készült. Ez a dokumentum röviden leírja, hogyan, és hogyan ellenőriztük a munkáját.

- **Mindenre a forrás a [docs/ai-log.md](ai-log.md):** 42 bejegyzés, 2026-12-07 és 2026-12-12 között, ez utóbbiban az M7/c is. Itt csak olyasmi szerepel, ami ott rögzítve van.
- **A zárójeles hivatkozások** (pl. M6/a) az ai-log bejegyzéseinek címére mutatnak.
- **A felhasználó saját véleményét ez a dokumentum nem írja le.** Arra az ai-log „Felhasználói megjegyzések” szakaszai szolgálnak.

## 1. Munkarend
A szabályok a [CLAUDE.md](../CLAUDE.md)-ben vannak, minden munkamenet elején betöltődnek:
- **Terv, jóváhagyás, kód:** egyszerre egy mérföldkő egy kis szelete, szeletenként egy commit, jóváhagyás után.
- **„Kész” csak lefuttatott ellenőrzés után,** a parancs és a kimenete megmutatva. Amit nem próbáltunk ki, azt ki kell mondani.
- **Tesztet nem szabad törölni vagy lazítani** azért, hogy zöld legyen.
- **Valódi titok soha nem kerülhet fájlba vagy commitba.** A felhasználó ezt kiterjesztette: az Argo CD és a Grafana jelszava kimenetbe sem kerül, csak a lekérdezésük módja (M1/c1, M5/c).
- **A felhasználónál maradó lépések:**
  - minden `git push`;
  - a main-re léptetés;
  - minden `v*` tag;
  - a prod romboló visszatöltése: az asszisztens csak a parancsot adja meg (M6/c).
- **Romboló parancs előtt szólni kell,** és jóváhagyás kell. Például a fürt törlése és a `docker compose down -v` a friss klónos próbához (M7/d).
- **Minden szelet végén ai-log-bejegyzés:** kérés, eredmény, hibák, ellenőrzés, és hely a felhasználó megjegyzéseinek.

A felhasználó nem ír kódot, de minden változtatást átnéz.

**A felhasználó közlése szerint (2026-12-12)** a terveket és a diffeket egy külön Claude-beszélgetésben, tanácsadóként is átnézte. A döntéseket, a jóváhagyást, és minden pusht, léptetést és tagelést ő végezte.

## 2. A szakmai ellenőrzés
Az ai-logban rögzített esetek, amikor a felhasználó kérése vagy döntése alakította a megoldást, vagy egy ellenőrzés kiszűrt egy hibát.

A „Ki” oszlop a felhasználó 2026-12-12-i megadása szerint, az ai-loggal összevetve:
- **tanácsadói felülvizsgálat → felhasználó:** a fogás a felhasználó külön tanácsadói beszélgetéséből jött, a döntést ő hozta;
- **közös:** a felhasználó megadása szerint közös fogás;
- **asszisztens:** az asszisztens saját ellenőrzése;
- **felhasználó:** a kérés tőle jött.

| Eset | Mi történt | Ki | Bejegyzés |
|---|---|---|---|
| ellátási lánc | Action-ök és image-ek commit SHA-ra, illetve digestre rögzítve, csak legalább 7 napos kiadás (a túl friss `setup-uv` v10.4.2 helyett v10.4.1) | tanácsadói felülvizsgálat → felhasználó | M1/b, M3/b, M5/b |
| új függőség hitelessége | a `httpx2` csomag eredetét a commit előtt ellenőriztük a Starlette forrásában és dokumentációjában | felhasználó | M1/a |
| Trivy-kivétel | a Postgres image kritikus CVE-jénél az asszisztens megállt és kérdezett. A felhasználó egy szűk, lejáró kivételt választott: egy CVE, egy útvonal, 2027-01-31-ig, csak a külső image-ek vizsgálatában. | tanácsadói felülvizsgálat → felhasználó | M5/b |
| dashboard-hiba | az 5xx-panel „No data” hibája a felhasználó képernyőképén látszott. A javítás mellé teszt került, amely minden hányados-panelen megköveteli az `or vector(0)`-t. | közös | M5/e1 |
| prod-védelem | a felhasználó feltétele: a `db-restore.sh` a prodot `--allow-prod` nélkül visszautasítja. Ez hozzá lett adva és tesztelve. | tanácsadói felülvizsgálat → felhasználó | M6/c |
| kockázatos parancs | a tervezett `pkill -9 -f koltes.worker` a prod workert is leállította volna, mert egy node-on futnak. Helyette csak a dev konténer PID-je, a `cmdline` ellenőrzése után. | asszisztens | M6/b |
| elnyelt hiba | a mentés-script `\|\| true`-ja elnyelt egy 60 mp-es időtúllépést, és „OK”-t írt ki. Javítva, a hibás mentés törölve. | asszisztens | M6/a |
| nem ellenőrzött állítás | a „`selfHeal` magától visszaállítja” és az „SLO riaszt” mondatok nem voltak kipróbálva. Pontosítva: nincs kipróbálva, illetve nincs riasztás. | asszisztens | M6/d, M6/e |
| előre jelzett állapot | a felhasználó kétszer jelezte késznek a CI-t és a bot-commitot, amikor még nem volt kész. Az asszisztens ellenőrizte, és megvárta. | asszisztens | M5/b léptetés után, M6/d |
| reprodukálhatóság | a friss klónos próba öt eltérést talált a README-ben. Mind javítva, és új klónból újrafuttatva. | tanácsadói felülvizsgálat → felhasználó (a próba sorrendje: képernyőképek, mentések, Docker Hub, csak utána a romboló előkészítés); a próbát az asszisztens futtatta | M7/d, M7/d2, M7/d3 |

## 3. Amiben az AI tévedett
Az ai-log „Hibák” szakaszai alapján csoportosítva. Mindegyiket a commit előtt vagy a következő szeletben javítottuk.

- **Elnyelt kilépési kód egy csővezetékben** (3 bejegyzés):
  - a `check-tools.sh` `| head`-je (M0);
  - a `grep -m1` pipefail mellett, ezt a shellcheck jelezte (M3/a);
  - a `|| true` a mentésnél (M6/a).
- **Pontatlan vagy ellenőrizetlen állítás a dokumentációban** (10 bejegyzés):
  - `--frozen` és `--locked` összekeverve (M2/b);
  - ki nem próbált Argo-parancs (M4/c2);
  - a 409-es érték téves magyarázata (M5/e2);
  - kézzel írt, hibás evidence-sor (M6/b);
  - rossz kereszthivatkozás (M6/b2);
  - még nem létező README-részre mutató hivatkozás (M6/c);
  - „riaszt” (M6/d);
  - „selfHeal magától” (M6/e);
  - rossz bizonyíték-hivatkozás (M7/a);
  - téves indoklás (M7/b).
- **Hibás mérés vagy lekérdezés** (7 bejegyzés):
  - rossz `gh run list` argumentum (M2/d2);
  - félreolvasott registry-manifest (M4/b);
  - rossz `grep`-minta (M4/c1);
  - rosszul idézett `psql` (M6/a);
  - jövőbe nyúló Prometheus-lekérdezés (M6/b);
  - elrontott összevetés (M6/b2);
  - egy dashboard-vonal félreértése (M7, b2-kép).
- **Téves feltevés egy könyvtárról vagy eszközről** (5 bejegyzés):
  - a Python `csv` modul viselkedése (M2/a);
  - az `uv` dátumkorlátja (M2/b);
  - a FastAPI belső route-objektuma (M5/a);
  - a promtool lebegőpontos egyezése (M5/d1);
  - a `gitleaks dir` argumentumai (M3/b).

**Az egyik hibát az ellenőrzés sem szűrte ki:** egy `pkill -f` a saját shellt is leállította (M2/c1). Egy másik esetben a gépi jóváhagyás állított meg egy `docker compose down -v`-t, amely a fejlesztői adatbázist törölte volna (M2/c2).

## 4. Hogyan ellenőriztük
- **Minden „kész” mögött ott van a parancs és a kimenete** az ai-logban vagy a [bizonyítékokban](evidence/): pytest, ruff, gitleaks, CI-futások azonosítóval, Argo-állapot, E2E.
- **A kísérletek előre leírt hipotézissel indultak, és az eltérést is rögzítettük:**
  - M6/b: a worker leállítása;
  - M6/b2: SLO-romlás;
  - M6/d: hibás verzió.
- **A pontos számok forrása az adatbázis és a pod-napló,** nem az extrapoláló Prometheus-függvények (M6/b, M6/b2).
- **A végső próba:** a README alapján, friss klónból, üres fürttel (M7/d).

## 5. Felhasználói megjegyzések
- A felhasználó saját észrevételei az [ai-log.md](ai-log.md) bejegyzéseinek végén, a „Felhasználói megjegyzések” szakaszokban vannak.
- Jelenleg 1 szakasz van kitöltve (M2/d).
- Az üres szakaszok szándékosan üresek. Ezeket a felhasználó tölti ki, az asszisztens nem ír bele.
