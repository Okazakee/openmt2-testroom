# E06 — serverless client testroom

Synthetic scenario pack and driver for the OpenMT2 client. The real client
boots into this pack with no server, database, auth or network and renders
deliberate scenes; the driver runs one client process per scenario, compares
the captured frame against a golden and checks scenario-specific assertions.

Local experimental work (E06), kept outside the OpenMT2 code repositories.

## Layout

| Path | What |
|---|---|
| `pack/Index.dev`, `pack/testroom/manifest`, `pack/testroom/testroom.py` | the testroom pack: entry script with the scenarios (`OPENMT2_TESTROOM_SCENARIO`) |
| `pack/testroom/tile.tga` | synthetic 64x64 checker texture |
| `pack/testroom/model.gr2`, `pack/testroom/anim_quad.gr2` | synthetic GR2 assets: static quad, animated quad (2-bone skeleton, position track) |
| `tools/make_synthetic_gr2.py`, `tools/make_animated_gr2.py` | their generators (`--check` verifies the committed asset) |
| `e06_testroom.py` | the driver: `run` / `accept` / `selftest` |
| `run_testroom.sh` | thin wrapper: `run_testroom.sh run [scenario…]` |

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
- Nothing here is pushed to the OpenMT2 repositories.
