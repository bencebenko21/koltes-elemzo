# 0009: Titokkezelés és biztonsági vizsgálat (gitleaks, Trivy, Syft)

- Dátum: 2026-12-09
- Állapot: elfogadva (M3/a: eszközök, gitleaks, titokkezelés; M3/b: Trivy, SBOM, base image-ek, CI-jogosultság)

## Kontextus
A SPEC 6 és 9.8 szerint:
- valódi titok nem lehet Gitben;
- gitleaks fut minden pushnál és PR-nél;
- Trivy vizsgálja az image-et (kritikus hibánál a CI elbukik, a javítás nélküli hibák kimaradnak);
- a Syft SPDX JSON SBOM-ot készít artifactként.

Az eszközverziók rögzítettek, és csak legalább 7 napos kiadás használható.

## Döntés

### Eszközök: hivatalos binárisok checksummal, wrapper action-ök nélkül
| Eszköz | Verzió | Kiadva | Letöltött fájl |
|---|---|---|---|
| Trivy | v0.77.0 | 2026-12-01 | `trivy_0.77.0_Linux-64bit.tar.gz` |
| Syft | v1.57.2 | 2026-11-16 | `syft_1.57.2_linux_amd64.tar.gz` |
| gitleaks | v8.30.1 | 2026-03-21 | `gitleaks_8.30.1_linux_x64.tar.gz` |

- **A checksum forrása:** a kiadás hivatalos checksum-fájlja a GitHub-kiadás oldalán:
  - `https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_checksums.txt`
  - `https://github.com/anchore/syft/releases/download/v1.57.2/syft_1.57.2_checksums.txt`
  - `https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_checksums.txt`

  Ezekből a linux x86_64 `tar.gz` sora került a `scripts/versions.env`-be (2026-12-09-én letöltve). A Trivy és a Syft checksum-fájljához sigstore-aláírás is tartozik (`.sigstore.json`). Ezt nem ellenőrizzük, mert nincs `cosign`: a bizalom alapja a GitHub-kiadás HTTPS-en, és a checksum rögzítése Gitben.
- A `scripts/install-tools.sh` tölti le őket a `.tools/` alá, sudo nélkül. Az archívumot a checksum ellenőrzése után tartja meg, és csak ebből bontja ki a binárist; eltérő checksumnál semmit nem telepít. Választható eszközlistával fut (a CI csak a szükségeset kéri, a bootstrap a `kind kubectl`-t). Helyben és CI-ban ugyanaz a verzió fut.
- Miért nem az action-ök (`aquasecurity/trivy-action`, `anchore/sbom-action`, `gitleaks/gitleaks-action`):
  - egy wrapper action is külső kód, ami a CI-ban fut;
  - a `trivy-action` több tagje (`v0.33.0`…`v0.35.0`) ugyanazon a napon (2026-03-20) jelent meg újra, ami tag-átírásra utal;
  - a `gitleaks-action` v3 szervezeti fiókban licenckulcsot kér.

### gitleaks
- Külön workflow (`.github/workflows/secrets.yml`), mert a `ci.yml` push-triggere csak a main-re szól. A SPEC minden pushot kér: a `secrets` workflow bármely ágra és tagre pusholáskor és minden PR-nél fut.
- A teljes Git-történetet vizsgálja (`fetch-depth: 0`, `gitleaks git`). Találatnál a job elbukik, a naplóban a titok helyén `REDACTED` áll (`--redact`).
- Saját szabály és kivétel (`.gitleaks.toml`) nincs. A CI rögzített, nem titkos Postgres-jelszavára (0006) a gitleaks nem jelez.
- A merge commitokat a `gitleaks git` (`git log -p`) nem vizsgálja külön. Ez akkor kockázat, ha egy merge commit saját tartalmat visz be (konfliktusfeloldás); a mostani két merge commit (`def80b3`, `ea09b84`) nem visz be ilyet (`git show --cc`: 0 sor).

### Titokkezelés (SPEC 6)
- Helyben: a `.env` gitignore-olt, Gitben csak a `.env.example` van, üres jelszóval. A jelszót a README parancsa generálja kiírás nélkül.
- Kubernetesben: a `koltes-db` Secretet a `scripts/db-secret.sh` hozza létre, a bootstrap hívja (0008). Gitben nincs Secret-manifest, ezért az Argo CD nem kezeli.
- CI-ban: a `GITHUB_TOKEN` jobonként minimális jogosultsággal fut; más titok nincs. A CI Postgres-jelszava szándékosan nem titok (0006).

### Image-vizsgálat és SBOM a CI-ban (M3/b)
- Az `image` job minden pushnál és PR-nél fut (`needs: [test, e2e]`), lépései:
  1. `docker build` (tag `sha-<SHA>`);
  2. **Trivy:** `trivy image --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1`, a táblázat a job naplójában;
  3. **Syft:** `syft docker:<image> -o spdx-json=sbom.spdx.json`, majd `actions/upload-artifact` (v7.0.2, 2026-10-07, commit `cf430e030ddbb5b0abf93d22962f4752f3646cd9`), artifact `sbom-<SHA>`, a GitHub alapértelmezett megőrzési idejével;
  4. **csak main-pushnál:** GHCR-login és `docker push`.
- A GHCR-be pontosan az az image kerül, amit a Trivy átvizsgált és amiből az SBOM készült; nincs újraépítés.
- A Trivy sebezhetőség-adatbázisa futáskor töltődik le, mert frissnek kell lennie, ezért nincs rögzítve. Ugyanaz az image egy későbbi futásban új CVE miatt elbukhat; ez szándékos.
- A `docker/setup-buildx-action` és a `docker/build-push-action` kikerült: a sima `docker build` és `docker push` elég, így két külső action-nel kevesebb fut.

### Kompromisszum: `packages: write` PR-en is
- A GitHub Actions jogosultsága job szintű, lépésenként nem adható meg. Az `image` job PR-en is fut (build, vizsgálat, SBOM), ezért a `packages: write` PR-futásban is megvan a tokenben.
- Miért elfogadható:
  - PR-nél a GHCR-login és a push lépés nem fut (`if: github.event_name == 'push' && github.ref == 'refs/heads/main'`);
  - forkból jövő PR-nél a GitHub a `GITHUB_TOKEN`-t mindenképp csak olvashatóra korlátozza;
  - a saját repóban PR-t nyitni amúgy is csak írási joggal lehet.
- A szigorúbb változat egy külön, csak main-en futó `publish` job lenne `packages: write`-tal. Ehhez a vizsgált image-et (kb. 180 MB) `docker save`-vel artifactként kellene átadni, vagy újra kellene építeni, és akkor nem pontosan a vizsgált image kerülne ki. Az egyszerűség és a „vizsgált = kiadott” elv miatt maradt az egy job.

### Trivy-kivétel csak jóváhagyással
- `.trivyignore` (vagy bármilyen Trivy-kivétel, küszöblazítás) csak a projekt gazdájának kifejezett jóváhagyásával kerülhet be, indoklással és dátummal.
- Kritikus találatnál a sorrend:
  1. a base image digestjének frissítése egy legalább 7 napos kiadásra (lásd lent);
  2. ha a hiba Python-függőségben van, a függőség frissítése (szintén legalább 7 napos kiadás);
  3. csak ha egyik sem segít: kivétel-javaslat a gazdának, a CVE-vel, az érintett csomaggal és az indoklással.
- Az első jóváhagyott kivétel (2026-12-11): `.trivyignore.yaml`, csak a külső image-ek vizsgálatára, lejárattal; lásd 0012.

### Base image-ek digestre rögzítve
| Image | Tag | Kiadva | Digest (multi-arch index) |
|---|---|---|---|
| Python | `python:3.12.16-slim-trixie` | 2026-11-28 | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` |
| uv | `ghcr.io/astral-sh/uv:0.13.9` | 2026-11-17 | `sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d` |

- A Python-digest megegyezik az előtte használt `python:3.12-slim` taggel (a build cache-ből jött), tehát a tartalom nem változott, csak rögzült.
- A uv verziója egyezik a CI `setup-uv` beállításával (0.13.9); a kettőt együtt érdemes frissíteni.
- **A frissítés módja:**
  1. új tag kiválasztása, aminek a kiadása (Docker Hub `last_updated`, illetve a uv GitHub-kiadása) legalább 7 napos;
  2. a digest lekérése: `docker buildx imagetools inspect <image>:<tag>` (`Digest:` sor);
  3. a Dockerfile `FROM`/`COPY --from` sorainak és a fejléc-megjegyzés dátumainak cseréje;
  4. helyben `docker build`, Trivy (`--severity CRITICAL --ignore-unfixed --exit-code 1`), és az app indítása;
  5. napló, PR, a CI zöld.
- Hátrány: a base image biztonsági javításai nem jönnek automatikusan, csak a digest frissítésével. Ezt a Trivy jelzi, ha kritikus.

## Következmények
- Eszközfrissítés: az új verzió kiadási dátumának legalább 7 napja kell legyen. A frissítés lépései:
  1. a `versions.env` verziójának és checksumjának cseréje a kiadás `checksums.txt`-jéből;
  2. `scripts/install-tools.sh`;
  3. a napló.
- A gitleaks csak a Gitbe került tartalmat nézi. A helyi `.env`-et (ami valódi jelszót tartalmaz) a `.gitignore` védi; a munkakönyvtárat szándékosan nem vizsgáljuk, mert a találat a `.env`-ből jönne.
