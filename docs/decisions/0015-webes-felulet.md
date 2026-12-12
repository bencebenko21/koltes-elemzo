# 0015: Webes felület a kézi teszthez: egyetlen statikus HTML-fájl

- Dátum: 2026-12-12
- Állapot: elfogadva (w/a). A bizonyíték a `v0.4.0` után: `docs/evidence/web-felulet.md`.

## Kontextus
- A SPEC 4 egyszerű HTML-oldalt kér a `/` útvonalon; eddig ez egy beágyazott, csak űrlapos szöveg volt az `api.py`-ban.
- A kézi teszthez kell: CSV feltöltése, az állapot automatikus követése, a riport táblázatban, a hibák listája és a duplikáció jelzése.
- A SPEC 1 kizárja a frontend keretrendszert.
- A felhasználó keretei:
  - egyetlen statikus fájl;
  - nincs új függőség, build-eszköz vagy külső erőforrás;
  - a backend logikája nem változik.

## Döntés
- **Fájl:** `src/koltes/static/index.html`, beágyazott CSS-sel és JS-sel, keretrendszer nélkül.
- **Kiszolgálás:**
  - Az `api.py` induláskor egyszer beolvassa csomagadatként (`importlib.resources`); a `/` ezt adja vissza.
  - A hatchling a `src/koltes` csomag nem `.py` fájljait is a wheelbe teszi. A Dockerfile `uv sync --no-editable` lépése ezt telepíti, így a fájl a `site-packages`-ben van.
  - A Dockerfile és a `deploy/` nem változik.
- **`readOnlyRootFilesystem`:** csak olvasás, új volume nem kell. Kipróbálva: `docker run --read-only --tmpfs /tmp --user 10001`.
- **CSP** a `/` válaszán: `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`.
  - A böngésző tiltja a külső betöltést, a más címre küldést és a beágyazást.
  - A beágyazott JS és CSS miatt `'unsafe-inline'` kell. Ezt az alábbi szövegkezelési szabály ellensúlyozza.
- **Szövegkezelés:**
  - Ami a felhasználótól vagy az API-ból jön (kategória, hibaüzenet, `detail`, azonosító), az csak `textContent`-tel vagy `createElement` + `textContent`-tel kerül az oldalra.
  - Nincs `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` és `eval`.
- **Progresszív bővítés:** az űrlap (`action="/api/uploads"`, `multipart/form-data`, `name="file"`) JavaScript nélkül is elküldhető, a válasz JSON.
- **Riport:**
  - A havi tábla: hónap, bevétel, kiadás, nettó.
  - Havonta egy kétoszlopos kategóriatábla: kategória, nettó. Az API kategóriánként csak a nettót adja (`by_category`), ezért a bevétel–kiadás bontás csak a havi sorban van.
- **Állapotkövetés:** másodpercenként `GET /api/uploads/{id}`, legfeljebb 60 mp, utána „Frissítés” gomb.
- **Duplikáció:**
  - `200` a meglévő azonosítóval: „már fel volt töltve”.
  - `202`: új feltöltés, vagy technikai hiba utáni újrasorolás. Ezt az API nem különbözteti meg.

## Tesztek
- **Unit** (`tests/test_index_page.py`, adatbázis nélkül):
  - a `/` a csomagban lévő fájlt adja, `text/html`;
  - a CSP-fejléc pontos értéke;
  - az űrlap JavaScript nélkül is működik;
  - nincs HTML-ként értelmezett szöveg;
  - nincs külső erőforrás.
- **A régi teszt változatlan:** `test_index_page_has_upload_form`.
- **E2E** (`test_4_index_page`): a Compose-ban, a Dockerfile-ból épített image ellen. Ez bizonyítja, hogy a fájl bekerül az image-be.
- **A JavaScript viselkedését automata teszt nem ellenőrzi.**
  - A böngészős eszköz (pl. Playwright) új függőség lenne.
  - Node nincs a gépen, ezért a JS szintaxisa sincs géppel ellenőrizve.
  - Kézi próba a böngészőben az `examples/minta.csv`-vel, a `hibas.csv`-vel és egy duplikátummal (a felhasználó végzi).

## Következmények
- **Az oldal változása kiadást igényel:** csomagadat, ezért új image és új tag kell hozzá.
- **Trivy:** a vizsgálat (`--scanners vuln`) a HTML-fájlra nem változik, új csomag nincs.
- **Metrikák:** az állapotkövetés másodpercenként egy kérést küld a `GET /api/uploads/{id}`-re. Ez az (a) SLI kérései közé számít; a kézi teszt forgalma elhanyagolható.
