#!/usr/bin/env bash
# build_headless_image.sh — online provisioning of the derived headless CI
# image (E07 P4). This is the ONLY place the image is built: the test wrapper
# never builds or pulls implicitly; it verifies a preloaded image whose recipe
# key matches this checkout and refuses anything else (exit 2).
#
#   bash ci/build_headless_image.sh [--no-cache]
#   bash ci/build_headless_image.sh --check        # offline: is the local image current?
#   bash ci/build_headless_image.sh --print-key    # print the recipe key
#
# Recipe inputs: ci/devkit-headless.Dockerfile + ci/devkit-headless.lock
# (base manifest digest, platform, Debian snapshot date, exact package pins).
# Recipe key = sha256(Dockerfile + lock), written to the image label
# org.openmt2.recipe-key and to /etc/openmt2/build-info.
# Network: needed here (snapshot.debian.org + base digest pull if not cached).
# Offline rebuild: retain the base image (digest) and the full dependency
# closure or a local snapshot mirror; see REPRODUCE.md.
set -uo pipefail

CI_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
LOCK=$CI_DIR/devkit-headless.lock
DOCKERFILE=$CI_DIR/devkit-headless.Dockerfile
IMAGE=${TESTROOM_HEADLESS_IMAGE:-${E06_HEADLESS_IMAGE:-openmt2-devkit-headless:local}}

die() { echo "build_headless_image: $*" >&2; exit 2; }
usage() {
  cat <<'EOF'
usage: build_headless_image.sh [--no-cache]
       build_headless_image.sh --check | --print-key
env: TESTROOM_HEADLESS_IMAGE (legacy E06_HEADLESS_IMAGE) default openmt2-devkit-headless:local
EOF
}

lock_get() { sed -n "s/^$1=//p" "$LOCK" | head -1; }

[ -f "$LOCK" ] || die "lock not found: $LOCK"
[ -f "$DOCKERFILE" ] || die "Dockerfile not found: $DOCKERFILE"
BASE_DIGEST=$(lock_get base_digest)
PLATFORM=$(lock_get platform)
SNAPSHOT=$(lock_get snapshot_date)
[ -n "$BASE_DIGEST" ] && [ -n "$PLATFORM" ] && [ -n "$SNAPSHOT" ] \
  || die "incomplete lock $LOCK (base_digest/platform/snapshot_date)"

# the Dockerfile must reference exactly the locked base digest and snapshot
grep -qx "FROM ghcr.io/open-mt2/devkit@${BASE_DIGEST}" "$DOCKERFILE" \
  || die "Dockerfile FROM does not match lock base_digest ${BASE_DIGEST}"
grep -q "^ARG SNAPSHOT_DATE=${SNAPSHOT}\$" "$DOCKERFILE" \
  || die "Dockerfile ARG SNAPSHOT_DATE default does not match lock snapshot_date ${SNAPSHOT}"
grep -qx "snapshot_date=${SNAPSHOT}" "$LOCK" || die "lock snapshot_date line missing"

# recipe identity over ALL recipe inputs (Dockerfile + lock, lock carries the base digest)
RECIPE_KEY=$( { cat "$DOCKERFILE"; printf '\n--- lock ---\n'; cat "$LOCK"; } | sha256sum | cut -d' ' -f1 )

nocache=()
case "${1:-}" in
  --print-key) echo "$RECIPE_KEY"; exit 0 ;;
  --check)
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
      echo "build_headless_image: image $IMAGE is not present; build it online first: bash $CI_DIR/build_headless_image.sh" >&2
      exit 1
    fi
    have=$(docker image inspect -f '{{index .Config.Labels "org.openmt2.recipe-key"}}' "$IMAGE" 2>/dev/null || true)
    if [ "$have" != "$RECIPE_KEY" ]; then
      echo "build_headless_image: image $IMAGE is stale (label recipe-key='${have:-none}', expected '$RECIPE_KEY'); rebuild: bash $CI_DIR/build_headless_image.sh" >&2
      exit 1
    fi
    echo "image_ok: $IMAGE recipe_key=$RECIPE_KEY"
    exit 0
    ;;
  --no-cache) nocache=(--no-cache) ;;
  "") ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; die "unknown argument: $1" ;;
esac

command -v docker >/dev/null 2>&1 || die "docker not found"
echo "build_headless_image: image=$IMAGE recipe_key=$RECIPE_KEY base=$BASE_DIGEST platform=$PLATFORM snapshot=$SNAPSHOT"
docker build ${nocache[@]+"${nocache[@]}"} \
  --platform "$PLATFORM" \
  --build-arg SNAPSHOT_DATE="$SNAPSHOT" \
  --build-arg RECIPE_ID="$RECIPE_KEY" \
  -f "$DOCKERFILE" -t "$IMAGE" "$CI_DIR" || die "docker build failed"
id=$(docker image inspect -f '{{.Id}}' "$IMAGE")
label=$(docker image inspect -f '{{index .Config.Labels "org.openmt2.recipe-key"}}' "$IMAGE")
npkgs=$(docker run --rm --entrypoint bash "$IMAGE" -c 'sed -n "/^\[packages\]$/,\$p" /etc/openmt2/packages.lock | grep -vcE "^\[|^#|^$"' 2>/dev/null || echo "?")
echo "build_headless_image: built id=$id recipe_key_label=$label packages=$npkgs image=$IMAGE"
