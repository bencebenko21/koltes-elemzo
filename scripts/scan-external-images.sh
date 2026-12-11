#!/usr/bin/env bash
# A deploy/ alatti, digesttel rögzített külső image-ek Trivy-vizsgálata (SPEC 9.8; docs/decisions/0012):
# kritikus, javítható sebezhetőségnél hibával lép ki. Mindegyik image-et megvizsgálja, a végén összesít.
# A saját app image-ét (ghcr.io/…/koltes-elemzo, tag az overlayben) a ci.yml image jobja vizsgálja.
# Kivételek: .trivyignore.yaml (CVE + útvonal + lejárat, csak jóváhagyással; docs/decisions/0012).
# Használat: scripts/scan-external-images.sh   (a trivyt telepíti, ha hiányzik)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
"$root/scripts/install-tools.sh" trivy >/dev/null

mapfile -t images < <(grep -rhoE '^\s*image:\s*\S+@sha256:[0-9a-f]{64}' "$root/deploy" \
  | sed -E 's/^\s*image:\s*//' | sort -u)
if [ "${#images[@]}" -eq 0 ]; then
  echo "HIBA: nincs digesttel rögzített image a deploy/ alatt." >&2
  exit 1
fi

failed=()
for image in "${images[@]}"; do
  echo "== $image"
  if ! "$root/.tools/bin/trivy" image --image-src remote --scanners vuln --severity CRITICAL \
    --ignore-unfixed --ignorefile "$root/.trivyignore.yaml" --exit-code 1 --no-progress \
    "$image"; then
    failed+=("$image")
  fi
done

if [ "${#failed[@]}" -gt 0 ]; then
  printf 'HIBA: kritikus, javítható sebezhetőség: %s\n' "${failed[@]}" >&2
  exit 1
fi
echo "OK   ${#images[@]} külső image, kritikus javítható sebezhetőség nincs"
