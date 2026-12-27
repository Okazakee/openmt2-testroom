# E06 M4 headless CI image (owner option B: compositor in the devkit env).
# Derived locally from the devkit image; NOT pushed to any registry.
#
# Adds:
#   xvfb                     virtual X11 server (own display, -nolisten tcp)
#   fontconfig + fonts-noto-core + fonts-liberation
#                            the client rasterises text with FreeType through
#                            fontconfig; the goldens were accepted on a host where
#                            the testroom font name falls back to Noto Sans. The base
#                            image only had DejaVu, which renders different glyphs.
#   python3-pil              Pillow for the driver comparison + contact sheet
#   libvulkan1               Vulkan loader (the base image has no Vulkan)
#   mesa-vulkan-drivers      Mesa lavapipe ICD (software Vulkan))
#   vulkan-validationlayers  VK_LAYER_KHRONOS_validation for the 0-VUID check
#   vulkan-tools             vulkaninfo, for environment evidence
#
# Build:
#   docker build -f projects/e06-testroom/ci/devkit-headless.Dockerfile \
#                -t openmt2-devkit-headless:local \
#                projects/e06-testroom/ci
FROM ghcr.io/open-mt2/devkit:latest

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      xvfb \
      fontconfig \
      fonts-noto-core \
      fonts-liberation \
      python3-pil \
      libvulkan1 \
      mesa-vulkan-drivers \
      vulkan-validationlayers \
      vulkan-tools \
 && rm -rf /var/lib/apt/lists/*
