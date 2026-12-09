# 0004: kind és idempotens bootstrap script, nem Terraform

- Dátum: 2026-12-09
- Állapot: elfogadva

## Kontextus
A SPEC verziózott kind konfigurációt és egy idempotens bootstrap scriptet kér rögzített eszközverziókkal, valamint indoklást arra, miért nem Terraform. Felhőszolgáltató nincs; minden egy helyi gépen, WSL2-ben fut.

## Döntés
- `deploy/kind-config.yaml`: egy node-os fürt; a node image digestre rögzítve a `scripts/versions.env`-ben.
- `scripts/versions.env`: minden eszköz verziója és sha256 checksumja (kind, kubectl, kind node image, Argo CD manifest). Csak legalább 7 napos kiadás.
- `scripts/install-tools.sh`: a kind és a kubectl a `.tools/bin` alá kerül, sudo nélkül, checksum-ellenőrzéssel.
- `scripts/bootstrap.sh`: fürt (ha nincs), Argo CD a hivatalos manifestből (`kubectl apply --server-side --force-conflicts`), majd a dev Application. Minden lépés idempotens (létezés-ellenőrzés, deklaratív `apply`). Csak a `kind-koltes` kontextuson dolgozik.

## Indoklás (miért nem Terraform)
- Nincs felhős erőforrás, amit állapotfájlban kellene követni; a fürt eldobható, és percek alatt újra létrehozható.
- A fürt tartalmát az Argo CD kezeli Gitből (GitOps). Terraform mellette egy második, ütköző igazságforrás lenne.
- A Terraform kind providere közösségi, és állapotfájlt (`terraform.tfstate`) igényel; ez egy helyi, egyfelhasználós fürtnél több hibalehetőség, mint haszon.
- Egy bash script a meglévő eszközökkel (kind, kubectl) egyszerűbben olvasható és átnézhető.

## Alternatívák
- Terraform + kind provider + kubernetes/helm provider: lásd fent.
- Argo CD Helm charttal: a SPEC (9.7) a hivatalos manifestet írja elő, Helm nélkül.
- Rendszerszintű eszköztelepítés (apt, sudo): nem reprodukálható verzió, és sudo kell hozzá.
