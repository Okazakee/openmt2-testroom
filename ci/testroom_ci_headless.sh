#!/usr/bin/env bash
# testroom_ci_headless.sh — headless CI (Xvfb in the devkit image).
#
# From the laptop host (one backend, own container, offline):
#   bash ci/testroom_ci_headless.sh <gl|vk|gles> [testroom_ci.sh options...]
#   e.g. testroom_ci_headless.sh vk --artifacts ~/openmt2/evidence-out
#
# Outer mode (host): requires the local derived image openmt2-devkit-headless:local
# to be provisioned already with `bash ci/build_headless_image.sh` (online; it is
# never built or pulled here, never pushed), then runs this same script inside
# the container (TESTROOM_HEADLESS_INNER=1) as the host
# uid:gid. The workspace is mounted at the neutral container root CROOT
# (/workspace/openmt2, independent of the host user and OPENMT2_ROOT); one
# path map (map_path) translates argv, env and mounts. Container isolation and
# filesystem contract:
#   --user $(id -u):$(id -g)   files stay owned by the host user (no root leftovers)
#   --network none             the isolation boundary: the container has only `lo`
#   (default docker seccomp profile; seccomp=unconfined is NOT used)
#   --read-only                read-only root filesystem
#   -v ROOT:CROOT:ro           the workspace is mounted read-only
#   rw leaves only:            the run dir, the artifact staging dir (when
#                              --artifacts is given) and the private /tmp tmpfs
#                              (1777); they are mounted explicitly, also when
#                              they live under ROOT (nested bind over the ro
#                              workspace)
#   HOME=/tmp/testroom-home    writable HOME/XDG/cache live in the tmpfs
#   PYTHONDONTWRITEBYTECODE=1  no .pyc writes next to the read-only pack
#   --entrypoint bash          skip the devkit build entrypoint
# Host paths are canonicalized (symlinks resolved) before mapping; broad roots
# (/ /home /tmp $HOME $ROOT ...), paths overlapping a read-only tree (builds,
# projects, harness, pack, goldens, stdlib, runtime) and overlapping run/artifact
# aliases are refused with exit 2 before docker runs.
# OPENMT2_ROOT selects the workspace (any existing directory holding the client
# package; runtime/defaults) and TESTROOM_HARNESS selects the harness used both
# for invocation and as the pack source (default: the checkout containing this
# script).
# Artifact export (--artifacts DIR): the container writes into a fresh
# per-invocation staging directory; after the run ci/verify_export.sh checks
# that env.txt carries this invocation's run id and that the FULL SHA256SUMS
# validates (result.json included) before the files are published into DIR.
# A failed verification exits 2 and leaves the staging dir for inspection;
# pre-existing files in DIR can never make a lost export look green. A test
# failure keeps its exit status (1) when the bundle verified.
# Inside the container `unshare -rn` is not permitted under the default seccomp
# profile and is not needed: headless mode passes --no-unshare to testroom_ci.sh and
# the offline claim rests on --network none, proved by ci/isolation_probe.py
# (only lo, DNS/UDP/TCP fail, no listener, X socket on the private tmpfs);
# ci/ro_probe.py proves EROFS on the read-only trees and write access to the
# rw leaves before any test starts. Both probes fail the run with exit 2.
# Only the container this script creates (unique name) is ever removed.
#
# Inner mode (inside the container):
#   - maps the label to TESTROOM_BUILD and TESTROOM_RUN_DIR:
#       gl   -> builds/client-dotnet-scripting/openmt2  test-results/testroom-headless-gl
#       vk   -> builds/client-vk/openmt2                test-results/testroom-headless-vk
#       gles -> builds/client-gles/openmt2              test-results/testroom-headless-gles
#     and sets the backend env:
#       vk   VK_LOADER_DRIVERS_SELECT=lvp_icd* (lavapipe) + VK_LAYER_KHRONOS_validation
#       gles LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
#   - starts its own Xvfb (:99, 1024x768x24, -nolisten tcp -ac), exports
#     DISPLAY and unsets WAYLAND_DISPLAY, so SDL uses the x11 video driver with
#     the client's normal initialisation (no client code change). `-ac` is
#     container-only: it is never copied to a host display launcher.
#   - runs ci/isolation_probe.py and ci/ro_probe.py (fail closed, exit 2)
#   - runs ci/testroom_ci.sh --label <label> --no-unshare [options] (selftest + 13
#     scenarios: 9 core + 4 3C scene; 39 runs across the three backends)
#   - stops Xvfb and waits; writes <run_dir>/headless_meta.txt and, if
#     --artifacts DIR was given, adds xvfb.log and the "--- headless ---" block
#     to env.txt and refreshes SHA256SUMS
#   - default stdlib inside the container: /usr/local/lib/python2.7 (satisfies
#     CheckPythonLibraryFilenames; override with TESTROOM_STDLIB)
#
# Env knobs: TESTROOM_HEADLESS_IMAGE (default openmt2-devkit-headless:local),
#            TESTROOM_XVFB_DISPLAY (:99), TESTROOM_XVFB_SCREEN (1024x768x24),
#            TESTROOM_STDLIB, TESTROOM_RUN_DIR, TESTROOM_BUILD, TESTROOM_GOLDEN_DIR, TESTROOM_TIMEOUT,
#            TESTROOM_HARNESS, TESTROOM_RUNTIME, OPENMT2_ROOT.
# CTest / caller overrides (TESTROOM_BUILD, TESTROOM_RUN_DIR, TESTROOM_GOLDEN_DIR, TESTROOM_STDLIB,
# TESTROOM_TIMEOUT, TESTROOM_HARNESS, TESTROOM_RUNTIME) are forwarded into the container with
# their paths mapped. (For CTest: cmake -DTESTROOM_HEADLESS=ON
# -DTESTROOM_HARNESS=<harness>; the deprecated E06_TESTROOM_* aliases are still
# accepted and become these variables.)
set -uo pipefail

CI_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Historical E06_* knobs are accepted as deprecated aliases of TESTROOM_*.
for _knob in HARNESS GOLDEN_DIR RUNTIME BUILD RUN_DIR STDLIB TIMEOUT \
             HEADLESS_IMAGE HEADLESS_INNER RUN_ID XVFB_DISPLAY XVFB_SCREEN; do
  _new="TESTROOM_$_knob"; _old="E06_$_knob"
  if [ -z "${!_new:-}" ] && [ -n "${!_old:-}" ]; then
    printf -v "$_new" '%s' "${!_old}"
    export "$_new"
    echo "testroom_ci_headless: $_old is a deprecated alias of $_new" >&2
  fi
done

usage() {
  cat <<'EOF'
usage: testroom_ci_headless.sh <gl|vk|gles> [testroom_ci.sh options...]
  e.g. testroom_ci_headless.sh vk --artifacts <dir>
       testroom_ci_headless.sh gl --run-only --scenarios "clear ui_2d"
EOF
}

die() { echo "testroom_ci_headless: $*" >&2; exit 2; }
canon() { realpath -m -- "$1"; }
# is_inside child parent: true when child == parent or child is under parent
is_inside() {
  local c=$1 p=$2
  [ "$c" = "$p" ] && return 0
  case "$c" in "$p"/*) return 0 ;; esac
  return 1
}

label=${1:-}
case "$label" in
  gl|vk|gles) ;;
  -h|--help) usage; exit 0 ;;
  "") usage >&2; exit 2 ;;
  *) echo "testroom_ci_headless: unknown backend label '$label' (expected gl|vk|gles)" >&2
     usage >&2; exit 2 ;;
esac
shift

# ---- outer mode: host -> docker -------------------------------------------
if [ "${TESTROOM_HEADLESS_INNER:-}" != 1 ]; then
  ROOT=$(canon "${OPENMT2_ROOT:-$HOME/openmt2}")
  IMAGE=${TESTROOM_HEADLESS_IMAGE:-openmt2-devkit-headless:local}
  DOCKERFILE=$CI_DIR/devkit-headless.Dockerfile
  command -v docker >/dev/null 2>&1 || die "docker not found"
  [ -d "$ROOT" ] || die "workspace root not found at $ROOT"

  # make a relative --artifacts path absolute on the host (the container cwd
  # is the mounted workspace, not the caller's directory)
  args=("$@")
  ART=
  for ((i=0; i<${#args[@]}; i++)); do
    if [ "${args[$i]}" = "--artifacts" ] && [ $((i+1)) -lt ${#args[@]} ]; then
      a=${args[$((i+1))]}
      case "$a" in /*) ;; *) args[$((i+1))]=$(realpath -m -- "$a") ;; esac
      ART=${args[$((i+1))]}
    fi
  done

  CROOT=/workspace/openmt2
  HARNESS=$(canon "${TESTROOM_HARNESS:-$(cd "$CI_DIR/.." && pwd)}")
  RUNTIME=$(canon "${TESTROOM_RUNTIME:-$ROOT/builds/devkit-dist/runtime}")
  GOLDEN_DIR=$(canon "${TESTROOM_GOLDEN_DIR:-$ROOT/test-results/testroom-golden}")
  # TESTROOM_STDLIB defaults to the in-image CPython 2.7 stdlib; a host path is only
  # mounted when the caller explicitly set TESTROOM_STDLIB (it must exist on the
  # host).  Never forward the image-internal default as a host bind: the host
  # does not have it and Docker would create an empty directory over it.
  STDLIB=${TESTROOM_STDLIB:-}
  if [ -n "$STDLIB" ]; then
    STDLIB=$(canon "$STDLIB")
    [ -e "$STDLIB" ] || die "TESTROOM_STDLIB=$STDLIB does not exist on the host"
  fi
  [ -d "$HARNESS" ] || die "harness not found: $HARNESS (set TESTROOM_HARNESS)"
  [ -d "$RUNTIME" ] || die "runtime libs not found: $RUNTIME (set TESTROOM_RUNTIME)"
  [ -d "$GOLDEN_DIR" ] || die "golden dir not found: $GOLDEN_DIR (set TESTROOM_GOLDEN_DIR)"
  case "$label" in
    gl)   def_build=$ROOT/builds/client-dotnet-scripting/openmt2
          def_run=$ROOT/test-results/testroom-headless-gl ;;
    vk)   def_build=$ROOT/builds/client-vk/openmt2
          def_run=$ROOT/test-results/testroom-headless-vk ;;
    gles) def_build=$ROOT/builds/client-gles/openmt2
          def_run=$ROOT/test-results/testroom-headless-gles ;;
  esac
  BUILD=$(canon "${TESTROOM_BUILD:-$def_build}")
  RUN_DIR=$(canon "${TESTROOM_RUN_DIR:-$def_run}")

  # Read-only trees that must never be exposed through a writable leaf.
  PROTECTED=("$ROOT/builds" "$ROOT/projects" "$ROOT/forks" "$ROOT/worktrees" "$ROOT/upstream"
             "$ROOT/src" "$HARNESS" "$HARNESS/pack" "$GOLDEN_DIR" "$(dirname "$BUILD")" "$RUNTIME")
  [ -n "$STDLIB" ] && PROTECTED+=("$STDLIB")
  FORBIDDEN=(/ /bin /sbin /boot /dev /etc /home /lib /lib64 /proc /root /run /sys /tmp /usr /var
             "$HOME" "$ROOT")

  # validate_writable PATH NAME: canonicalize and refuse broad roots, any
  # overlap (equal, ancestor or descendant) with a protected read-only tree.
  validate_writable() {
    local path=$1 name=$2 w p b
    w=$(canon "$path")
    for b in "${FORBIDDEN[@]}"; do
      [ "$w" = "$b" ] && die "$name: refusing broad or protected root: $w"
    done
    for p in "${PROTECTED[@]}"; do
      [ -n "$p" ] || continue
      if is_inside "$w" "$p" || is_inside "$p" "$w"; then
        die "$name: refusing $w (overlaps read-only tree $p)"
      fi
    done
    printf '%s\n' "$w"
  }

  RUN_DIR=$(validate_writable "$RUN_DIR" TESTROOM_RUN_DIR) || exit 2
  if [ -n "$ART" ]; then
    ART=$(validate_writable "$ART" --artifacts) || exit 2
    if is_inside "$RUN_DIR" "$ART" || is_inside "$ART" "$RUN_DIR"; then
      die "refusing overlapping output aliases: run dir $RUN_DIR and artifacts $ART"
    fi
  fi
  # a stdlib inside a writable leaf could be rewritten by the workload
  if [ -n "$STDLIB" ]; then
    for w in "$RUN_DIR" "$ART"; do
      [ -n "$w" ] || continue
      if is_inside "$STDLIB" "$w"; then
        die "TESTROOM_STDLIB=$STDLIB is inside the writable leaf $w; move it out or protect it separately"
      fi
    done
  fi

  # the run path never builds or pulls. The image must be preloaded and
  # its recipe key (sha256 of Dockerfile + lock) must match this checkout;
  # online provisioning is ci/build_headless_image.sh, run explicitly.
  if ! bash "$CI_DIR/build_headless_image.sh" --check >/dev/null 2>&1; then
    bash "$CI_DIR/build_headless_image.sh" --check >&2 || true
    die "refusing to run with a missing or stale headless image $IMAGE (build online with: bash $CI_DIR/build_headless_image.sh)"
  fi
  RECIPE_KEY=$(bash "$CI_DIR/build_headless_image.sh" --print-key)
  IMAGE_ID=$(docker image inspect -f '{{.Id}}' "$IMAGE")
  IMAGE_REPO_DIGEST=$(docker image inspect -f '{{if .RepoDigests}}{{index .RepoDigests 0}}{{end}}' "$IMAGE" 2>/dev/null || true)
  BASE_DIGEST=$(sed -n 's/^base_digest=//p' "$CI_DIR/devkit-headless.lock" | head -1)
  SNAPSHOT_DATE=$(sed -n 's/^snapshot_date=//p' "$CI_DIR/devkit-headless.lock" | head -1)
  cname="testroom-ci-${label}-$$"
  cleanup() { docker rm -f "$cname" >/dev/null 2>&1 || true; }
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  # map_path: host path under ROOT -> the same path inside the container
  # (chrooted at CROOT); any other host path is mounted at the same path.
  map_path() {
    local p=$1
    case "$p" in
      "$ROOT") printf '%s\n' "$CROOT" ;;
      "$ROOT"/*) printf '%s\n' "$CROOT${p#$ROOT}" ;;
      *) printf '%s\n' "$p" ;;
    esac
  }

  export TESTROOM_HARNESS="$HARNESS" TESTROOM_GOLDEN_DIR="$GOLDEN_DIR" \
         TESTROOM_RUNTIME="$RUNTIME" TESTROOM_BUILD="$BUILD" TESTROOM_RUN_DIR="$RUN_DIR"
  if [ -n "$STDLIB" ]; then export TESTROOM_STDLIB="$STDLIB"; else unset TESTROOM_STDLIB; fi
  env_args=()
  # the workspace is read-only; only the explicit rw leaves are writable
  mount_args=(-v "$ROOT:$CROOT:ro")
  # forward_path_env VAR kind(dir|file) mode(ro|rw): pass VAR into the container
  # with its path mapped; mount it when it is not already covered by the
  # read-only workspace. rw leaves are ALWAYS mounted explicitly (a nested rw
  # bind over the ro workspace), also when they live under ROOT.
  forward_path_env() {
    local var=$1 kind=$2 mode=$3 host cpath cdir
    host=${!var:-}
    [ -n "$host" ] || return 0
    host=$(canon "$host")
    cpath=$(map_path "$host")
    if [ "$mode" = rw ]; then
      if [ "$kind" = dir ]; then mkdir -p -- "$host" || die "cannot create $host"; fi
      mount_args+=(-v "$host:$cpath:rw")
    else
      case "$cpath" in
        "$CROOT"|"$CROOT"/*) ;;   # covered by the read-only workspace mount
        *)
          if [ "$kind" = file ]; then
            cdir=$(dirname "$host")
            [ -d "$cdir" ] && mount_args+=(-v "$cdir:$cdir:ro")
          else
            mount_args+=(-v "$host:$cpath:ro")
          fi
          ;;
      esac
    fi
    env_args+=(-e "$var=$cpath")
  }
  forward_path_env TESTROOM_HARNESS dir ro
  forward_path_env TESTROOM_GOLDEN_DIR dir ro
  if [ -n "$STDLIB" ]; then forward_path_env TESTROOM_STDLIB dir ro; fi
  forward_path_env TESTROOM_RUNTIME dir ro
  forward_path_env TESTROOM_BUILD file ro
  forward_path_env TESTROOM_RUN_DIR dir rw
  if [ -n "${TESTROOM_TIMEOUT:-}" ]; then env_args+=(-e "TESTROOM_TIMEOUT=$TESTROOM_TIMEOUT"); fi
  # OPENMT2_TESTROOM_FIXED_STEP / OPENMT2_TESTROOM_MUTATE are NOT
  # forwarded from the caller environment: they are native-scenario scoped and
  # set explicitly by the driver only on the native child process (fixed-step
  # on every native run, mutation only in the frozen-clip-negative regression,
  # selected with --frozen-clip-negative).  Legacy runs never inherit
  # them.  testroom_ci.sh REFUSES (exit 2) any run that selects a c3_native_*
  # scenario without --frozen-clip-negative: the real frozen-clip negative is a
  # required promotion step and the gate summary records frozen_required=1.

  # artifact dir: mapped path on argv + explicit rw mount of a FRESH staging
  # directory for this invocation (also when the target lives under ROOT).
  RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$-${RANDOM:-0}"
  ART_STAGE=
  if [ -n "$ART" ]; then
    ART_C=$(map_path "$ART")
    mkdir -p -- "$ART" || die "cannot create artifact dir $ART"
    ART_STAGE="$ART/.testroom-staging-$RUN_ID"
    mkdir -p -- "$ART_STAGE" || die "cannot create staging dir $ART_STAGE"
    mount_args+=(-v "$ART_STAGE:$ART_C:rw")
    for ((i=0; i<${#args[@]}; i++)); do
      if [ "${args[$i]}" = "--artifacts" ] && [ $((i+1)) -lt ${#args[@]} ]; then
        args[$((i+1))]=$ART_C
      fi
    done
  fi

  CHARNESS=$(map_path "$HARNESS")
  docker run --rm --name "$cname" \
    --user "$(id -u):$(id -g)" \
    --network none \
    --read-only \
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 \
    "${mount_args[@]}" \
    -w "$CROOT" \
    -e HOME=/tmp/testroom-home \
    -e XDG_CACHE_HOME=/tmp/testroom-cache \
    -e PYTHONDONTWRITEBYTECODE=1 \
    -e OPENMT2_ROOT="$CROOT" \
    -e TESTROOM_RUN_ID="$RUN_ID" \
    -e TESTROOM_HEADLESS_INNER=1 \
    -e TESTROOM_HEADLESS_IMAGE="$IMAGE" \
    -e TESTROOM_RECIPE_KEY="$RECIPE_KEY" \
    -e TESTROOM_IMAGE_ID="$IMAGE_ID" \
    -e TESTROOM_IMAGE_REPO_DIGEST="$IMAGE_REPO_DIGEST" \
    -e TESTROOM_BASE_DIGEST="$BASE_DIGEST" \
    -e TESTROOM_SNAPSHOT_DATE="$SNAPSHOT_DATE" \
    "${env_args[@]}" \
    --entrypoint bash \
    "$IMAGE" \
    "$CHARNESS/ci/testroom_ci_headless.sh" "$label" "${args[@]}"
  rc=$?

  if [ -n "$ART_STAGE" ]; then
    verify_mode=--require-result
    case " ${args[*]} " in *" --selftest-only "*) verify_mode=--no-result ;; esac
    if ! bash "$CI_DIR/verify_export.sh" "$ART_STAGE" "$RUN_ID" "$verify_mode"; then
      echo "testroom_ci_headless: exported bundle failed verification (run_id=$RUN_ID); staged files kept at $ART_STAGE" >&2
      exit 2
    fi
    cp -a "$ART_STAGE"/. "$ART"/ || { echo "testroom_ci_headless: publishing $ART_STAGE to $ART failed" >&2; exit 2; }
    rm -rf -- "$ART_STAGE"
    echo "testroom_ci_headless: artifacts verified and published to $ART (run_id=$RUN_ID)"
  fi
  exit "$rc"
fi

# ---- inner mode: inside the headless devkit container ---------------------
# TESTROOM_BUILD / TESTROOM_RUN_DIR / TESTROOM_GOLDEN_DIR / TESTROOM_STDLIB / TESTROOM_TIMEOUT /
# TESTROOM_HARNESS / TESTROOM_RUNTIME come from the outer mode (already mapped); only
# unset values default, so a manual in-container run still works.
ROOT=${OPENMT2_ROOT:-$HOME/openmt2}
export OPENMT2_ROOT="$ROOT"
export TESTROOM_HARNESS="${TESTROOM_HARNESS:-$(cd "$CI_DIR/.." && pwd)}"
export TESTROOM_GOLDEN_DIR="${TESTROOM_GOLDEN_DIR:-$ROOT/test-results/testroom-golden}"
export TESTROOM_STDLIB="${TESTROOM_STDLIB:-/usr/local/lib/python2.7}"
export TESTROOM_RUNTIME="${TESTROOM_RUNTIME:-$ROOT/builds/devkit-dist/runtime}"
HARNESS_CI="$TESTROOM_HARNESS/ci"

case "$label" in
  gl)
    export TESTROOM_BUILD="${TESTROOM_BUILD:-$ROOT/builds/client-dotnet-scripting/openmt2}"
    export TESTROOM_RUN_DIR="${TESTROOM_RUN_DIR:-$ROOT/test-results/testroom-headless-gl}"
    ;;
  vk)
    export TESTROOM_BUILD="${TESTROOM_BUILD:-$ROOT/builds/client-vk/openmt2}"
    export TESTROOM_RUN_DIR="${TESTROOM_RUN_DIR:-$ROOT/test-results/testroom-headless-vk}"
    export VK_LOADER_DRIVERS_SELECT="${VK_LOADER_DRIVERS_SELECT:-lvp_icd*}"
    export VK_INSTANCE_LAYERS="${VK_INSTANCE_LAYERS:-VK_LAYER_KHRONOS_validation}"
    ;;
  gles)
    export TESTROOM_BUILD="${TESTROOM_BUILD:-$ROOT/builds/client-gles/openmt2}"
    export TESTROOM_RUN_DIR="${TESTROOM_RUN_DIR:-$ROOT/test-results/testroom-headless-gles}"
    export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
    export GALLIUM_DRIVER="${GALLIUM_DRIVER:-llvmpipe}"
    ;;
esac

# HOME/XDG/cache live in the private tmpfs (the workspace and rootfs are ro)
mkdir -p "$HOME" "${XDG_CACHE_HOME:-/tmp/testroom-cache}" "$TESTROOM_RUN_DIR" 2>/dev/null || true

# Xvfb: own display, local socket only (no TCP listener), access control off.
# The socket is on the container's private /tmp tmpfs; -ac is never used on a
# host display (see README).
DISPLAY_NUM=${TESTROOM_XVFB_DISPLAY:-:99}
SCREEN=${TESTROOM_XVFB_SCREEN:-1024x768x24}
XVFB_LOG="$TESTROOM_RUN_DIR/xvfb.log"
mkdir -p /tmp/.X11-unix 2>/dev/null || true
Xvfb "$DISPLAY_NUM" -screen 0 "$SCREEN" -nolisten tcp -ac >"$XVFB_LOG" 2>&1 &
XVFB_PID=$!
cleanup_xvfb() {
  kill "$XVFB_PID" 2>/dev/null || true
  wait "$XVFB_PID" 2>/dev/null || true
}
trap cleanup_xvfb EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# wait for the X socket (strip the colon and any screen suffix)
suffix=${DISPLAY_NUM#:}; suffix=${suffix%%.[0-9]*}
sock="/tmp/.X11-unix/X$suffix"
ready=0
for _ in $(seq 1 100); do
  if [ -S "$sock" ]; then ready=1; break; fi
  if ! kill -0 "$XVFB_PID" 2>/dev/null; then break; fi
  sleep 0.1
done
if [ "$ready" != 1 ]; then
  echo "testroom_ci_headless: Xvfb did not come up on $DISPLAY_NUM (see $XVFB_LOG)" >&2
  cat "$XVFB_LOG" >&2 2>/dev/null || true
  exit 2
fi

export DISPLAY="$DISPLAY_NUM"
unset WAYLAND_DISPLAY WAYLAND_SOCKET XDG_SESSION_TYPE SDL_VIDEODRIVER SDL_VIDEO_DRIVER
# private runtime dir: avoids stray /run/user lookups and wayland WSI noise
export XDG_RUNTIME_DIR=/tmp/testroom-xdg-runtime
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"

# offline boundary: the isolation boundary is `docker --network none` under the
# default docker seccomp profile.  Headless mode never relies on `unshare -rn`
# inside the container: it passes --no-unshare explicitly and proves the
# boundary with ci/isolation_probe.py, which fails the run unless the
# container has only `lo`, DNS/UDP/TCP to the outside fail, no TCP listener
# (or port < 1024) exists and the X socket is on the private tmpfs.
offline_args=(--no-unshare)
offline_mode="docker --network none (headless, --no-unshare, default seccomp)"

# isolation probe: run after Xvfb is up so its socket is also checked.  The
# summary line goes into the evidence metadata; a failing probe aborts before
# any test runs (exit 2, preflight).
ISOLATION_LINE=
if probe_out=$(python3 "$CI_DIR/isolation_probe.py" --display "$DISPLAY" 2>&1); then
  ISOLATION_LINE=$probe_out
else
  echo "testroom_ci_headless: isolation probe failed - refusing to run" >&2
  echo "$probe_out" >&2
  exit 2
fi

# capture optional --artifacts DIR so the ro probe can test it and the
# headless metadata is added afterwards
ART=
prev=
for a in "$@"; do
  if [ "$prev" = "--artifacts" ]; then ART=$a; fi
  prev=$a
done
if [ -n "$ART" ]; then mkdir -p "$ART" 2>/dev/null || true; fi

# read-only proof: every read-only tree must refuse a write with EROFS and
# every writable leaf must accept one; fail closed before any test runs.
ro_args=(--ro "workspace=$ROOT" --ro "harness=$TESTROOM_HARNESS" --ro "pack=$TESTROOM_HARNESS/pack"
         --ro "goldens=$TESTROOM_GOLDEN_DIR" --ro "build=$TESTROOM_BUILD" --ro "runtime=$TESTROOM_RUNTIME"
         --ro "stdlib=$TESTROOM_STDLIB" --ro "rootfs_etc=/etc" --ro "rootfs_usr=/usr/lib")
rw_args=(--rw "run_dir=$TESTROOM_RUN_DIR" --rw "home=$HOME" --rw tmp=/tmp)
if [ -n "$ART" ]; then rw_args+=(--rw "artifacts=$ART"); fi
RO_LINE=
if ro_out=$(python3 "$CI_DIR/ro_probe.py" "${ro_args[@]}" "${rw_args[@]}" 2>&1); then
  RO_LINE=$ro_out
else
  echo "testroom_ci_headless: read-only proof failed - refusing to run" >&2
  echo "$ro_out" >&2
  exit 2
fi

echo "== testroom_ci_headless label=$label display=$DISPLAY xvfb_pid=$XVFB_PID offline=$offline_mode"

# runtime/EGL/GL/GLES/Vulkan declaration probe: NEEDED/ldd inventory of
# the built binary, pinned package inventory, renderer/tool versions, effective
# fonts, runtime and embedded Python hashes, and the SDL window probe for GL,
# GLES (EGL) and Vulkan. Fail closed before any test runs (exit 2).
RUNTIME_LINE=
if rp_out=$(CI_DIR="$CI_DIR" bash "$HARNESS_CI/runtime_probe.sh" 2>&1); then
  RUNTIME_LINE=$(printf '%s\n' "$rp_out" | grep -E '^runtime_probe: ' | tail -1)
else
  echo "testroom_ci_headless: runtime probe failed - refusing to run" >&2
  echo "$rp_out" >&2
  exit 2
fi

bash "$HARNESS_CI/testroom_ci.sh" --label "$label" "${offline_args[@]}" "$@"
rc=$?

meta_block() {
  echo "--- headless (testroom_ci_headless.sh) ---"
  echo "headless_image: ${TESTROOM_HEADLESS_IMAGE:-unknown}"
  echo "headless_image_id: ${TESTROOM_IMAGE_ID:-unknown}"
  echo "headless_image_repo_digest: ${TESTROOM_IMAGE_REPO_DIGEST:-<none: local build>}"
  echo "headless_recipe_key: ${TESTROOM_RECIPE_KEY:-unknown}"
  echo "headless_base_digest: ${TESTROOM_BASE_DIGEST:-unknown}"
  echo "headless_snapshot_date: ${TESTROOM_SNAPSHOT_DATE:-unknown}"
  echo "$RUNTIME_LINE"
  echo "headless_xvfb: $DISPLAY_NUM screen=$SCREEN -nolisten tcp -ac (container tmpfs only)"
  echo "headless_video: DISPLAY=$DISPLAY WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-<unset>} SDL_VIDEODRIVER=${SDL_VIDEODRIVER:-<unset>}"
  echo "headless_offline: $offline_mode"
  echo "headless_seccomp: docker default profile (seccomp=unconfined not used)"
  echo "headless_rootfs: read-only rootfs, workspace :ro, rw leaves: run dir + artifacts + /tmp"
  echo "container_net_interfaces: $(ls /sys/class/net 2>/dev/null | tr '\n' ' ')"
  echo "$ISOLATION_LINE"
  echo "$RO_LINE"
  echo "container_os: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
  echo "container_hostname: $(cat /etc/hostname 2>/dev/null)"
  echo "container_vulkan_icds: $(ls /usr/share/vulkan/icd.d 2>/dev/null | tr '\n' ' ')"
  echo "container_egl_vendors: $(ls /usr/share/glvnd/egl_vendor.d 2>/dev/null | tr '\n' ' ')"
}

# always keep the headless metadata next to the run (the run dir is a host
# bind mount), and append it to the artifact env.txt when --artifacts was given
meta_block > "$TESTROOM_RUN_DIR/headless_meta.txt" 2>&1 || true
if [ -n "$ART" ] && [ -d "$ART" ]; then
  [ -f "$XVFB_LOG" ] && cp -f "$XVFB_LOG" "$ART/xvfb.log"
  [ -f "$TESTROOM_RUN_DIR/runtime_probe.txt" ] && cat "$TESTROOM_RUN_DIR/runtime_probe.txt" >> "$ART/env.txt"
  meta_block >> "$ART/env.txt"
  (cd "$ART" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS 2>/dev/null) || true
fi
exit "$rc"
