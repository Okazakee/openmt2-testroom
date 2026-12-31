#!/usr/bin/env bash
# testroom_ci.sh — E06 testroom CI entry point (E06 M4).
#
# Runs the E06 scenario suite offline (unshare -rn) against one client build:
#   1. testroom_driver.py selftest   negative controls (BREAK, MUTATE)
#   2. testroom_driver.py run [...]  scenario suite + golden comparison
#      (default: 9 E06 + 4 E07 3C scenarios = 13 per backend, 39 runs total)
# and optionally archives the evidence (result.json, frames, state traces,
# goldens, logs, contact sheet, environment fingerprint) into --artifacts DIR.
#
# Exit codes: 0 all green | 1 a test failed | 2 preflight/configuration error.
# Headless (no display session): use ci/testroom_ci_headless.sh <gl|vk|gles>,
# which runs this script inside the devkit + Xvfb image.
# See README.md (Headless CI) and REPRODUCE.md.
set -uo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Env knobs use the descriptive TESTROOM_* names; the historical E06_* names
# are accepted as deprecated aliases (one-line note on stderr).
knob() {
  local name=$1 legacy=$2
  if [ -n "${!name:-}" ]; then printf '%s\n' "${!name}"; return 0; fi
  if [ -n "${!legacy:-}" ]; then
    echo "testroom_ci: $legacy is a deprecated alias of $name" >&2
    printf '%s\n' "${!legacy}"; return 0
  fi
  return 1
}

LABEL=$(knob TESTROOM_LABEL E06_LABEL) || LABEL=gl
ARTIFACT_DIR=
OFFLINE=1
DO_SELFTEST=1
DO_RUN=1
CANDIDATE=0
# S3c/N-08: optional required regression step - the real frozen-clip negative
# (positive vs OPENMT2_TESTROOM_MUTATE=1 on c3_native_move).  Needs a client
# with the S3b+ native readbacks and the native goldens.
DO_FROZEN=0
# Per-scenario wall-clock cap. The slowest scenario is c3_move on the software
# renderers: ~7 s GL, ~26 s GLES, ~35-40 s Vulkan (lavapipe) on the 4-core VM,
# so the former 40 s default sat on the boundary and a loaded host could kill
# a passing run.
TIMEOUT=$(knob TESTROOM_TIMEOUT E06_TIMEOUT) || TIMEOUT=120
SCENARIOS=()

die() { echo "testroom_ci: $*" >&2; exit 2; }
usage() {
  cat <<'EOF'
usage: testroom_ci.sh [--label NAME] [--artifacts DIR] [--scenarios "a b c"]
                 [--selftest-only] [--run-only] [--no-unshare] [--timeout S]
                 [--candidate] [--frozen-clip-negative]
env: TESTROOM_RUN_DIR TESTROOM_GOLDEN_DIR TESTROOM_BUILD TESTROOM_STDLIB TESTROOM_TIMEOUT  (driver knobs)
     XDG_RUNTIME_DIR + WAYLAND_DISPLAY                           (session display)
exit: 0 all green | 1 a test failed | 2 preflight/config error
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --label) LABEL=$2; shift 2 ;;
    --artifacts) ARTIFACT_DIR=$2; shift 2 ;;
    --scenarios) read -r -a SCENARIOS <<< "$2"; shift 2 ;;
    --selftest-only) DO_RUN=0; shift ;;
    --run-only) DO_SELFTEST=0; shift ;;
    --no-unshare) OFFLINE=0; shift ;;
    --candidate) CANDIDATE=1; shift ;;
    --frozen-clip-negative) DO_FROZEN=1; shift ;;
    --timeout) TIMEOUT=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1 (try --help)" ;;
  esac
done
if [ "$DO_SELFTEST" = 0 ] && [ "$DO_RUN" = 0 ]; then
  die "--selftest-only and --run-only cancel out"
fi
if [ -n "$ARTIFACT_DIR" ]; then
  case "$(realpath -m -- "$ARTIFACT_DIR")" in
    /|"$HOME") die "refusing artifact dir: $ARTIFACT_DIR" ;;
  esac
fi

ROOT=${OPENMT2_ROOT:-$HOME/openmt2}
HARNESS=$(knob TESTROOM_HARNESS E06_HARNESS) || HARNESS=$(cd "$SCRIPT_DIR/.." && pwd)
DRIVER=$HARNESS/testroom_driver.py
RUN_DIR=$(knob TESTROOM_RUN_DIR E06_RUN_DIR) || RUN_DIR=$ROOT/test-results/testroom-ci-$LABEL/run
GOLDEN_DIR=$(knob TESTROOM_GOLDEN_DIR E06_GOLDEN_DIR) || GOLDEN_DIR=$ROOT/test-results/testroom-golden
BUILD=$(knob TESTROOM_BUILD E06_BUILD) || BUILD=$ROOT/builds/client-dotnet-scripting/openmt2
STDLIB=$(knob TESTROOM_STDLIB E06_STDLIB) || STDLIB=$ROOT/test-results/testroom-run/lib_real
# the selected harness (TESTROOM_HARNESS) is both the invocation source and the
# pack source; runtime libs follow OPENMT2_ROOT unless TESTROOM_RUNTIME overrides.
PACK=$HARNESS/pack
RUNTIME=$(knob TESTROOM_RUNTIME E06_RUNTIME) || RUNTIME=$ROOT/builds/devkit-dist/runtime

if [ ${#SCENARIOS[@]} -eq 0 ]; then
  # 9 E06 scenarios + 4 E07 3C scenarios = 13 per backend (39 runs)
  SCENARIOS=(clear ui_2d ui_3d camera texture text model animation input \
             c3_move c3_camera c3_anim c3_interactive)
fi

# S3d/N-08: a run that includes any native scenario MUST also run the real
# frozen-clip negative: it is a REQUIRED promotion step, not a manual extra.
NEED_FROZEN=0
if [ "$DO_RUN" = 1 ]; then
  for s in "${SCENARIOS[@]}"; do
    case "$s" in c3_native_*) NEED_FROZEN=1 ;; esac
  done
fi
if [ "$NEED_FROZEN" = 1 ] && [ "$DO_FROZEN" = 0 ]; then
  die "native scenarios in this run require --frozen-clip-negative: the real frozen-clip negative is a required promotion step (N-08)"
fi

# ---- preflight -------------------------------------------------------------
command -v python3 >/dev/null 2>&1 || die "python3 not found"
[ -f "$DRIVER" ] || die "driver not found: $DRIVER (set TESTROOM_HARNESS)"
python3 -c 'import PIL' 2>/dev/null || die "Pillow (PIL) is not importable by python3"
[ -x "$BUILD" ] || die "client binary not found or not executable: $BUILD (set TESTROOM_BUILD)"
[ -d "$STDLIB" ] || die "CPython 2.7 stdlib not found: $STDLIB (set TESTROOM_STDLIB)"
[ -d "$PACK" ] || die "pack folder not found: $PACK (TESTROOM_HARNESS=$HARNESS)"
[ -d "$RUNTIME" ] || die "runtime libs not found: $RUNTIME (set TESTROOM_RUNTIME or check OPENMT2_ROOT=$ROOT)"
# pack manifest + fixture checksums are verified before launch (P4)
for k in version host entry; do
  grep -qE "^[[:space:]]*$k[[:space:]]*=" "$PACK/testroom/manifest" 2>/dev/null \
    || die "pack manifest $PACK/testroom/manifest is missing '$k'"
done
[ -f "$HARNESS/ci/pack.SHA256SUMS" ] || die "pack checksum manifest missing: $HARNESS/ci/pack.SHA256SUMS"
( cd "$PACK" && sha256sum -c --quiet "$HARNESS/ci/pack.SHA256SUMS" ) \
  || die "pack files do not match $HARNESS/ci/pack.SHA256SUMS"

if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ]; then
  die "no display server in this session (WAYLAND_DISPLAY and DISPLAY are empty).
For headless runs use the Xvfb wrapper (option B):
  bash projects/e06-testroom/ci/testroom_ci_headless.sh <gl|vk|gles> [options]
or run in a real session:
  export XDG_RUNTIME_DIR=/run/user/\$(id -u) WAYLAND_DISPLAY=wayland-1"
fi
if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -z "${XDG_RUNTIME_DIR:-}" ]; then
  die "WAYLAND_DISPLAY is set but XDG_RUNTIME_DIR is empty (export XDG_RUNTIME_DIR=/run/user/\$(id -u))"
fi

if [ "$DO_RUN" = 1 ] && [ "$CANDIDATE" = 0 ]; then
  for s in "${SCENARIOS[@]}"; do
    [ -f "$GOLDEN_DIR/$s.png" ] || die "no golden for '$s' in $GOLDEN_DIR (run accept only after assertions pass)"
  done
fi

if [ "$OFFLINE" = 1 ]; then
  command -v unshare >/dev/null 2>&1 || die "unshare not found (use --no-unshare only if the offline proof is not required)"
  unshare -rn true 2>/dev/null || die "unshare -rn is not permitted on this host (use --no-unshare only if the offline proof is not required)"
fi

mkdir -p "$RUN_DIR" || die "cannot create run dir: $RUN_DIR"
LOGFILE=
if [ -n "$ARTIFACT_DIR" ]; then
  mkdir -p "$ARTIFACT_DIR" || die "cannot create artifact dir: $ARTIFACT_DIR"
  LOGFILE="$ARTIFACT_DIR/driver.log"
  : > "$LOGFILE"
fi

export TESTROOM_RUN_DIR="$RUN_DIR" TESTROOM_GOLDEN_DIR="$GOLDEN_DIR" TESTROOM_BUILD="$BUILD" \
       TESTROOM_STDLIB="$STDLIB" TESTROOM_TIMEOUT="$TIMEOUT"

run_driver() {
  local -a cmd=(python3 "$DRIVER" "$@")
  if [ "$OFFLINE" = 1 ]; then
    cmd=(unshare -rn "${cmd[@]}")
  fi
  echo "+ ${cmd[*]}"
  if [ -n "$LOGFILE" ]; then
    "${cmd[@]}" 2>&1 | tee -a "$LOGFILE"
    return "${PIPESTATUS[0]}"
  fi
  "${cmd[@]}"
}

echo "== testroom_ci label=$LABEL offline=$OFFLINE run_dir=$RUN_DIR"
echo "   build=$BUILD golden=$GOLDEN_DIR stdlib=$STDLIB timeout=${TIMEOUT}s"

rc_selftest=0
rc_run=0
rc_frozen=0
if [ "$DO_SELFTEST" = 1 ]; then
  echo "== selftest (negative controls)"
  run_driver selftest
  rc_selftest=$?
  echo "== selftest rc=$rc_selftest"
fi
if [ "$DO_RUN" = 1 ]; then
  echo "== run (${SCENARIOS[*]})"
  run_args=("${SCENARIOS[@]}")
  if [ "$CANDIDATE" = 1 ]; then run_args=(--candidate "${SCENARIOS[@]}"); fi
  run_driver run "${run_args[@]}"
  rc_run=$?
  echo "== run rc=$rc_run"
fi
if [ "$DO_FROZEN" = 1 ]; then
  echo "== frozen-clip negative regression (c3_native_move)"
  run_driver frozen-clip-negative c3_native_move
  rc_frozen=$?
  echo "== frozen-clip-negative rc=$rc_frozen"
fi

GATES_LINE="testroom_ci: gates selftest=$rc_selftest run=$rc_run frozen_clip_negative=$rc_frozen frozen_required=$NEED_FROZEN native_scenarios=$NEED_FROZEN"
echo "$GATES_LINE"
if [ -n "$LOGFILE" ]; then echo "$GATES_LINE" >> "$LOGFILE"; fi

# ---- archive ---------------------------------------------------------------
archive() {
  [ -n "$ARTIFACT_DIR" ] || return 0
  echo "== archiving into $ARTIFACT_DIR"
  [ -f "$RUN_DIR/result.json" ] && cp -f "$RUN_DIR/result.json" "$ARTIFACT_DIR/"
  # S3c frozen-clip negative evidence (isolated scratch run dir)
  [ -f "$RUN_DIR/frozen-clip-negative.json" ] && cp -f "$RUN_DIR/frozen-clip-negative.json" "$ARTIFACT_DIR/"
  if [ -d "$RUN_DIR/frozen-clip-negative" ]; then
    mkdir -p "$ARTIFACT_DIR/frozen-clip-negative"
    cp -a "$RUN_DIR/frozen-clip-negative/state" "$RUN_DIR/frozen-clip-negative/logs" \
      "$ARTIFACT_DIR/frozen-clip-negative/" 2>/dev/null || true
  fi
  local d f s
  # state/ holds the D6 traces ($RUN_DIR/state/<scenario>.json): the trace is
  # the deterministic contract of the 3C suite and travels with the bundle
  for d in frames logs state; do
    if [ -d "$RUN_DIR/$d" ]; then
      mkdir -p "$ARTIFACT_DIR/$d"
      cp -f "$RUN_DIR/$d"/* "$ARTIFACT_DIR/$d/" 2>/dev/null || true
    fi
  done
  for f in log.txt syserr.txt openmt2.cfg mark; do
    [ -f "$RUN_DIR/$f" ] && cp -f "$RUN_DIR/$f" "$ARTIFACT_DIR/"
  done
  mkdir -p "$ARTIFACT_DIR/goldens"
  for s in "${SCENARIOS[@]}"; do
    [ -f "$GOLDEN_DIR/$s.png" ] && cp -f "$GOLDEN_DIR/$s.png" "$ARTIFACT_DIR/goldens/"
  done
  # evidence copies + contact sheet (optional: script sits beside testroom_artifacts.py)
  if [ -f "$SCRIPT_DIR/testroom_artifacts.py" ] && [ -f "$RUN_DIR/result.json" ]; then
    python3 "$SCRIPT_DIR/testroom_artifacts.py" "$LABEL" "$RUN_DIR" \
      "$ARTIFACT_DIR/evidence" "$ARTIFACT_DIR/screenshots" || true
  fi
  {
    echo "date: $(date -Is)"
    echo "label: $LABEL"
    echo "run_id: ${TESTROOM_RUN_ID:-}"
    echo "openmt2_root: $ROOT"
    echo "testroom_harness: $HARNESS"
    echo "offline_unshare: $OFFLINE"
    echo "exit: selftest=$rc_selftest run=$rc_run frozen_clip_negative=$rc_frozen"
    echo "frozen_clip_negative: required=$NEED_FROZEN rc=$rc_frozen (required when a native scenario is in the run; N-08)"
    echo "binary: $BUILD"
    sha256sum "$BUILD" "$DRIVER" 2>/dev/null || true
    echo "run_dir: $RUN_DIR"
    echo "golden_dir: $GOLDEN_DIR"
    echo "stdlib: $STDLIB"
    echo "timeout_s: $TIMEOUT"
    echo "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-} DISPLAY=${DISPLAY:-} XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-}"
    echo "kernel: $(uname -srm)"
    echo "python: $(python3 --version 2>&1)"
    python3 -c 'import PIL; print("Pillow", PIL.__version__)' 2>/dev/null || true
    echo "unshare: $(unshare --version 2>/dev/null || echo missing)"
    for w in client-integration-dotnet-scripting neoeter-integration-dotnet-scripting \
             neoeter-python-integration-dotnet-scripting; do
      if [ -e "$ROOT/worktrees/$w/.git" ]; then
        echo "$w: $(git -C "$ROOT/worktrees/$w" rev-parse --abbrev-ref HEAD 2>/dev/null) $(git -C "$ROOT/worktrees/$w" rev-parse --short HEAD 2>/dev/null)"
      fi
    done
    echo "harness: $(git -C "$HARNESS" rev-parse --short HEAD 2>/dev/null) dirty=$(git -C "$HARNESS" status --porcelain 2>/dev/null | wc -l)"
  } > "$ARTIFACT_DIR/env.txt" 2>&1
  (cd "$ARTIFACT_DIR" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS 2>/dev/null) || true
  echo "== artifacts: $(find "$ARTIFACT_DIR" -type f | wc -l) files in $ARTIFACT_DIR"
}

archive

if [ "$rc_selftest" != 0 ] || [ "$rc_run" != 0 ] || [ "$rc_frozen" != 0 ]; then
  echo "testroom_ci: FAILED (selftest rc=$rc_selftest run rc=$rc_run frozen rc=$rc_frozen)"
  exit 1
fi
echo "testroom_ci: OK label=$LABEL selftest=$rc_selftest run=$rc_run frozen_clip_negative=$rc_frozen frozen_required=$NEED_FROZEN"
exit 0
