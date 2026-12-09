#!/usr/bin/env bash
# Eszközellenőrzés mérföldkőig.
# Használat: scripts/check-tools.sh [M0..M7]   (alapértelmezés: M0)
# Hibával (1) csak akkor lép ki, ha a megadott mérföldkőig kötelező eszköz hiányzik.
# A későbbi mérföldkövek és az opcionális eszközök hiánya csak figyelmeztetés.
set -uo pipefail

# a scripts/install-tools.sh által telepített, rögzített verziójú eszközök előnyt élveznek
export PATH="$(cd "$(dirname "$0")/.." && pwd)/.tools/bin:$PATH"

target="${1:-M0}"
if [[ ! "$target" =~ ^M[0-7]$ ]]; then
  echo "Hibás paraméter: '$target' (várt: M0..M7)" >&2
  exit 2
fi
target_n="${target#M}"

missing=0

# ellenőrzés: név, mérföldkő (szám), kötelező-e (1/0), parancs, ami sikeres, ha az eszköz megvan
check() {
  local name="$1" ms="$2" required="$3" cmd="$4"
  local out
  # pipefail: a csővezeték bármely hibája hiánynak számít (pl. "kubectl ... | head")
  if out=$(bash -o pipefail -c "$cmd" 2>&1 | head -n1); then
    printf 'OK     M%s  %-16s %s\n' "$ms" "$name" "$out"
  elif [ "$required" -eq 1 ] && [ "$ms" -le "$target_n" ]; then
    printf 'HIÁNY  M%s  %-16s (kötelező ehhez: %s)\n' "$ms" "$name" "$target"
    missing=1
  elif [ "$required" -eq 1 ]; then
    printf 'később M%s  %-16s (még nem kell)\n' "$ms" "$name"
  else
    printf 'opc.   M%s  %-16s (nem kötelező)\n' "$ms" "$name"
  fi
}

echo "Eszközellenőrzés, cél: $target"
check git            0 1 'git --version'
check uv             0 1 'uv --version'
check python3.12     0 1 'uv python find 3.12'
check docker         1 1 'docker --version'
check docker-daemon  1 1 'docker info --format "server {{.ServerVersion}}"'
check kubectl        1 1 'kubectl version --client | head -n1'
check kind           1 1 'kind version'
check gh             1 1 'gh --version'
check gh-auth        1 1 'gh auth status >/dev/null 2>&1 && echo bejelentkezve'
check docker-compose 2 1 'docker compose version'
# trivy, syft, gitleaks: M3-tól kötelező; a rögzített verziót a scripts/install-tools.sh telepíti
check argocd         1 0 'argocd version --client --short'
check trivy          3 1 'trivy --version'
check syft           3 1 'syft version'
check gitleaks       3 1 'gitleaks version'
check jq             0 0 'jq --version'

if [ "$missing" -ne 0 ]; then
  echo "EREDMÉNY: hiányzó kötelező eszköz $target-ig." >&2
  exit 1
fi
echo "EREDMÉNY: minden kötelező eszköz megvan $target-ig."
