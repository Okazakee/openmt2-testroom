#!/usr/bin/env bash
# 3C scene launcher - interactive (manual) mode of the testroom scene.
#
#   ./run_testroom.sh [options]
#
# What it does: stages a run directory (<run-dir>/openmt2, pack, runtime, lib
# as symlinks), exports OPENMT2_TESTROOM=1 with the frozen testroom mode, the
# run directory for the capture hook and OPENMT2_TESTROOM_MODE=interactive, then
# starts the client in the CURRENT display session (Wayland or X11 - the
# launcher never forces a video driver and never starts Xvfb: this is the
# manual path, not a CI path).
#
# Options:
#   --backend gl|vk|gles   renderer (default gl)
#   --build PATH           client binary
#                          (default $OPENMT2_ROOT/builds/openmt2-<backend>/openmt2)
#   --harness DIR          harness root holding pack/ (default: this repo)
#   --runtime DIR          devkit runtime libs
#                          (default $OPENMT2_ROOT/builds/devkit-dist/runtime)
#   --stdlib DIR           embedded CPython 2.7 stdlib
#                          (default $OPENMT2_ROOT/test-results/testroom-run/lib_real)
#   --run-dir DIR          staged run directory (default: a unique directory
#                          $OPENMT2_ROOT/test-results/testroom-run-<mode>-<YYYYMMDDTHHMMSSZ>-<pid>)
#   --replay SEQUENCE      run a committed sequence from
#                          pack/testroom/sequences/<SEQUENCE> instead of the
#                          manual scene (no HUD, fixed tick, exits by itself)
#   --native               native 3C scene (native movement/camera on the
#                          synthetic map, WASD/arrows, mouse drag orbit, Esc
#                          quit; no run modifier on the native DIK route); the
#                          legacy interactive scene stays the default when
#                          --native is not given
#   --ticks N              bounded interactive smoke: exit after N ticks
#   --shot NAME.tga        with --ticks: capture on the last tick
#   --print-env            print the staged paths/environment and exit
#   -h, --help             this text
#
# Controls (interactive mode):
#   W A S D   move relative to the camera yaw      Shift   run
#   mouse     hold the left button and drag        orbit (hover never orbits)
#   Q / E     rotate the camera                    R / F   pitch
#   + / -     zoom in / out                        Esc     quit
#
# Controls (--native mode): W A S D / arrows move relative to the camera yaw,
#   mouse drag orbit (pitch + yaw), Esc quit.  No Shift run modifier: the
#   engine DIK route consumes only the four arrows (deferred).  A held
#   direction keeps its heading while dragging (release and re-press).
#
# Requirements: a display session (WAYLAND_DISPLAY or DISPLAY), the devkit
# runtime libraries and the embedded CPython 2.7 stdlib next to the binary.
# Offline: the scene reads only the pack and the sequence file; it never opens
# a network socket.  Pack checksums are verified before launch.
#
# Env knobs: TESTROOM_RUNTIME, TESTROOM_STDLIB, TESTROOM_RUN_DIR (the
# historical E07_RUNTIME / E07_STDLIB / E07_RUN_DIR names are accepted as
# deprecated fallbacks).
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=${OPENMT2_ROOT:-$HOME/openmt2}
BACKEND=gl
HARNESS=$SCRIPT_DIR
BUILD=
if [ -z "${TESTROOM_RUNTIME:-}" ] && [ -n "${E07_RUNTIME:-}" ]; then
  echo "run_testroom: E07_RUNTIME is a deprecated alias of TESTROOM_RUNTIME" >&2
fi
if [ -z "${TESTROOM_STDLIB:-}" ] && [ -n "${E07_STDLIB:-}" ]; then
  echo "run_testroom: E07_STDLIB is a deprecated alias of TESTROOM_STDLIB" >&2
fi
if [ -z "${TESTROOM_RUN_DIR:-}" ] && [ -n "${E07_RUN_DIR:-}" ]; then
  echo "run_testroom: E07_RUN_DIR is a deprecated alias of TESTROOM_RUN_DIR" >&2
fi
RUNTIME=${TESTROOM_RUNTIME:-${E07_RUNTIME:-$ROOT/builds/devkit-dist/runtime}}
STDLIB=${TESTROOM_STDLIB:-${E07_STDLIB:-$ROOT/test-results/testroom-run/lib_real}}
RUN_DIR=${TESTROOM_RUN_DIR:-${E07_RUN_DIR:-}}
MODE=interactive
SEQUENCE=
TICKS=
SHOT=
PRINT_ONLY=0

while [ $# -gt 0 ]; do
  case "$1" in
    --backend) BACKEND=${2:?}; shift 2 ;;
    --build) BUILD=${2:?}; shift 2 ;;
    --harness) HARNESS=${2:?}; shift 2 ;;
    --runtime) RUNTIME=${2:?}; shift 2 ;;
    --stdlib) STDLIB=${2:?}; shift 2 ;;
    --run-dir) RUN_DIR=${2:?}; shift 2 ;;
    --replay) MODE=replay; SEQUENCE=${2:?}; shift 2 ;;
    --native) MODE=native-interactive; shift ;;
    --ticks) TICKS=${2:?}; shift 2 ;;
    --shot) SHOT=${2:?}; shift 2 ;;
    --print-env) PRINT_ONLY=1; shift ;;
    -h|--help) sed -n '2,50p' "$0"; exit 0 ;;
    *) echo "run_testroom: unknown option $1 (try --help)" >&2; exit 2 ;;
  esac
done

# Default run dir: unique per invocation (mode + UTC timestamp + pid), so two
# concurrent or consecutive default launches never share a run directory.
# --run-dir and TESTROOM_RUN_DIR overrides keep working unchanged.
if [ -z "$RUN_DIR" ]; then
  RUN_DIR="$ROOT/test-results/testroom-run-$MODE-$(date -u +%Y%m%dT%H%M%SZ)-$$"
fi

case "$BACKEND" in
  gl)   BACKEND_ENV=() ;;
  vk)   BACKEND_ENV=(VK_LOADER_DRIVERS_SELECT='lvp_icd*' VK_INSTANCE_LAYERS=VK_LAYER_KHRONOS_validation) ;;
  gles) BACKEND_ENV=(LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe) ;;
  *) echo "run_testroom: unknown backend $BACKEND (gl|vk|gles)" >&2; exit 2 ;;
esac
[ -n "$BUILD" ] || BUILD=$ROOT/builds/openmt2-$BACKEND/openmt2

die() { echo "run_testroom: $*" >&2; exit 2; }
[ -x "$BUILD" ] || die "client binary not found or not executable: $BUILD"
[ -d "$HARNESS/pack/testroom" ] || die "pack not found under $HARNESS/pack"
[ -d "$RUNTIME" ] || die "runtime libs not found: $RUNTIME"
[ -d "$STDLIB" ] || die "embedded CPython 2.7 stdlib not found: $STDLIB"
if [ "$MODE" = replay ]; then
  [ -n "$SEQUENCE" ] || die "--replay needs a sequence name"
  [ -f "$HARNESS/pack/testroom/sequences/$SEQUENCE" ] || \
    die "sequence not found: $HARNESS/pack/testroom/sequences/$SEQUENCE"
fi
if [ "$MODE" = native-interactive ]; then
  [ -d "$HARNESS/pack/testroom/map" ] || \
    die "native map fixture not found: $HARNESS/pack/testroom/map"
fi
if [ -f "$HARNESS/ci/pack.SHA256SUMS" ]; then
  ( cd "$HARNESS/pack" && sha256sum -c --quiet "$HARNESS/ci/pack.SHA256SUMS" ) \
    || die "pack files do not match $HARNESS/ci/pack.SHA256SUMS"
fi
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ]; then
  die "no display session (WAYLAND_DISPLAY and DISPLAY are both empty); the interactive mode needs a desktop, the headless smoke uses ci/testroom_ci_headless.sh or the Xvfb wrapper"
fi

mkdir -p "$RUN_DIR/captures" "$RUN_DIR/logs"
RUN_DIR=$(cd "$RUN_DIR" && pwd)
ln -sfn "$BUILD" "$RUN_DIR/openmt2"
ln -sfn "$HARNESS/pack" "$RUN_DIR/pack"
[ -d "$HARNESS/pack/testroom/textureset" ] && ln -sfn "$HARNESS/pack/testroom/textureset" "$RUN_DIR/textureset"
ln -sfn "$RUNTIME" "$RUN_DIR/runtime"
ln -sfn "$STDLIB" "$RUN_DIR/lib"

echo "run_testroom: mode=$MODE backend=$BACKEND"
echo "  build   $BUILD ($(sha256sum "$BUILD" | cut -d' ' -f1))"
echo "  run dir $RUN_DIR"
echo "  pack    -> $(readlink -f "$RUN_DIR/pack")"
echo "  display WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-<unset>} DISPLAY=${DISPLAY:-<unset>}"
[ -n "$TICKS" ] && echo "  bounded ticks=$TICKS shot=${SHOT:-<none>}"
[ "$MODE" = replay ] && echo "  sequence $SEQUENCE"
if [ "$PRINT_ONLY" = 1 ]; then
  echo "  OPENMT2_TESTROOM=1 OPENMT2_TESTROOM_MODE=$MODE LD_LIBRARY_PATH=$RUNTIME"
  exit 0
fi

cd "$RUN_DIR"
# native controls are never inherited from the caller's environment.
# The launcher passes only the controls the selected mode needs; a legacy
# interactive/replay run gets none of the fixed-step/mutate/fault controls.
unset OPENMT2_TESTROOM_FIXED_STEP OPENMT2_TESTROOM_MUTATE OPENMT2_TESTROOM_BREAK \
      OPENMT2_TESTROOM_RENDER_FAULT OPENMT2_TESTROOM_SEQUENCE \
      OPENMT2_TESTROOM_TICKS OPENMT2_TESTROOM_SHOT \
      OPENMT2_TESTROOM_FAIL_AFTER_CREATE OPENMT2_TESTROOM_MAP \
      OPENMT2_E07_SEQUENCE OPENMT2_E07_TICKS OPENMT2_E07_SHOT \
      OPENMT2_E07_FAIL_AFTER_CREATE OPENMT2_E07_MAP \
      OPENMT2_E07_MUTATE OPENMT2_E07_BREAK \
      OPENMT2_TESTROOM_MODE OPENMT2_E07_MODE
export LD_LIBRARY_PATH="$RUNTIME"
export OPENMT2_TESTROOM=1
export OPENMT2_PYTHON_STDLIB="$STDLIB"
export OPENMT2_TESTROOM_RUN_DIR="$RUN_DIR"
export OPENMT2_TESTROOM_MODE="$MODE"
[ -n "$SEQUENCE" ] && export OPENMT2_TESTROOM_SEQUENCE="$SEQUENCE"
[ -n "$TICKS" ] && export OPENMT2_TESTROOM_TICKS="$TICKS"
[ -n "$SHOT" ] && export OPENMT2_TESTROOM_SHOT="$SHOT"
for kv in ${BACKEND_ENV[@]+"${BACKEND_ENV[@]}"}; do export "$kv"; done

exec ./openmt2
