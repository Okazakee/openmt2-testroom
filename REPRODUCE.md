# Reproducing the offline testroom

## Compatible source revisions

The integration snapshot below is the current pinned baseline. Check out the exact commits when reproducing reported results; branch heads can advance.

| Repository | Branch | Commit |
|---|---|---|
| [client](https://github.com/Okazakee/client) | `integration/native-clients` | `e87ad42b759abc0e835519e8666a4402bf46552e` |
| [neoeter](https://github.com/Okazakee/neoeter) | `integration/native-clients` | `0216cce6a89d20c854df32176cd65d783075289a` |
| [neoeter-python](https://github.com/Okazakee/neoeter-python) | `integration/native-clients` | `df059d7152174a46f425c6b6bd82f1d01471fe7c` |
| [neoeter-dotnet](https://github.com/Okazakee/neoeter-dotnet) | `integration/native-clients` | `a552e94f9770b72cc88782763a035ebd006094bc` |
| [devkit](https://github.com/Okazakee/devkit) | `feat/ship-shader-payload` | `c557255ccaef7462df7731c216a104d89129a52f` |
| Testroom | `main` | `4a7639582d8ea2b42b67b8318bed9b7a0703e082` (fixture code `bf5f4d5`; later documentation updates do not alter fixtures) |

The client, engine and Python integration branches are based on upstream `integration/dotnet-scripting`; .NET and devkit are based on upstream `main`. These bases are proposed for integration, not yet approved upstream.

## Provision a client build

Use the OpenMT2 devkit with the matching sources above. Configure separate client builds for `-DNEOETER_RENDERER=GL`, `VK` and `GLES` (Vulkan needs headers and a GLSL-to-SPIR-V compiler). The devkit from-source packaging path is supported on Linux; the installed-prefix path currently requires an explicit `-L<prefix>/lib` for `neoeter_script`. Windows packaging has not been validated. See the [shader packaging guide](https://github.com/Okazakee/neoeter/blob/integration/native-clients/docs/shaders.md).

For the runner, retain the entire packaged executable directory, including `runtime/` and `shaders/` for GL/GLES. A symlink to a binary alone is insufficient if shader lookup cannot reach its sources. For a build-tree binary, install or stage the engine shader component next to the executable before running outside the original build environment. For example, with a NeoEter build that exposes the `shaders` install component:

```bash
cmake --install /absolute/path/to/neoeter-build --component shaders --prefix "$DIST"
mkdir -p "$DIST/shaders"
cp -a "$DIST/share/neoeter/shaders/." "$DIST/shaders/"
```

This document describes execution using provisioned builds; the historical full from-source bootstrap was run against older revisions. A clean-machine rebuild of the entire current integration tuple using these revised instructions has not been rerun. Do not treat the reported binary hashes below as the expected hash of a fresh build.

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
    --scenarios "fx_multimaterial fx_alpha_test fx_alpha_blend fx_lighting fx_terrain fx_font"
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
