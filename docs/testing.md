# Test execution and reference images

## Driver and CI

`testroom_driver.py` runs each scenario in a fresh client process, checks exit status, script errors, callback failures, captures, state assertions, pixel samples and golden similarity. The default list contains 13 scenarios, including `text`. The opt-in fixture set is the six `fx_*` scenarios (`fx_multimaterial fx_alpha_test fx_alpha_blend fx_lighting fx_terrain fx_font`); the seven-case fixture command in [REPRODUCE.md](../REPRODUCE.md) (`... fx_font text`) runs those six fixtures plus `text`. Three native scenarios are also opt-in. The capture size is 1024 × 768. Pixel samples permit one LSB per channel; golden comparison uses two LSB per channel and a minimum 99.5% similarity. Do not loosen a threshold to hide a regression.

```bash
python3 <harness>/testroom_driver.py run clear ui_2d
python3 <harness>/testroom_driver.py selftest
python3 <harness>/testroom_driver.py selftest-c3
```

The driver reads `TESTROOM_BUILD` (compatible client executable) and `TESTROOM_GOLDEN_DIR` (reference images); host (non-image) runs also need `TESTROOM_STDLIB` pointing at the CPython 2.7 standard library, while the headless image provides `/usr/local/lib/python2.7`.

For isolated runs use `ci/testroom_ci_headless.sh <gl|vk|gles>` with the headless image already provisioned: run `bash ci/build_headless_image.sh` first (an explicit online step). The wrapper does not build or pull the image on demand. The host runner uses a display session and network isolation; the Docker wrapper starts Xvfb, disables network, checks the runtime, protects source/build/pack/golden paths read-only, and gives each run its own writable output.

| Variable | Purpose |
|---|---|
| `OPENMT2_ROOT` | Workspace root (default `$HOME/openmt2`); any existing directory, no fixed layout required |
| `TESTROOM_HARNESS` | Harness checkout (default: the checkout containing the script) |
| `TESTROOM_BUILD` | Compatible client executable |
| `TESTROOM_RUNTIME` | Runtime libraries |
| `TESTROOM_STDLIB` | Embedded Python 2.7 standard library |
| `TESTROOM_GOLDEN_DIR` | Reference images (use checkout's `goldens/`) |
| `TESTROOM_RUN_DIR` | Writable output directory |
| `TESTROOM_TIMEOUT` | Per-scenario timeout |
| `TESTROOM_HEADLESS_IMAGE` | Local derived image tag |

`OPENMT2_ROOT` only needs to be an existing workspace directory holding the client package; the harness defaults to the checkout that contains `ci/testroom_ci_headless.sh`. Default output directories are `$OPENMT2_ROOT/test-results/testroom-headless-<label>` for the headless wrapper and `$OPENMT2_ROOT/test-results/testroom-run-<mode>-<timestamp>-<pid>` for `run_testroom.sh`. Run directories must be outside protected source/build/pack/golden paths. The headless wrapper defaults to the in-image Python stdlib; explicit overrides are mounted read-only. Add `--artifacts DIR` to collect verified logs, captures, runtime info and result.json. The export validates its invocation ID and checksums before publishing. Exit codes: 0 pass, 1 regression, 2 configuration/preflight error.

## CTest integration

The client exposes `testroom_selftest` and `testroom_run` when configured with tests enabled and a harness checkout:

```bash
cmake -S /path/to/client-source -B /path/to/client-build \
  -DBUILD_TESTS=ON \
  -DTESTROOM_HARNESS=/path/to/openmt2-testroom \
  -DTESTROOM_GOLDEN_DIR=/path/to/openmt2-testroom/goldens \
  -DTESTROOM_RUN_DIR=/path/to/writable/results \
  -DTESTROOM_STDLIB=/path/to/python2.7 \
  -DTESTROOM_HEADLESS=ON
ctest --test-dir /path/to/client-build -R '^testroom' --output-on-failure
```

Use the normal client workspace configuration and renderer flags as well. A skipped test is not a passing run. Native scenario runs through the shell wrapper require `--frozen-clip-negative`.

## Reference image management

`goldens/` holds 22 accepted frames. Verify checksums with:

```bash
(cd goldens && sha256sum -c SHA256SUMS)
(cd pack && sha256sum -c ../ci/pack.SHA256SUMS)
```

CI only compares; it never accepts new goldens. Legacy `accept` writes only after all scenario assertions pass. Native and fixture acceptance stages candidate PNGs and a manifest outside the reference directory; promotion requires an explicit digest after reviewing the images. Accept one suite type at a time; the two native map scenarios must be staged together.

```bash
python3 testroom_driver.py accept c3_native_move c3_native_map c3_native_map_open
# Review the staged images and manifest digest printed by the driver.
python3 testroom_driver.py promote /path/to/golden-candidates/manifest.json --approved DIGEST
```

The promotion path verifies the manifest, candidate hashes and decoded image size, rejects duplicate or incomplete entries, serializes writers with a lock, and retains recovery information. Its per-file atomic renames are not a multi-file atomic transaction. Commit the updated `goldens/SHA256SUMS` with any approved image changes.

For hardware differences, retain the software reference and investigate the exact scene, driver and pixel/semantic probe; do not regenerate reference images simply to make a hardware run pass.
