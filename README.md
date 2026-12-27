# E06 — serverless client testroom

Synthetic scenario pack and driver for the OpenMT2 client. The real client
boots into this pack with no server, database, auth or network and renders
deliberate scenes; the driver runs one client process per scenario, compares
the captured frame against a golden and checks scenario-specific assertions.

Repository: `Okazakee/openmt2-testroom` — harness, synthetic fixtures, goldens,
CI scripts and reproduction instructions for the E06 review. The client and
engine changes are on the `feat/*` / `fix/*` branches of the Okazakee forks;
tested revisions, base commits and the reproduction procedure are in
`REPRODUCE.md`.

## Layout

| Path | What |
|---|---|
| `pack/Index.dev`, `pack/testroom/manifest`, `pack/testroom/testroom.py` | the testroom pack: entry script with the scenarios (`OPENMT2_TESTROOM_SCENARIO`) |
| `pack/testroom/tile.tga` | synthetic 64x64 checker texture |
| `pack/testroom/model.gr2`, `pack/testroom/anim_quad.gr2` | synthetic GR2 assets: static quad, animated quad (2-bone skeleton, position track) |
| `tools/make_synthetic_gr2.py`, `tools/make_animated_gr2.py` | their generators (`--check` verifies the committed asset) |
| `e06_testroom.py` | the driver: `run` / `accept` / `selftest` |
| `run_testroom.sh` | thin wrapper: `run_testroom.sh run [scenario…]` |
| `goldens/<scenario>.png`, `goldens/SHA256SUMS` | the nine original accepted golden frames (1024x768 RGB), captured from the synthetic scenes |
| `ci/` | session and headless CI scripts plus the derived devkit Dockerfile |
| `REPRODUCE.md` | tested revisions, build and run procedure on a fresh machine |

## Requirements

- Client built from the worktrees (`builds/client-dotnet-scripting/openmt2`) with
  `OPENMT2_TESTROOM` support (client branch `feat/e06-testroom`).
- Run dir `~/openmt2/test-results/e06-run/` with `lib` (full CPython 2.7
  stdlib), `runtime` (devkit shared libs), `openmt2`, `pack` and `frames/`.
- Goldens in `~/openmt2/test-results/e06-golden/<scenario>.png`.

## Usage

```bash
python3 e06_testroom.py run [scenario ...]      # run + compare against goldens
python3 e06_testroom.py accept [scenario ...]   # write goldens (assertions must pass first)
python3 e06_testroom.py selftest                # negative controls
```

Environment knobs:

| Variable | Effect |
|---|---|
| `E06_RUN_DIR`, `E06_GOLDEN_DIR`, `E06_BUILD`, `E06_STDLIB`, `E06_TIMEOUT` | driver overrides (per-backend run dirs/goldens, build path, stdlib, timeout) |
| `OPENMT2_TESTROOM_MUTATE=1` | scenario skips one bar / the text draw / the model / the motion control / the input dispatch: visual and state regression control |
| `OPENMT2_TESTROOM_BREAK=1` | scenario raises inside `OnRender`: callback diagnostics control |

## Scenarios

`clear` (background only) · `ui_2d` (wndMgr panel + bars) · `ui_3d` (3D quad +
wireframe box in the UI pass) · `camera` (same scene through `SetEyeCamera`) ·
`texture` (64x64 checker through `grpImage`) · `text` (`grpText` line) ·
`model` (synthetic GR2 thing through `grpThing`) · `animation` (animated GR2
drawn at local time 0.0 and 1.0 in one frame; the two copies are asserted via
their disjoint lobes) · `input` (scripted key/mouse events dispatched through
`wndMgr.Run*` into a probe window's Python handlers; the recorded handler
state is asserted before the marker bar is drawn).

Each scenario declares its expected frame content in `EXPECTATIONS` of the
driver: colour-count bounds, exact pixels at known positions and regions that
must not stay background. Exact pixel samples accept at most
`SAMPLE_TOLERANCE = 1` per channel (an LSB of blend rounding between the GL
reference and VK/GLES glyph edges is accepted; a blank/absent draw is far
outside it). The golden-similarity tolerance (`TOLERANCE = 2`, min similarity
99.5%), colour-count bounds and region checks are not relaxed. `accept` refuses
to write a golden while those assertions fail — a golden is never taken from an
unvalidated frame.

## Rules

- Renderer code is not touched to make a scenario pass: a blank or wrong frame
  is investigated (script arity, winding under `D3DCULL_CW`, colour state)
  before anything else.
- Every fix stays revertible; commits are authored with the project identity
  `Okazakee <17621558+Okazakee@users.noreply.github.com>` (local config).
- The harness is published in this repository; client and engine changes stay on the Okazakee fork branches, and nothing is pushed to the OpenMT2 repositories.

## Headless CI (E06 M4, owner option B)

No display session is needed: the client runs under Xvfb inside a locally built
derived devkit image (`ci/devkit-headless.Dockerfile`, tag
`openmt2-devkit-headless:local`, never pushed). The client is not modified: SDL
picks its normal x11 video driver because the wrapper sets `DISPLAY` and unsets
`WAYLAND_DISPLAY`.

```bash
bash projects/e06-testroom/ci/e06_ci_headless.sh gl      # builds the image if missing
bash projects/e06-testroom/ci/e06_ci_headless.sh vk --artifacts ~/openmt2/out-vk
bash projects/e06-testroom/ci/e06_ci_headless.sh gles
```

Per backend label the wrapper maps to the canonical build and its own run dir
`test-results/e06-m4-<label>-headless`, and sets the backend env (`vk`:
`VK_LOADER_DRIVERS_SELECT=lvp_icd*` lavapipe + `VK_LAYER_KHRONOS_validation`;
`gles`: `LIBGL_ALWAYS_SOFTWARE=1` `GALLIUM_DRIVER=llvmpipe`), then runs
`ci/e06_ci.sh --label <label>` (selftest + the nine scenarios) inside the
container. The container runs as the host uid:gid with the workspace mounted
**read-only** at the neutral container root `/workspace/openmt2` (independent of
the host user and of `OPENMT2_ROOT`; no root-owned leftovers) and `--network
none`; the isolation boundary is that empty network namespace under Docker's
**default** seccomp profile (`seccomp=unconfined` is not used). The container
root filesystem is read-only (`--read-only`); the only writable paths are the
run dir, the artifact staging dir (when `--artifacts` is given) and the private
`/tmp` tmpfs. `HOME`, `XDG_CACHE_HOME` and config writes go to the tmpfs and
`PYTHONDONTWRITEBYTECODE=1` keeps the pack free of `.pyc`. Builds, pack,
harness, runtime, stdlib and goldens stay read-only through every alias;
`ci/ro_probe.py` proves EROFS on each of them and write access to the leaves
before any test runs. Host paths are canonicalized (symlinks resolved), mapped
by one function (`map_path`) for argv, env and mounts, and broad roots (`/`,
`/home`, `/tmp`, `$HOME`, `$ROOT`), paths overlapping a read-only tree and
overlapping run/artifact aliases are refused with exit 2. `OPENMT2_ROOT`
selects the workspace (runtime/libs/defaults); `E06_HARNESS` selects the
harness used for invocation **and** as the pack source. Headless mode passes
`--no-unshare` to `e06_ci.sh` and proves the boundary with
`ci/isolation_probe.py` before any test runs: the container must have only
`lo`, DNS/UDP/TCP to the outside must fail, no TCP listener (or port below
1024) may exist and the X socket must be on the private container tmpfs. The
probe summary is recorded in `env.txt` (`isolation ... verdict=PASS`); a
failing probe aborts the run with exit 2. Host runs of `e06_ci.sh` outside the
container still use `unshare -rn`. The wrapper stops its own Xvfb (`:99`,
`-nolisten tcp -ac`, container-only: the `-ac` invocation is never used for a
host display) and removes its own container. Default stdlib inside the
container is `/usr/local/lib/python2.7` (verified against
`CheckPythonLibraryFilenames`); override with `E06_STDLIB`.

`ci/e06_ci.sh` runs all nine scenarios as default; it is usable directly in a
real session when `DISPLAY` or `WAYLAND_DISPLAY` is set. Exit codes: 0 all
green, 1 test failed, 2 preflight/config error.

Artifact export (`--artifacts DIR`): the container writes into a fresh
per-invocation staging directory (`DIR/.e07-staging-<run_id>`); after the run
`ci/verify_export.sh` checks that the bundle's `env.txt` carries this
invocation's `run_id` and that the FULL `SHA256SUMS` (result.json included)
validates, then the files are published into `DIR`. A failed verification
exits 2 and keeps the staging directory for inspection; a test failure keeps
exit 1 when the bundle verified. Pre-existing files in `DIR` are never
consulted, so a lost export cannot turn green. A relative `--artifacts` path
is resolved against the caller's directory on the host and refused if it lands
inside a protected read-only tree (e.g. the harness checkout).

| File | What |
|---|---|
| `ci/devkit-headless.Dockerfile` | derived devkit image: xvfb, fontconfig, fonts-noto-core, fonts-liberation, python3-pil, libvulkan1, mesa-vulkan-drivers, vulkan-validationlayers, vulkan-tools |
| `ci/e06_ci_headless.sh` | headless wrapper: host -> docker container -> Xvfb -> `ci/e06_ci.sh` |
| `ci/e06_ci.sh` | CI entry point (selftest + scenario suite + optional artifacts) |
| `ci/e06_artifacts.py` | artifact/contact-sheet collector used by `e06_ci.sh --artifacts` |
| `ci/isolation_probe.py` | in-container boundary proof (only `lo`, DNS/UDP/TCP blocked, no listener, private X socket) |
| `ci/ro_probe.py` | EROFS proof for workspace/harness/pack/goldens/build/runtime/stdlib/rootfs and write proof for the rw leaves |
| `ci/verify_export.sh` | verifies a staged artifact bundle (run_id + full SHA256SUMS) before publication |

`fonts-noto-core` matters: the client's font lookup falls back to the default
sans font through fontconfig, and the goldens were accepted on a host where
that is Noto Sans (the base image only had DejaVu and `text` failed on it).

Caller/CTest overrides `E06_BUILD`, `E06_RUN_DIR`, `E06_GOLDEN_DIR`,
`E06_STDLIB`, `E06_RUNTIME`, `E06_TIMEOUT`, `E06_HARNESS` are forwarded into
the container with their paths mapped: paths under `OPENMT2_ROOT` become paths
under `/workspace/openmt2`; paths outside are bind-mounted at the same path
(read-only for build/goldens/stdlib/harness/runtime, read-write for the run
dir and the artifact staging dir), so CTest's `E06_TESTROOM_*` settings work
identically headless:

```cmake
-DE06_TESTROOM_HARNESS=/home/okazakee/openmt2/projects/e06-testroom
-DE06_TESTROOM_HEADLESS=ON
# (client branch feat/e06-testroom: cmake var E06_TESTROOM_HARNESS, tests
#  e06_testroom_selftest + e06_testroom_run, SKIP_RETURN_CODE 77; on the host
#  it calls <harness>/ci/e06_ci.sh, with HEADLESS=ON it calls
#  <harness>/ci/e06_ci_headless.sh <label> --selftest-only|--run-only, ...)
ctest --test-dir <build> -R '^e06_testroom' --output-on-failure
```

## Provenance and licensing

- All files in this repository are original work produced for the E06 testroom.
- `pack/testroom/tile.tga`, `pack/testroom/model.gr2` and `pack/testroom/anim_quad.gr2` are synthetic assets generated by `tools/make_synthetic_gr2.py` and `tools/make_animated_gr2.py` (`--check` verifies the committed bytes). No proprietary game assets, game data, client packs or third-party content are included.
- `goldens/*.png` are the accepted frames rendered by the OpenMT2 client from those synthetic scenes (1024x768 RGB) by `e06_testroom.py accept`; `goldens/SHA256SUMS` lists them.
- The upstream OpenMT2 repositories (and the fork branches) declare no license file; this repository carries no separate license file either.
