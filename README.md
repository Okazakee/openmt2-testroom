# OpenMT2 permanent offline testroom — E06 + E07 3C

Synthetic scenario pack and driver for the OpenMT2 client. The real client
boots into this pack with no server, database, auth or network and renders
deliberate scenes; the driver runs one client process per scenario, compares
the captured frame against a golden and checks scenario-specific assertions.

The consolidated testroom is one harness for 13 scenarios: the 9 E06 scenarios
plus the 4 E07 3C scenarios (`c3_move`, `c3_camera`, `c3_anim`,
`c3_interactive`), 13 per backend = 39 runs across GL/VK/GLES. The same
repository carries the automated driver (`testroom_driver.py`
`run`/`accept`/`selftest`/`selftest-c3`), the headless CI path
(`ci/testroom_ci_headless.sh` -> `ci/testroom_ci.sh`) and the interactive 3C launcher
(`run_testroom.sh`, `--replay`, `--ticks`). Identifiers renamed in P3-6 are
mapped in "Identifiers (old -> new)" below.

Repository: `Okazakee/openmt2-testroom` — harness, synthetic fixtures, goldens,
CI scripts and reproduction instructions. The client and engine changes are on
the `feat/*` / `fix/*` branches of the Okazakee forks; tested revisions, base
commits and the reproduction procedure are in `REPRODUCE.md`.

## Layout

| Path | What |
|---|---|
| `pack/Index`, `pack/Index.dev` | pack index, two byte-identical copies of `testroom<TAB>FOLDER` (see "Pack index files") |
| `pack/testroom/manifest`, `pack/testroom/testroom.py` | the testroom pack: entry script with the scenarios (`OPENMT2_TESTROOM_SCENARIO`) |
| `pack/testroom/tile.tga` | synthetic 64x64 checker texture |
| `pack/testroom/fx_red.tga`, `fx_cyan.tga`, `fx_cutout.tga`, `fx_blend.tga` | P3-2a fixture textures (generated 64x64 32-bit TGA: two solid colours for the multi-material mesh, a binary-alpha cutout mask with identical RGB inside/outside, and a half-transparent alpha 128 blend) |
| `pack/testroom/fx_multi.gr2` | P3-2a multi-material mesh: one GR2 mesh with two material bindings and two triangle groups (`fxMatRed` -> `fx_red.tga`, `fxMatCyan` -> `fx_cyan.tga`) |
| `pack/testroom/fx_cutout.gr2`, `fx_cutout.msm` | P3-2a alpha-test actor: 2-bone actor-compatible cutout quad, material `BlendCutout` with two maps so the engine classifies it `TYPE_BLEND_PNT` and draws it through the actor opacity pass (real alpha-test state) |
| `pack/testroom/fx_lit.gr2`, `fx_unlit.gr2` | P3-2a lighting fixture: the same `tile.tga` quad at x = -210 / +210 for the lit vs unlit comparison |
| `pack/testroom/model.gr2`, `pack/testroom/anim_quad.gr2` | synthetic GR2 assets: static quad, animated quad (2-bone skeleton, position track) |
| `pack/testroom/actor.gr2`, `actor_idle.gr2`, `actor_move.gr2` | E07 3C actor: base model + two single-clip animations (keys 0 idle, 1 move), 2-bone skeleton, upright quad |
| `pack/testroom/sequences/testroom_smoke.json` | E07 replay hook smoke sequence |
| `pack/testroom/sequences/c3_{move,camera,anim,interactive}.json` | the four automated 3C scenarios (Stage B; read-only pack mount, listed in the manifest) |
| `pack/testroom/sequences/c3_native_map.json`, `c3_native_map_open.json` | R10 step 2 native map witnesses: same input schedule, wall on (`map`) and wall off (`map_open`) |
| `pack/testroom/map`, `pack/testroom/map_open` | generated one-tile outdoor maps (tile `000000`: `height.raw`, `attr.atr`, `tile.raw`, `water.wtr`, `shadowmap.raw`, `AreaProperty.txt`, `AreaData.txt`, `AreaAmbienceData.txt`, `environment.msenv`, `regen.txt`; plus `MapProperty.txt`, `Setting.txt`); `map_open` has the `ATTRIBUTE_BLOCK` strip removed |
| `pack/testroom/textureset/testroom_texset.txt`, `pack/testroom/map_PROVENANCE.txt` | texture set referenced by `Setting.txt` (reuses `tile.tga`) and the fixture provenance note |
| `tools/make_synthetic_gr2.py`, `tools/make_animated_gr2.py`, `tools/make_actor_gr2.py`, `tools/make_map_tile.py`, `tools/make_fixture_textures.py`, `tools/make_multimaterial_gr2.py`, `tools/make_cutout_actor.py`, `tools/make_lighting_gr2.py` | their generators (`--check` verifies the committed assets) |
| `pack/testroom/fixtures_PROVENANCE.txt` | P3-2a fixture provenance note (original generated content, per-fixture purpose and generator) |
| `testroom_driver.py` | the driver: `run` / `accept` / `selftest`, plus the four `c3_*` scenarios and `selftest-c3`; since Stage B2 the default `run` list is the 9 E06 + 4 c3 scenarios |
| `run_testroom.sh` | E07 3C scene launcher: legacy interactive mode on the desktop (default), `--native` for the native 3C live scene, or `--replay <sequence>` |
| `goldens/<scenario>.png`, `goldens/SHA256SUMS` | the 22 accepted golden frames: the 9 E06 frames, the 4 E07 3C goldens (`c3_move`, `c3_camera`, `c3_anim`, `c3_interactive`), the 3 native opt-in goldens (`c3_native_move`, `c3_native_map`, `c3_native_map_open`), the 4 P3-2a fixture goldens (`fx_multimaterial`, `fx_alpha_test`, `fx_alpha_blend`, `fx_lighting`) and the two P3-2b fixture goldens (`fx_terrain`, `fx_font`; 1024x768 RGB), captured from the synthetic scenes. The default run selection is still the 13 non-native scenarios; the three native goldens and the six fixture goldens are compared only when those scenarios are named explicitly |
| `ci/` | session and headless CI scripts plus the derived devkit Dockerfile |
| `REPRODUCE.md` | tested revisions, build and run procedure on a fresh machine |

## Identifiers (old -> new)

P3-6 and R2 renamed the internal project identifiers to descriptive names. Old
names have no file aliases (every caller in this repository was updated); the
compatibility rules that do exist are listed at the end.

| Old | New | Scope |
|---|---|---|
| `e06_testroom.py` | `testroom_driver.py` | driver: entry point, messages, usage |
| `ci/e06_ci.sh` | `ci/testroom_ci.sh` | CI entry point |
| `ci/e06_ci_headless.sh` | `ci/testroom_ci_headless.sh` | headless wrapper |
| `ci/e06_artifacts.py` | `ci/testroom_artifacts.py` | artifact/contact-sheet helper |
| `ci/e07_sdl_probe.c` | `ci/testroom_sdl_probe.c` | SDL window probe compiled by `ci/runtime_probe.sh` |
| `run_testroom_3c.sh` | `run_testroom.sh` | 3C scene launcher, same options (the old 3-line `run_testroom.sh` driver shim is gone: call `python3 testroom_driver.py run ...` directly) |
| `pack/testroom/e07_actor.gr2`, `e07_actor_idle.gr2`, `e07_actor_move.gr2` | `actor.gr2`, `actor_idle.gr2`, `actor_move.gr2` | pack actor assets, `actor.msm` / `actor_*.msa` references, `tools/make_actor_gr2.py` |
| `pack/testroom/sequences/e07_smoke.json` | `pack/testroom/sequences/testroom_smoke.json` | replay smoke sequence (manifest, `ci/pack.SHA256SUMS`, captures `testroom_smoke_{move,orbit}.tga`) |
| `e07-native-trace-4` | `testroom-native-trace-4` | native trace schema written by the scene and required by a fresh `run`/`accept` |
| `e07-3c-replay-1`, `e07-native-replay-1`, `e07-3c-trace-1` | `testroom-3c-replay-1`, `testroom-native-replay-1`, `testroom-3c-trace-1` | replay sequence and 3C trace schemas: committed sequences and fresh traces use the new names, the old strings stay readable on input |
| `OPENMT2_E07_MODE` | `OPENMT2_TESTROOM_MODE` | scene entry mode; the old name is a deprecated alias (one-line warning) |
| `OPENMT2_E07_SEQUENCE`, `OPENMT2_E07_MUTATE`, `OPENMT2_E07_BREAK`, `OPENMT2_E07_TICKS`, `OPENMT2_E07_SHOT`, `OPENMT2_E07_FAIL_AFTER_CREATE`, `OPENMT2_E07_MAP` | `OPENMT2_TESTROOM_SEQUENCE`, `OPENMT2_TESTROOM_MUTATE`, `OPENMT2_TESTROOM_BREAK`, `OPENMT2_TESTROOM_TICKS`, `OPENMT2_TESTROOM_SHOT`, `OPENMT2_TESTROOM_FAIL_AFTER_CREATE`, `OPENMT2_TESTROOM_MAP` | 3C scene controls; the old `OPENMT2_E07_*` names are deprecated aliases (one-line warning). `OPENMT2_TESTROOM_MUTATE` / `OPENMT2_TESTROOM_BREAK` are shared with the legacy E06 negative controls: legacy mode reads them as boolean flags (`1`/`true`), the 3C scene reads `MUTATE=draw/pose` |
| `E06_RUN_DIR`, `E06_GOLDEN_DIR`, `E06_BUILD`, `E06_STDLIB`, `E06_TIMEOUT`, `E06_HARNESS`, `E06_RUNTIME`, `E06_LABEL`, `E06_RUN_ID`, `E06_HEADLESS_IMAGE`, `E06_HEADLESS_INNER`, `E06_XVFB_DISPLAY`, `E06_XVFB_SCREEN` | same names with `TESTROOM_` | driver and CI knobs; the old `E06_*` names are accepted as fallbacks |
| `E07_RUNTIME`, `E07_STDLIB`, `E07_RUN_DIR` | `TESTROOM_RUNTIME`, `TESTROOM_STDLIB`, `TESTROOM_RUN_DIR` | launcher knobs; the old names are accepted as fallbacks |
| default paths `test-results/e06-ci-<label>`, `test-results/testroom-golden`, `test-results/testroom-run/lib_real` | `test-results/testroom-ci-<label>`, `test-results/testroom-golden`, `test-results/testroom-run/lib_real` | driver, CI and launcher defaults (the VM keeps its own explicit overrides) |
| scene helpers `e07_*`, constants `E07_*` | `testroom_*`, `TESTROOM_*` | `pack/testroom/testroom.py` internals (`tools/check_clip_wrap.py` follows) |

Kept on purpose (not renamed):

- the E06/E07 historical record in `REPRODUCE.md`, the `E06` / `E07 3C`
  scenario family labels and the `c3_*` scenario and witness names (3C is the
  genre term; `c3_*` is descriptive);
- the deprecated aliases: `OPENMT2_E07_MODE` and the `OPENMT2_E07_*` scene
  controls, the `E06_*` / `E07_*` driver, CI and launcher knobs, the client
  `E06_TESTROOM_*` CMake cache variables and the client CTest/helper old names
  (`e06_testroom_*`, `cmake/e06_testroom_ctest.sh`; renamed to `testroom_*`);
- path conventions outside this repository: the harness directory
  `projects/e06-testroom`, `test-results/e06-m4-*-headless`,
  `builds/e07-<backend>` and the launcher default
  `test-results/e07-3c-<mode>-<timestamp>-<pid>`.

Compatibility:

- old trace schema names `e07-native-trace-1..4` are readable (read-only)
  through `python3 testroom_driver.py archive-check <scenario> <trace.json>`;
  a fresh run/accept requires `testroom-native-trace-4`;
- the historical replay/trace schema strings `e07-3c-replay-1`,
  `e07-native-replay-1`, `e07-3c-trace-1` are accepted when the scene loader
  or the driver reads an existing sequence or trace (no per-read warning); new
  files always write `testroom-3c-replay-1`, `testroom-native-replay-1`,
  `testroom-3c-trace-1`;
- old scene control names `OPENMT2_E07_*` (including `OPENMT2_E07_MODE`) are
  deprecated aliases: the new `OPENMT2_TESTROOM_*` name wins, the old one
  prints a one-line stderr warning and is stripped from child environments;
- old knob names (`E06_*`, `E07_RUNTIME/STDLIB/RUN_DIR`) are accepted with
  the new names preferred;
- the `goldens/` bytes, the scenario names and the default 13-scenario list
  did not change with the rename.

## Pack index files

The pack ships two index files, `pack/Index` and `pack/Index.dev`, both
byte-identical (`testroom<TAB>FOLDER`). The client `Packs::Mount()` selects the
index by build flavour: a non-`_DISTRIBUTE` build opens `pack/Index.dev` when
present (file-first), while a `_DISTRIBUTE` build (the released client and the
devkit client) opens `pack/Index` only and fails with
`SYSERR: Pack index not found: pack/Index` when it is missing. Shipping both
names lets either flavour mount the same pack; `ci/pack.SHA256SUMS` covers both
and the CI and launcher preflight verify every entry.

## Requirements

- Client built from the worktrees (`builds/client-dotnet-scripting/openmt2`) with
  `OPENMT2_TESTROOM` support (client branch `feat/e06-testroom`, E07 gating
  tuple `feat/e07-gating`). Both build flavours mount the pack: non-`_DISTRIBUTE`
  builds use `Index.dev`, `_DISTRIBUTE` release/devkit builds use `Index`.
- Run dir: by default a unique per-invocation directory
  `~/openmt2/test-results/testroom-run-<YYYYMMDDTHHMMSSZ>-<pid>/` (created on
  demand) with `lib` (full CPython 2.7 stdlib, default
  `~/openmt2/test-results/testroom-run/lib_real`), `runtime` (devkit shared libs),
  `openmt2`, `pack`, `frames/` and the `captures/` directory the client writes
  the captured TGA into. `TESTROOM_RUN_DIR` overrides the default unchanged; the
  3C launcher defaults to `test-results/e07-3c-<mode>-<YYYYMMDDTHHMMSSZ>-<pid>`
  and keeps `--run-dir` / `TESTROOM_RUN_DIR` overrides unchanged, so two concurrent
  or consecutive default invocations never share a run directory.
- Goldens in `~/openmt2/test-results/testroom-golden/<scenario>.png`.

## Usage

```bash
python3 testroom_driver.py run [scenario ...]      # run + compare (default: all 13 scenarios)
python3 testroom_driver.py accept [scenario ...]   # legacy: write goldens; native: STAGE only (see "Accept scope")
python3 testroom_driver.py promote <manifest.json> --approved <sha256>  # native: publish a reviewed stage manifest
python3 testroom_driver.py selftest                # E06 negative controls
python3 testroom_driver.py selftest-c3             # E07 3C negative controls
```

The default `run` list is the 9 E06 scenarios followed by the 4 E07 3C
scenarios (`c3_move`, `c3_camera`, `c3_anim`, `c3_interactive`), 13 scenarios
per backend = 39 runs across GL/VK/GLES. Opt-in scenarios are never in the
default list: the three native 3C witnesses (`c3_native_move`, `c3_native_map`,
`c3_native_map_open`) and the six fixture scenarios (`fx_multimaterial`,
`fx_alpha_test`, `fx_alpha_blend`, `fx_lighting`, `fx_terrain`, `fx_font`) run only when named
explicitly (`python3 testroom_driver.py run fx_multimaterial ...`). `accept` is
never invoked by the CI scripts. Legacy `accept` writes a golden only after
every assertion passes; native and P3-2a fixture `accept` are stage-only
(candidates + verified manifest under `<run_dir>/golden-candidates`) and
`promote --approved` is the only writer of those goldens (see "Accept scope").

P3-2a fixtures (each has a deterministic generator under `tools/`, a
provenance note in `pack/testroom/fixtures_PROVENANCE.txt`, a checksum in
`ci/pack.SHA256SUMS`, one opt-in scenario with exact pixel assertions and a
golden per backend):

| Fixture | Scenario | Assertions | Engine path |
|---|---|---|---|
| multi-material mesh `fx_multi.gr2` | `fx_multimaterial` | red-material sample `(112,22,22)` and cyan-material sample `(26,117,143)` both visible | one GR2 mesh, two material bindings / two triangle groups (`CGrannyMesh::LoadMaterials`, `LoadTriGroupNodeList`), `grpThing` lit pass |
| alpha-test cutout `fx_cutout.gr2` + `.msm` + `fx_cutout.tga` | `fx_alpha_test` | inside-shape pixel `(91,29,29)` opaque, outside-shape pixels = background `(25,25,38)` | actor opacity pass with real `ALPHATESTENABLE TRUE`, `ALPHAREF 0`, `D3DCMP_GREATER` (`CActorInstanceRender::BeginOpacityRender`); binary alpha 0/255 avoids the `alpha_ref_equal` boundary |
| alpha-blend TGA `fx_blend.tga` | `fx_alpha_blend` | background `(64,128,192)` and blended `(152,154,126)` (alpha 128 mix) | interface pass `ALPHABLENDENABLE TRUE`, `SRCALPHA`/`INVSRCALPHA` (`grpImage.Render`) |
| lighting pair `fx_lit.gr2`, `fx_unlit.gr2` | `fx_lighting` | lit quad `(91,18,18)`/`(16,24,79)` vs unlit exact texture `(200,40,40)`/`(40,60,200)` | `SetGameRenderState` + `SetOmniLight` vs `SetInterfaceRenderState` (`LIGHTING FALSE`) |
| terrain map `pack/testroom/fx_terrain/` + `fx_terrain_ground.tga`/`fx_terrain_rock.tga` | `fx_terrain` | ground pixel `(52,118,73)` and rock pixel `(129,95,58)` (two splat textures, distinct), both halves non-background, in-frame splat assertion (>=1 patch, >=2 splats, textures 1 and 2) | `app.RenderGame` -> `CMapOutdoorRender::RenderTerrain` -> `__RenderTerrain_RenderHardwareTransformPatch` -> `__HardwareTransformPatch_RenderPatchSplat` (per-patch splat pass, `pack/testroom/map` style map with `ViewRadius 64`) |
| bundled font `pack/testroom/fonts/DejaVuSans.ttf` (2.37, Bitstream Vera / Arev license, `fonts/DejaVuSans-LICENSE.txt`) | `fx_font` (and the re-promoted `text` golden) | 12 px glyph pixel `(255,230,77)` and 24 px glyph pixel `(217,242,255)`, both text bands non-background | `grpText.SetFontName` -> `CGraphicText` `.fnt` resource -> `CFontRasterizer` -> `FontLocator_FindFontFile`; the scenario points `$OPENMT2_FONT` at the bundled ttf and uses the slash-free face name `OpenMT2BundledDejaVu` (no fontconfig, no FHS lookup). The old `text` golden was rendered with the image NotoSans (`Arial` via fontconfig) and was re-promoted with the bundled font |

Fixture determinism (R3, wall-clock lighting): the client derives the
day/night hour from the wall clock (`DayNight_GetHour` in
`src/map/Lighting.cpp`) unless `OPENMT2_TIME` freezes it, and `CMapManager`'s
constructor latches that variable at startup, before the pack script runs, so
a scenario cannot freeze the hour from `testroom.py` (an `os.environ` write
there is too late). The driver therefore pins it on the child environment for
the lighting-dependent fixtures: `FIXTURE_LIGHTING_HOUR = "3.16"` and
`LIGHTING_DEPENDENT_SCENARIOS = ("fx_terrain",)` in `testroom_driver.py`, set
in `run_scenario`. `3.16` is the hour printed by the 03:09 run that produced
`goldens/fx_terrain.png`; the day/night key table is flat from 0.0 to 4.5, so
the existing golden stays valid (no golden change) and `fx_terrain` renders
sim 100.0 at any hour (verified at wall clock 14:44 against candidate hours
3.15, 3.150, 3.152, 3.155, 3.158, 3.16, 3.162, 3.165). At the same 14:44 wall
clock the other five fixture scenarios (`fx_multimaterial`, `fx_alpha_test`,
`fx_alpha_blend`, `fx_lighting`, `fx_font`) and `text` already passed sim
100.0 unpinned, so they are not pinned. `OPENMT2_TIME` is in
`CHILD_ENV_CONTROLS`: a shell-exported value is stripped from every child and
only `fx_terrain` receives the pinned hour.

Water, particles and shadows (P3-2b gaps, exact file:line in the report):
water is reachable (`background.RenderWater`, called from `RenderGame`) but
`CMapOutdoorRender::LoadWaterTexture` hardcodes 30 assets under
`ymir work/special/water/NN.dds` and `RenderWater` picks the frame from the
wall clock (`ELTimer_GetMSec()/70 % 30`) plus a `random_range` wave offset, so
no stable golden exists without a client hook; the effect module
(`effect.RegisterEffect/CreateEffect/Update/Render`) is bound and driven by
`RenderGame`, but `CreateEffect` needs a selected character instance and an
`.mse` particle script (`emitterproperty`/`particleproperty`) that the pack
does not carry; the static shadow pass is gated on a tile shadow texture
(`MapOutdoorRenderHTP.cpp`: `m_bDrawShadow && pTerrain->GetShadowTexture()`),
which `fx_terrain` now provides as a neutral white 256x256 DXT1 `shadowmap.dds`
(loaded: `CTerrain::LoadShadowTexture` succeeds), but a probe scenario with
`background.SetShadowLevel(SHADOW_ALL)` and the `fx_cutout` actor rendered no
character-shadow pixels yet.

Environment knobs: the descriptive `TESTROOM_*` names are current; the
historical `E06_*` names (and the launcher's `E07_RUNTIME` / `E07_STDLIB` /
`E07_RUN_DIR`) are accepted as deprecated fallbacks with a one-line warning
(full list in "Identifiers (old -> new)").

| Variable | Effect |
|---|---|
| `TESTROOM_RUN_DIR`, `TESTROOM_GOLDEN_DIR`, `TESTROOM_BUILD`, `TESTROOM_STDLIB`, `TESTROOM_TIMEOUT` | driver overrides (per-backend run dirs/goldens, build path, stdlib, timeout) |
| `TESTROOM_HARNESS`, `TESTROOM_RUNTIME` | harness checkout (pack source) and devkit runtime library directory |
| `OPENMT2_TESTROOM_MUTATE=1` | legacy E06 scenario skips one bar / the text draw / the model / the motion control / the input dispatch: visual and state regression control |
| `OPENMT2_TESTROOM_BREAK=1` | legacy E06 scenario raises inside `OnRender`: callback diagnostics control |
| `OPENMT2_TESTROOM_SEQUENCE`, `OPENMT2_TESTROOM_MUTATE=draw/pose`, `OPENMT2_TESTROOM_BREAK=1`, `OPENMT2_TESTROOM_TICKS`, `OPENMT2_TESTROOM_SHOT`, `OPENMT2_TESTROOM_FAIL_AFTER_CREATE`, `OPENMT2_TESTROOM_MAP` | 3C scene controls (the old `OPENMT2_E07_*` names are deprecated aliases); see "Modes and knobs" |
| `OPENMT2_TESTROOM_RUN_DIR`, `OPENMT2_TESTROOM_SHOT` (set by the driver per scenario) | the validated run directory and the RELATIVE capture name handed to the client; the client writes `<run_dir>/captures/<name>` |

`TESTROOM_TIMEOUT` is the per-scenario wall-clock cap in seconds (default 120). The slowest
scenario is `c3_move` on the software backends (~7 s GL, ~26 s GLES, ~35-40 s Vulkan
on the 4-core VM); a 40 s cap sat on the boundary under load.

## Testroom gating (E07 D2/D3)

The driver sets `OPENMT2_TESTROOM=1` for the client process. The client reads
that variable once at native startup and freezes the value. Parsing is explicit
(N-08): ON only for `1`, `true`, `yes`, `on` (case-insensitive, surrounding
whitespace trimmed); OFF for unset, empty, whitespace-only, `0`, `false`, `no`,
`off` and any unrecognised value. The trim set is the full ASCII whitespace
set Python's `str.strip()` uses (space, tab, LF, CR, VT `0x0b`, FF `0x0c`), so
pack and client parse the same strings. The same latch covers the two native flags
`OPENMT2_TESTROOM_FIXED_STEP` and `OPENMT2_TESTROOM_MUTATE`, so a post-start
environment change has no effect (covered by `test_python_client_api`). The
same frozen value drives the non-interactive loading screen, the
callback-failure exit code and the script bindings. In **normal** mode the
gated entry points do not exist: `app.Screenshot`
and `wndMgr.RunKeyDown/RunKeyUp/RunMouseMove/RunMouseLeftButtonDown/Up/RunFocusLost`
(seven names) are absent from the module tables and a pack calling them gets an
`AttributeError`.
Legacy `grp.SaveScreenShot*` APIs are normal client APIs and are unchanged.

Capture contract (`app.Screenshot(name)`): `name` is a **relative `.tga`
basename** only (no path separators, no `..`, not `.`, non-empty stem). The
driver never passes an absolute path; it hands the client
`OPENMT2_TESTROOM_RUN_DIR` (the validated run dir: absolute, existing, a real
directory, not `/` or `$HOME`) and the relative `OPENMT2_TESTROOM_SHOT`. The
client refuses absolute names, `..`, separators, wrong extensions, a
missing/relative/symlinked run dir, a symlinked `captures/` directory and any
symlink or existing file at the target name, and writes the capture with
`O_NOFOLLOW` + create-exclusive at the deferred open in
`<run_dir>/captures/<name>` (a partial file is removed). This confines the E06
capture hook, not all script I/O. Testroom mode is not an authentication
boundary: never launch untrusted packs with it.

## Scenarios

The 9 E06 scenarios below; the 4 E07 3C scenarios (`c3_move`, `c3_camera`,
`c3_anim`, `c3_interactive`) are documented under "E07 3C scene (interactive /
replay)". The driver default run list is all 13.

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
99.5%), colour-count bounds and region checks are not relaxed. Legacy `accept`
writes a golden only after every gate passed — process exit 0, no timeout, no
script errors, no script callback failures, the pixel assertions and a
captured frame; otherwise it refuses (`golden: "refused: ..."`) and leaves the
existing golden bytes untouched (the native and P3-2a fixture paths only stage
and never write a golden, see "Accept scope"). `selftest` exercises that
refusal three ways (valid
PNG + callback failure, failed assertions, timeout; golden hash compared
before/after) on a scratch golden directory under the run dir.

`EXPECTATIONS` is validated strictly before anything runs (`validate_expectations`,
also covered by `selftest`): only `min_colors`, `max_colors`, `samples` and
`regions` are allowed, every scenario in `SCENARIOS` + `FIXTURE_SCENARIOS`
needs an entry, no entry
may name an unknown scenario, and samples/regions must be integers inside the
pinned 1024x768 frame. An unknown or malformed declaration, or an unknown
scenario name on the command line, fails with exit 2 and a clear message
instead of being silently ignored.

## E07 3C scene (interactive / replay)

Golden inventory (current): `goldens/` holds 22 PNGs (`goldens/SHA256SUMS`,
`sha256sum -c` 22/22 OK) = 13 default (9 E06 + the 4 E07 3C goldens
`c3_move`, `c3_camera`, `c3_anim`, `c3_interactive`) + 9 opt-in (the 3 native
witness goldens `c3_native_move`, `c3_native_map`, `c3_native_map_open` and the
6 fixture goldens `fx_multimaterial`, `fx_alpha_test`, `fx_alpha_blend`,
`fx_lighting`, `fx_terrain`, `fx_font`). The default selection is unchanged:
13 non-native scenarios per backend = 39 runs across GL/VK/GLES; the 9 opt-in
scenarios run only when named explicitly. The launcher default stays the
legacy interactive scene (`--native` selects the native live scene); the
manual desktop evidence listed under "Host requirements and offline limits" is
the only closure item that cannot be automated headless.

The same pack entry `pack/testroom/testroom.py` also carries the E07 3C
(Character, Control, Camera) scene. Nothing of the E06 scenarios changes: with
`OPENMT2_TESTROOM_MODE` unset the file behaves exactly as before (the E06 scenario
named by `OPENMT2_TESTROOM_SCENARIO`, 1024x786 request, `Screenshot(); Process();
Exit()`).

### Modes and knobs

All scene controls are named `OPENMT2_TESTROOM_*`; their historical
`OPENMT2_E07_*` names (including `OPENMT2_E07_MODE`) are accepted as deprecated
aliases: the new name wins, the old one prints one-line stderr warning.

| Variable | Effect |
|---|---|
| `OPENMT2_TESTROOM_MODE=interactive` | manual scene: real window, real input, real elapsed time clamped per tick, 2D HUD legend, Esc quits |
| `OPENMT2_TESTROOM_MODE=replay` | the same scene driven by a committed sequence: fixed 1/30 s tick, no wall clock, no HUD, captures per the sequence schedule |
| `OPENMT2_TESTROOM_SEQUENCE=<name>.json` | replay: the sequence file under `RUN_DIR/pack/testroom/sequences` (no `__file__` inference, no writable fallback, fail closed) |
| `OPENMT2_TESTROOM_TICKS=<N>` | interactive smoke only: bound the loop to N ticks (unbounded when unset) |
| `OPENMT2_TESTROOM_SHOT=<name>.tga` | interactive smoke only: capture on the last bounded tick |

Launch (manual, real session):

```bash
./run_testroom.sh                       # gl, interactive
./run_testroom.sh --backend vk          # or gles
./run_testroom.sh --replay testroom_smoke.json   # replay on the desktop
./run_testroom.sh --ticks 30 --shot smoke.tga   # bounded interactive smoke
```

By default each launch stages a unique run directory per invocation
(`$OPENMT2_ROOT/test-results/e07-3c-<mode>-<YYYYMMDDTHHMMSSZ>-<pid>`);
`--run-dir DIR` (or `TESTROOM_RUN_DIR`) selects an explicit one. The capture hook
still refuses to overwrite an existing `captures/<name>.tga` (exit 3).

### Controls (interactive)

| Input | Action |
|---|---|
| `W` `A` `S` `D` | move / strafe relative to the camera yaw; the actor turns to the movement direction (shortest angle, 540 deg/s) |
| `Shift` | run (260 u/s) instead of walk (120 u/s) |
| left button + drag | orbit: pointer x rotates, pointer y pitches; the drag is captured on the button down and anchored there, hover never orbits |
| `Q` / `E` | rotate the camera (-/+ 90 deg/s) |
| `R` / `F` | pitch (-/+ 60 deg/s), clamped to [-10, 70] |
| `+` / `-` | zoom in / out (distance 300..1500) |
| `Esc` | quit |

### How the scene is wired

- **Input seam (D1):** window callbacks only. `OnKeyDown`/`OnKeyUp` maintain the
  held-key set; `OnMouseLeftButtonDown` captures the drag and anchors it at the
  current pointer, `OnMouseLeftButtonUp` and `OnFocusLost` release it (focus
  loss also clears the held keys). The pointer is polled once per tick with
  `wndMgr.GetMousePosition()`; there is no `OnMouseMove` script callback. Replay
  dispatches the sequence with `wndMgr.RunKeyDown/Up`, `RunMouseMove`,
  `RunMouseLeftButtonDown/Up` and `RunFocusLost` only; no Python handler is
  called directly.
- **Camera (D5):** written only with `app.SetCenterPosition(x, y, z)` and
  `app.SetCamera(distance, pitch, rotation, height)` and read back with
  `app.GetCamera()`, `grp.GetCameraPosition()`, `grp.GetTargetPosition()`.
  `grp.SetEyeCamera` is never called. The 3D pass re-installs the engine camera
  view matrix through the `PushState`/`PopState` pair, so the frame shows
  exactly the camera the client holds; `app.SetCenterPosition` lands one frame
  later (`Process` applies it), `app.SetCamera` immediately. Every tick checks
  the readback (target, look height, eye) against the submission and fails
  closed on a mismatch.
- **Actor:** one `grpThing` handle, two single-clip GR2 files registered on
  motion keys 0/1, clip switched only at a strictly increasing local time, zero
  blend, fixed tick, wrap with a clip re-arm; `SetLocalTime` then
  `Update` (update + deform) then `Render`. `SetPosition`/`SetRotation` commit
  the world matrix (binding change in neoeter-python).
- **Collision (script-side):** a box footprint (half extent 34) against
  `ARENA_LIMIT` and the two solid props (`pillar_a`, `block_b`), bounded
  substeps of at most 4 units and an axis-separated edge-slide policy; the
  attempted and applied displacement plus the contact faces are logged per tick.
- **Scene data:** `ARENA_LIMIT` and the `TESTROOM_PROPS` table (id, kind, box,
  height, colour) are the single source for the rendered props and for the
  collision boxes; the four walls are derived from `ARENA_LIMIT`.
- **Rendering (D5):** 1024x768, opaque background drawn by the scene, depth
  cleared between the 2D background and the 3D pass, 2D HUD legend only in
  interactive mode. The E06 `FrameClear` is untouched.

### Sequence schema (`testroom-3c-replay-1`, Stage B contract; the historical `e07-3c-replay-1` string is still accepted on read)

```json
{
  "schema": "testroom-3c-replay-1",
  "sequence": "c3_move",
  "doc": "what this sequence exercises",
  "dt": 0.03333333333333333,
  "captures": [{"tick": 10, "id": "walk_done", "name": "c3_move_walk.tga"}],
  "ticks": [{"tick": 0, "commands": [["key_down", 17], ["mouse_move", 512, 384]]}]
}
```

Commands: `key_down`/`key_up` (DIK code 0..255), `mouse_move`,
`mouse_left_down`, `mouse_left_up` (x 0..1023, y 0..767), `focus_lost`.
One sequence tick = one update/render pair; after the last sequence tick the
scene runs one terminal tick and exits one frame later (so a capture armed on
the terminal tick is written).

Failure policy (all before the first frame, exit 1, no window):
`sequence` must equal the file basename, ticks are 0..N-1 in order, every
command is validated (arity, int type, range), and a stateful pass over the
whole sequence refuses a repeated `key_down`, a `key_up` for a key that is not
held, two edges for the same key in one tick, a second button down while
dragging or a button up that was never pressed (`focus_lost` clears the held
set and the drag, so a later `key_up` for it is refused too). Capture names
must be relative `.tga` basenames (unique), ids are required, capture ticks
are ordered. The pack manifest lists the committed sequences
(`sequences = ...`); `ci/pack.SHA256SUMS` carries their hashes. The pack entry
is embedded by the client in a triple-quoted string literal when it is loaded,
so a backslash escape in `testroom.py` is expanded before compilation: use
`chr(10)`, not `"\n"`.

### Trace (`testroom-3c-trace-1`, `$RUN_DIR/state/<scenario>.json`; the historical `e07-3c-trace-1` string is still accepted on read)

Every replay run writes a deterministic trace next to the captures: schema
version, scenario, relative sequence id + sha256, fixed dt, framebuffer,
per-tick records (ordered dispatched commands and the edges the window
callbacks observed, pointer, held set, drag, actor x/y/z/yaw/speed, the engine
world-matrix transform from `grpThing.GetPosition/GetRotation`, attempted vs
applied motion, collision contacts, clip key and requested/observed local
time — the engine advances its clip clock by its own frame step (16-17 ms at
60 Hz), so the observed local time and its offset are recorded at 10 ms
resolution to keep the trace byte-identical between runs —, requested camera
tuple and observed eye/target plus the one-frame target
lag), counts (updates/renders/captures/dispatched), the capture schedule,
named assertions (expected/actual/tolerance/pass) and the exit reason. No
timestamps, host paths or FPS: backend/package/present diagnostics stay in the
driver's evidence metadata. The trace is written from inside the final
`OnRender` callback, so a failed assertion is a script callback failure
(client exit code 3) and the trace is already on disk.

Named scene assertions (all required by the driver): `framebuffer_dims`,
`camera_lag_target`, `camera_readback`, `actor_transform_getter`,
`dispatch_observed_edges`, `local_time_progression`, `local_time_offset`,
`zero_motion_when_idle`, `clip_follows_motion`, `no_penetration`,
`contacts_match_clamping`, `camera_limits`, `replay_counts`,
`capture_schedule`. An unsupported observation is reported as
`{"supported": false}` with null values, distinct from a measured value.

### Manual vs automated

- **Manual:** interactive mode with the launcher on a real desktop session
  (Wayland or X11; the launcher never forces SDL_VIDEODRIVER and never starts
  Xvfb). HUD legend and live state line are part of this mode.
- **Automated:** replay mode, driven by a sequence; N ticks, captures through
  `app.Screenshot` into `<run_dir>/captures`, exit 0, no HUD, no wall clock.
  The four `c3_*` scenarios (`c3_move`, `c3_camera`, `c3_anim`,
  `c3_interactive`) are committed under `pack/testroom/sequences/`; since
  Stage B2 they are in the driver default run list and the E06 headless CI
  selection (9 E06 + 4 c3 = 13 scenarios per backend, 39 runs). The driver
  validates the trace, an independent kinematic model, the hand-derived named
  checkpoints, the capture alignment and the rendered frames, and compares the
  canonical capture of each scenario against its golden (`c3_move`: `contact`,
  `c3_camera`: `orbit`, `c3_anim`: `move_mid2`, `c3_interactive`: `orbit`).
  `--candidate` still runs them when no golden exists. `testroom_driver.py
  selftest-c3` holds their negative controls (dropped movement event,
  suppressed actor draw, frozen pose, accept refusals, missing and stale
  trace); the E06 `selftest` and its BREAK/MUTATE knobs are unchanged.
- **Golden floors (Stage B2):** cross-backend frames are compared **with
  tolerance**: `TOLERANCE=2` per channel, `MIN_SIMILARITY=99.5 %`,
  `SAMPLE_TOLERANCE=1` LSB. The four c3 goldens were accepted from the GL
  candidate after all three backends passed; the observed cross-backend
  similarity against the GL golden is 100.000 % with 0 pixels over tolerance
  (0/1 LSB channel deltas) on VK and GLES for all four scenarios. The
  deterministic traces (`state/<scenario>.json`) are byte-identical across
  runs and backends; a same-backend re-run is byte-identical per backend (trace
  bytes and frame bytes equal pass1/pass2). Cross-backend frames are never
  claimed to be byte-identical. Floors are never lowered to make a run pass.
- **Automated reproduction (13 scenarios, 39 runs):**

  ```bash
  # one backend at a time, pinned headless image:
  OPENMT2_ROOT="$ROOT" TESTROOM_HARNESS="$HARNESS" TESTROOM_BUILD="$ROOT/builds/e07-gl/openmt2" \
    TESTROOM_RUN_DIR="$ROOT/test-results/e07-gl" TESTROOM_GOLDEN_DIR="$HARNESS/goldens" \
    bash "$HARNESS/ci/testroom_ci_headless.sh" gl --run-only
  # repeat with vk / builds/e07-vk and gles / builds/e07-gles (or drop --run-only
  # to include the E06 selftest); E06 9/9 + E07 4/4 per backend = 39/39
  bash "$HARNESS/ci/testroom_ci_headless.sh" gl --run-only --scenarios "c3_move"
  # negative controls for the 3C scenarios (all three backends):
  bash <evidence>/scripts/e07b2_c3_xvfb.sh gl "$HARNESS" "$RUN" selftest-c3
  ```

  Determinism (`r2`, D6): run each backend twice and compare the canonical
  trace (`state/<scenario>.json`) and frame bytes per backend; the traces are
  byte-identical across runs and backends and the frames are byte-identical
  pass1/pass2 per backend. Cross-backend frames are compared with the golden
  tolerances (`TOLERANCE=2` per channel, `MIN_SIMILARITY=99.5 %`,
  `SAMPLE_TOLERANCE=1`), never byte equality; the observed cross-backend
  similarity is 100.000 % with 0 pixels over tolerance (0/1 LSB channel
  deltas). `accept` is never run in CI; when a pack file changes, regenerate
  `ci/pack.SHA256SUMS` in the same commit:

  ```bash
  (cd pack && find . -type f | sed 's#^\./##' | LC_ALL=C sort | xargs sha256sum) > ci/pack.SHA256SUMS
  ```
- **Negative controls (scene, never set by the driver for a real run):**
  `OPENMT2_TESTROOM_BREAK=1` drops the first dispatched movement `key_down`
  (dispatch/state failure, trace records the drop), `OPENMT2_TESTROOM_MUTATE=draw`
  skips the actor draw and `OPENMT2_TESTROOM_MUTATE=pose` never binds a motion (the
  state stays valid, the targeted image check fails).
- **Replay pointer:** the host SDL pointer is written into the window manager
  every frame, so in replay mode the pointer of record is the one the
  sequence's mouse command produced (sampled right after the dispatch);
  interactive mode keeps polling `wndMgr.GetMousePosition()` every tick.

### Host requirements and offline limits

- Display session for the manual mode (`WAYLAND_DISPLAY` or `DISPLAY`); the
  headless smoke and the 39 automated runs use Xvfb inside the pinned headless
  image with no display session on the host.
- Devkit runtime libraries (`builds/devkit-dist/runtime`), the embedded
  CPython 2.7 stdlib (`test-results/testroom-run/lib_real` by default) and a client
  built from the E07 tuple (`builds/e07-{gl,vk,gles}/openmt2`).
- Real desktop manual evidence (controls, focus loss, clean close, GL/GLES/VK
  windows) needs a laptop session with the owner present: run
  `./run_testroom.sh` (GL), `--backend vk`, `--backend gles`; check
  W/A/S/D + Shift, drag orbit, Q/E, R/F, +/- zoom, Esc quit, window focus
  loss/refocus without stuck movement or drag, and a clean process exit.
  Native desktop checklist: run the pinned tuple on the laptop with explicit
  laptop-local paths (the launcher defaults point at the historical
  `builds/e07-<backend>` binaries, which have no native clock/readback):

  ```bash
  ./run_testroom.sh --native --backend gl \
    --build <laptop pinned GL binary> --runtime <laptop devkit runtime> \
    --stdlib <laptop lib_real>
  # and the same with --backend vk / --backend gles and the matching binary
  ```

  Driver note: the launcher's `vk` branch selects the software Vulkan driver
  (`VK_LOADER_DRIVERS_SELECT=lvp_icd*` + validation layer) and the `gles`
  branch forces llvmpipe (`LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe`);
  only the `gl` branch uses the host GL driver. State which driver each
  screenshot/observation came from.
  Checks: W/A/S/D and the alias arrows move; press W and Up together, release
  one: movement continues, release the other: it stops; drag while a direction
  is held orbits without re-aiming the held move (defined limitation); hold
  through an orbit and re-press to take the new heading; simultaneous press
  and drag; focus out/in releases movement and drag (no stuck key); Esc and
  the title-bar close both quit; the window closes and the process exits with
  the actor deleted (teardown guard starts at `CreateInstance`, log line
  `NATIVE teardown created=1 deleted=1 has_after=0`) and every DIK released.
  Shift, ground picking and prop collision are deferred out of the native
  switch (the engine DIK route has no run modifier). This is the only closure
  item that cannot be automated headless.
- The scene reads only the pack and the sequence file and opens no socket; the
  launcher verifies `ci/pack.SHA256SUMS` before launch. Offline limits are the
  E06 ones: the headless image must already exist locally (no build, no pull),
  and the runtime and stdlib must be present on the host; the four c3 goldens
  and the committed pack/sequences are read-only inputs. Regenerate
  `ci/pack.SHA256SUMS` in the same commit as any pack change (command above).

## Native 3C witnesses and synthetic outdoor map (P3-1/R10)

- `c3_native_move` (step 1) and `c3_native_map` / `c3_native_map_open`
  (step 2) are native client scenarios on the `OPENMT2_TESTROOM_MODE=native`
  path (`chrmgr`/`chr`/`player`, logical key edges through one shared input
  adapter, `player.SetSingleDIKKeyState`, `app.UpdateGame` once per update in
  the window `OnUpdate` callback, `chr.Deform`/`chr.Render` only in
  `OnRender`). They are not in the default 13-scenario list; run them
  explicitly, e.g.
  `bash ci/testroom_ci_headless.sh gl --run-only --scenarios "c3_native_map c3_native_map_open"`.
- Native getter contract (B-01/N-06): `chr.GetMotionState(vid)`,
  `chr.GetMotionTime(vid)` and `chr.GetBonePosition(vid, model, bone)` exist
  only in testroom mode. Arguments are validated BEFORE narrowing to int: a
  float, None, string, bool or missing argument raises `TypeError` and leaves
  no pending exception (a valid call right after still works); an integer
  outside the C int range returns `None` (2**31, 2**32 and -2**32 are
  rejected, never narrowed to model 0). `GetBonePosition` returns a 3-float
  tuple (the bone matrix translation) for an existing actor, in-range model
  index and known bone name, and `None` for an absent actor, an out-of-range
  model index, a missing model instance, an unknown bone or a null bone
  matrix. The engine initializes an undeformed pose to `(0, 0, 0)`: a
  pre-deform call returns that zero pose, NOT None. The engine's world-pose
  accessor still asserts its internal skeleton invariant before it can return
  null; with the initialized fixture that assertion is unreachable (the client
  checks the null bone matrix first), so no witness is needed. Covered by the
  `native-probe` selftest with the real client.
- Deterministic native time contract, evidence gate and render ownership
  (S3d/B-03): the native driver runs with `OPENMT2_TESTROOM_FIXED_STEP=1` set
  explicitly on the native child only (never inherited from the caller,
  stripped from every legacy E06/E07 spawn, unset by `run_testroom.sh`).
  The client clock advances exactly once per `app.UpdateGame` tick (17/16 ms
  alternating from tick zero), frame-skip calibration is off, and every
  update owns exactly one drawn frame: OnUpdate performs the tick, OnRender
  draws the frame owned by that update and consumes the capture due at that
  tick. There is no hold or compensation frame in the fixed-step path (the
  old pause-parity hold was removed with the per-update clock: an OnUpdate
  either performs the next tick or finishes the scenario). A FRESH run or
  accept must produce trace schema `testroom-native-trace-4` (the P3-6 name);
  schema 1/2/3 are refused for fresh execution and are read only through
  `testroom_driver.py archive-check <scenario> <trace.json>` (B-03; the archived
  schema-1/2/3 traces predate the render-ownership field and cannot be
  fresh-validated). `archive-check` accepts the current
  `testroom-native-trace-1..4` names and the historical `e07-native-trace-1..4`
  names carried by older evidence bundles. Every row carries `renders`: the number of drawn frames
  owned by that tick's update, exactly 1 in fixed-step including capture
  ticks; `counts.renders_unowned` counts drawn frames with no owning update
  and must be 0. The scene asserts the same (`render_ownership`) and the
  driver enforces it in `validate_native_trace` (fresh) and in the
  `render_ownership_per_tick` evidence check: an omitted render (0) or a
  duplicate render (2) fails both. Negative controls: tamper cases in
  `selftest` (omitted tick 2, duplicate tick 13, missing/bool renders) and a
  real-client probe (`OPENMT2_TESTROOM_RENDER_FAULT=omit:<tick>|dup:<tick>`,
  native child only) proving the fresh gate rejects both. The runtime gate
  also enforces: `counts.renders == updates == ticks == plan`, captures
  requested == completed == planned with no misses, the process `NATIVE done`
  counters agree and differ by exactly one exit-only render after trace
  finalization; every row's `engine_time` follows the exact 17/16 ms schedule
  and `clip_time` equals it; `motion` identity (WAIT(1) -> RUN(3) -> WAIT(1)),
  `clip_time_advances`, `pose_advances` and `locomotion_with_clip` are
  mandatory checks and required scene assertions. The validator is
  type-strict: `true` never passes for an integer press, and the null
  `goto_dispatch` field must be PRESENT on every row.
- Capture plan (N-05): capture ticks are unique and strictly increasing; the
  driver rejects duplicates in preflight and the scene rejects them in
  `native_read_sequence`; at most one capture is requested per render (single
  deferred client slot) and requested vs completed vs missed are logged and
  recorded separately in `counts`.
- Frozen-clip negative (required promotion step, real client): the positive
  `c3_native_move` trace is compared against the run with
  `OPENMT2_TESTROOM_MUTATE=1`; assert: the frozen trace is a valid fresh
  schema-4 trace; exactly `clip_time_advances`, `pose_advances`,
  `locomotion_with_clip` and the aggregate `scene_assertions` fail (scene and
  driver); actor, camera, engine clock, key edges and motion identity are
  identical to the positive run (actor state preserved); the run is red
  (exit 3, golden not matched). `python3 testroom_driver.py
  frozen-clip-negative c3_native_move` exits 0 only when all of that holds.
  In `ci/testroom_ci.sh` it is a REQUIRED promotion step: a run that includes any
  `c3_native_*` scenario is refused (exit 2) without `--frozen-clip-negative`
  and the gate summary records `frozen_required=1
  frozen_clip_negative=<rc>` (also in `env.txt` and the artifacts).
- Native live mode: `./run_testroom.sh --native` starts the same native 3C
  actor on `pack/testroom/map` with W/A/S/D or arrow keys and mouse-drag
  camera orbit through the same input adapter, Esc quit; the legacy
  interactive scene stays the launcher default. No run modifier: the engine
  DIK route (`CPythonPlayerInput::NEW_SetSingleDIKKeyState`) consumes only the
  four arrows, so Shift has no native semantics and is not advertised
  (deferred). Held physical DIKs are tracked and each logical action is
  derived from them: with W and Up both down, releasing W keeps the "up"
  action held until Up is released (recording-stub probe in the selftest).
  Defined limitation: a movement heading is chosen when the action is
  pressed; dragging the camera while a direction is held orbits the camera but
  does not re-aim the running move, and holding through an orbit keeps the
  original heading until the key is released and pressed again. Focus loss
  clears the drag and releases every held DIK.
- Teardown ownership (B-02): `native_boot_actor` calls the teardown guard's
  `created_now` immediately after `charmod.CreateInstance` (before
  SelectInstance and the position/facing setup); replay, live and probe all
  wrap the call in one `try/finally` that releases held input and deletes the
  instance exactly once, printing `NATIVE teardown created=1 deleted=1
  has_after=0`. Failure injection after creation
  (`OPENMT2_TESTROOM_FAIL_AFTER_CREATE=after_create|after_select`, child only)
  proves the actor is deleted and no process is leaked in all three entry
  paths (selftest `native teardown ...`). A bounded headless proof is
  `run_testroom.sh --native --ticks 60 --shot native_live.tga` (add
  `--run-dir`/`--build`/`--backend` as needed).
- Pinned one-shot recipe for the three native scenarios on the S3d worktree
  (all paths explicit, nothing resolved from the default checkout; the
  `--frozen-clip-negative` flag is mandatory with native scenarios since S3d):

  ```bash
  ROOT="${OPENMT2_ROOT:-$HOME/openmt2}"
  HARNESS="$ROOT/worktrees/r10-s3d"           # the harness being read
  for label in gl vk gles; do
    TESTROOM_HARNESS="$HARNESS" \
    TESTROOM_BUILD="$ROOT/work/phase3-p31/openmt2-s3d-$label" \
    TESTROOM_GOLDEN_DIR="$HARNESS/goldens" \
    TESTROOM_RUN_DIR="$ROOT/test-results/<run>-$label" \
      bash "$HARNESS/ci/testroom_ci_headless.sh" "$label" --run-only \
        --frozen-clip-negative \
        --scenarios "c3_native_move c3_native_map c3_native_map_open"
  done
  ```

  The backend is the positional label (not a `--backend` option of the
  wrapper); `--backend` only exists on `run_testroom.sh`. Without
  `TESTROOM_HARNESS` the wrapper reads the default checkout, without
  `TESTROOM_GOLDEN_DIR` it compares against `test-results/testroom-golden`, and without
  `TESTROOM_BUILD` it uses the legacy `builds/client-*` binary (no native
  bindings, no readbacks). The tested tuple is pinned in `REPRODUCE.md`.
- Accept scope (N-07): `accept` is legacy-only, fixture-only or native-only,
  never a mixed
  set; duplicate scenario names in one invocation are refused (exit 2); any
  native accept requires the full wall pair `c3_native_map` +
  `c3_native_map_open` (single-map refused, exit 2 before any run). Native and
  P3-2a fixture `accept` are STAGE-ONLY: they run the scenarios, write the candidates and a
  verified `manifest.json` (each candidate re-read by bytes: sha256, size and
  a decoded 1024x768 PNG) under `<run_dir>/golden-candidates/`, and does NOT
  touch the golden directory. Promotion is a separate, explicit step from the
  reviewed manifest:

  ```bash
  python3 testroom_driver.py accept c3_native_move c3_native_map c3_native_map_open
  # review the staged PNGs and the manifest digest printed by accept, then:
  python3 testroom_driver.py promote <run_dir>/golden-candidates/manifest.json \
    --approved <manifest sha256>
  ```

  `promote` refuses unless the manifest bytes hash to `--approved`, refuses
  duplicate scenario keys, missing pair members, bytes that changed after
  staging and non-PNG/wrong-size candidates (all read from the staged bytes),
  then publishes under `golden_dir/.promote.lock` (a concurrent promotion is
  refused): journal `.promote-journal.json` (fsync + rename) -> backups and
  temp copies (fsync) -> per-file `os.replace` -> durable
  `promotion-manifest.json` -> only then backup/journal/lock cleanup. A crash
  before the durable manifest is rolled back (previous goldens restored from
  the backups); a crash after it is completed; a rollback that cannot restore
  (missing backup with a changed target) returns `rollback_failed` with the
  journal kept and the unresolved entries listed - it never claims the
  previous goldens were restored. `recover_native_promotion` is exercised on
  hand-built interrupted states in the selftest. Per-file `os.replace` is not
  multi-file atomicity: visibility of the set is serialized by the lock and
  recoverable through the journal/manifest. Update `goldens/SHA256SUMS` in
  the same commit as a promoted golden.

- Pack manifest modes: `pack/testroom/manifest` (`version = 1`) lists the
  committed sequences on the `sequences = ...` line; that is the current
  mode and the driver refuses any scenario whose sequence is not listed or
  whose sha256 differs from `ci/pack.SHA256SUMS`. Older manifests written
  before the replay sequences (no `sequences` line, or a subset) are not
  accepted by the replay driver: add the sequence name to the manifest and
  the checksum entry in the same commit as the JSON. The single-scenario E06
  mode (`OPENMT2_TESTROOM_MODE` unset, `OPENMT2_TESTROOM_SCENARIO=...`) does not
  read the sequences line.
- `c3_native_map` calls `background.Initialize()` and
  `background.LoadMap("pack/testroom/map", spawn_x, spawn_y, 0)` after
  `app.Create` and before the actor is spawned; `c3_native_map_open` uses
  `pack/testroom/map_open` with the identical phase schedule. The map
  witnesses are engine observables only (actor pixel x/y/z, `ATTRIBUTE_BLOCK`
  stop, wall-off crossing, `chr.MoveToDestPosition` arrival); the loader
  logs missing files and hides failures, so no assertion trusts a return
  value.
- `pack/testroom/map{,_open}` and `pack/testroom/textureset/` are generated
  by `tools/make_map_tile.py` (`--check` verifies the bytes; see
  `pack/testroom/map_PROVENANCE.txt`). Layout: one tile `000000` (25600 px
  square), flat floor, a 4000x4000 plateau at z=100, a full-width
  `ATTRIBUTE_BLOCK` strip at y 16800..17400. `Setting.txt` names
  `textureset/testroom_texset.txt`; the pack manager resolves loose paths
  relative to the client CWD (the run dir), so the driver and the 3C
  launcher stage a `textureset` symlink next to `pack`.

## Rules

- Renderer code is not touched to make a scenario pass: a blank or wrong frame
  is investigated (script arity, winding under `D3DCULL_CW`, colour state)
  before anything else.
- Every fix stays revertible; commits are authored with the project identity
  `Okazakee <17621558+Okazakee@users.noreply.github.com>` (local config).
- The harness is published in this repository; client and engine changes stay on the Okazakee fork branches, and nothing is pushed to the OpenMT2 repositories.

## Headless CI (owner option B)

No display session is needed: the client runs under Xvfb inside a locally built
derived devkit image (`ci/devkit-headless.Dockerfile` + `ci/devkit-headless.lock`,
tag `openmt2-devkit-headless:local`, never pushed). The client is not modified:
SDL picks its normal x11 video driver because the wrapper sets `DISPLAY` and
unsets `WAYLAND_DISPLAY`.

The image is pinned and built **only** by an explicit online provisioning step;
the test wrapper never builds or pulls and refuses a missing or stale image:

```bash
bash projects/e06-testroom/ci/build_headless_image.sh   # online: snapshot.debian.org + base digest
bash projects/e06-testroom/ci/testroom_ci_headless.sh gl      # offline run of the verified preloaded image
bash projects/e06-testroom/ci/testroom_ci_headless.sh vk --artifacts ~/openmt2/out-vk
bash projects/e06-testroom/ci/testroom_ci_headless.sh gles
```

Pinned build inputs (`ci/devkit-headless.lock`, single source):

- base `ghcr.io/open-mt2/devkit@sha256:eed6a064a30f63a6e94719fba74879e3e998bfbc61280c8fc4b1eec3543c0492`
  (manifest RepoDigest, platform `linux/amd64`; the local config ID is not used);
- Debian snapshot sources at `20261227T000000Z` for `bookworm` and
  `bookworm-security` (signed by `debian-archive-keyring`; apt's expired
  `Valid-Until` is disabled for these immutable sources only, signature
  verification stays on), every explicit package at an exact version;
- client build extras `libvulkan-dev` + `glslc` pinned with the runtime.
- EGL / GLES / GL / GLX runtime declared and pinned: `libglvnd0`, `libegl1`,
  `libegl-mesa0`, `libgles2`, `libgl1`, `libglx0`, `libglx-mesa0`,
  `libopengl0`, `libgl1-mesa-dri`; Vulkan `libvulkan1`, `mesa-vulkan-drivers`
  (lavapipe ICD), `vulkan-validationlayers`, `vulkan-tools`; Wayland client
  `libwayland-client0`, `libwayland-egl1`, `libxkbcommon0`, `libsdl2-2.0-0`.

Recipe identity = `sha256(devkit-headless.Dockerfile + devkit-headless.lock)`
(image label `org.openmt2.recipe-key`, `/etc/openmt2/build-info`). The wrapper
checks it before every run (exit 2 on mismatch). `env.txt` records the derived
image ID (RepoDigest only if present — a local build is never pushed, so its
RepoDigests entry is a local content-store reference), the recipe key, the base
digest and the snapshot date.

Every headless run also executes `ci/runtime_probe.sh` in the container before
the tests (fail closed, exit 2): NEEDED/`ldd` inventory of the built binary
(any `not found` fails), pinned-package inventory hash and mismatch count
against `/etc/openmt2/packages.lock`, renderer/tool versions (Mesa, Xvfb,
Vulkan loader/validation/tools, SDL, FreeType, Pillow, Python, gcc, glslc),
effective fonts (`fc-match Arial|sans-serif|monospace` + file hash), runtime
library and embedded Python/stdlib hashes, and `ci/testroom_sdl_probe.c` compiled in
the container to create a real SDL window and context and present frames for
GL, GLES (SDL default and explicit EGL), and Vulkan — logging the actual video
driver, API/provider, renderer and present counts (`ldd` cannot prove EGL
vendor/ICD discovery). The probe summary line is `runtime_probe: gl=.. gles=..
gles_egl=.. vk=.. ldd_not_found=0 pinned_mismatch=0 verdict=PASS`.

Online vs offline: online provisioning is `ci/build_headless_image.sh` plus
cloning/building the client binaries and the runtime libs; offline execution
uses that preloaded image and the provisioned binaries/runtime with no implicit
build or pull (`--network none` container). Offline **rebuilds** are not
supported by the wrapper: the snapshot sources need network, so an offline
rebuild requires a retained base image (by digest) plus the full apt/build
dependency closure or an equivalent local mirror. Rebuilds never refresh
goldens.

Host runtime requirements for a desktop-session check (real window, no forced
SDL driver): a working Wayland or X11 session (`XDG_RUNTIME_DIR` +
`WAYLAND_DISPLAY`, or `DISPLAY` + `XAUTHORITY`), SDL2 runtime (image: 2.26.5;
the build host carried 2.32.x), Mesa 22.3.6 providers (`libgl1-mesa-dri`,
`libglx-mesa0`, `libegl-mesa0`, lavapipe `mesa-vulkan-drivers`), the Vulkan
loader `libvulkan1`, fontconfig with Noto Sans + Liberation fonts, and the
client binary's NEEDED list (FreeType, fontconfig, libzip, liblzo2, libOpenGL
or libGLESv2/libvulkan per backend, SDL2, embedded CPython 2.7).

Per backend label the wrapper maps to the canonical build and its own run dir
`test-results/e06-m4-<label>-headless`, and sets the backend env (`vk`:
`VK_LOADER_DRIVERS_SELECT=lvp_icd*` lavapipe + `VK_LAYER_KHRONOS_validation`;
`gles`: `LIBGL_ALWAYS_SOFTWARE=1` `GALLIUM_DRIVER=llvmpipe`), then runs
`ci/testroom_ci.sh --label <label>` (selftest + the 13 scenarios: 9 E06 + 4 E07 3C,
39 runs across the three backends) inside the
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
selects the workspace (runtime/libs/defaults); `TESTROOM_HARNESS` selects the
harness used for invocation **and** as the pack source. Headless mode passes
`--no-unshare` to `testroom_ci.sh` and proves the boundary with
`ci/isolation_probe.py` before any test runs: the container must have only
`lo`, DNS/UDP/TCP to the outside must fail, no TCP listener (or port below
1024) may exist and the X socket must be on the private container tmpfs. The
probe summary is recorded in `env.txt` (`isolation ... verdict=PASS`); a
failing probe aborts the run with exit 2. Host runs of `testroom_ci.sh` outside the
container still use `unshare -rn`. The wrapper stops its own Xvfb (`:99`,
`-nolisten tcp -ac`, container-only: the `-ac` invocation is never used for a
host display) and removes its own container. Default stdlib inside the
container is `/usr/local/lib/python2.7` (verified against
`CheckPythonLibraryFilenames`); override with `TESTROOM_STDLIB`.

`ci/testroom_ci.sh` runs all 13 scenarios as default (9 E06 + 4 E07 3C, 39 runs
across GL/VK/GLES; E06 stays 9/9 per backend); it is usable directly in a real
session when `DISPLAY` or `WAYLAND_DISPLAY` is set. Exit codes: 0 all green,
1 test failed, 2 preflight/config error (wrapper semantics unchanged).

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
| `ci/devkit-headless.Dockerfile` | derived devkit image: pinned base digest + dated Debian snapshot sources; package list read from the lock |
| `ci/devkit-headless.lock` | pinned build inputs: base manifest digest, platform, Debian snapshot date, exact package pins (single source) |
| `ci/build_headless_image.sh` | online provisioning of the derived image; `--check` verifies the preloaded image's recipe key (no network) |
| `ci/runtime_probe.sh`, `ci/testroom_sdl_probe.c` | in-container EGL/GL/GLES/Vulkan declaration evidence and real SDL window probe |
| `ci/pack.SHA256SUMS` | pack fixture checksums verified by `testroom_ci.sh` before launch |
| `ci/testroom_ci_headless.sh` | headless wrapper: host -> docker container -> Xvfb -> `ci/testroom_ci.sh` |
| `ci/testroom_ci.sh` | CI entry point (selftest + scenario suite + optional artifacts) |
| `ci/testroom_artifacts.py` | artifact/contact-sheet collector used by `testroom_ci.sh --artifacts` |
| `ci/isolation_probe.py` | in-container boundary proof (only `lo`, DNS/UDP/TCP blocked, no listener, private X socket) |
| `ci/ro_probe.py` | EROFS proof for workspace/harness/pack/goldens/build/runtime/stdlib/rootfs and write proof for the rw leaves |
| `ci/verify_export.sh` | verifies a staged artifact bundle (run_id + full SHA256SUMS) before publication |

`fonts-noto-core` matters: the client's font lookup falls back to the default
sans font through fontconfig, and the goldens were accepted on a host where
that is Noto Sans (the base image only had DejaVu and `text` failed on it).

Caller/CTest overrides `TESTROOM_BUILD`, `TESTROOM_RUN_DIR`, `TESTROOM_GOLDEN_DIR`,
`TESTROOM_STDLIB`, `TESTROOM_RUNTIME`, `TESTROOM_TIMEOUT`, `TESTROOM_HARNESS` are forwarded into
the container with their paths mapped: paths under `OPENMT2_ROOT` become paths
under `/workspace/openmt2`; paths outside are bind-mounted at the same path
(read-only for build/goldens/stdlib/harness/runtime, read-write for the run
dir and the artifact staging dir), so CTest's `TESTROOM_*` settings work
identically headless:

```cmake
-DTESTROOM_HARNESS=/home/okazakee/openmt2/projects/e06-testroom
-DTESTROOM_HEADLESS=ON
# (client: cmake vars TESTROOM_HARNESS/TESTROOM_HEADLESS, tests
#  testroom_selftest + testroom_run, labels testroom;integration,
#  SKIP_RETURN_CODE 77; the deprecated E06_TESTROOM_* aliases are still
#  honoured with a STATUS note; on the host it calls <harness>/ci/testroom_ci.sh,
#  with HEADLESS=ON <harness>/ci/testroom_ci_headless.sh <label>
#  --selftest-only|--run-only, ...)
ctest --test-dir <build> -R '^testroom' --output-on-failure
```

## Provenance and licensing

- All files in this repository are original work produced for the E06 testroom and the E07 3C scene.
- `pack/testroom/tile.tga`, `pack/testroom/model.gr2` and `pack/testroom/anim_quad.gr2` are synthetic assets generated by `tools/make_synthetic_gr2.py` and `tools/make_animated_gr2.py` (`--check` verifies the committed bytes). No proprietary game assets, game data, client packs or third-party content are included.
- `pack/testroom/map`, `pack/testroom/map_open` and `pack/testroom/textureset/testroom_texset.txt` are synthetic, original map fixtures generated by `tools/make_map_tile.py` (`--check` verifies them); no editor output, game pack or extracted data is used (`pack/testroom/map_PROVENANCE.txt`).
- `goldens/*.png` are the accepted frames rendered by the OpenMT2 client from those synthetic scenes (1024x768 RGB) by `testroom_driver.py accept` (the 9 E06 frames, the 4 E07 3C goldens `c3_move`, `c3_camera`, `c3_anim`, `c3_interactive` promoted in Stage B2 after cross-backend verification, the native 3C witness goldens `c3_native_move`, `c3_native_map`, `c3_native_map_open`, the 4 P3-2a fixture goldens `fx_multimaterial`, `fx_alpha_test`, `fx_alpha_blend`, `fx_lighting`, and the P3-2b `fx_terrain` and `fx_font` goldens promoted through the same stage/promote flow; the `text` golden was re-promoted with the bundled DejaVu Sans (the pre-P3-2b frame, rendered with the image NotoSans, is in git history at `b624cac`; 22 goldens total); `goldens/SHA256SUMS` lists them.
- `pack/testroom/fonts/DejaVuSans.ttf` (DejaVu fonts 2.37, unmodified) is the one bundled third-party file; it is distributed under the Bitstream Vera / Arev licenses reproduced in `pack/testroom/fonts/DejaVuSans-LICENSE.txt`. The scenario points `$OPENMT2_FONT` at it.
- `pack/testroom/fx_terrain/`, `pack/testroom/textureset/fx_terrain_texset.txt`, `pack/testroom/fx_terrain_ground.tga`, `pack/testroom/fx_terrain_rock.tga` are the original synthetic P3-2b terrain fixture generated by `tools/make_terrain_fixture.py` (`--check` verifies them); no proprietary or extracted content (`pack/testroom/fixtures_PROVENANCE.txt`).
- `pack/testroom/fx_red.tga`, `fx_cyan.tga`, `fx_cutout.tga`, `fx_blend.tga`, `fx_multi.gr2`, `fx_cutout.gr2`, `fx_cutout.msm`, `fx_lit.gr2`, `fx_unlit.gr2` are original synthetic P3-2a fixtures generated by `tools/make_fixture_textures.py`, `tools/make_multimaterial_gr2.py`, `tools/make_cutout_actor.py`, `tools/make_lighting_gr2.py` (`--check` verifies them); no proprietary, third-party or extracted content is used (`pack/testroom/fixtures_PROVENANCE.txt`).
- The upstream OpenMT2 repositories (and the fork branches) declare no license file; this repository carries no separate license file either.
