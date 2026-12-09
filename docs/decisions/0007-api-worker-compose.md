# 0007: API, worker és méretkorlát

- Dátum: 2026-12-09
- Állapot: elfogadva (M2/c1: API és worker; M2/c2: teljes Compose és E2E)

## Kontextus
Az M2/c köti össze a CSV-ellenőrzést, a kategorizálást és a job-sort egy HTTP API-val és egy
háttér-workerrel (SPEC 4, 9.3-9.5). A feltöltés `multipart/form-data`, a fájl legfeljebb 1 MiB.

## Döntés
- **python-multipart 0.0.34** (2026-11-16; a döntés napján ez a legfrissebb, és több mint 7 napos).
  A Starlette ezzel dolgozza fel a `multipart/form-data` kérést (`UploadFile`); a FastAPI csak a
  `standard` extrában hozná, a többi függőség ott nem kell. Nincs saját függősége; Apache-2.0,
  forrás: `github.com/Kludex/python-multipart`.
- **Méretkorlát két lépésben:**
  1. a feltöltési útvonal saját route-osztálya (`UploadLimitRoute`, csak a `POST /api/uploads`-ra):
     ha a `Content-Length` nagyobb, mint 1 MiB + 16 KiB (tűrés a multipart-határolókra és -fejlécekre),
     azonnal `413`, a törzs beolvasása nélkül. Nem middleware, hogy más kérést ne érintsen; az útvonal
     kezelője elé kerül, mert a FastAPI a form-törzset a végpont függvénye előtt dolgozza fel.
     Érvénytelen fejléc (nem csak ASCII számjegy, pl. `abc`, `-1`, `²`): `400`; 18 jegynél hosszabb szám:
     `413` (a Python `int()` 4300 jegy felett hibát dobna). A uvicorn az érvénytelen fejlécet már maga
     elutasítja (400); ez az ellenőrzés a második védvonal;
  2. a végpont legfeljebb 1 048 577 bájtot olvas a fájlból; ha ennyi megvan, `413`. Ez dönt a fejléc
     nélküli (chunked) kérésnél és a tűrésen belüli, de túl nagy fájlnál.
  Ilyenkor feltöltés nem jön létre. Chunked kérésnél a Starlette a teljes törzset feldolgozza (1 MB felett
  a `/tmp`-be ír), mielőtt a végpont dönt; ezt a kis alkalmazásnál elfogadjuk.
- **Hibaválaszok:** a saját hibák rögzített szövegűek; nem kezelt kivételnél a válasz csak
  `Internal Server Error` (a Starlette alapértéke, debug mód nélkül), SQL vagy traceback nélkül.
- **Érzékeny adat a naplóban:** az engine `hide_parameters=True` beállítással fut, így a SQLAlchemy
  hibaszövegei és naplói nem tartalmazzák az SQL-paramétereket (a CSV leírásait). A worker csak
  job-azonosítót, állapotot és darabszámot naplóz; kivételnél csak a típusát, a szövegét és a tracebacket
  nem, mert azok CSV-tartalmat hordozhatnak. Ára: a hibakereséshez a job azonosítójával kell a hibát
  helyben reprodukálni.
- **Azonosító:** a nem UUID formájú azonosító is `404`, nem a FastAPI alap `422`-je, mert a SPEC 9.5
  szerint ismeretlen azonosítóra `404` jár.
- **Worker:** külön folyamat ugyanabból az image-ből (`python -m koltes.worker`). Körönként egy
  tranzakcióban visszasorolja a beragadt jobokat és felvesz egyet, ezt azonnal commitolja; a
  feldolgozás eredményét egy második tranzakció írja. Üres sornál 1 mp-et vár (SPEC 9.4).
  Váratlan hibánál `retry_or_fail`; adatbázis-hibánál naplóz és tovább fut.
  SIGTERM/SIGINT esetén a folyamatban lévő jobot befejezi, utána kilép.
- **Compose (helyi teljes stack):** `db`, `migrate` (egyszer lefutó `alembic upgrade head`, a Kubernetes
  init container megfelelője), `api` és `worker`. Az image-et csak a `migrate` építi (`build: .`), a többi
  ugyanazt a `koltes:dev` taget használja `pull_policy: never`-rel; különben a Compose szolgáltatásonként
  külön, párhuzamosan építené ugyanazt az image-et. Az indítás előtt külön `docker compose build` fut
  (README, CI), hogy az image létezése ne függjön attól, milyen sorrendben indítja a Compose-verzió a
  szolgáltatásokat. Az `api` és a `worker` csak a sikeres migráció után
  indul. Az app-konténerek a Kubernetes-beállításhoz hasonlóan csak olvasható gyökérrel és `tmpfs` `/tmp`-vel
  futnak. Az `api` healthcheckje Pythonnal hívja a `/health/ready`-t (az image-ben nincs curl), így a
  `docker compose up --wait` akkor tér vissza, amikor az API az adatbázissal együtt kész.
- **E2E teszt (`e2e/`):** a SPEC 2. fejezetének három folyamata HTTP-n, egy futó példány ellen. A cím az
  `E2E_BASE_URL` (alap `http://localhost:8000`), így ugyanez a teszt fut a Compose és később a Kubernetes
  (port-forward) ellen. A jobra legfeljebb `E2E_TIMEOUT` mp-et vár (alap 30, az SLO szerint). Minden futás
  egyedi tartalmat tölt fel, mert a hash-duplikáció miatt egy ismételt futás különben `200`-at kapna. A
  `tests/` mellett külön mappa, ezért a sima `uv run pytest` nem gyűjti be.
- **CI `e2e` job:** pushra és PR-re is felépíti a Compose-stacket, és lefuttatja az E2E-t; hibánál kiírja
  a konténernaplókat. Az `image` job a `test` mellett az `e2e`-re is vár, így E2E-n elbukó kód nem kerül a
  GHCR-be és a devbe. Az E2E a helyben épített image-et teszteli; az `image` job ugyanabból a Dockerfile-ból
  és ugyanazon a commiton épít, ezért a kettő egyezik.
- **Naplózás:** most egyszerű szöveg a job-azonosítóval; a JSON log és a metrikák az M5-ben jönnek.

## Következmények
- Az API és a worker egymástól függetlenül skálázható és indítható újra; csak az adatbázison át
  kommunikálnak.
- A `/health/ready` már az adatbázist ellenőrzi (`SELECT 1`, 3 mp-es kapcsolódási időkorlát), ezért a
  Kubernetesben a Postgres nélküli telepítés nem lesz ready (az M2/d ezért kell a merge előtt).
