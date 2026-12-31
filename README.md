# OpenMT2 Offline Testroom

Run the OpenMT2 client in an offline, reproducible environment, without a game server or proprietary game assets. The testroom includes generated models, animations, terrain and textures, an interactive scene, and automated rendering regression tests.

![Synthetic terrain fixture](goldens/fx_terrain.png)

## What it tests

| Suite | Coverage | Scenarios |
|---|---|---:|
| Default | Rendering, UI, text, textures, models, animation, input and scripted character/camera replay | 13 |
| Native character scene (opt-in) | Client movement, animation, camera and outdoor map collision | 3 |
| Rendering fixtures (opt-in) | Materials, alpha testing/blending, lighting, terrain and fonts | 6 |

The driver compares 1024 × 768 captures against committed reference images and checks scene-specific assertions. OpenGL, Vulkan and OpenGL ES use the same scenario pack.

## Requirements

- Linux with a compatible OpenMT2 client build, its runtime libraries and embedded CPython 2.7 standard library. See [compatible revisions and reproduction](REPRODUCE.md); without a prebuilt package, start from the [from-source build recipe](REPRODUCE.md#build-a-client-package-from-the-published-branches).
- Bash; Python 3 and Pillow for automated comparisons.
- A desktop session for interactive runs, or Docker for headless runs.
- GL/GLES builds need their shader sources alongside the executable (or in the installed shader directory). Keep the complete devkit package.

The client and engine changes are currently on integration branches in the contributor forks, not upstream main.

## Quick start

Clone this repository and use the explicit paths to a provisioned client package:

```bash
git clone https://github.com/Okazakee/openmt2-testroom.git
cd openmt2-testroom
# Point this at your compatible client package:
DIST=/absolute/path/to/client-dist

./run_testroom.sh --backend gl --build "$DIST/openmt2" \
  --runtime "$DIST/runtime" --stdlib /absolute/path/to/python2.7
```

The default interactive scene uses scripted movement and animation. Add `--native` to exercise the client’s native character and camera logic. The backend label must match the client build; the current Vulkan and GLES launcher paths select software drivers. This is not a hardware performance benchmark.

| Input | Default scene | Native scene |
|---|---|---|
| WASD | Move | Move |
| Left mouse drag | Orbit camera | Orbit camera |
| Shift | Run | Not supported |
| Q/E, R/F, +/- | Camera rotation, pitch and zoom | Not supported by this mode |
| Esc | Quit | Quit |

## Automated testing

With a compatible client package and the headless image provisioned as described in [REPRODUCE.md](REPRODUCE.md):

```bash
bash ci/build_headless_image.sh  # Online provisioning, once

export OPENMT2_ROOT="$HOME/openmt2"  # Any existing workspace directory
export TESTROOM_BUILD="$DIST/openmt2"
export TESTROOM_RUNTIME="$DIST/runtime"
export TESTROOM_GOLDEN_DIR="$PWD/goldens"
export TESTROOM_HARNESS="$PWD"  # Optional: defaults to the checkout containing the script

bash ci/testroom_ci_headless.sh gl                 # Default suite and selftests
bash ci/testroom_ci_headless.sh gl --run-only --scenarios "clear ui_2d"
bash ci/testroom_ci_headless.sh gl --run-only --frozen-clip-negative \
  --scenarios "c3_native_move c3_native_map c3_native_map_open"
```

`OPENMT2_ROOT` only needs to be an existing directory holding the client package; it does not have to follow the harness repository's internal layout. The harness defaults to the checkout containing `ci/testroom_ci_headless.sh`.

Use the matching Vulkan or GLES package and backend label to repeat the suite. See the [CI guide](docs/testing.md) for output paths, environment settings, reference-image updates and CTest integration. A successful default suite runs 13 scenarios per renderer; opt-in scenarios are selected explicitly.

## Project layout

| Path | Purpose |
|---|---|
| `pack/` | Testroom entry script and generated assets |
| `goldens/` | Reference images and checksums |
| `tools/` | Deterministic asset generators |
| `testroom_driver.py` | Automated execution and assertions |
| `run_testroom.sh` | Interactive and replay launcher |
| `ci/` | Headless image, isolation and test scripts |

## Current limitations

- The native scene remains opt-in until its complete desktop checklist has been verified across all backends.
- Water, particle effects and dynamic character shadows still need dedicated coverage.
- Reference images use a pinned software-rendering environment; hardware differences require separate investigation.
- The current tested provisioning path is Linux. Windows devkit packaging is not yet validated.

## Documentation

- [Build inputs, compatible revisions and reproduction](REPRODUCE.md)
- [Scenarios and native scene](docs/scenes.md)
- [CI, regression tests and reference images](docs/testing.md)
- [Compatibility and legacy names](docs/compatibility.md)

## Assets and licensing

The scene assets and reference images are generated for this testroom. No proprietary game asset packs are included. The bundled unmodified DejaVu Sans font has its own [Bitstream Vera / Arev license](pack/testroom/fonts/DejaVuSans-LICENSE.txt). A repository-wide license has not yet been selected.
