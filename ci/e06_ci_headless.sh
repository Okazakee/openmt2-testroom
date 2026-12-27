#!/usr/bin/env bash
# e06_ci_headless.sh — E06 M4 headless CI (owner option B: Xvfb in the devkit).
#
# From the laptop host (one backend, own container, offline):
#   bash projects/e06-testroom/ci/e06_ci_headless.sh <gl|vk|gles> [e06_ci.sh options...]
#   e.g. e06_ci_headless.sh vk --artifacts ~/openmt2/evidence-out
#
# Outer mode (host): builds the local derived image openmt2-devkit-headless:local
# from ci/devkit-headless.Dockerfile if it is missing (never pushed), then runs
# this same script inside the container (E06_HEADLESS_INNER=1) as the host
# uid:gid with ~/openmt2 mounted at /home/okazakee/openmt2. Container flags:
#   --user $(id -u):$(id -g)   files stay owned by the host user (no root leftovers)
#   -v ~/openmt2:/home/okazakee/openmt2  HOME=/home/okazakee (ROOT=~/openmt2)
#   --tmpfs /tmp               private /tmp for the X11 socket (mode 1777)
#   --network none             the isolation boundary: the container has only `lo`
#   (default docker seccomp profile; seccomp=unconfined is NOT used)
#   --entrypoint bash          skip the devkit build entrypoint
# Inside the container `unshare -rn` is not permitted under the default seccomp
# profile and is not needed: headless mode passes --no-unshare to e06_ci.sh and
# the offline claim rests on --network none, proved by ci/isolation_probe.py
# (only lo, DNS/UDP/TCP fail, no listener, X socket on the private tmpfs).
# Only the container this script creates (unique name) is ever removed.
#
# Inner mode (inside the container):
#   - maps the label to E06_BUILD and E06_RUN_DIR:
#       gl   -> builds/client-dotnet-scripting/openmt2  test-results/e06-m4-gl-headless
#       vk   -> builds/client-vk/openmt2                test-results/e06-m4-vk-headless
#       gles -> builds/client-gles/openmt2              test-results/e06-m4-gles-headless
#     and sets the backend env:
#       vk   VK_LOADER_DRIVERS_SELECT=lvp_icd* (lavapipe) + VK_LAYER_KHRONOS_validation
#       gles LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
#   - starts its own Xvfb (:99, 1024x768x24, -nolisten tcp -ac), exports
#     DISPLAY and unsets WAYLAND_DISPLAY, so SDL uses the x11 video driver with
#     the client's normal initialisation (no client code change)
#   - runs ci/e06_ci.sh --label <label> [options] (selftest + 9 scenarios, offline)
#   - stops Xvfb and waits; if --artifacts DIR was given, adds xvfb.log and a
#     "--- headless ---" block to env.txt and refreshes SHA256SUMS
#   - default stdlib inside the container: /usr/local/lib/python2.7 (satisfies
#     CheckPythonLibraryFilenames; override with E06_STDLIB)
#
# Env knobs: E06_HEADLESS_IMAGE (default openmt2-devkit-headless:local),
#            E06_XVFB_DISPLAY (:99), E06_XVFB_SCREEN (1024x768x24),
#            E06_STDLIB, E06_RUN_DIR, E06_BUILD, E06_GOLDEN_DIR, E06_TIMEOUT,
#            E06_HARNESS, OPENMT2_ROOT.
# CTest / caller overrides (E06_BUILD, E06_RUN_DIR, E06_GOLDEN_DIR, E06_STDLIB,
# E06_TIMEOUT, E06_HARNESS) are forwarded into the container. Paths inside
# ~/openmt2 keep the same absolute path in the container (mounted there); paths
# outside it are bind-mounted at the same path (read-only for build/goldens/
# stdlib, read-write for the run dir) so E06_BUILD/E06_RUN_DIR/etc. work the
# same headless as on the host. E06_BUILD overrides the per-label default
# binary, E06_RUN_DIR the run dir. (For CTest: cmake -DE06_TESTROOM_HEADLESS=ON
# -DE06_TESTROOM_HARNESS=<harness>; E06_TESTROOM_* become these variables.)
set -uo pipefail

CI_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

usage() {
  cat <<'EOF'
usage: e06_ci_headless.sh <gl|vk|gles> [e06_ci.sh options...]
  e.g. e06_ci_headless.sh vk --artifacts <dir>
       e06_ci_headless.sh gl --run-only --scenarios "clear ui_2d"
EOF
}

label=${1:-}
case "$label" in
  gl|vk|gles) ;;
  -h|--help) usage; exit 0 ;;
  "") usage >&2; exit 2 ;;
  *) echo "e06_ci_headless: unknown backend label '$label' (expected gl|vk|gles)" >&2
     usage >&2; exit 2 ;;
esac
shift

# ---- outer mode: host -> docker -------------------------------------------
if [ "${E06_HEADLESS_INNER:-}" != 1 ]; then
  ROOT=${OPENMT2_ROOT:-$HOME/openmt2}
  IMAGE=${E06_HEADLESS_IMAGE:-openmt2-devkit-headless:local}
  DOCKERFILE=$CI_DIR/devkit-headless.Dockerfile
  command -v docker >/dev/null 2>&1 || { echo "e06_ci_headless: docker not found" >&2; exit 2; }
  [ -d "$ROOT/projects/e06-testroom" ] || { echo "e06_ci_headless: openmt2 workspace not found at $ROOT" >&2; exit 2; }
  if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "e06_ci_headless: building $IMAGE from $DOCKERFILE"
    docker build -f "$DOCKERFILE" -t "$IMAGE" "$CI_DIR" || exit 2
  fi
  cname="e06-m4-headless-${label}-$$"
  cleanup() { docker rm -f "$cname" >/dev/null 2>&1 || true; }
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  # make a relative --artifacts path absolute on the host (the container cwd
  # is the mounted workspace, not the caller's directory)
  args=("$@")
  for ((i=0; i<${#args[@]}; i++)); do
    if [ "${args[$i]}" = "--artifacts" ] && [ $((i+1)) -lt ${#args[@]} ]; then
      a=${args[$((i+1))]}
      case "$a" in /*) ;; *) args[$((i+1))]=$(realpath -m "$a") ;; esac
    fi
  done
  CROOT=/home/okazakee/openmt2
  # Map a host path under ROOT to the same path inside the container (the
  # workspace is mounted at $CROOT; with HOME=/home/okazakee this is identity).
  map_path() {
    local p=$1
    case "$p" in
      "$ROOT") printf '%s\n' "$CROOT" ;;
      "$ROOT"/*) printf '%s\n' "$CROOT${p#$ROOT}" ;;
      *) printf '%s\n' "$p" ;;
    esac
  }
  env_args=()
  mount_args=()
  # forward_path_env VAR kind(dir|file) mode(ro|rw): pass VAR into the container
  # with its path mapped; bind-mount it at the same path when it lives outside
  # the workspace mount. This is what makes CTest's E06_BUILD / E06_RUN_DIR /
  # E06_GOLDEN_DIR / E06_STDLIB / E06_TIMEOUT effective headless.
  forward_path_env() {
    local var=$1 kind=$2 mode=$3 host cpath cdir
    host=${!var:-}
    [ -n "$host" ] || return 0
    cpath=$(map_path "$host")
    case "$cpath" in
      "$CROOT"|"$CROOT"/*) ;;
      *)
        if [ "$kind" = file ]; then
          cdir=$(dirname "$host")
          [ -d "$cdir" ] && mount_args+=(-v "$cdir:$cdir:$mode")
        else
          if [ "$mode" = rw ]; then mkdir -p "$host"; fi
          mount_args+=(-v "$host:$host:$mode")
        fi
        ;;
    esac
    env_args+=(-e "$var=$cpath")
  }
  forward_path_env E06_BUILD file ro
  forward_path_env E06_RUN_DIR dir rw
  forward_path_env E06_GOLDEN_DIR dir ro
  forward_path_env E06_STDLIB dir ro
  forward_path_env E06_HARNESS dir ro
  if [ -n "${E06_TIMEOUT:-}" ]; then env_args+=(-e "E06_TIMEOUT=$E06_TIMEOUT"); fi
  docker run --rm --name "$cname" \
    --user "$(id -u):$(id -g)" \
    --network none \
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 \
    -v "$ROOT:$CROOT" \
    "${mount_args[@]}" \
    -w "$CROOT" \
    -e HOME=/home/okazakee \
    -e OPENMT2_ROOT="$CROOT" \
    -e E06_HEADLESS_INNER=1 \
    -e E06_HEADLESS_IMAGE="$IMAGE" \
    "${env_args[@]}" \
    --entrypoint bash \
    "$IMAGE" \
    "$CROOT/projects/e06-testroom/ci/e06_ci_headless.sh" "$label" "${args[@]}"
  exit $?
fi

# ---- inner mode: inside the headless devkit container ---------------------
# E06_BUILD / E06_RUN_DIR / E06_GOLDEN_DIR / E06_STDLIB / E06_TIMEOUT may come
# from the outer mode (host overrides, e.g. CTest); only unset values default.
ROOT=${OPENMT2_ROOT:-$HOME/openmt2}
export OPENMT2_ROOT="$ROOT"
export E06_HARNESS="${E06_HARNESS:-$ROOT/projects/e06-testroom}"
export E06_GOLDEN_DIR="${E06_GOLDEN_DIR:-$ROOT/test-results/e06-golden}"
export E06_STDLIB="${E06_STDLIB:-/usr/local/lib/python2.7}"
HARNESS_CI="$ROOT/projects/e06-testroom/ci"

case "$label" in
  gl)
    export E06_BUILD="${E06_BUILD:-$ROOT/builds/client-dotnet-scripting/openmt2}"
    export E06_RUN_DIR="${E06_RUN_DIR:-$ROOT/test-results/e06-m4-gl-headless}"
    ;;
  vk)
    export E06_BUILD="${E06_BUILD:-$ROOT/builds/client-vk/openmt2}"
    export E06_RUN_DIR="${E06_RUN_DIR:-$ROOT/test-results/e06-m4-vk-headless}"
    export VK_LOADER_DRIVERS_SELECT="${VK_LOADER_DRIVERS_SELECT:-lvp_icd*}"
    export VK_INSTANCE_LAYERS="${VK_INSTANCE_LAYERS:-VK_LAYER_KHRONOS_validation}"
    ;;
  gles)
    export E06_BUILD="${E06_BUILD:-$ROOT/builds/client-gles/openmt2}"
    export E06_RUN_DIR="${E06_RUN_DIR:-$ROOT/test-results/e06-m4-gles-headless}"
    export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
    export GALLIUM_DRIVER="${GALLIUM_DRIVER:-llvmpipe}"
    ;;
esac

# Xvfb: own display, local socket only (no TCP listener), access control off
DISPLAY_NUM=${E06_XVFB_DISPLAY:-:99}
SCREEN=${E06_XVFB_SCREEN:-1024x768x24}
mkdir -p "$E06_RUN_DIR"
XVFB_LOG="$E06_RUN_DIR/xvfb.log"
# the socket dir is normally created by root; create it as the container user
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
  echo "e06_ci_headless: Xvfb did not come up on $DISPLAY_NUM (see $XVFB_LOG)" >&2
  cat "$XVFB_LOG" >&2 2>/dev/null || true
  exit 2
fi

export DISPLAY="$DISPLAY_NUM"
unset WAYLAND_DISPLAY WAYLAND_SOCKET XDG_SESSION_TYPE SDL_VIDEODRIVER SDL_VIDEO_DRIVER
# private runtime dir: avoids stray /run/user lookups and wayland WSI noise
export XDG_RUNTIME_DIR=/tmp/e06-xdg-runtime
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"

# offline (P1): the isolation boundary is `docker --network none` under the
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
  echo "e06_ci_headless: isolation probe failed - refusing to run" >&2
  echo "$probe_out" >&2
  exit 2
fi

# capture optional --artifacts DIR so headless metadata is added afterwards
ART=
prev=
for a in "$@"; do
  if [ "$prev" = "--artifacts" ]; then ART=$a; fi
  prev=$a
done

echo "== e06_ci_headless label=$label display=$DISPLAY xvfb_pid=$XVFB_PID offline=$offline_mode"
bash "$HARNESS_CI/e06_ci.sh" --label "$label" "${offline_args[@]}" "$@"
rc=$?

meta_block() {
  echo "--- headless (e06_ci_headless.sh) ---"
  echo "headless_image: ${E06_HEADLESS_IMAGE:-unknown}"
  echo "headless_xvfb: $DISPLAY_NUM screen=$SCREEN -nolisten tcp -ac (container tmpfs only)"
  echo "headless_video: DISPLAY=$DISPLAY WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-<unset>} SDL_VIDEODRIVER=${SDL_VIDEODRIVER:-<unset>}"
  echo "headless_offline: $offline_mode"
  echo "headless_seccomp: docker default profile (seccomp=unconfined not used)"
  echo "container_net_interfaces: $(ls /sys/class/net 2>/dev/null | tr '\n' ' ')"
  echo "$ISOLATION_LINE"
  echo "container_os: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
  echo "container_hostname: $(cat /etc/hostname 2>/dev/null)"
  echo "container_vulkan_icds: $(ls /usr/share/vulkan/icd.d 2>/dev/null | tr '\n' ' ')"
  echo "container_egl_vendors: $(ls /usr/share/glvnd/egl_vendor.d 2>/dev/null | tr '\n' ' ')"
}

# always keep the headless metadata next to the run (the run dir is a host
# bind mount), and append it to the artifact env.txt when --artifacts was given
meta_block > "$E06_RUN_DIR/headless_meta.txt" 2>&1 || true
if [ -n "$ART" ] && [ -d "$ART" ]; then
  [ -f "$XVFB_LOG" ] && cp -f "$XVFB_LOG" "$ART/xvfb.log"
  meta_block >> "$ART/env.txt"
  (cd "$ART" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS 2>/dev/null) || true
fi
exit "$rc"
