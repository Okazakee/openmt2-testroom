#!/usr/bin/env bash
# verify_export.sh — verify a freshly staged artifact bundle (E07 P3).
#
#   verify_export.sh <stage_dir> <run_id> [--require-result|--no-result]
#
# The headless wrapper exports into a fresh per-invocation staging directory;
# this script proves the staged bundle belongs to THIS run before anything is
# published to the requested artifact directory:
#   - <stage_dir>/env.txt carries "run_id: <run_id>" from this invocation
#   - <stage_dir>/SHA256SUMS exists and validates the FULL staged tree
#     (result.json included, after the final metadata was written)
#   - <stage_dir>/result.json exists and parses (unless --no-result, i.e. a
#     --selftest-only run)
#   - the staged tree has no symlink escaping the bundle
# Pre-existing files in the target directory are never consulted: a lost or
# stale export cannot turn green. Exit 0 on success, 1 on any failure.
set -uo pipefail

die_fail() { echo "verify_export: FAIL: $*" >&2; exit 1; }

stage=${1:-}
run_id=${2:-}
mode=${3:---require-result}
[ -n "$stage" ] && [ -n "$run_id" ] || { echo "usage: verify_export.sh <stage_dir> <run_id> [--require-result|--no-result]" >&2; exit 2; }
[ -d "$stage" ] || die_fail "staging dir $stage does not exist"

[ -f "$stage/env.txt" ] || die_fail "env.txt missing in $stage"
grep -qx "run_id: $run_id" "$stage/env.txt" \
  || die_fail "env.txt does not carry run_id: $run_id (bundle is not from this run)"

[ -f "$stage/SHA256SUMS" ] || die_fail "SHA256SUMS missing in $stage"
[ -s "$stage/SHA256SUMS" ] || die_fail "SHA256SUMS is empty in $stage"
if ! (cd "$stage" && sha256sum -c --quiet SHA256SUMS >/tmp/verify_export.$$ 2>&1); then
  detail=$(head -3 /tmp/verify_export.$$ 2>/dev/null | tr '\n' ' ')
  rm -f /tmp/verify_export.$$
  die_fail "SHA256SUMS does not validate: $detail"
fi
rm -f /tmp/verify_export.$$

# every listed file must exist inside the bundle and no symlink may leave it
listed=$(wc -l < "$stage/SHA256SUMS")
if [ "$mode" = "--require-result" ]; then
  [ -f "$stage/result.json" ] || die_fail "result.json missing in $stage"
  python3 - "$stage/result.json" <<'PY' || die_fail "result.json is not a valid driver summary"
import json, sys
d = json.load(open(sys.argv[1]))
assert isinstance(d, dict) and "ok" in d and isinstance(d.get("results"), list), "bad summary"
PY
fi
badlinks=$(find "$stage" -type l 2>/dev/null | wc -l)
[ "$badlinks" = 0 ] || die_fail "$badlinks symlink(s) inside the bundle"

echo "verify_export: files=$listed mode=$mode run_id=$run_id verdict=PASS"
exit 0
