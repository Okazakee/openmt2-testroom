# Reproducing the offline testroom suite (E06 + E07 3C)

This repository is the harness side of the permanent offline testroom: the
synthetic scenario pack, the golden-image driver, the negative-control
selftests (`selftest`, `selftest-c3`), the headless CI scripts, the interactive
3C launcher (`run_testroom.sh`, `--native`, `--replay`, `--ticks`) and the
22 golden PNGs = 13 default (nine E06 + four E07 3C `c3_*`) + 9 opt-in (the
three native witness goldens `c3_native_move`, `c3_native_map`,
`c3_native_map_open` and the six fixture goldens `fx_multimaterial`,
`fx_alpha_test`, `fx_alpha_blend`, `fx_lighting`, `fx_terrain`, `fx_font`; the
`text` golden was re-promoted with the bundled DejaVu Sans). The
consolidated default suite is 13 scenarios (9 E06 + 4 E07 3C) per backend =
39 runs across GL/VK/GLES, driven by the automated driver and the headless CI
path; the three native scenarios (`c3_native_move`, `c3_native_map`,
`c3_native_map_open`) and the six fixture scenarios (`fx_multimaterial`, `fx_alpha_test`,
`fx_alpha_blend`, `fx_lighting`, `fx_terrain`, `fx_font`) are opt-in and run
only when named explicitly. The
client and engine changes it exercises are published as branches on the
Okazakee forks of the OpenMT2 repositories (no pull requests opened, upstream
untouched).

Everything here plus the revisions below and two container images built from
public sources (`ghcr.io/open-mt2/devkit:latest`, and the headless image built
from `ci/devkit-headless.Dockerfile`) is enough to reproduce the tests on a
fresh machine. The suite was executed end-to-end this way on 2026-12-27.

## Tested revisions

### Final reconciliation tuple (2026-12-31)
Current tested revisions after the identifier cleanup, the fixture-time fix and the devkit prefix packaging:
| Repo | Branch | Head |
|---|---|---|
| testroom (this repo) | `main` | `bf5f4d5` (identifier cleanup `f1191fa`, fixture lighting pin) + this docs commit |
| client | `integration/native-clients` | `e87ad42b759abc0e835519e8666a4402bf46552e` (CMake/CTest identifier cleanup, `E06_TESTROOM_*` deprecated aliases) |
| neoeter | `integration/native-clients` | `0216cce6a89d20c854df32176cd65d783075289a` (docs/shaders.md devkit packaging note) |
| neoeter-python | `integration/native-clients` | `df059d7152174a46f425c6b6bd82f1d01471fe7c` |
| neoeter-dotnet | `integration/native-clients` | `a552e94f9770b72cc88782763a035ebd006094bc` |
| devkit | `main` | `c557255ccaef7462df7731c216a104d89129a52f` (shader payload staged from `--neoeter-prefix` installs) |
Binaries unchanged from the block below (the cleanup touched CMake/CTest and the harness only): GL `cde631d5…`,
VK `c68b87e8…`, GLES `328230f5…` (S3d) and GL `8dba544f…`, VK `8c6088e6…`, GLES `c43c1b0b…` (bench).
Gates at this tuple: fixtures 7/7 × GL/VK/GLES (lighting-dependent `fx_terrain` pins `OPENMT2_TIME=3.16` in the
driver; no golden change), default GL 13/13, selftest 131 PASS; native `c3_native_move`/`c3_native_map`/`c3_native_map_open` × GL/VK/GLES with
`--frozen-clip-negative` at the previous tuple (`bc029d0`); at this tuple native GL 3/3 + `--frozen-clip-negative`
was rerun on `39351d1` (VK/GLES native not rerun: the cleanup and the fixture pin touch neither native code nor
the native scenarios); pack 75/75, goldens 22/22; CTest `testroom_selftest` +
`testroom_run` (new names) `ctest -R testroom` 2/2; archive-check of old `e07-native-trace-4` PASS.
Fixtures that depend on day/night lighting: only `fx_terrain` today — run it pinned or at the golden's hour.

### Merged-era tuple — 2026-12-30 (superseded by the block above)

This block records the merged-era tuple (native opt-in; the default selection stays the legacy 13 non-native
scenarios, and the legacy launcher/replay paths are unchanged rollback). The binaries named "S3d" below were
built from client `1db5913` + neoeter `55f8a00` (the S3d witness build); the matrix was produced with those
binaries and re-run at the merged-era tuple (client `ab0f680` + neoeter `d7d4db3`, harness `e86427d`; the heads
in this table are the merged-era ones):

| Repo | Branch | Head |
|---|---|---|
| testroom (this repo) | `main` | `00ec2d1` (P3-6: `e86427d` identifier renames + `00ec2d1` docs consolidation; base `42b5ec6` = P3-2a + P3-2b) |
| client | `integration/native-clients-20261229` | `ab0f680` (P3-5a bench instrumentation, env off by default; parent `1db5913` is the S3d tuple) |
| neoeter | `integration/native-clients-20261229` | `d7d4db3` (P3-5a bench present mode; P3-4 GLES alpha fix in `5a37137`) |
| neoeter-python | `integration/native-clients-20261229` | `df059d7152174a46f425c6b6bd82f1d01471fe7c` |
| neoeter-dotnet | `integration/native-clients-20261229` | `a552e94f9770b72cc88782763a035ebd006094bc` |

Identifier mapping (old `e06_*` / `e07_*` / `E06_*` / `E07_*` names still found
in older evidence bundles): `README.md` section "Identifiers (old -> new)".

Client binaries built with the devkit image from the client head worktree,
stored under `work/phase3-p31/` (canonical `builds/` untouched): sha256
GL `cde631d559539837b4741dbe0e4a8a62b65ac5dba8032fcc6841d26bdfec676b`,
VK `c68b87e87d8cb25011cf1b93ef091dfdbca7086ec2efb86d7b29bc11911615fa`,
GLES `328230f5d2fa35460a07abc49f2869a0697159310afa60945fa1e9c19259f739`.
P3-5a bench builds (`bench-client-*`, client `ab0f680` + neoeter `d7d4db3`; bench env off by default):
GL `8dba544f33c3665c7ace347fb0b73421711b6fada171e0bc48ffe54cafaacfa1`,
VK `8c6088e6dd8ea70235aed7db9f5adfe8094c89b4345ffbf2e4b5c4657514ba15`,
GLES `c43c1b0bdbc968c6f55db05c75fc19ad4f83fe9992d34e8b9c255de894b0df59`.
The matrix below was executed on the VM against these binaries and the
`036cc73` harness (headless image, `--network none`). P3-6 (`e86427d`) re-ran
the gates after the renames with the same three binaries: default GL 13/13,
native `c3_native_move c3_native_map c3_native_map_open` GL/VK/GLES with
`--frozen-clip-negative`, the six fixture scenarios + `text` GL/VK/GLES,
selftest, pack and golden checksums; goldens unchanged.

Evidence matrix — historic S3d tuple (S3d binaries, harness `036cc73`; P3-6 rerun at `e86427d`):

| Run | GL | VK | GLES |
|---|---|---|---|
| selftest (negative controls incl. new tamper, teardown, render fault, promotion, env) | 118 PASS / 0 FAIL | 118 / 0 | 118 / 0 |
| native `c3_native_move` checks / similarity | 23/23, 99.992% | 23/23, 99.992% | 23/23, 99.992% |
| native `c3_native_map` | 28/28, 99.994% | 28/28, 99.994% | 28/28, 99.994% |
| native `c3_native_map_open` | 29/29, 99.994% | 29/29, 99.994% | 29/29, 99.994% |
| native goldens | 3/3 matched | 3/3 matched | 3/3 matched |
| frozen-clip negative (required step, `frozen_required=1`) | PASS (exit 3, 4 expected IDs) | PASS | PASS |
| legacy default suite (9 E06 + 4 c3) | 13/13 green | 13/13 green | 13/13 green |
| native elapsed s move / map / map_open | 3.45 / 6.25 / 6.24 | 12.08 / 28.04 / 27.71 | 10.36 / 24.41 / 23.60 |
| legacy elapsed s (max: c3_move) | 7.61 | 62.23 | 44.15 |

Trace sha256 per native scenario is byte-equal across GL/VK/GLES:
`c3_native_move` `350c70c5da4fa78076c7b7ab08277b2d52f50c2a0dfb9d482bb0a9fd01141ebd`,
`c3_native_map` `62aaf446b0f5f81c07ace8a98e0f4d00c3ee34cec70cc4e3fe99175ece152af8`,
`c3_native_map_open` `ea8cbe4628304ce03890398117231196ce0e0860a33a77a05602a6f0c4bdc8fe`.
Frozen-clip traces: positive `350c70c5…` (identical to the positive run),
frozen `872496f5c0da167df1c8024de1dd05ccc913fef6fb1d0dd4f9f5cb674bf58fcb` on
all three backends; failed check IDs exactly `clip_time_advances`,
`pose_advances`, `locomotion_with_clip`, `scene_assertions` (scene failed:
the three animation assertions); actor/camera/clock/edges/motion identical.
`testroom_ci.sh` refuses (exit 2) a native run without `--frozen-clip-negative`
(exercised). Schema-3 S3c traces stay readable via `archive-check` (0
problems) and are refused fresh; their non-render fields and assertion values
are identical to the S3d schema-4 traces (only `renders`,
`counts.renders_unowned` and the `render_ownership` assertion were added; the
removed pause-parity hold never fired in the fixed-step path).
`test_python_client_api` normal + testroom PASS (35 modules, 2163/2173
attributes, snapshots unchanged; env probe now fork+exec, VT/FF cases).
Goldens 16/16 `sha256sum -c` OK and untouched at S3d (the inventory is 22
after P3-2a + P3-2b); `ci/pack.SHA256SUMS` 47 entries OK (only `testroom.py`
hash changed at S3d; 75 entries after P3-2b and P3-6).

### Merged-head runs (2026-12-31) — current heads, bench binaries
Tuple: testroom `bc029d0` (main), client `ab0f680`, neoeter `d7d4db3`; binaries `bench-client-{gl,vk,gles}`
(digests above). Artifacts `test-results/p3final-{default,native}-{gl,vk,gles}-art`.

| Run | GL | VK | GLES |
|---|---|---|---|
| default suite (13 scenarios) + selftest | `testroom_ci: OK label=gl` | OK label=vk | OK label=gles |
| native `c3_native_move` / `c3_native_map` / `c3_native_map_open`, `--frozen-clip-negative` | 23/23, 28/28, 29/29; sim 99.992/99.994/99.994; goldens matched | same | same |

CTest integration (`TESTROOM_HARNESS=<testroom>`, `TESTROOM_HEADLESS=ON`, run dir outside the harness
root; the deprecated `E06_TESTROOM_*` aliases are accepted): `ctest -R testroom` -> 2/2 passed (207 s):
`testroom_selftest` and `testroom_run` ran (not skipped) against `ci/testroom_ci_headless.sh` with
`TESTROOM_*` env (client `73a60c9`, option help `d53d35c`; R2 renamed the tests and cmake variables).

Rollback (defaults stay legacy), commands:

- launcher: `./run_testroom.sh` (no `--native`: legacy interactive scene is the
  default; `--backend vk|gles` selects the renderer);
- suite: `bash ci/testroom_ci.sh` / `bash ci/testroom_ci_headless.sh gl`
  without `--scenarios` runs the default 13 non-native scenarios per backend;
- binaries: the canonical `builds/client-*` binaries are untouched, and the S3c
  tuple (`ce1e866` harness, `73f19c2` client) remains a valid previous pin if
  the S3d binaries under `work/phase3-p31/` are dropped;
- P3-6 rename commit: `git revert e86427d` restores the old file and env names;
  it is not needed for compatibility, because the old env names
  (`OPENMT2_E07_MODE`, `OPENMT2_E07_*`, `E06_*`, `E07_RUNTIME/STDLIB/RUN_DIR`), the
  old replay/trace schema strings (accepted on read) and the old trace schema
  names (`e07-native-trace-1..4`, archive-check only) already work. R2 renamed
  the remaining identifiers (scene controls, replay/trace schemas, default
  paths, client CMake options/CTest names) with the same alias policy.

No data migration is involved.

The tables below are the E06/E07 historical record of how the testroom was built;
the branches named there are superseded by the integration branches above.

The tables below are the E06/E07 historical record of how the testroom was built;
the branches named there are superseded by the integration branches above.

### E06/E07 historical record

Forks: `https://github.com/Okazakee/{client,neoeter,neoeter-python}.git`
(remotes: `upstream` = `https://github.com/open-mt2/<repo>.git`). Every branch
starts at a commit of the upstream `integration/dotnet-scripting` branch.

| Repo | Branch | Commits | Head | Base (upstream) |
|---|---|---|---|---|
| client | `feat/e06-testroom` | 8 | `ff732723d6341eb440ee7c6382c783dd3dc3db9e` | `308f6368acbfb1b01528c63b6dd935c1ac15a267` |
| neoeter-python | `feat/ui-regression-harness` | 2 | `568281fe7b9db4dfe5b6dcf09e7d44466a35fc47` | `e7afc94c01525107b41f7377556beb8ea2872f70` |
| neoeter-python | `feat/grpthing-motion-bindings` | 6 (the 2 above + 4 E06) | `7d1a332e129217b77b99df0d6bc75b5037548f87` | `e7afc94c01525107b41f7377556beb8ea2872f70` |
| neoeter | `feat/vulkan-render-backend` | 16 | `3f6c574ee8986b5580c421e675e97d549d7e7860` | `4b1ed9a896466cb00f4e9f1ce25f1ddf81f71403` |
| neoeter | `feat/e06-vk-client` | 17 (Vulkan + tested client integration + diagnostics fix) | `4cdfa85882e4ef239919b1483a2a85e5dca8111f` | `4b1ed9a896466cb00f4e9f1ce25f1ddf81f71403` |
| neoeter | `feat/gles-render-backend` | 7 | `fce78c271b81602b9054c534c625303ca284cdfa` | `4b1ed9a896466cb00f4e9f1ce25f1ddf81f71403` |
| neoeter | `fix/script-callback-diagnostics` | 2 | `083f384fb84f4003cbc0d946df430da4178a2279` | `4b1ed9a896466cb00f4e9f1ce25f1ddf81f71403` |

What each branch carries:

- **client `feat/e06-testroom`** — `Screenshot` API, non-interactive testroom
  startup/exit path, Python host script-callback diagnostics, `OPENMT2_TESTROOM`
  handling, CTest registration (`e06_testroom_*`), Locale feature-macro fix,
  refreshed Python API golden data.
- **neoeter-python `feat/ui-regression-harness`** — the UI regression harness
  (snapshot fixture + goldens + parity test); **`feat/grpthing-motion-bindings`**
  adds the `grpThing` motion/input bindings that the `model`/`animation`/`input`
  scenarios call, and the diagnostics fixed in the Python host.
- **neoeter `feat/vulkan-render-backend`** — the Vulkan backend behind
  `IRenderBackend` (`-DNEOETER_RENDERER=VK`); **`feat/e06-vk-client`** is the
  tested client integration (adds the final lighting parity and the callback
  diagnostics fix; this is the recommended VK branch for review);
  **`feat/gles-render-backend`** — the GLES backend (`-DNEOETER_RENDERER=GLES`);
  **`fix/script-callback-diagnostics`** — the same diagnostics fix alone, as an
  independent minimal branch on the GL reference base.

Tested binaries (devkit Debug builds of these sources, byte-identical on
rebuild and on the fresh-machine reproduction):

| Variant | Sources (client + neoeter + neoeter-python) | Targets | sha256 | Bytes |
|---|---|---|---|---|
| GL | `feat/e06-testroom` + `fix/script-callback-diagnostics` + `feat/grpthing-motion-bindings` | 405/405 | `4ed665740eaa8af962e7ff4352d6d666c306ab2c01bf687f2d6f51d03cad743e` | 62,976,408 |
| VK | `feat/e06-testroom` + `feat/e06-vk-client` + `feat/grpthing-motion-bindings` | 405/405 | `9ea5c8cb8a8bb12fbe84193adfcfb8ea855b17ee9f29448a727b33178ef20f3e` | 63,997,344 |
| GLES | `feat/e06-testroom` + `feat/gles-render-backend` + `feat/grpthing-motion-bindings` | 404/404 | `0cca8a4daafeb457a03f56bd9cdb8f295435144962e38c090673e6efad83fd78` | 62,960,368 |

Expected suite result: 9/9 E06 scenarios per backend (27/27) plus 4/4 E07 3C
scenarios per backend (12/12), 13 scenarios per backend = 39 runs total,
selftest rc=0, selftest-c3 8/8, 0 VK validation messages.

## 1. Requirements

- Linux x86_64 with Docker, `git`, GNU `bash`/`tar`, ~8 GB free disk.
- Network needed only for `docker pull ghcr.io/open-mt2/devkit:latest`, the
  clones, and package installation inside two Docker builds (`apt-get` for the
  headless image and, for the VK build, `libvulkan-dev` + `glslc`). The test
  runs themselves are offline (`--network none`, `unshare -rn` inside).

## 2. Workspace layout

The scripts assume the usual `openmt2` workspace layout rooted at
`$OPENMT2_ROOT` (default `$HOME/openmt2`):

```
$ROOT/src/{client,neoeter-gl,neoeter-vk,neoeter-gles,neoeter-python}
$ROOT/projects/e06-testroom        # this repository
$ROOT/test-results/testroom-golden      # the 22 PNGs from goldens/ (13 default: nine E06 + four E07 3C; 9 opt-in: three native + six fixtures)
$ROOT/builds/{client-dotnet-scripting,client-vk,client-gles,devkit-dist/runtime}
```

```bash
ROOT="$HOME/openmt2"
mkdir -p "$ROOT"/{src,projects,test-results/testroom-golden,builds/devkit-dist/runtime}
git clone https://github.com/Okazakee/openmt2-testroom.git "$ROOT/projects/e06-testroom"
cp "$ROOT"/projects/e06-testroom/goldens/*.png "$ROOT/test-results/testroom-golden/"
(cd "$ROOT/test-results/testroom-golden" && sha256sum -c "$ROOT/projects/e06-testroom/goldens/SHA256SUMS")  # 22/22 OK
```

The pack ships two byte-identical index files, `pack/Index` and
`pack/Index.dev` (`testroom<TAB>FOLDER`). The client `Packs::Mount()` opens
`pack/Index.dev` when present in non-`_DISTRIBUTE` builds (file-first) and
`pack/Index` only in `_DISTRIBUTE` release/devkit builds, which otherwise fail
with `SYSERR: Pack index not found: pack/Index`. `ci/pack.SHA256SUMS` covers
both files and the wrapper and the 3C launcher verify it before launch.

The driver's default run dir is a unique directory per invocation,
`$ROOT/test-results/e06-run-<YYYYMMDDTHHMMSSZ>-<pid>/` (created on demand; the
embedded stdlib stays at the stable `$ROOT/test-results/testroom-run/lib_real`).
`TESTROOM_RUN_DIR` overrides it unchanged, so two concurrent or consecutive default
invocations never share a run dir.

## 3. Sources at the tested revisions

```bash
cd "$ROOT/src"
git clone -b feat/e06-testroom https://github.com/Okazakee/client.git client
git clone -b feat/grpthing-motion-bindings https://github.com/Okazakee/neoeter-python.git neoeter-python
git clone https://github.com/Okazakee/neoeter.git neoeter-gl
git clone --shared https://github.com/Okazakee/neoeter.git neoeter-vk
git clone --shared https://github.com/Okazakee/neoeter.git neoeter-gles

git -C neoeter-gl   checkout fix/script-callback-diagnostics        # 083f384
git -C neoeter-vk   checkout feat/e06-vk-client                     # 4cdfa85
git -C neoeter-gles checkout feat/gles-render-backend               # fce78c2

# expected heads (verify)
for r in client:ff73272 neoeter-python:7d1a332 neoeter-gl:083f384 neoeter-vk:4cdfa85 neoeter-gles:fce78c2; do
  d=${r%%:*}; sha=${r#*:}; echo "$d $(git -C $d rev-parse --short HEAD) (expect $sha)"
done
```

The capture environment (from the headless image) is Mesa 22.3.6 / FreeType
2.12.1 with fonts-noto-core; that is the environment the goldens were accepted
in. The base image has only DejaVu, and `text` drops to 99.912 similarity on
it — the headless image adds the fonts so the suite is deterministic.

## 4. Runtime libraries the driver needs

```bash
docker run --rm --entrypoint bash -v "$ROOT/builds/devkit-dist/runtime:/out" \
  ghcr.io/open-mt2/devkit:latest -c \
  'cp /usr/local/lib/libpython2.7.so.1.0 /usr/local/lib/libpython2.7.so /lib/x86_64-linux-gnu/libzip.so.4 /out/'
```

## 5. Build the three clients in the devkit image

```bash
build() { # label neoeter-src-dir cmake-command
  local label=$1 nd=$2; shift 2
  mkdir -p "$ROOT/builds/client-$label"
  docker run --rm --entrypoint bash \
    -v "$ROOT/src/client:/workspace/src/client:ro" \
    -v "$ROOT/src/$nd:/workspace/src/neoeter:ro" \
    -v "$ROOT/src/neoeter-python:/workspace/src/neoeter-python:ro" \
    -v "$ROOT/builds/client-$label:/build" \
    ghcr.io/open-mt2/devkit:latest -lc \
    "set -e; $*; cmake --build /build --target openmt2 --parallel 12"
}
build dotnet-scripting neoeter-gl \
  'cmake -S /workspace -B /build -G Ninja -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTS=ON -DBUILD_TESTING=ON'
build vk neoeter-vk \
  'apt-get update -qq && apt-get install -y -qq --no-install-recommends libvulkan-dev glslc && cmake -S /workspace -B /build -G Ninja -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTS=ON -DNEOETER_RENDERER=VK -DCMAKE_CXX_FLAGS="-UOPENMT2_RENDERER_GL"'
build gles neoeter-gles \
  'cmake -S /workspace -B /build -G Ninja -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTS=ON -DNEOETER_RENDERER=GLES -DCMAKE_CXX_FLAGS="-UOPENMT2_RENDERER_GL"'
```

Check the resulting binaries against the sha256 table above. The builds run as
root inside the container, so the files in the mount are root-owned; the
headless runner only reads the binary, so no `chown` is needed.

## 6. Headless image and test suite

The headless image is pinned by `ci/devkit-headless.lock` (base manifest
digest `ghcr.io/open-mt2/devkit@sha256:eed6a064a30f63a6e94719fba74879e3e998bfbc61280c8fc4b1eec3543c0492`,
platform `linux/amd64`, Debian snapshot sources at `20261227T000000Z` for
`bookworm` + `bookworm-security`, exact versions for every explicit package,
including the EGL/GLES/GL/GLX/Vulkan runtime and the `libvulkan-dev`/`glslc`
build extras). Build it online, once; the test wrapper never builds or pulls
and refuses a missing or stale image (recipe key = sha256(Dockerfile + lock)):

```bash
cd "$ROOT/projects/e06-testroom"
bash ci/build_headless_image.sh            # online: snapshot.debian.org + base digest
# or another tag: export TESTROOM_HEADLESS_IMAGE=my-headless:local

for label in gl vk gles; do
  OPENMT2_ROOT="$ROOT" bash ci/testroom_ci_headless.sh "$label"
done
```

With the E07 tuple the default selection is 13 scenarios and the defaults above
are the E06 ones: those three commands then need the `TESTROOM_BUILD`,
`TESTROOM_RUN_DIR` and `TESTROOM_GOLDEN_DIR` overrides shown in §8, otherwise the
preflight aborts with `no golden for 'c3_move'`.

`env.txt` records the derived image ID, recipe key, base digest, snapshot date,
the pinned-package inventory hash and mismatch count, renderer/tool versions
(Mesa, Xvfb, Vulkan loader/validation, SDL, FreeType, Pillow, Python), effective
fonts (`fc-match` + file hashes), runtime and embedded Python/stdlib hashes,
the binary's NEEDED/`ldd` inventory, and the `runtime_probe` SDL window results
for GL, GLES (default and explicit EGL) and Vulkan. The wrapper also verifies
`ci/pack.SHA256SUMS` and the pack manifest before launch.

Offline execution vs online provisioning: a run uses only the preloaded verified
image, the provisioned client binary and runtime libs — no build, no pull
(container `--network none`). Offline **rebuilds** need a retained base image
by digest plus the full apt/build dependency closure or a local snapshot
mirror; the snapshot sources themselves require network. A rebuild never
refreshes goldens.

`ci/testroom_ci_headless.sh` runs `docker run --rm --user $(id -u):$(id -g)
--network none --read-only --tmpfs /tmp -v "$ROOT:/workspace/openmt2:ro"`
plus explicit read-write bind mounts for the run dir and the artifact staging
dir only, under Docker's default seccomp profile. The workspace is mounted at
the neutral container root `/workspace/openmt2` (independent of the host user);
one `map_path` translates argv, env and mounts. It canonicalizes the host paths
and refuses broad roots, paths overlapping a read-only tree (builds, pack,
harness, runtime, stdlib, goldens) and overlapping run/artifact aliases with
exit 2. `OPENMT2_ROOT` selects the workspace (runtime/defaults) and
`TESTROOM_HARNESS` the harness used for invocation and as the pack source. It
starts `Xvfb :99 -screen 0 1024x768x24 -nolisten tcp -ac` (container tmpfs
only), sets `DISPLAY=:99`, unsets `WAYLAND_DISPLAY`, runs
`ci/isolation_probe.py` (the boundary proof: only `lo`, DNS/UDP/TCP to the
outside fail, no listener, X socket on the private tmpfs) and `ci/ro_probe.py`
(EROFS on workspace, harness, pack, goldens, build, runtime, stdlib, `/etc`,
`/usr/lib`; writable run dir, HOME, `/tmp`, artifacts), then runs
`ci/testroom_ci.sh --no-unshare` (selftest + 13 scenarios: 9 E06 + 4 E07 3C, 39 runs
across the three backends; no `unshare -rn`
inside the container, no `seccomp=unconfined`). `HOME`, `XDG_CACHE_HOME` and
config writes live in the tmpfs and `PYTHONDONTWRITEBYTECODE=1` is set. The
client C++ is unchanged: SDL initialises normally against the X server.
Artifacts (`--artifacts DIR`) are written into a fresh per-invocation staging
directory and verified by `ci/verify_export.sh` (run id in `env.txt` + full
`SHA256SUMS` including `result.json`) before publication; a failed
verification exits 2, a verified bundle keeps the test exit status (1 on
failure). Expected end of each log: `testroom_ci: OK label=<label>`.

Expected similarities (golden tolerance 2 per channel, minimum similarity
99.5 %, exact pixel samples ±1 LSB):

| Scenario | GL | VK | GLES |
|---|---|---|---|
| clear | 100.0 | 100.0 | 100.0 |
| ui_2d | 99.825 | 99.824 | 99.825 |
| ui_3d | 100.0 | 100.0 | 100.0 |
| camera | 100.0 | 100.0 | 100.0 |
| texture | 100.0 | 100.0 | 100.0 |
| text | 100.0 | 100.0 | 100.0 |
| model | 100.0 | 100.0 | 100.0 |
| animation | 100.0 | 99.85 | 99.726 |
| input | 99.898 | 99.898 | 99.898 |
| c3_move | 100.0 | 100.0 | 100.0 |
| c3_camera | 100.0 | 100.0 | 100.0 |
| c3_anim | 100.0 | 100.0 | 100.0 |
| c3_interactive | 100.0 | 100.0 | 100.0 |

The four `c3_*` floors are the E06 values unchanged (`TOLERANCE=2` per channel,
`MIN_SIMILARITY=99.5 %`, `SAMPLE_TOLERANCE=1` LSB). Cross-backend frames are
compared with tolerance, never byte equality: the observed cross-backend
similarity is 100.000 % with 0 pixels over tolerance (0/1 LSB channel deltas),
and the deterministic traces (`state/<scenario>.json`) are byte-identical across
runs and backends; a same-backend re-run is byte-identical pass1/pass2 (trace
bytes and frame bytes per backend).

Per-run artefacts (result.json, frames, logs, contact sheets) land in
`$ROOT/test-results/e06-m4-<label>-headless`; add `--artifacts DIR` to collect
a self-contained evidence bundle.

## 7. What was verified on 2026-12-27

- Fresh clones of the upstream repos at the base commits (`open-mt2/client`
  `308f636`, `open-mt2/neoeter` `4b1ed9a`, `open-mt2/neoeter-python` `e7afc94`)
  + patch series equal to the branches above → all six tree hashes match the
  branch heads; the three test binaries built from them are bit-identical to
  the sha256 values in the table.
- Headless image built from this repository's
  `ci/devkit-headless.Dockerfile`; `testroom_ci_headless.sh gl|vk|gles` on a fresh
  workspace → `testroom_ci: OK` ×3, selftest rc=0, 9/9 `ok=True` each, similarities
  as in the table above.
- The nine E06 PNGs in `goldens/` are the original accepted captures (1024x768
  RGB), not regenerated; the four E07 3C goldens (`c3_move.png`,
  `c3_camera.png`, `c3_anim.png`, `c3_interactive.png`) were promoted in
  Stage B2 only after all three backends passed at 100.000 % similarity with 0
  pixels over tolerance (0/1 LSB channel deltas); `goldens/SHA256SUMS` lists
  all 13 (`sha256sum -c` 13/13 OK). The deterministic traces are byte-identical
  across runs and backends.

Not covered here: native desktop-session runs and host GPU driver comparisons
(RADV/radeonsi/llvmpipe/lavapipe), which were recorded on the build host; the
CTest/API test targets need `-DBUILD_TESTS=ON` with the superproject test
targets built and `E06_TESTROOM_HARNESS` set (CMake variables documented in
`README.md`).

## 8. E07 3C scene (assets, shared scene, the four automated scenarios)

Stage B2 status: the E06 suite is unchanged (same pack, same nine E06
scenarios, same nine E06 goldens). The four `c3_*` scenarios
(`c3_move`, `c3_camera`, `c3_anim`, `c3_interactive`), their traces and their
negative controls are part of the default run list and the E06 headless CI
selection since Stage B2: **13 scenarios per backend (9 E06 + 4 c3) = 39 runs
across GL/VK/GLES**; E06 stays 9/9 per backend. The four new goldens
`goldens/c3_move.png`, `goldens/c3_camera.png`, `goldens/c3_anim.png`,
`goldens/c3_interactive.png` are promoted (new files only; at that step
`goldens/` = 9 + 4, `sha256sum -c` 13/13 OK; the inventory is 22 since P3-2b) from the canonical GL candidates (`contact`, `orbit`,
`move_mid2`, `orbit`) after VK and GLES matched at 100.000 % with 0 pixels over
tolerance (0/1 LSB channel deltas; the deterministic traces are byte-identical
across backends). `accept` is never run in CI.

Build the E07 client binaries from the tuple (client `feat/e07-3c`, neoeter-python
`feat/e07-3c`, neoeter GL/VK/GLES unchanged) into `builds/e07-{gl,vk,gles}`, then:

```bash
# headless smoke of the scene, one backend at a time (Xvfb in the pinned image)
HARNESS=$ROOT/projects/e06-testroom          # or the worktree
RUN=$ROOT/test-results/e07-3c-smoke-gl
E07_TICKS=14 E07_SHOT=scene_interactive.tga \
  bash <evidence>/scripts/e07_scene_xvfb.sh gl interactive "$HARNESS" "$RUN"
# replay mode: fixed 1/30 s tick, captures per the sequence schedule
bash <evidence>/scripts/e07_scene_xvfb.sh gl replay "$HARNESS" "$RUN2" \
  OPENMT2_TESTROOM_SEQUENCE=testroom_smoke.json
```

Manual run on a real session (the only interactive path; needs the owner at the
laptop and is the only open closure item):

```bash
./run_testroom.sh                       # GL, interactive, HUD legend
./run_testroom.sh --backend vk          # VK
./run_testroom.sh --backend gles        # GLES
./run_testroom.sh --replay testroom_smoke.json
```

By default each launch stages a unique run directory per invocation
(`$OPENMT2_ROOT/test-results/e07-3c-<mode>-<YYYYMMDDTHHMMSSZ>-<pid>`);
`--run-dir DIR` (or `TESTROOM_RUN_DIR`) selects an explicit one. Two consecutive
default launches never share a run dir; with an explicit run dir a pre-existing
`captures/<name>.tga` is still refused by the client (exit 3).

Manual desktop checklist (GL, GLES, VK windows):

- Legacy interactive scene: real window opens in the native Wayland or
  XWayland session (no forced `SDL_VIDEODRIVER`), HUD legend and live state line
  visible; `W A S D` move/strafe, `Shift` run, left-button drag orbit (hover
  never orbits, release stops the drag), `Q`/`E` rotate, `R`/`F` pitch, `+`/`-`
  zoom, `Esc` quits; focus loss (Alt-Tab) clears held keys and the drag with no
  stuck movement on refocus; clean close (`Esc`/window close) leaves no
  `openmt2` process; capture screenshots and a short video per backend.
- Native live scene: run the pinned tuple with EXPLICIT laptop-local paths
  (the launcher default `builds/e07-<backend>/openmt2` predates the native
  clock binding):

  ```bash
  ./run_testroom.sh --native --backend gl \
    --build <laptop pinned GL binary> --runtime <laptop devkit runtime> \
    --stdlib <laptop lib_real>
  # same for --backend vk / --backend gles with the matching binary
  ```

  The launcher's `vk` branch selects the software Vulkan driver
  (`VK_LOADER_DRIVERS_SELECT=lvp_icd*`, validation layer) and its `gles`
  branch forces llvmpipe (`LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe`);
  only `gl` uses the host GL driver. Record the actual driver/GPU behind each
  observation (software vs hardware) and state it in the desktop gate note.
  Checks: W/A/S/D and the alias arrows move; press W and Up together and
  release one: movement continues, release the other: it stops (no aliasing
  drop); drag while holding a direction orbits the camera without re-aiming
  the running move (defined limitation; release and re-press to take the new
  heading); hold through an orbit keeps the original heading until re-press;
  simultaneous press and drag; focus out/in releases movement and drag; Esc
  and the title-bar close both quit; window close/exit leaves no `openmt2`
  process, the log prints `NATIVE teardown created=1 deleted=1 has_after=0`
  (the teardown guard starts at `CreateInstance`, so a partial bootstrap is
  covered too) and every DIK is released. Shift, ground picking and prop
  collision are deferred out of the native switch (the engine DIK route
  consumes only the four arrows). Screenshot + log per backend.
  The launcher unsets inherited `OPENMT2_TESTROOM_FIXED_STEP/MUTATE/BREAK`,
  `OPENMT2_TESTROOM_RENDER_FAULT`, the `OPENMT2_TESTROOM_SEQUENCE/TICKS/SHOT/
  FAIL_AFTER_CREATE/MAP` controls and the deprecated `OPENMT2_E07_*` aliases
  before exec, so a legacy interactive/replay run never receives native
  controls.

Driving the manual run unattended on a Wayland session (KDE/KWin), four traps
that all look like client defects and are not:

- Never position the pointer with `ydotool mousemove --absolute`: ydotool 1.0.4
  fakes absolute moves with a relative delta after a tracked-position reset and
  lands at (0,0) or desyncs (upstream ydotool issue #326). With the pointer at
  the top-left corner the click opens the Plasma application launcher instead of
  the game window: SDL reports no mouse focus, `SDL_GetMouseState()` stays
  (0,0), no `SDL_MOUSEBUTTONDOWN` reaches the client, and the launcher takes
  keyboard focus so the following `Esc` closes the launcher, not the scene.
- Position the pointer in closed loop against KWin's `workspace.cursorPos` (KWin
  scripting over D-Bus: `org.kde.kwin.Scripting.loadScript` + `start`) and walk
  it with relative `ydotool mousemove -x dx -y dy` steps capped at ~260 px. The
  ydotoold device is accelerated by KWin (measured 1.3x-2.0x) and a single large
  relative jump clamps to the screen edge.
- Close the window through the compositor with the KWin scripting call
  `window.closeWindow()`. It sends `xdg_toplevel.close`, the client sees
  `SDL_WINDOWEVENT_CLOSE` and exits rc 0. `window.close()` sends nothing on the
  wire for Wayland windows.
- Never inject input through XTEST/XWayland under KWin Wayland: it raises the
  `kwin_eis_prompter` permission dialog, which blocks new window mapping.

Requirements: a display session for the manual mode, the devkit runtime
libraries, the embedded CPython 2.7 stdlib and a client built from the E07
tuple. Offline limits: the scene reads only the pack and the committed sequence
and opens no socket; the launcher verifies `ci/pack.SHA256SUMS` first; the
headless image must already exist locally (no build, no pull) and the runtime
and stdlib must be provisioned on the host. When any pack file changes,
regenerate `ci/pack.SHA256SUMS` in the same commit:

```bash
(cd pack && find . -type f | sed 's#^\./##' | LC_ALL=C sort | xargs sha256sum) > ci/pack.SHA256SUMS
```

Generator (committed, deterministic, `--check` verifies the assets):

```bash
python3 tools/make_actor_gr2.py            # writes e07_actor{, _idle, _move}.gr2
python3 tools/make_actor_gr2.py --check    # byte-for-byte comparison
```

The synthetic outdoor map fixtures (`pack/testroom/map`, `map_open`,
`pack/testroom/textureset/`) are generated and checked by
`tools/make_map_tile.py` (`--check`). The native map witnesses are not in
the default 13-scenario selection; run them explicitly with
`--scenarios "c3_native_move c3_native_map c3_native_map_open"`.

The P3-2a fixture assets (`fx_red.tga`, `fx_cyan.tga`, `fx_cutout.tga`,
`fx_blend.tga`, `fx_multi.gr2`, `fx_cutout.gr2`, `fx_cutout.msm`, `fx_lit.gr2`,
`fx_unlit.gr2`) are generated and checked by:

```bash
python3 tools/make_fixture_textures.py [--check]
python3 tools/make_multimaterial_gr2.py [--check]
python3 tools/make_cutout_actor.py [--check]
python3 tools/make_lighting_gr2.py [--check]
```

Their four opt-in scenarios (`fx_multimaterial`, `fx_alpha_test`,
`fx_alpha_blend`, `fx_lighting`) are not in the default 13-scenario selection;
run them explicitly (`python3 testroom_driver.py run fx_multimaterial ...`). The
goldens were promoted through the same stage/promote flow (accept stages
`<run_dir>/golden-candidates`; `promote --approved <manifest sha256>` publishes
them, manifest sha recorded in the P3-2a report).

Fixture determinism note (R3): the client day/night lighting reads the wall
clock unless `OPENMT2_TIME` freezes the hour, and the client latches that
variable at startup before the pack script runs. Lighting-dependent fixtures
are therefore pinned by the driver (`FIXTURE_LIGHTING_HOUR = "3.16"`,
`LIGHTING_DEPENDENT_SCENARIOS = ("fx_terrain",)` in `testroom_driver.py`,
passed as `OPENMT2_TIME` on the child env; stripped from all other children).
The 03:09 pass that produced the goldens ran at hour 3.16 because of the wall
clock; with the pin `fx_terrain` gives sim 100.0 at any time of day (the
day/night table is flat 0.0-4.5, no golden change). Measured 2026-12-31 at
wall clock 14:44: `fx_terrain` unpinned fails (sim 74.659), pinned passes
100.0; `fx_multimaterial`, `fx_alpha_test`, `fx_alpha_blend`, `fx_lighting`,
`fx_font` and `text` already pass unpinned and are not pinned.

The four automated scenarios run in the normal CI selection (13 scenarios per
backend; driver inside the pinned headless image with a private Xvfb). The
wrapper defaults are still the E06 ones (`SCENARIOS` of
`ci/testroom_ci.sh`, `builds/client-{dotnet-scripting,vk,gles}` and
`test-results/testroom-golden` with the nine E06 PNGs), and the canonical E06
binaries have no `grpThing.GetPosition/GetRotation`, so the 13-scenario
selection **requires** the overrides below: `TESTROOM_BUILD` (an E07 build),
`TESTROOM_RUN_DIR` and `TESTROOM_GOLDEN_DIR=<harness>/goldens` (all 21 goldens;
the default selection uses 13 of them).
Without `TESTROOM_GOLDEN_DIR` the run aborts in preflight with
`no golden for 'c3_move'`; without `TESTROOM_BUILD` the c3 scenarios fail the
`actor_transform_getter` assertion.

Pinned one-shot recipe for the three native scenarios on the S3d worktree
(explicit overrides: the wrapper otherwise reads the default checkout, the
external `test-results/testroom-golden` directory and the legacy build). The
backend is the POSITIONAL label of the wrapper, with the backend-specific
staged binary. Since S3d a run that includes any `c3_native_*` scenario is
refused (exit 2) unless `--frozen-clip-negative` is passed: the real
frozen-clip negative is a required promotion step, recorded in the gate
output (`frozen_required=1`):

```bash
ROOT="${OPENMT2_ROOT:-$HOME/openmt2}"
HARNESS="$ROOT/worktrees/r10-s3d"
for label in gl vk gles; do
  TESTROOM_HARNESS="$HARNESS" \
  TESTROOM_BUILD="$ROOT/work/phase3-p31/openmt2-s3d-$label" \
  TESTROOM_GOLDEN_DIR="$HARNESS/goldens" \
  TESTROOM_RUN_DIR="$ROOT/test-results/<run>-$label" \
    bash "$HARNESS/ci/testroom_ci_headless.sh" "$label" --run-only \
      --frozen-clip-negative \
      --scenarios "c3_native_move c3_native_map c3_native_map_open"
done
# or directly: python3 "$HARNESS/testroom_driver.py" frozen-clip-negative c3_native_move
```

Pack manifest modes: `pack/testroom/manifest` (`version = 1`) carries the
committed sequence list on its `sequences = ...` line. That is the current
mode: the driver refuses a scenario whose sequence is not listed or whose
sha256 does not match `ci/pack.SHA256SUMS`. Older manifests from before the
replay sequences (no `sequences` line, or a subset) are refused by the replay
driver; add the sequence name to the manifest and the checksum entry in the
same commit as the JSON. The single-scenario E06 mode (`OPENMT2_TESTROOM_MODE`
unset) does not read the sequences line. Native trace schema is
`testroom-native-trace-4` (schema 3 plus per-tick render ownership: `renders` on
every row with exactly 1 in fixed-step, `counts.renders_unowned` 0). A fresh
native run/accept REQUIRES schema 4; schema-1/2/3 traces are refused for
fresh execution and are read only through the explicit archive path
`python3 testroom_driver.py archive-check <native-scenario> <trace.json> [...]`
(the archived schema-1/2/3 traces predate the ownership field and cannot be
fresh-validated). The runtime gate enforces: per-tick render ownership
(`render_ownership_per_tick`, omitted or duplicate renders fail, capture
ticks included), `counts.renders == updates == ticks == plan`, captures
requested == completed == planned (unique capture ticks, one capture per
render), the exact 17/16 ms engine clock from tick zero, `clip_time` equal to
it, mandatory motion/clip/pose checks, type-strict key edges (true is not 1)
and a present `goto_dispatch` field on every row. There is no hold or
compensation frame in the fixed-step path: the native control frames are
scoped to the native child process (`OPENMT2_TESTROOM_FIXED_STEP=1`, plus
`OPENMT2_TESTROOM_MUTATE=1` only for the frozen-clip negative, and the
selftest-only `OPENMT2_TESTROOM_RENDER_FAULT` /
`OPENMT2_TESTROOM_FAIL_AFTER_CREATE` injections); the driver strips every control
from the parent environment before spawning any legacy E06/E07 child, and
`run_testroom.sh` unsets them. The client parses both flags explicitly
(only `1`/`true`/`yes`/`on`, case-insensitive, ASCII whitespace trimmed -
including VT and FF as in Python `str.strip()` - are ON;
unset/empty/whitespace/`0`/`false`/unknown are OFF) and latches them at
startup.

Native getter contract (N-06): `chr.GetBonePosition(vid, model, bone)` is
registered only in testroom mode. Arguments are validated before narrowing
to `int`: a float, None, string, bool or missing argument raises `TypeError`
with no pending exception; an integer outside the C int range (2**31, 2**32,
-2**32) returns `None` and never aliases model 0. A pre-deform pose is the
engine's initialized `(0, 0, 0)`, not `None`; `None` is returned for an
absent actor, out-of-range model index, missing model instance, unknown bone
or null bone matrix. The engine's world-pose skeleton assertion is
unreachable with the initialized fixture, so no witness is required.

Frozen-clip negative (required promotion step, real client): the positive
`c3_native_move` trace is compared against the run with
`OPENMT2_TESTROOM_MUTATE=1`. Expected failed check IDs (scene and driver):
`clip_time_advances`, `pose_advances`, `locomotion_with_clip`,
`scene_assertions`; actor/camera/engine clock/key edges/motion identity are
identical to the positive run (actor state preserved) and the frozen run is
red (exit 3, golden not matched). Selected with `--frozen-clip-negative` on
`ci/testroom_ci.sh` / `ci/testroom_ci_headless.sh` (mandatory with native scenarios) or
directly with `testroom_driver.py frozen-clip-negative c3_native_move`.

Accept scope (N-07): `accept` is legacy-only, fixture-only or native-only;
duplicate scenario names in one invocation are refused (exit 2); a native
accept requires the wall pair `c3_native_map` + `c3_native_map_open`
(single-map accept refused, exit 2). Native `accept` is STAGE-ONLY: the
validated candidates and a `manifest.json` (sha256/size of each staged PNG,
unique scenario keys, full pair) are written under
`<run_dir>/golden-candidates/` and the golden directory is not touched. The
P3-2a fixture accept is STAGE-ONLY with the same manifest/promotion contract
and no wall pair (`schema e06-fixture-golden-stage-1`). Promotion is explicit
from the reviewed manifest: `python3 testroom_driver.py promote <manifest.json>
--approved <manifest sha256>`. It refuses a digest mismatch, duplicate keys,
a missing pair, staged bytes that changed since staging and non-PNG/wrong
size candidates (all verified by re-reading and decoding the STAGED bytes),
then publishes under `golden_dir/.promote.lock` (concurrent promotion
refused): journal `.promote-journal.json` (fsync + rename) -> backups and
temp copies (fsync) -> per-file `os.replace` -> durable
`promotion-manifest.json` -> then backup/journal/lock cleanup. A crash
before the durable manifest is rolled back from the backups; a crash after
it is completed; a rollback that cannot restore the previous goldens
returns `rollback_failed`, keeps the journal and lists the unresolved
entries (never claims a restore). Recovery is tested on hand-built
interrupted states in `selftest`. Update `goldens/SHA256SUMS` in the same
commit as a promoted golden.

```bash
# all 13 scenarios (9 E06 + 4 c3) on each backend: 39/39.
# On the build host the E07 harness is the worktree, e.g.
#   HARNESS="$ROOT/worktrees/e07-testroom"; on a fresh clone leave it unset.
ROOT="${OPENMT2_ROOT:-$HOME/openmt2}"
HARNESS="${HARNESS:-$ROOT/projects/e06-testroom}"
ART="${ART:-$ROOT/test-results/e07-artifacts}"
FAIL=0
for label in gl vk gles; do
  OPENMT2_ROOT="$ROOT" TESTROOM_HARNESS="$HARNESS" \
    TESTROOM_BUILD="$ROOT/builds/e07-$label/openmt2" \
    TESTROOM_RUN_DIR="$ROOT/test-results/e07-$label" \
    TESTROOM_GOLDEN_DIR="$HARNESS/goldens" \
    bash "$HARNESS/ci/testroom_ci_headless.sh" "$label" \
      --artifacts "$ART/$label" || FAIL=1
done
[ "$FAIL" = 0 ] && echo "39/39 OK" || { echo "FAILED: see $ART/*/driver.log"; false; }
# expected: 13/13 per backend (39/39), each log ends with
# "testroom_ci: OK label=<label>"; the bundle carries state/<scenario>.json
# (the D6 trace) next to frames/ and logs/
```

The same 13 names also run through the plain `ci/testroom_ci.sh` from a real display
session, with the same three overrides (`TESTROOM_BUILD`, `TESTROOM_RUN_DIR`,
`TESTROOM_GOLDEN_DIR`).

The 3C suite alone and its negative controls (driver wrapper:
`<gl|vk|gles> <harness> <run_dir> [args]`; the `<evidence>` scripts are the
ones recorded with the gate evidence, not part of this repository):

```bash
bash <evidence>/scripts/e07b2_c3_xvfb.sh gl "$HARNESS" "$RUN" \
  run c3_move c3_camera c3_anim c3_interactive
# negative controls (dropped movement event, suppressed actor draw, frozen
# pose, accept refusals, missing/stale trace)
bash <evidence>/scripts/e07b2_c3_xvfb.sh gl "$HARNESS" "$RUN2" selftest-c3
# S3d native selftests (schema-2/3 refused fresh, omitted/duplicate render
# ownership tamper, bool key edges, missing null goto_dispatch, engine clock
# schedule, render-ownership gate, duplicate capture ticks, stage manifest /
# approval / promote journal rollback and rollback-failure, env scoping,
# teardown failure injection, render-fault real-client probe, native probe)
# run inside `selftest`; the frozen-clip regression is `testroom_driver.py
# frozen-clip-negative c3_native_move` (see the native section above).
```

Determinism (`r2`, design D6): run each backend twice and compare the canonical
trace (`state/<scenario>.json`) and frame bytes per backend; the traces are
byte-identical across runs and backends, and the frames are byte-identical
pass1/pass2 per backend. Cross-backend frames are compared with tolerance
(`TOLERANCE=2` per channel, `MIN_SIMILARITY=99.5 %`, `SAMPLE_TOLERANCE=1`),
never byte equality; the observed cross-backend similarity is 100.000 % with 0
pixels over tolerance (0/1 LSB channel deltas).

Each c3 run writes `state/<scenario>.json` (the D6 trace) next to
`captures/<scenario>_*.tga`; the driver converts the captures to PNG, validates
the trace schema/hash/schedule, replays the committed sequence through its own
kinematic model, evaluates the named checkpoints and the image checks, and
writes `<run_dir>/result.json`. `--artifacts DIR` copies `state/` into the
bundle next to `frames/` and `logs/`, so the traces are covered by the bundle
`SHA256SUMS` and can be re-validated without the build host.

