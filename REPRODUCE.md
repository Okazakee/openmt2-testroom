# Reproducing the offline testroom suite (E06 + E07 3C)

This repository is the harness side of the permanent offline testroom: the
synthetic scenario pack, the golden-image driver, the negative-control
selftests (`selftest`, `selftest-c3`), the headless CI scripts, the interactive
3C launcher (`run_testroom_3c.sh`, `--native`, `--replay`, `--ticks`) and the
sixteen golden PNGs (nine E06 + four E07 3C + three native opt-in). The
consolidated default suite is 13 scenarios (9 E06 + 4 E07 3C) per backend =
39 runs across GL/VK/GLES, driven by the automated driver and the headless CI
path; the three native scenarios (`c3_native_move`, `c3_native_map`,
`c3_native_map_open`) are opt-in and run only when named explicitly. The
client and engine changes it exercises are published as branches on the
Okazakee forks of the OpenMT2 repositories (no pull requests opened, upstream
untouched).

Everything here plus the revisions below and two container images built from
public sources (`ghcr.io/open-mt2/devkit:latest`, and the headless image built
from `ci/devkit-headless.Dockerfile`) is enough to reproduce the tests on a
fresh machine. The suite was executed end-to-end this way on 2026-12-27.

## Tested revisions

### Current revisions — Phase 3 / R10 S3c (2026-12-30)

The revision tested by this testroom is the S3c tuple (native opt-in; the
default selection stays the legacy 13 non-native scenarios):

| Repo | Branch | Head |
|---|---|---|
| testroom (this repo) | `p3/r10-native-evidence-gate` | `ce1e866eca19f4815f34b0672ba2a85a19c3c35f` |
| client | `p3/testroom-native-hardening` | `73f19c2e79ff1eae5e64f57adef206533b00a73f` |
| neoeter | `integration/native-clients-20261229` | `87331ad7b1bd690239c63c690394ca3e48f174c1` |
| neoeter-python | `integration/native-clients-20261229` | `df059d7152174a46f425c6b6bd82f1d01471fe7c` |
| neoeter-dotnet | `integration/native-clients-20261229` | `a552e94f9770b72cc88782763a035ebd006094bc` |

Client binaries built with the devkit image from the client head worktree,
stored under `work/phase3-p31/` (canonical `builds/` untouched): sha256
GL `98bb1e02dda17890e08e79a45eb73daf5d5aacab412172b009c4a842e4b88a6e`, VK `d907393fffe0b548a6d8f1c3bc93c60017fa7f9e7e3b0137423325188a92d2f2`, GLES `bd41c15b66040bcce50a623c2966b15924f882b78578a0ce07c640039b31eae6`.
On this tuple: native 3 scenarios GL+VK+GLES 3/3 each with goldens matched and
byte-identical traces; legacy default 13/13 on GL; selftest (including the new
tamper cases and the native probe) rc=0; frozen-clip negative red with the
expected check IDs; `test_python_client_api` normal + testroom PASS.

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
$ROOT/test-results/e06-golden      # the 16 PNGs from goldens/ (nine E06 + four E07 3C + three native opt-in)
$ROOT/builds/{client-dotnet-scripting,client-vk,client-gles,devkit-dist/runtime}
```

```bash
ROOT="$HOME/openmt2"
mkdir -p "$ROOT"/{src,projects,test-results/e06-golden,builds/devkit-dist/runtime}
git clone https://github.com/Okazakee/openmt2-testroom.git "$ROOT/projects/e06-testroom"
cp "$ROOT"/projects/e06-testroom/goldens/*.png "$ROOT/test-results/e06-golden/"
(cd "$ROOT/test-results/e06-golden" && sha256sum -c "$ROOT/projects/e06-testroom/goldens/SHA256SUMS")  # 16/16 OK
```

The pack ships two byte-identical index files, `pack/Index` and
`pack/Index.dev` (`testroom<TAB>FOLDER`). The client `Packs::Mount()` opens
`pack/Index.dev` when present in non-`_DISTRIBUTE` builds (file-first) and
`pack/Index` only in `_DISTRIBUTE` release/devkit builds, which otherwise fail
with `SYSERR: Pack index not found: pack/Index`. `ci/pack.SHA256SUMS` covers
both files and the wrapper and the 3C launcher verify it before launch.

The driver's default run dir is a unique directory per invocation,
`$ROOT/test-results/e06-run-<YYYYMMDDTHHMMSSZ>-<pid>/` (created on demand; the
embedded stdlib stays at the stable `$ROOT/test-results/e06-run/lib_real`).
`E06_RUN_DIR` overrides it unchanged, so two concurrent or consecutive default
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
# or another tag: export E06_HEADLESS_IMAGE=my-headless:local

for label in gl vk gles; do
  OPENMT2_ROOT="$ROOT" bash ci/e06_ci_headless.sh "$label"
done
```

With the E07 tuple the default selection is 13 scenarios and the defaults above
are the E06 ones: those three commands then need the `E06_BUILD`,
`E06_RUN_DIR` and `E06_GOLDEN_DIR` overrides shown in §8, otherwise the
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

`ci/e06_ci_headless.sh` runs `docker run --rm --user $(id -u):$(id -g)
--network none --read-only --tmpfs /tmp -v "$ROOT:/workspace/openmt2:ro"`
plus explicit read-write bind mounts for the run dir and the artifact staging
dir only, under Docker's default seccomp profile. The workspace is mounted at
the neutral container root `/workspace/openmt2` (independent of the host user);
one `map_path` translates argv, env and mounts. It canonicalizes the host paths
and refuses broad roots, paths overlapping a read-only tree (builds, pack,
harness, runtime, stdlib, goldens) and overlapping run/artifact aliases with
exit 2. `OPENMT2_ROOT` selects the workspace (runtime/defaults) and
`E06_HARNESS` the harness used for invocation and as the pack source. It
starts `Xvfb :99 -screen 0 1024x768x24 -nolisten tcp -ac` (container tmpfs
only), sets `DISPLAY=:99`, unsets `WAYLAND_DISPLAY`, runs
`ci/isolation_probe.py` (the boundary proof: only `lo`, DNS/UDP/TCP to the
outside fail, no listener, X socket on the private tmpfs) and `ci/ro_probe.py`
(EROFS on workspace, harness, pack, goldens, build, runtime, stdlib, `/etc`,
`/usr/lib`; writable run dir, HOME, `/tmp`, artifacts), then runs
`ci/e06_ci.sh --no-unshare` (selftest + 13 scenarios: 9 E06 + 4 E07 3C, 39 runs
across the three backends; no `unshare -rn`
inside the container, no `seccomp=unconfined`). `HOME`, `XDG_CACHE_HOME` and
config writes live in the tmpfs and `PYTHONDONTWRITEBYTECODE=1` is set. The
client C++ is unchanged: SDL initialises normally against the X server.
Artifacts (`--artifacts DIR`) are written into a fresh per-invocation staging
directory and verified by `ci/verify_export.sh` (run id in `env.txt` + full
`SHA256SUMS` including `result.json`) before publication; a failed
verification exits 2, a verified bundle keeps the test exit status (1 on
failure). Expected end of each log: `e06_ci: OK label=<label>`.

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
  `ci/devkit-headless.Dockerfile`; `e06_ci_headless.sh gl|vk|gles` on a fresh
  workspace → `e06_ci: OK` ×3, selftest rc=0, 9/9 `ok=True` each, similarities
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
`goldens/c3_interactive.png` are promoted (new files only; `goldens/` = 9 + 4,
`sha256sum -c` 13/13 OK) from the canonical GL candidates (`contact`, `orbit`,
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
  OPENMT2_E07_SEQUENCE=e07_smoke.json
```

Manual run on a real session (the only interactive path; needs the owner at the
laptop and is the only open closure item):

```bash
./run_testroom_3c.sh                       # GL, interactive, HUD legend
./run_testroom_3c.sh --backend vk          # VK
./run_testroom_3c.sh --backend gles        # GLES
./run_testroom_3c.sh --replay e07_smoke.json
```

By default each launch stages a unique run directory per invocation
(`$OPENMT2_ROOT/test-results/e07-3c-<mode>-<YYYYMMDDTHHMMSSZ>-<pid>`);
`--run-dir DIR` (or `E07_RUN_DIR`) selects an explicit one. Two consecutive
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
- Native live scene (`./run_testroom_3c.sh --native`): W/A/S/D and the alias
  arrows move; press W and Up together and release one: movement continues,
  release the other: it stops (no aliasing drop); drag while holding a
  direction orbits the camera without re-aiming the running move (defined
  limitation; release and re-press to take the new heading); hold through an
  orbit keeps the original heading until re-press; focus out/in releases
  movement and drag; Esc quits; window close/exit leaves no `openmt2` process
  and the actor/DIK teardown runs in the `finally`. Shift, ground picking and
  prop collision are deferred out of the native switch (the engine DIK route
  consumes only the four arrows). Screenshot + log per backend.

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

The four automated scenarios run in the normal CI selection (13 scenarios per
backend; driver inside the pinned headless image with a private Xvfb). The
wrapper defaults are still the E06 ones (`SCENARIOS` of
`ci/e06_ci.sh`, `builds/client-{dotnet-scripting,vk,gles}` and
`test-results/e06-golden` with the nine E06 PNGs), and the canonical E06
binaries have no `grpThing.GetPosition/GetRotation`, so the 13-scenario
selection **requires** the overrides below: `E06_BUILD` (an E07 build),
`E06_RUN_DIR` and `E06_GOLDEN_DIR=<harness>/goldens` (all 16 goldens;
the default selection uses 13 of them).
Without `E06_GOLDEN_DIR` the run aborts in preflight with
`no golden for 'c3_move'`; without `E06_BUILD` the c3 scenarios fail the
`actor_transform_getter` assertion.

Pinned one-shot recipe for the three native scenarios on the S3c worktree
(explicit overrides: the wrapper otherwise reads the default checkout, the
external `test-results/e06-golden` directory and the legacy build). The
backend is the POSITIONAL label of the wrapper, with the backend-specific
staged binary:

```bash
ROOT="${OPENMT2_ROOT:-$HOME/openmt2}"
HARNESS="$ROOT/worktrees/r10-s3c"
for label in gl vk gles; do
  E06_HARNESS="$HARNESS" \
  E06_BUILD="$ROOT/work/phase3-p31/openmt2-s3c-$label" \
  E06_GOLDEN_DIR="$HARNESS/goldens" \
  E06_RUN_DIR="$ROOT/test-results/<run>-$label" \
    bash "$HARNESS/ci/e06_ci_headless.sh" "$label" --run-only \
      --scenarios "c3_native_move c3_native_map c3_native_map_open"
done
# required frozen-clip negative regression (real client, native child only):
E06_HARNESS="$HARNESS" \
E06_BUILD="$ROOT/work/phase3-p31/openmt2-s3c-gl" \
E06_GOLDEN_DIR="$HARNESS/goldens" \
E06_RUN_DIR="$ROOT/test-results/<run>-neg" \
  bash "$HARNESS/ci/e06_ci_headless.sh" gl --run-only --frozen-clip-negative \
    --scenarios "c3_native_move"
# or directly: python3 "$HARNESS/e06_testroom.py" frozen-clip-negative c3_native_move
```

Pack manifest modes: `pack/testroom/manifest` (`version = 1`) carries the
committed sequence list on its `sequences = ...` line. That is the current
mode: the driver refuses a scenario whose sequence is not listed or whose
sha256 does not match `ci/pack.SHA256SUMS`. Older manifests from before the
replay sequences (no `sequences` line, or a subset) are refused by the replay
driver; add the sequence name to the manifest and the checksum entry in the
same commit as the JSON. The single-scenario E06 mode (`OPENMT2_E07_MODE`
unset) does not read the sequences line. Native trace schema is
`e07-native-trace-3` (one row per update, `key_edges`, `goto_dispatch`, plus
`motion`/`clip_time`/`pose` from the testroom-gated `chr` readback). A fresh
native run/accept REQUIRES schema 3; schema-1/schema-2 traces are refused for
fresh execution and are read only through the explicit archive path
`python3 e06_testroom.py archive-check <native-scenario> <trace.json> [...]`.
The runtime gate enforces `renders == updates == ticks == plan`, captures
requested == completed == planned (unique capture ticks, one capture per
render), the exact 17/16 ms engine clock from tick zero, `clip_time` equal to
it, mandatory motion/clip/pose checks, type-strict key edges (true is not 1)
and a present `goto_dispatch` field on every row. Native runs set
`OPENMT2_TESTROOM_FIXED_STEP=1` and (only for the frozen-clip negative)
`OPENMT2_TESTROOM_MUTATE=1` explicitly on the native child process; the
caller environment is never forwarded and legacy E06/E07 runs never inherit
them. The client parses both flags explicitly (only `1`/`true`/`yes`/`on`,
case-insensitive, trimmed, are ON; unset/empty/whitespace/`0`/`false`/unknown
are OFF) and latches them at startup.

Frozen-clip negative (required regression, real client): the positive
`c3_native_move` trace is compared against the run with
`OPENMT2_TESTROOM_MUTATE=1`. Expected failed check IDs (scene and driver):
`clip_time_advances`, `pose_advances`, `locomotion_with_clip`,
`scene_assertions`; actor/camera/engine clock/key edges/motion identity are
identical to the positive run (actor state preserved) and the frozen run is
red (exit 3, golden not matched). Selected with `--frozen-clip-negative` on
`ci/e06_ci.sh` / `ci/e06_ci_headless.sh` or directly with
`e06_testroom.py frozen-clip-negative c3_native_move`.

Accept scope (N-07): `accept` is legacy-only or native-only; a native accept
requires the wall pair `c3_native_map` + `c3_native_map_open` (single-map
accept refused, exit 2). Candidates are staged under
`<run_dir>/golden-candidates/` with a per-scenario manifest; review
`sha256sum <run_dir>/golden-candidates/*.png` and the candidate diff before
promoting. Promotion validates the whole set (PNG readable 1024x768, sha256
matches the manifest), copies to temp names, renames atomically, restores the
previous goldens on failure, writes `<run_dir>/golden-promotion-manifest.json`
and exits nonzero with no partial state on any missing candidate or failed
copy/rename. Update `goldens/SHA256SUMS` in the same commit.

```bash
# all 13 scenarios (9 E06 + 4 c3) on each backend: 39/39.
# On the build host the E07 harness is the worktree, e.g.
#   HARNESS="$ROOT/worktrees/e07-testroom"; on a fresh clone leave it unset.
ROOT="${OPENMT2_ROOT:-$HOME/openmt2}"
HARNESS="${HARNESS:-$ROOT/projects/e06-testroom}"
ART="${ART:-$ROOT/test-results/e07-artifacts}"
FAIL=0
for label in gl vk gles; do
  OPENMT2_ROOT="$ROOT" E06_HARNESS="$HARNESS" \
    E06_BUILD="$ROOT/builds/e07-$label/openmt2" \
    E06_RUN_DIR="$ROOT/test-results/e07-$label" \
    E06_GOLDEN_DIR="$HARNESS/goldens" \
    bash "$HARNESS/ci/e06_ci_headless.sh" "$label" \
      --artifacts "$ART/$label" || FAIL=1
done
[ "$FAIL" = 0 ] && echo "39/39 OK" || { echo "FAILED: see $ART/*/driver.log"; false; }
# expected: 13/13 per backend (39/39), each log ends with
# "e06_ci: OK label=<label>"; the bundle carries state/<scenario>.json
# (the D6 trace) next to frames/ and logs/
```

The same 13 names also run through the plain `ci/e06_ci.sh` from a real display
session, with the same three overrides (`E06_BUILD`, `E06_RUN_DIR`,
`E06_GOLDEN_DIR`).

The 3C suite alone and its negative controls (driver wrapper:
`<gl|vk|gles> <harness> <run_dir> [args]`; the `<evidence>` scripts are the
ones recorded with the gate evidence, not part of this repository):

```bash
bash <evidence>/scripts/e07b2_c3_xvfb.sh gl "$HARNESS" "$RUN" \
  run c3_move c3_camera c3_anim c3_interactive
# negative controls (dropped movement event, suppressed actor draw, frozen
# pose, accept refusals, missing/stale trace)
bash <evidence>/scripts/e07b2_c3_xvfb.sh gl "$HARNESS" "$RUN2" selftest-c3
# S3c native selftests (schema-2 downgrade refused fresh, bool key edges,
# missing null goto_dispatch, engine clock schedule, counts gate, duplicate
# capture ticks, promotion pair/rollback, env parse, native probe) run inside
# `selftest`; the frozen-clip regression is `e06_testroom.py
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

