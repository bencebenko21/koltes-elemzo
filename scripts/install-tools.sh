#!/usr/bin/env bash
# A rögzített kind és kubectl letöltése a .tools/bin alá (sudo nélkül), sha256-ellenőrzéssel.
# Idempotens: ha a fájl már ott van és a checksumja egyezik, nem tölt le újra.
# Használat: scripts/install-tools.sh
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
bin="$root/.tools/bin"
mkdir -p "$bin"

if [ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]; then
  echo "Csak Linux x86_64 támogatott (a checksumok erre szólnak)." >&2
  exit 1
fi

# install <név> <url> <várt sha256>
install() {
  local name="$1" url="$2" sha="$3"
  local target="$bin/$name"
  if [ -f "$target" ] && echo "$sha  $target" | sha256sum --check --status -; then
    echo "OK   $name (már telepítve, checksum egyezik)"
    return
  fi
  local tmp
  tmp="$(mktemp "$bin/.$name.XXXXXX")"
  if ! curl -fsSL -o "$tmp" "$url"; then
    rm -f "$tmp"
    echo "HIBA $name: a letöltés nem sikerült: $url" >&2
    exit 1
  fi
  if ! echo "$sha  $tmp" | sha256sum --check --status -; then
    rm -f "$tmp"
    echo "HIBA $name: a checksum nem egyezik, nem telepítem." >&2
    exit 1
  fi
  chmod +x "$tmp"
  mv "$tmp" "$target"
  echo "ÚJ   $name -> $target"
}

install kind \
  "https://github.com/kubernetes-sigs/kind/releases/download/${KIND_VERSION}/kind-linux-amd64" \
  "$KIND_SHA256"
install kubectl \
  "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
  "$KUBECTL_SHA256"

"$bin/kind" version
"$bin/kubectl" version --client | head -n1
