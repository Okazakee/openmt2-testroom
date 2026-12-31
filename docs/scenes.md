# Testroom scenes

## Default suite

| Scenario | Coverage |
|---|---|
| `clear` | Background clear |
| `ui_2d` | Window manager panel and bars |
| `ui_3d` | 3D quad and wireframe box in UI pass |
| `camera` | Eye camera |
| `texture` | Checker texture |
| `text` | Text rendered using bundled font |
| `model` | Generated GR2 model |
| `animation` | Two animation poses |
| `input` | Scripted key and mouse dispatch |
| `c3_move` | Character movement replay |
| `c3_camera` | Camera replay |
| `c3_anim` | Animation transitions |
| `c3_interactive` | Combined replay |

The interactive launcher defaults to the script-controlled character scene. The `--replay` option takes a committed JSON filename from `pack/testroom/sequences/`. Automated replays use a fixed 1/30 s tick and compare state traces in addition to pixels. The interactive launcher uses elapsed time instead.

## Native character scene (opt-in)

`--native` exercises the real client character, camera, animation and map modules. It uses synthetic actor descriptors and a generated one-tile outdoor map. The map pair contains matching wall-on and wall-off variants for collision checks.

| Scenario | Coverage |
|---|---|
| `c3_native_move` | Native locomotion, clip time and pose advancement |
| `c3_native_map` | Terrain height, wall collision, destination walking |
| `c3_native_map_open` | Negative control with wall removed |

The native fixed-step path is restricted to testroom mode and is not a change to normal game simulation. The runner requires the frozen-animation negative control when executing native scenarios. The negative must reject a frozen pose even when character and camera movement still look correct. The native live scene remains opt-in until the desktop gate in [REPRODUCE.md](../REPRODUCE.md) is complete.

## Rendering fixtures (opt-in)

| Scenario | Coverage |
|---|---|
| `fx_multimaterial` | Two materials and triangle groups in a GR2 mesh |
| `fx_alpha_test` | Binary-alpha cutout in actor opacity pass |
| `fx_alpha_blend` | Half-transparent image in UI pass |
| `fx_lighting` | Lit vs unlit generated mesh |
| `fx_terrain` | Two terrain splat textures and static shadowmap path |
| `fx_font` | Bundled font at two sizes |

Terrain uses a frozen day/night hour (`OPENMT2_TIME=3.16`, set by the driver before startup). This avoids a wall-clock dependency in the terrain golden. Water, particle effects and dynamic character shadow rendering remain uncovered by dedicated fixtures.

## Data and controls

The pack entry is `pack/testroom/testroom.py`. The manifest lists allowed replay files; pack checksums are verified before launch. Both `pack/Index` and `pack/Index.dev` are shipped for release and development client builds.

The generated models, maps and textures have source generators in `tools/`. See [fixture provenance](../pack/testroom/fixtures_PROVENANCE.txt) and [map provenance](../pack/testroom/map_PROVENANCE.txt). Use the generators' `--check` option to verify the committed bytes. The neutral static shadowmap only demonstrates the static path; it is not evidence that dynamic character shadows work.

| Environment variable | Purpose |
|---|---|
| `OPENMT2_TESTROOM` | Enable testroom mode at native startup |
| `OPENMT2_TESTROOM_SCENARIO` | Select a basic scenario |
| `OPENMT2_TESTROOM_MODE` | Scene entry mode; set by launcher/driver |
| `OPENMT2_TESTROOM_SEQUENCE` | Replay filename |
| `OPENMT2_TESTROOM_TICKS`, `OPENMT2_TESTROOM_SHOT` | Bound interactive smoke and capture last tick |
| `OPENMT2_TESTROOM_RUN_DIR` | Capture root, frozen at startup |
| `OPENMT2_TESTROOM_MUTATE`, `OPENMT2_TESTROOM_BREAK` | Negative-control injection, not normal settings |

Replay and trace versions are validated by the driver. New files use descriptive `testroom-*` schema names; see [compatibility](compatibility.md).
