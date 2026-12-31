# Reproducing the offline testroom

## Compatible source revisions

The integration snapshot below is the current pinned baseline. Check out the exact commits when reproducing reported results; branch heads can advance.

| Repository | Branch | Commit |
|---|---|---|
| [client](https://github.com/Okazakee/client) | `integration/native-clients` | `efaf5f6d9bcb084dfef7e46ae653aad82750d87d` |
| [neoeter](https://github.com/Okazakee/neoeter) | `integration/native-clients` | `5042758e2337454b6d8057cafe5212cf253907bf` |
| [neoeter-python](https://github.com/Okazakee/neoeter-python) | `integration/native-clients` | `4e0620be53f793836ccaef71e841850b8124396c` |
| [neoeter-dotnet](https://github.com/Okazakee/neoeter-dotnet) | `integration/native-clients` | `a552e94f9770b72cc88782763a035ebd006094bc` |
| [devkit](https://github.com/Okazakee/devkit) | `feat/ship-shader-payload` | `8d11a9937c27e3de39f141946de58455390f264b` |
| Testroom | `main` | `d304051` (documentation updates after this code commit do not alter fixtures) |

The client, engine and Python integration branches are based on upstream `integration/dotnet-scripting`; .NET and devkit are based on upstream `main`. These bases are proposed for integration, not yet approved upstream.

## Build a client package from the published branches

This is the copyable, from-source onboarding recipe. It needs `git`, Docker and network access for the clones and the headless image; no original game assets are required.

```bash
# 1. Fetch the published work (client, engine, Python bindings, devkit, testroom)
WS=$HOME/openmt2-from-sources
mkdir -p "$WS/src" && cd "$WS"
git clone -b integration/native-clients https://github.com/Okazakee/client.git         src/client
git clone -b integration/native-clients https://github.com/Okazakee/neoeter.git        src/neoeter
git clone -b integration/native-clients https://github.com/Okazakee/neoeter-python.git src/neoeter-python
git clone -b feat/ship-shader-payload   https://github.com/Okazakee/devkit.git         devkit
git clone -b main                       https://github.com/Okazakee/openmt2-testroom.git testroom

# Pinned checkouts: these are the revisions the recorded results were produced with;
# later comment-only commits on the same fork branches do not change the code
git -C src/client checkout efaf5f6d9bcb084dfef7e46ae653aad82750d87d
git -C src/neoeter checkout 43dac40d98eb9a2165c6a5d526ab2c6ff9426bbb
git -C src/neoeter-python checkout 4e0620be53f793836ccaef71e841850b8124396c
git -C devkit checkout 8d11a9937c27e3de39f141946de58455390f264b

# The testroom checkout is the main commit that contains this document or a later
# documentation-only commit.

# 2. Assemble the devkit build workspace: devkit scripts + top-level project + the three repositories
cp -r devkit/scripts scripts
cp devkit/docker/root/CMakeLists.txt .
cp -r devkit/docker/root/cmake cmake

# 3. Provision the pinned headless image (needed for the build container and for the testroom runner)
bash testroom/ci/build_headless_image.sh

# 4. Build one client package per renderer (default GL, VK, GLES); no original game assets are needed
for R in GL VK GLES; do
  docker run --rm --entrypoint bash -v "$WS":/workspace -w /workspace \
      openmt2-devkit-headless:local -c "rm -rf build dist && bash scripts/build.sh --skip-pack --renderer $R"
  mv dist "dist-$(echo "$R" | tr 'A-Z' 'a-z')"
done
mkdir -p dist && mv dist-gl dist/gl && mv dist-vk dist/vk && mv dist-gles dist/gles

# 5. Run the GL package smoke against the build just produced
# Inside the headless image the stdlib is /usr/local/lib/python2.7; on a host run add TESTROOM_STDLIB=/path/to/python2.7
cd "$WS/testroom"
OPENMT2_ROOT="$WS" \
TESTROOM_BUILD="$WS/dist/gl/openmt2" \
TESTROOM_RUNTIME="$WS/dist/gl/runtime" \
TESTROOM_HARNESS="$WS/testroom" \
TESTROOM_GOLDEN_DIR="$WS/testroom/goldens" \
TESTROOM_RUN_DIR="$WS/results/gl-smoke" \
  bash ci/testroom_ci_headless.sh gl --run-only --scenarios "clear ui_2d"
```

Each `dist/<backend>/` contains `openmt2`, `runtime/` (`libzip.so.4`, `libpython2.7.so.1.0`), `shaders/{gl,gles}` and `share/neoeter/shaders/{gl,gles}` (the shader payload the loader resolves next to the executable; seven `*.vert`/`*.frag` files across the two backend subdirectories in each root, mirrored by the build), `lib/` and `pack/`. Without the original game `bin/`, asset copying is skipped, which is all the offline testroom needs. `--neoeter-prefix` builds are supported for staging but a prefix link needs `-L<prefix>/lib` (the installed `NeoeterConfig.cmake` does not export the `neoeter_script` target yet); the from-source path above is the supported one.

Then run the testroom against `dist/<backend>` with the automated-testing commands in [README.md](README.md), setting `OPENMT2_ROOT="$WS"`, `TESTROOM_BUILD="$WS/dist/<backend>/openmt2"`, `TESTROOM_RUNTIME="$WS/dist/<backend>/runtime"`, `TESTROOM_HARNESS="$WS/testroom"`, `TESTROOM_GOLDEN_DIR="$WS/testroom/goldens"` and `TESTROOM_RUN_DIR="$WS/results/<name>"`. Inside the headless image the embedded CPython 2.7 standard library is the image's `/usr/local/lib/python2.7`; only when running the driver outside the image do you need to pass `TESTROOM_STDLIB=/path/to/python2.7`.

Driver selection: the headless wrapper passes `VK_LOADER_DRIVERS_SELECT=lvp_icd*` and `VK_LAYER_KHRONOS_validation` for Vulkan and `LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe` for GLES; for GL it does not force anything and the GPU-less image resolves Mesa llvmpipe, which is what the runtime probe records in the run directory. Interactive `./run_testroom.sh` uses the host driver for GL and selects lavapipe/llvmpipe for VK and GLES.

## Provision a client build

Use the OpenMT2 devkit with the matching sources above. Configure separate client builds for `-DNEOETER_RENDERER=GL`, `VK` and `GLES` (Vulkan needs headers and a GLSL-to-SPIR-V compiler). The devkit from-source packaging path is supported on Linux; the installed-prefix path currently requires an explicit `-L<prefix>/lib` for `neoeter_script`. Windows packaging has not been validated. See the [shader packaging guide](https://github.com/Okazakee/neoeter/blob/integration/native-clients/docs/shaders.md).

For the runner, retain the entire packaged executable directory, including `runtime/` and `shaders/` for GL/GLES. A symlink to a binary alone is insufficient if shader lookup cannot reach its sources. For a build-tree binary, install or stage the engine shader component next to the executable before running outside the original build environment. For example, with a NeoEter build that exposes the `shaders` install component:

```bash
cmake --install /absolute/path/to/neoeter-build --component shaders --prefix "$DIST"
mkdir -p "$DIST/shaders"
cp -a "$DIST/share/neoeter/shaders/." "$DIST/shaders/"
```

The from-source recipe above was validated in a clean directory against the current pinned tuple for building and shader staging; a fresh full-suite run from that directory is still pending. Do not treat the reported binary hashes below as the expected hash of a fresh build.

## Headless reference environment

The image recipe `ci/devkit-headless.Dockerfile` and lock file `ci/devkit-headless.lock` pin the base image digest, Debian snapshot, packages, Mesa drivers, Vulkan validation and Xvfb. Provisioning needs network access, execution does not.

```bash
export OPENMT2_ROOT="$HOME/openmt2"  # Any existing workspace directory
mkdir -p "$OPENMT2_ROOT"
# Clone the harness and place GL/VK/GLES client packages under this root.
git clone https://github.com/Okazakee/openmt2-testroom.git "$OPENMT2_ROOT/testroom"
cd "$OPENMT2_ROOT/testroom"
bash ci/build_headless_image.sh
```

`OPENMT2_ROOT` is any existing workspace directory; the harness defaults to the checkout containing `ci/testroom_ci_headless.sh`, so the layout above is a convenience, not a requirement. Assuming the three packages are placed at `$OPENMT2_ROOT/dist/{gl,vk,gles}`:

```bash
export TESTROOM_HARNESS="$PWD"
export TESTROOM_GOLDEN_DIR="$PWD/goldens"
run_suite() {
  local backend="$1" suite="$2"
  shift 2
  local pkg="$OPENMT2_ROOT/dist/$backend"
  TESTROOM_BUILD="$pkg/openmt2" TESTROOM_RUNTIME="$pkg/runtime" \
    TESTROOM_RUN_DIR="$OPENMT2_ROOT/results/$suite-$backend-$(date +%s)" \
    bash ci/testroom_ci_headless.sh "$backend" "$@"
}
for backend in gl vk gles; do
  run_suite "$backend" default
done
```

The wrapper defaults to CPython 2.7 stdlib inside the image. Override `TESTROOM_STDLIB` only if a compatible host standard library is needed. Use fresh run and artifact directories for each invocation, outside the harness and build roots. To verify the opt-in suites, use the same function:

```bash
for backend in gl vk gles; do
  run_suite "$backend" native --run-only --frozen-clip-negative \
    --scenarios "c3_native_move c3_native_map c3_native_map_open"
  run_suite "$backend" fixtures --run-only \
    --scenarios "fx_multimaterial fx_alpha_test fx_alpha_blend fx_lighting fx_terrain fx_font text"
done
```

See [test execution and golden management](docs/testing.md).

## Recorded verification

The following summarizes previously recorded runs; the latest testroom documentation changes do not constitute a new execution.

| Check | Result | Qualification |
|---|---|---|
| Default suite | 13/13 on each backend | All three at earlier merged snapshot; GL rerun after final cleanup |
| Native scenarios | 3/3 on each backend + frozen-animation negative | All three at earlier merged snapshot; GL rerun after final cleanup |
| Rendering fixtures + text | 7/7 on each backend | After fixing terrain time-of-day determinism |
| Driver selftests | 131 pass | Current pinned tuple |
| Pack and golden checksums | 75/75 and 22/22 | Current pinned tuple |
| Client CTest integration | 2/2 pass | Final test names; no skip |
| Desktop smoke | Vulkan game and native scene | Full itemised GL/GLES desktop gate not completed |

The earlier merged-suite source tuple was testroom `bc029d0`, client `ab0f680`, engine `d7d4db3`. The binaries recorded for that run were:

| Backend | SHA-256 |
|---|---|
| GL | `8dba544f33c3665c7ace347fb0b73421711b6fada171e0bc48ffe54cafaacfa1` |
| VK | `8c6088e6dd8ea70235aed7db9f5adfe8094c89b4345ffbf2e4b5c4657514ba15` |
| GLES | `c43c1b0bdbc968c6f55db05c75fc19ad4f83fe9992d34e8b9c255de894b0df59` |

The earlier native fixed-step witness binaries were built from client `1db5913` and engine `55f8a00`:

| Backend | SHA-256 |
|---|---|
| GL | `cde631d559539837b4741dbe0e4a8a62b65ac5dba8032fcc6841d26bdfec676b` |
| VK | `c68b87e87d8cb25011cf1b93ef091dfdbca7086ec2efb86d7b29bc11911615fa` |
| GLES | `328230f5d2fa35460a07abc49f2869a0697159310afa60945fa1e9c19259f739` |

The final client/engine heads include later changes, including CMake and documentation updates. The previous binary hashes identify artifacts, not rebuilt final source binaries. The full historical evidence remains in the previous version of this document in Git history.

## Hardware verification

The software baseline uses Mesa llvmpipe/lavapipe and does not establish exact pixel or performance equivalence on hardware. Before promoting the native scene from opt-in to default, run it on GL, Vulkan and GLES with a real desktop session. Verify movement/stop, camera orbit, focus loss and clean close, inspect the screenshots, and record the actual binary, GPU and driver. Note that the current launcher selects software drivers for Vulkan and GLES; a hardware run requires an independently verified hardware invocation.
