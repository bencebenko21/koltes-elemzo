#!/usr/bin/env bash
# Rögzített verziójú eszközök letöltése a .tools/bin alá (sudo nélkül), sha256-ellenőrzéssel.
# A verziók és checksumok: scripts/versions.env (forrásuk: docs/decisions/0004, 0009).
# Idempotens: ha a fájl már ott van és a checksumja egyezik, nem tölt le újra.
# Használat: scripts/install-tools.sh [kind] [kubectl] [trivy] [syft] [gitleaks]   (alap: mind)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
bin="$root/.tools/bin"
dl="$root/.tools/dl"
mkdir -p "$bin" "$dl"

if [ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]; then
  echo "Csak Linux x86_64 támogatott (a checksumok erre szólnak)." >&2
  exit 1
fi

# fetch <cél> <url> <várt sha256>: letöltés ideiglenes fájlba, csak egyező checksum után a helyére
fetch() {
  local target="$1" url="$2" sha="$3"
  if [ -f "$target" ] && echo "$sha  $target" | sha256sum --check --status -; then
    return 1 # már megvan
  fi
  local tmp
  tmp="$(mktemp "$target.XXXXXX")"
  if ! curl -fsSL -o "$tmp" "$url"; then
    rm -f "$tmp"
    echo "HIBA: a letöltés nem sikerült: $url" >&2
    exit 1
  fi
  if ! echo "$sha  $tmp" | sha256sum --check --status -; then
    rm -f "$tmp"
    echo "HIBA: a checksum nem egyezik, nem telepítem: $url" >&2
    exit 1
  fi
  mv "$tmp" "$target"
}

# install <név> <url> <várt sha256>: önálló bináris
install() {
  local name="$1" url="$2" sha="$3"
  if fetch "$bin/$name" "$url" "$sha"; then
    chmod +x "$bin/$name"
    echo "ÚJ   $name -> $bin/$name"
  else
    echo "OK   $name (már telepítve, checksum egyezik)"
  fi
}

# install_tgz <név> <url> <várt sha256>: a checksum a tar.gz-re szól (a kiadás checksums.txt-je szerint);
# az ellenőrzött archívum a .tools/dl alatt marad, belőle csak a <név> bináris kerül a bin alá
install_tgz() {
  local name="$1" url="$2" sha="$3"
  local archive="$dl/${url##*/}"
  if fetch "$archive" "$url" "$sha"; then
    echo "ÚJ   $name archívum, checksum egyezik"
  else
    echo "OK   $name archívum (már letöltve, checksum egyezik)"
  fi
  tar -xzf "$archive" -C "$bin" "$name"
  chmod +x "$bin/$name"
}

tools=("$@")
[ ${#tools[@]} -eq 0 ] && tools=(kind kubectl trivy syft gitleaks)

for t in "${tools[@]}"; do
  case "$t" in
    kind)
      install kind \
        "https://github.com/kubernetes-sigs/kind/releases/download/${KIND_VERSION}/kind-linux-amd64" \
        "$KIND_SHA256"
      "$bin/kind" version
      ;;
    kubectl)
      install kubectl \
        "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
        "$KUBECTL_SHA256"
      "$bin/kubectl" version --client | head -n1
      ;;
    trivy)
      install_tgz trivy \
        "https://github.com/aquasecurity/trivy/releases/download/${TRIVY_VERSION}/trivy_${TRIVY_VERSION#v}_Linux-64bit.tar.gz" \
        "$TRIVY_SHA256"
      "$bin/trivy" --version | head -n1
      ;;
    syft)
      install_tgz syft \
        "https://github.com/anchore/syft/releases/download/${SYFT_VERSION}/syft_${SYFT_VERSION#v}_linux_amd64.tar.gz" \
        "$SYFT_SHA256"
      grep -m1 '^Version' <<<"$("$bin/syft" version)"
      ;;
    gitleaks)
      install_tgz gitleaks \
        "https://github.com/gitleaks/gitleaks/releases/download/${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION#v}_linux_x64.tar.gz" \
        "$GITLEAKS_SHA256"
      echo "gitleaks $("$bin/gitleaks" version)"
      ;;
    *)
      echo "Ismeretlen eszköz: $t (választható: kind kubectl trivy syft gitleaks)" >&2
      exit 2
      ;;
  esac
done
