#!/usr/bin/env bash
# runtime_probe.sh — runtime/EGL/GL/GLES/Vulkan declaration evidence (E07 P4).
#
# Runs inside the pinned headless image with DISPLAY already up (Xvfb or a
# real session). Records, for the current build and image:
#   - NEEDED/ldd inventory of the client binary (fail if any lib is "not found")
#   - pinned package inventory hash and mismatch count against
#     /etc/openmt2/packages.lock
#   - renderer/tool versions (Mesa, Xvfb, Vulkan loader/ICD/validation, SDL,
#     FreeType, Pillow, Python) and effective fontconfig matches (fc-match)
#   - runtime library and embedded Python/stdlib hashes
#   - real SDL window/context/present probe for GL, GLES (EGL) and Vulkan
#     (ci/testroom_sdl_probe.c compiled in the container, no forced SDL driver)
# Prints one summary line "runtime_probe: gl=.. gles=.. vk=.. verdict=.." and
# exits 1 if any required check fails (the wrapper turns that into exit 2).
set -uo pipefail

CI_DIR=${CI_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
# TESTROOM_* is the current name; the historical E06_* name is a fallback.
BUILD=${TESTROOM_BUILD:-${E06_BUILD:-}}
[ -n "$BUILD" ] || { echo "runtime_probe: TESTROOM_BUILD not set" >&2; exit 1; }
RUNTIME=${TESTROOM_RUNTIME:-${E06_RUNTIME:-}}
[ -n "$RUNTIME" ] || { echo "runtime_probe: TESTROOM_RUNTIME not set" >&2; exit 1; }
STDLIB=${TESTROOM_STDLIB:-${E06_STDLIB:-/usr/local/lib/python2.7}}
RUN_DIR=${TESTROOM_RUN_DIR:-${E06_RUN_DIR:-/tmp}}
OUT=$RUN_DIR/runtime_probe.txt
: > "$OUT"

errors=0
emit() { echo "$*" | tee -a "$OUT"; }
err() { echo "runtime_probe: $*" >&2; errors=$((errors+1)); }
pkgver() { dpkg-query -W -f='${Version}' "$1" 2>/dev/null || echo missing; }

# --- image recipe identity (baked at build time) ----------------------------
if [ -f /etc/openmt2/build-info ]; then
  bi_recipe=$(sed -n 's/^recipe_key=//p' /etc/openmt2/build-info)
  bi_base=$(sed -n 's/^base_digest=//p' /etc/openmt2/build-info)
  bi_snap=$(sed -n 's/^snapshot_date=//p' /etc/openmt2/build-info)
  bi_plat=$(sed -n 's/^platform=//p' /etc/openmt2/build-info)
  if [ -n "${TESTROOM_RECIPE_KEY:-}" ] && [ "$bi_recipe" != "$TESTROOM_RECIPE_KEY" ]; then
    err "image recipe_key '$bi_recipe' != expected '$TESTROOM_RECIPE_KEY'"
  fi
  emit "image_recipe: recipe_key=$bi_recipe base_digest=$bi_base snapshot_date=$bi_snap platform=$bi_plat"
else
  err "missing /etc/openmt2/build-info (image not built from ci/devkit-headless.Dockerfile?)"
fi

# --- pinned package inventory ----------------------------------------------
pinned_total=0; pinned_bad=0
if [ -f /etc/openmt2/packages.lock ]; then
  while IFS='=' read -r p v; do
    case "$p" in ''|'#'*|'['*) continue ;; esac
    pinned_total=$((pinned_total+1))
    got=$(dpkg-query -W -f='${Version}' "$p" 2>/dev/null || echo none)
    [ "$got" = "$v" ] || { pinned_bad=$((pinned_bad+1)); err "package $p is '$got', lock says '$v'"; }
  done < /etc/openmt2/packages.lock
fi
[ "$pinned_total" -gt 0 ] || err "no pinned packages in /etc/openmt2/packages.lock"
inv_sha=$(dpkg-query -W -f='${Package} ${Version}\n' | sort | sha256sum | cut -d' ' -f1)
inv_total=$(dpkg-query -W -f='${Package} ${Version}\n' | wc -l)
emit "image_packages: pinned=$pinned_total mismatch=$pinned_bad installed=$inv_total inventory_sha256=$inv_sha"

# --- renderer / tool versions ----------------------------------------------
pilver=$(python3 -c 'import PIL; print(PIL.__version__)' 2>/dev/null || echo missing)
pyver=$(python3 --version 2>&1 | tr ' ' '-')
emit "renderer_versions: mesa=$(pkgver mesa-vulkan-drivers) mesa_gl=$(pkgver libgl1-mesa-dri) libglvnd=$(pkgver libglvnd0) xvfb=$(pkgver xvfb) vulkan_loader=$(pkgver libvulkan1) vulkan_validation=$(pkgver vulkan-validationlayers) vulkan_tools=$(pkgver vulkan-tools) sdl=$(pkgver libsdl2-2.0-0) freetype=$(pkgver libfreetype6) python3=$pyver pillow=$pilver gcc=$(gcc -dumpfullversion 2>/dev/null || echo missing) glslc=$(glslc --version 2>/dev/null | sed -n 's/^shaderc v\([^ ]*\).*/\1/p' | head -1 || echo missing)"

# --- effective fonts -------------------------------------------------------
for fam in Arial sans-serif monospace; do
  match=$(fc-match "$fam" 2>/dev/null || echo missing)
  file=$(fc-match -f '%{file}' "$fam" 2>/dev/null || echo "")
  if [ -n "$file" ] && [ -f "$file" ]; then
    h=$(sha256sum "$file" | cut -d' ' -f1)
  else
    h=missing
  fi
  emit "font $fam: $match sha256=$h"
done

# --- build NEEDED / ldd ----------------------------------------------------
if command -v readelf >/dev/null 2>&1; then
  needed=$(readelf -d "$BUILD" 2>/dev/null | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | tr '\n' ' ')
  emit "build_needed: $needed"
else
  err "readelf not found; cannot inventory NEEDED entries"
fi
if command -v ldd >/dev/null 2>&1; then
  ldd_all=$(ldd "$BUILD" 2>&1)
  notfound=$(echo "$ldd_all" | grep -c 'not found' || true)
  gi=$(echo "$ldd_all" | grep -E 'libEGL|libGLESv2|libGLX|libOpenGL|libGL\.so|libvulkan|libSDL2' | sed 's/^[[:space:]]*//' | tr '\n' ';')
  emit "build_ldd_graphics: $gi"
  emit "build_ldd_not_found: $notfound"
  [ "$notfound" = 0 ] || err "$notfound ldd entry(ies) not found for $BUILD"
else
  err "ldd not found; cannot resolve $BUILD"
fi

# --- runtime + embedded python hashes --------------------------------------
rhash=$(cd "$RUNTIME" && find . -maxdepth 1 -type f -print0 | sort -z | xargs -0 sha256sum 2>/dev/null)
runtime_files=$(echo "$rhash" | wc -l)
runtime_digest=$(echo "$rhash" | sha256sum | cut -d' ' -f1)
libpy=""
for cand in /usr/local/lib/libpython2.7.so.1.0 /usr/local/lib/libpython2.7.so "$STDLIB/../libpython2.7.so.1.0"; do
  [ -f "$cand" ] && { libpy="$cand"; break; }
done
libpy_sha=$( [ -n "$libpy" ] && sha256sum "$libpy" | cut -d' ' -f1 || echo missing )
emit "runtime_libs: files=$runtime_files digest=$runtime_digest embedded_libpython=${libpy:-missing} sha256=$libpy_sha"
if [ -d "$STDLIB" ]; then
  std_files=$(find "$STDLIB" -type f | wc -l)
  std_digest=$(find "$STDLIB" -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
  emit "stdlib: path=$STDLIB files=$std_files digest=$std_digest"
else
  err "stdlib $STDLIB missing"
fi

# --- SDL / EGL / GLES / Vulkan window probe --------------------------------
probe_src=$CI_DIR/testroom_sdl_probe.c
probe_bin=$RUN_DIR/testroom_sdl_probe
cflags=$(pkg-config --cflags sdl2 egl vulkan 2>/dev/null || true)
libs=$(pkg-config --libs sdl2 egl vulkan 2>/dev/null || true)
[ -n "$libs" ] || libs="-lSDL2 -lEGL -lvulkan"
if gcc -O2 -o "$probe_bin" "$probe_src" $cflags $libs >>"$OUT" 2>&1; then
  emit "probe_build: ok src=$probe_src"
else
  err "probe build failed (see $OUT)"
fi

declare -A probe_verdict
run_probe() {
  local label=$1 mode=$2; shift 2
  local line rc
  # SDL's video driver is never forced: only per-API library env is set
  if line=$(env -u SDL_VIDEODRIVER -u SDL_VIDEO_DRIVER "$@" "$probe_bin" "$mode" 2>&1); then
    rc=0
  else
    rc=$?
  fi
  echo "$line" | sed "s/^/probe[$label]: /" | tee -a "$OUT"
  case "$line" in
    *" ok") if [ "$rc" = 0 ]; then probe_verdict[$label]=PASS; else probe_verdict[$label]=FAIL; err "probe $label exited $rc with ok line"; fi ;;
    *) probe_verdict[$label]=FAIL; err "probe $label failed (rc=$rc)" ;;
  esac
}

if [ -x "$probe_bin" ] && [ -n "${DISPLAY:-}" ]; then
  run_probe gl gl
  # GLES: SDL's default GL selection, then the explicit EGL path
  # (SDL_VIDEO_X11_FORCE_EGL selects the EGL backend for the GLES context; the
  # SDL video driver stays x11) so the EGL loader + Mesa vendor are proved.
  run_probe gles gles LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
  run_probe gles-egl gles LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe SDL_VIDEO_X11_FORCE_EGL=1
  run_probe vk vk VK_LOADER_DRIVERS_SELECT="${VK_LOADER_DRIVERS_SELECT:-lvp_icd*}"
else
  err "probe not run (binary or DISPLAY missing)"
fi

summary="runtime_probe: gl=${probe_verdict[gl]:-FAIL} gles=${probe_verdict[gles]:-FAIL} gles_egl=${probe_verdict[gles-egl]:-FAIL} vk=${probe_verdict[vk]:-FAIL} ldd_not_found=${notfound:-?} pinned_mismatch=$pinned_bad verdict=$([ "$errors" = 0 ] && echo PASS || echo FAIL)"
emit "$summary"
cp -f "$OUT" "$RUN_DIR/runtime_probe.txt" 2>/dev/null || true
[ "$errors" = 0 ]
