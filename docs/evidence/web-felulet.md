# Bizonyíték: webes felület a kézi teszthez és a `v0.4.0` kiadás

- **Döntés:** [0015](../decisions/0015-webes-felulet.md).
- **A kód:** `82b58c9` (w/a): `src/koltes/static/index.html`, `src/koltes/api.py`, `tests/test_index_page.py`, `e2e/test_flows.py`.
- **Kiadás:** `v0.4.0` (annotált tag a `82b58c9`-on); a `deploy(prod): v0.4.0` bot-commit `db0bd56`.
- **Ebben a fájlban nincs jelszó és CSV-tartalom.** A feltöltéseket azonosító, állapot és hash jelöli.

## 1. Helyben, a merge előtt (2026-12-12, w/a)
- `uv run --env-file .env pytest -q`: 170 passed (165 + 5 új).
- A Compose-ban (`docker compose build && docker compose up -d --wait`), `uv run pytest e2e -q`: 4 passed.
- **Csomagolás az image-ben, csak olvasható gyökérrel:**
  ```
  $ docker run --rm --read-only --tmpfs /tmp --user 10001 koltes:dev python -c "…resources.files('koltes').joinpath('static/index.html')…"
  /app/.venv/lib/python3.12/site-packages/koltes/static/index.html
  9198 karakter
  ```
- **Trivy** (`--scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1`) a `koltes:dev`-en: exit 0, a `debian 13.8` réteg és minden Python-csomag 0.
- **Böngészős kézi próba** (a felhasználó, Compose):
  - `examples/minta.csv`: `done`, riport;
  - `examples/hibas.csv`: `failed`, 7 hiba;
  - ugyanaz a fájl újra: duplikáció.
  - A felhasználó jelzése szerint rendben.

## 2. CI
| Futás | Esemény | Eredmény |
|---|---|---|
| `49009832151` | PR (`web`) | zöld |
| `49010072641` | main push (`82b58c9`) | test, e2e, image, external-images, deploy-dev zöld; release, deploy-prod kimaradt |
| `49010072631` | `secrets` (main) | zöld |
| `49011172472` | `v0.4.0` tag | test zöld (18:38:20–18:38:46Z), release zöld (18:38:48–18:39:08Z), deploy-prod zöld (18:39:11–18:39:18Z) |

A `release` job naplója:
```
sha=82b58c991fef9b96347cda102d2890ac4504eeed
digest=sha256:a44e805efeb2ef8323ab1f4aaa44aee9a675c6fccfc3902a79a7b5e25365a6a0
Trivy (újravizsgálat, --image-src remote, CRITICAL, --ignore-unfixed): debian 13.8: 0
OK   ghcr.io/bencebenko21/koltes-elemzo:v0.4.0 = …:sha-82b58c991fef9b96347cda102d2890ac4504eeed = sha256:a44e805e…
```

## 3. Dev, a main-re kerülés után (18:33:03Z)
- **Argo:** `koltes-dev` `Synced/Healthy` az `a0c8bcd deploy(dev): sha-82b58c9`-en; az api és a worker image-e `sha-82b58c9…`.
- **`/health/live`:** `{"status":"ok","commit":"82b58c991fef9b96347cda102d2890ac4504eeed"}`.
- **`GET /`:**
  - `HTTP/1.1 200 OK`, `content-type: text/html; charset=utf-8`;
  - `content-security-policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`;
  - a törzs bájtra azonos a `src/koltes/static/index.html`-lel (`cmp`).
- **E2E a dev ellen:** 4 passed.

## 4. Prod, a `v0.4.0` után (18:43:51Z – 18:44:17Z)
- **Argo:**
  - a `koltes-prod` szinkron-történetében a `db0bd56` 18:39:29Z-kor települt, 11 mp-cel a `deploy-prod` vége után;
  - mindhárom Application `Synced/Healthy` a `db0bd56`-on, `automated` `{prune, selfHeal}`.
- **Podok:**
  - api és worker `ghcr.io/bencebenko21/koltes-elemzo:v0.4.0`, új podok, restart 0;
  - a `db-0` nem indult újra (kora 4h42m).
- **`/health/live`:** `{"status":"ok","commit":"82b58c991fef9b96347cda102d2890ac4504eeed"}`.
- **`GET /`:** 200, `text/html`, a fenti CSP-fejléc; a törzs bájtra azonos a forrásfájllal.
- **E2E a prod ellen:** 4 passed.

### A korábbi feltöltések megmaradtak
A `v0.4.0` előtt (18:39:29Z) létrejött mind a 9 feltöltés az új API-n át is olvasható, az állapota egyezik a DB-vel:

| Azonosító | Létrejött (UTC) | DB | API | Riport |
|---|---|---|---|---|
| `9ff21c94…` | 14:04:36 | done | done | 200 |
| `7d3e23f6…` | 14:04:37 | done | done | 200 |
| `bf476fe2…` | 14:04:38 | failed | failed | 409 |
| `6824af95…` | 14:04:39 | done | done | 200 |
| `2905bcb9…` | 17:27:14 | done | done | 200 |
| `9f66660d…` | 17:27:15 | done | done | 200 |
| `cd0fbd31…` | 17:27:16 | failed | failed | 409 |
| `e24d2c8e…` | 17:27:17 | done | done | 200 |
| `d8c6785b…` | 18:10:16 (felhasználó, kézi próba) | done | done | 200 |

- **A feltöltések eredete:**
  - A 14:04-esek a friss klónos próba prod-E2E-jéből jönnek ([M7](m7-fresh-clone.md)), a 17:27-esek az M7/e végső ellenőrzéséből.
  - A `d8c6785b…` eredete: felhasználó, kézi próba. A felhasználó a böngészős próbája közben küldte a prod port-forwardján át, az `examples/minta.csv`-ből. A tartalom egyezik: sha256 `b5bd96ba…`, 992 bájt.
- **`db-stats.sh prod`:**
  - a kiadás után és a prod-E2E előtt: uploads 9, transactions 52;
  - a prod-E2E után: uploads 13, transactions 65. A 4 E2E-teszt hozta létre.
- **A korábbi jelölő feltöltés nincs a prodban:**
  - az M5/e2 jelölő feltöltése (2026-12-11T22:18:31Z) a friss klónos próbánál törölt fürttel együtt eltűnt (M7/d, 13:57:47Z);
  - a próba előtti prod-mentés (`backups/prod-20261212T135646Z.dump`, 27 feltöltés, `--verify-only`-val ellenőrizve) tartalmazza;
  - a fürtöt nem állítottuk vissza ebből a mentésből.

## 5. Rollback (nem kellett)
Ha kellene, a `deploy(prod): v0.4.0` commit (`db0bd56`) `git revert`-je; a prod a `v0.3.0`-ra áll vissza (README, „Rollback”). Nem próbáltuk ki ennél a kiadásnál, az eljárás az M4-ben ki volt próbálva.
