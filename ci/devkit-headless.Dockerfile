# syntax=docker/dockerfile:1
# E07 P4 — pinned headless CI image (derived locally from the devkit base;
# never pushed to any registry).
#
# Recipe inputs (all pinned; see ci/devkit-headless.lock):
#   base      ghcr.io/open-mt2/devkit @ the manifest RepoDigest below
#             (platform linux/amd64; the local config ID is not used)
#   snapshot  Debian archive snapshots at a fixed date for bookworm and
#             bookworm-security: signed sources (debian-archive-keyring),
#             exact versions for every explicit package. apt's expired
#             Valid-Until is disabled for these immutable sources only;
#             signature verification stays on.
#   packages  the [packages] section of the lock is the single package list
# Recipe identity: sha256(Dockerfile + lock), recorded as the image label
# org.openmt2.recipe-key and inside /etc/openmt2/build-info; the wrapper
# refuses an image whose recipe key does not match the checkout.
#
# Build (online provisioning, never implicit in a test run):
#   bash ci/build_headless_image.sh [--no-cache]
#
# Adds to the base (base already carries libegl-dev/libgles-dev/libgl-dev/
# libsdl2-dev; the runtime libraries below are declared and pinned explicitly):
#   xvfb                     virtual X11 server (own display, -nolisten tcp)
#   fontconfig + fonts       the client rasterises text through fontconfig;
#                            the goldens were accepted with Noto Sans fallback
#   python3-pil              Pillow for the driver comparison + contact sheet
#   libglvnd0/libegl1/libegl-mesa0/libgles2/libgl1/libglx0/libglx-mesa0/
#   libopengl0/libgl1-mesa-dri  GL / GLES / GLX / EGL loader + Mesa providers
#   libwayland-client0/libwayland-egl1/libxkbcommon0 + libsdl2-2.0-0
#   libvulkan1 + mesa-vulkan-drivers (lavapipe ICD) + vulkan-validationlayers
#   + vulkan-tools           Vulkan loader, ICD, validation, vulkaninfo
#   libvulkan-dev + glslc    client build extras (VK client build recipe)
FROM ghcr.io/open-mt2/devkit@sha256:eed6a064a30f63a6e94719fba74879e3e998bfbc61280c8fc4b1eec3543c0492

ARG SNAPSHOT_DATE=20261227T000000Z
ARG RECIPE_ID=unset

LABEL org.openmt2.recipe-key="${RECIPE_ID}" \
      org.openmt2.base-digest="sha256:eed6a064a30f63a6e94719fba74879e3e998bfbc61280c8fc4b1eec3543c0492" \
      org.openmt2.snapshot-date="${SNAPSHOT_DATE}" \
      org.openmt2.platform="linux/amd64"

RUN --mount=type=bind,source=devkit-headless.lock,target=/tmp/devkit-headless.lock \
    set -eux; \
    rm -f /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; \
    printf '%s\n' \
      "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian/${SNAPSHOT_DATE} bookworm main" \
      "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian-security/${SNAPSHOT_DATE} bookworm-security main" \
      > /etc/apt/sources.list; \
    printf 'Acquire::Check-Valid-Until "false";\n' > /etc/apt/apt.conf.d/99-e07-snapshot; \
    apt-get update; \
    pkgs="$(sed -n '/^\[packages\]$/,$p' /tmp/devkit-headless.lock | grep -vE '^\[|^#|^$' | tr '\n' ' ')"; \
    apt-get install -y --no-install-recommends ${pkgs}; \
    rm -rf /var/lib/apt/lists/*; \
    mkdir -p /etc/openmt2; \
    sed -n '/^\[packages\]$/,$p' /tmp/devkit-headless.lock > /etc/openmt2/packages.lock; \
    { echo "recipe_key=${RECIPE_ID}"; \
      echo "base_digest=sha256:eed6a064a30f63a6e94719fba74879e3e998bfbc61280c8fc4b1eec3543c0492"; \
      echo "snapshot_date=${SNAPSHOT_DATE}"; \
      echo "platform=linux/amd64"; } > /etc/openmt2/build-info
