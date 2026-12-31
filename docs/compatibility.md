# Compatibility

New scripts, CMake options, environment variables and replay schemas use descriptive testroom names. Some older captures and integrations predate that naming. New integrations should not use the legacy aliases.

- Driver and CI environment settings: use `TESTROOM_*` rather than the deprecated `E06_*` names.
- Scene controls: use `OPENMT2_TESTROOM_*` rather than `OPENMT2_E07_*`. New names take precedence if both are provided.
- Launcher: use `TESTROOM_RUNTIME`, `TESTROOM_STDLIB`, `TESTROOM_RUN_DIR` rather than `E07_RUNTIME`, `E07_STDLIB`, `E07_RUN_DIR`.
- CMake: use `TESTROOM_*` rather than `E06_TESTROOM_*`. The old CTest/helper names were renamed; call `testroom_selftest` and `testroom_run`.
- New replay/trace files use `testroom-3c-replay-1`, `testroom-native-replay-1`, `testroom-3c-trace-1` and `testroom-native-trace-4`. Existing files with the old `e07-*` schema strings are accepted on read according to the driver rules.
- The old native trace schema versions 1–4 are readable through `testroom_driver.py archive-check <scenario> <trace.json>`; only the current native schema is accepted for fresh runs and acceptance.
- Use `run_testroom.sh` for interactive/replay launch; use `python3 testroom_driver.py run` for automated execution.
- Golden staging manifest format identifiers `e06-native-golden-stage-1`, `e06-fixture-golden-stage-1`, `e06-native-golden-journal-1` and `e06-native-golden-promotion-1` are kept as historical persisted values for manifests staged by earlier builds; no behaviour change.

The earlier, exhaustive filename and schema migration table remains available in the repository's history. Compatibility aliases are not a commitment to retain the old project-specific names indefinitely.
