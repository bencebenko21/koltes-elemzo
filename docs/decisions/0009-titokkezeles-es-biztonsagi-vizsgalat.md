# 0009: Titokkezelés és biztonsági vizsgálat (gitleaks, Trivy, Syft)

- Dátum: 2026-12-09
- Állapot: elfogadva (M3/a: eszközök, gitleaks, titokkezelés; az M3/b a Trivy, az SBOM és a base image-ek részével egészíti ki)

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

## Következmények
- Eszközfrissítés: az új verzió kiadási dátumának legalább 7 napja kell legyen. A frissítés lépései:
  1. a `versions.env` verziójának és checksumjának cseréje a kiadás `checksums.txt`-jéből;
  2. `scripts/install-tools.sh`;
  3. a napló.
- A gitleaks csak a Gitbe került tartalmat nézi. A helyi `.env`-et (ami valódi jelszót tartalmaz) a `.gitignore` védi; a munkakönyvtárat szándékosan nem vizsgáljuk, mert a találat a `.env`-ből jönne.
