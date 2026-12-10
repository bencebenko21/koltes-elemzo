#!/usr/bin/env bash
# Kiadás v* tagre újraépítés nélkül (SPEC 6, 9.7; docs/decisions/0010).
# A main-en már megépített, átvizsgált sha-<SHA> image kap egy vX.Y.Z címkét, ugyanarra a digestre.
#
#   scripts/release.sh check <tag>     ellenőrzések; kimenet: sha=<commit>, digest=<sha256:…> sorok
#   scripts/release.sh promote <tag>   a vX.Y.Z címke létrehozása és a digest összevetése
#
# Környezet: REPO (pl. ghcr.io/bencebenko21/koltes-elemzo). A CI-ban a GHCR-login előtte megtörténik.
# A git-ellenőrzéshez teljes történet kell (checkout fetch-depth: 0), benne az origin/main.
set -euo pipefail

mode="${1:?Használat: scripts/release.sh check|promote <tag>}"
tag="${2:?Használat: scripts/release.sh check|promote <tag>}"
: "${REPO:?A REPO környezeti változó kell (pl. ghcr.io/<owner>/koltes-elemzo)}"

fail() {
  echo "HIBA: $*" >&2
  exit 1
}

# 0: létezik, 1: nincs ilyen tag; minden más hiba (hálózat, jogosultság) leállítja a scriptet,
# hogy egy elérhetetlen registry ne tűnjön „nem létező tagnek”
image_exists() {
  local err
  if err="$(docker buildx imagetools inspect "$1" 2>&1 >/dev/null)"; then
    return 0
  fi
  if grep -q "not found" <<<"$err"; then
    return 1
  fi
  fail "a registry nem válaszolt értelmezhetően ($1): $err"
}

digest_of() {
  docker buildx imagetools inspect "$1" --format '{{.Manifest.Digest}}'
}

[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "a tag formája vX.Y.Z kell legyen, ez: '$tag'"

sha="$(git rev-parse "refs/tags/$tag^{commit}")"

case "$mode" in
  check)
    git merge-base --is-ancestor "$sha" origin/main ||
      fail "a $tag ($sha) nem a main egy commitjára mutat"

    if image_exists "$REPO:$tag"; then
      fail "a $REPO:$tag már létezik; kiadott verziót nem írunk felül, adj új verziószámot"
    fi

    if ! image_exists "$REPO:sha-$sha"; then
      # a CI csak olyan main-commitra épít image-et, ami nem csak overlay-t módosít;
      # a deploy-commit üzenete megnevezi azt a commitot, aminek az image-ét telepítette
      subject="$(git log -1 --format=%s "$sha")"
      hint="Csak olyan main-commit tagelhető, amire a CI image-et épített (a csak deploy/overlays-t módosító commitra nem épít)."
      if [[ "$subject" =~ ^deploy\(dev\):\ sha-([0-9a-f]{7,40})$ ]]; then
        target="$(git rev-parse "${BASH_REMATCH[1]}^{commit}")"
        hint="A $tag egy CI deploy-commitra ($subject) mutat. Tageld azt a commitot, amit telepített: $target
  git tag -d $tag && git push origin :refs/tags/$tag
  git tag -a $tag -m $tag $target && git push origin $tag"
      fi
      fail "nincs $REPO:sha-$sha image. $hint"
    fi

    echo "sha=$sha"
    echo "digest=$(digest_of "$REPO:sha-$sha")"
    ;;

  promote)
    src_digest="$(digest_of "$REPO:sha-$sha")"
    # --prefer-index=false: bájtra pontos másolat. Nélküle egyetlen forrásmanifestnél a buildx
    # egy új manifest listába csomagolja, és a vX.Y.Z tag más digestet kapna (0010, mérés).
    docker buildx imagetools create --prefer-index=false --tag "$REPO:$tag" "$REPO@$src_digest"
    tag_digest="$(digest_of "$REPO:$tag")"
    [ "$tag_digest" = "$src_digest" ] ||
      fail "a $tag digestje ($tag_digest) eltér a sha-$sha digestjétől ($src_digest)"
    echo "OK   $REPO:$tag = $REPO:sha-$sha = $src_digest"
    ;;

  *)
    fail "ismeretlen mód: $mode (check vagy promote)"
    ;;
esac
