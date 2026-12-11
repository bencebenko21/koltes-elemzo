#!/usr/bin/env bash
# Helyi kind fürt + Argo CD + a dev és a prod környezet (namespace, Secret, Application) + megfigyelés.
# Idempotens: többször is futtatható.
# Csak a kind-<CLUSTER_NAME> kontextuson dolgozik, más fürthöz nem nyúl.
# Használat: scripts/bootstrap.sh
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=versions.env
source "$root/scripts/versions.env"
"$root/scripts/install-tools.sh" kind kubectl
export PATH="$root/.tools/bin:$PATH"

k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }

if ! docker info >/dev/null 2>&1; then
  echo "HIBA: a Docker-démon nem érhető el (a kindnek kell)." >&2
  exit 1
fi

# 1. Fürt
echo "== fürt: $CLUSTER_NAME"
# nem csővel: pipefail mellett a grep -q korai kilépése SIGPIPE-ot okozhatna a kind-nak,
# és a feltétel tévesen hamis lenne
if grep -qx "$CLUSTER_NAME" < <(kind get clusters 2>/dev/null); then
  echo "OK   már létezik"
else
  kind create cluster --name "$CLUSTER_NAME" --image "$KIND_NODE_IMAGE" \
    --config "$root/deploy/kind-config.yaml" --wait 120s
fi

# 2. Argo CD: hivatalos, rögzített verziójú manifest, checksum-ellenőrzéssel.
#    Server-side apply: a nagy CRD-k nem férnek el a kliensoldali apply annotációjában.
echo "== Argo CD $ARGOCD_VERSION"
manifest="$root/.tools/argocd-install-$ARGOCD_VERSION.yaml"
if ! { [ -f "$manifest" ] && echo "$ARGOCD_INSTALL_SHA256  $manifest" | sha256sum --check --status -; }; then
  curl -fsSL -o "$manifest.tmp" \
    "https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"
  if ! echo "$ARGOCD_INSTALL_SHA256  $manifest.tmp" | sha256sum --check --status -; then
    rm -f "$manifest.tmp"
    echo "HIBA: az Argo CD manifest checksumja nem egyezik." >&2
    exit 1
  fi
  mv "$manifest.tmp" "$manifest"
fi
k create namespace argocd --dry-run=client -o yaml | k apply -f -
k apply -n argocd --server-side --force-conflicts -f "$manifest" >/dev/null
echo "OK   manifest alkalmazva"
k wait --for condition=established crd/applications.argoproj.io --timeout=60s
k -n argocd rollout status deployment/argocd-repo-server --timeout=300s
k -n argocd rollout status deployment/argocd-server --timeout=300s
k -n argocd rollout status statefulset/argocd-application-controller --timeout=300s

# 3-4. Környezetenként (SPEC 9.7): előbb a namespace és a saját adatbázis-jelszó Secret
#      (nincs Gitben, minden környezetnek külön véletlen jelszó), csak utána az Application,
#      hogy a Postgres és az app első indulásakor a Secret már meglegyen.
for env in dev prod; do
  echo "== namespace és Secret: $env"
  k create namespace "$env" --dry-run=client -o yaml | k apply -f -
  "$root/scripts/db-secret.sh" "$env"

  echo "== Application: koltes-$env"
  k apply -f "$root/deploy/argocd/app-$env.yaml"
done

# 5. Megfigyelés (SPEC 9.9): Prometheus és Grafana a monitoring namespace-ben, a devet és a prodot is figyeli.
echo "== namespace és Application: koltes-monitoring"
k create namespace monitoring --dry-run=client -o yaml | k apply -f -
# a Grafana admin-jelszava (nincs Gitben); az Application előtt, hogy a pod első indulásakor meglegyen
"$root/scripts/grafana-secret.sh"
k apply -f "$root/deploy/argocd/app-monitoring.yaml"

echo "KÉSZ. Állapot: kubectl --context kind-$CLUSTER_NAME -n argocd get applications"
