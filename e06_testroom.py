#!/usr/bin/env python3
"""E06 serverless testroom driver (M1-M4).

Runs the real OpenMT2 client (openmt2) against the synthetic testroom pack,
one scenario per process, each in its own process group with a bounded
timeout.  Captures the rendered frame, converts it to PNG and compares it
against the stored golden.

    e06_testroom.py run    [scenario ...]   run + compare (default: all)
    e06_testroom.py accept [scenario ...]   (re)write the goldens

Results: <run_dir>/result.json  --  frames: <run_dir>/frames/<name>.png
"""
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("OPENMT2_ROOT") or (Path.home() / "openmt2"))
# Default run dir: unique per invocation (UTC timestamp + pid), so two
# concurrent or consecutive default invocations never share a run directory.
# An explicit E06_RUN_DIR keeps overriding it exactly as before.
_STAMP = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
_DEFAULT_RUN_DIR = ROOT / "test-results" / ("e06-run-%s-%d" % (_STAMP, os.getpid()))
RUN_DIR = Path(os.environ.get("E06_RUN_DIR", _DEFAULT_RUN_DIR))
GOLDEN_DIR = Path(os.environ.get("E06_GOLDEN_DIR", ROOT / "test-results" / "e06-golden"))
BUILD = Path(os.environ.get("E06_BUILD", ROOT / "builds" / "client-dotnet-scripting" / "openmt2"))
# The embedded stdlib default stays the stable test-results/e06-run/lib_real
# unless E06_STDLIB or an explicit E06_RUN_DIR points elsewhere (behaviour
# unchanged from before the unique default run dir).
_STDLIB_BASE = RUN_DIR if "E06_RUN_DIR" in os.environ else ROOT / "test-results" / "e06-run"
LIB_REAL = Path(os.environ.get("E06_STDLIB", _STDLIB_BASE / "lib_real"))
# the selected harness is the pack source; runtime libs follow OPENMT2_ROOT
# unless E06_RUNTIME overrides
HARNESS = Path(os.environ.get("E06_HARNESS") or (ROOT / "projects" / "e06-testroom"))
RUNTIME = Path(os.environ.get("E06_RUNTIME") or (ROOT / "builds" / "devkit-dist" / "runtime"))
PACK = HARNESS / "pack"
TIMEOUT = float(os.environ.get("E06_TIMEOUT", "60"))
TOLERANCE = 2            # per-channel difference that still counts as equal
MIN_SIMILARITY = 99.5    # percent of pixels that must match the golden
# Exact pixel samples (EXPECTATIONS[...]["samples"]) allow this many LSB per
# channel: backends differ by 1 LSB on glyph-edge texture-modulate/alpha-blend
# rounding (VK/GLES vs the GL reference), which is not missing content.  A
# blank or absent draw is orders of magnitude outside it.  Only the sample
# comparison uses this; TOLERANCE (golden similarity), min_colors/max_colors
# and the region checks stay strict.
SAMPLE_TOLERANCE = 1

SCENARIOS = ["clear", "ui_2d", "ui_3d", "camera", "texture", "text", "model", "animation", "input"]
# Per-scenario expectations checked on the captured frame.  A scenario has to
# satisfy its own assertions before its output can become a golden: a blank
# frame or a missing shape must fail, not merely differ from a picture.
BG = (25, 25, 38)
EXPECTATIONS = {
    "clear": {"max_colors": 1, "samples": [(512, 384, BG)]},
    "ui_2d": {"min_colors": 4,
              # centres of the three filled bars and a point inside the outline
              "samples": [(200, 140, (255, 63, 76)), (400, 280, (38, 204, 127)),
                          (500, 220, (255, 216, 63))],
              "regions": {"red_bar": (80, 80, 320, 180), "green_bar": (240, 200, 320, 180),
                          "yellow_bar": (420, 140, 200, 200)}},
    # 3D: filled quad (orange) + white wireframe box; two camera positions.
    "ui_3d": {"min_colors": 2,
              "samples": [(512, 360, (229, 140, 51)), (341, 370, (255, 255, 255))],
              "regions": {"quad": (340, 250, 300, 250), "box_top_edge": (345, 187, 330, 10)}},
    "camera": {"min_colors": 2,
               "samples": [(512, 360, (229, 140, 51)), (297, 360, (255, 255, 255))],
               "regions": {"quad": (300, 200, 400, 300), "box_top_edge": (300, 136, 420, 10)}},
    "texture": {"min_colors": 3,
                # 64x64 checkerboard at (128,128): block (0,0) red, block (1,0) blue
                "samples": [(132, 132, (200, 40, 40)), (140, 132, (40, 60, 200))],
                "regions": {"checker": (128, 128, 64, 64)}},
    "text": {"min_colors": 2,
             "samples": [(224 + 7, 505, (224, 203, 72))],
             "regions": {"glyphs": (200, 505, 109, 16)}},
    # GR2 model: synthetic rigid quad (model.gr2) textured with tile.tga,
    # same camera as ui_3d plus grp.SetOmniLight (the client's scene lights).
    # 8x8 checker cells stay flat under the per-vertex lighting, so the sampled
    # pixels are exact: red cells (99,20,20) top row / (75,15,15) centre row,
    # navy cells (20,30,99) / (15,23,75).  The quad covers about 86k pixels and
    # the lighting gradient spreads it over thousands of colours.
    "model": {"min_colors": 1000,
              "samples": [(382, 278, (99, 20, 20)), (419, 278, (20, 30, 99)),
                          (451, 401, (75, 15, 15)), (492, 401, (15, 23, 75))],
              "regions": {"quad": (380, 270, 260, 180)}},
    # Animated GR2 (anim_quad.gr2): same camera and lighting, drawn twice in
    # one frame at local time 0 (quad centred) and 1.0 (Bip01_arm shifted +100
    # along x).  Silhouette extends left (t=0 only) and right (t=1 only).
    # Exact samples: a navy checker cell of the t=0 copy (never overdrawn) and
    # of the t=1 copy (background in the no-motion negative control).
    "animation": {"min_colors": 1000,
                  "samples": [(370, 380, (16, 24, 79)), (735, 380, (16, 24, 80))],
                  "regions": {"early_lobe": (345, 340, 50, 60),
                              "late_lobe": (720, 355, 40, 50)}},
    # Scripted input: a probe window receives RunKeyDown(0x4B) / RunKeyUp /
    # RunMouseLeftButtonDown(300,240) / RunMouseLeftButtonUp through the real
    # CWindowManager dispatch; its Python handlers record the state and the
    # scenario raises (exit 3, SCRIPT-ERROR) on a mismatch.  When it passes,
    # draw_input() paints the green marker bar the golden pins.
    "input": {"min_colors": 2,
              "samples": [(512, 384, (38, 204, 127))],
              "regions": {"probe_bar": (312, 284, 400, 200)}},
}


# Strict schema for EXPECTATIONS (E07 P6): only these keys are allowed and
# every scenario in SCENARIOS must declare an entry; unknown keys, unknown
# scenarios and malformed samples/regions fail before anything runs.
EXPECTATION_KEYS = frozenset(("min_colors", "max_colors", "samples", "regions"))
FRAME_W, FRAME_H = 1024, 768   # pinned capture dimensions (1024x768 RGB)
# E07 D3: the client confines the E06 capture hook to a relative .tga basename
# under <run_dir>/captures (OPENMT2_TESTROOM_RUN_DIR).
CAPTURE_DIR = "captures"


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def validate_expectations(expectations=None, scenarios=None):
    """Return a list of schema errors (empty when the table is valid)."""
    exps = EXPECTATIONS if expectations is None else expectations
    scens = SCENARIOS if scenarios is None else scenarios
    errors = []
    if not isinstance(scens, (list, tuple)) or not scens:
        errors.append("SCENARIOS must be a non-empty list")
        scens = []
    seen = set()
    for s in scens:
        if not isinstance(s, str) or not s:
            errors.append("SCENARIOS entry %r is not a non-empty string" % (s,))
        elif s in seen:
            errors.append("SCENARIOS lists '%s' twice" % s)
        else:
            seen.add(s)
    if not isinstance(exps, dict):
        return errors + ["EXPECTATIONS must be a dict"]
    for name in exps:
        if name not in seen:
            errors.append("EXPECTATIONS has unknown scenario '%s' (not in SCENARIOS)" % name)
    for name in scens:
        if name not in exps:
            errors.append("scenario '%s' has no EXPECTATIONS entry" % name)
            continue
        exp = exps[name]
        if not isinstance(exp, dict) or not exp:
            errors.append("%s: expectations must be a non-empty dict" % name)
            continue
        for k in exp:
            if k not in EXPECTATION_KEYS:
                errors.append("%s: unknown expectation key '%s' (allowed: %s)"
                              % (name, k, ", ".join(sorted(EXPECTATION_KEYS))))
        for k in ("min_colors", "max_colors"):
            if k in exp and (not _is_int(exp[k]) or exp[k] < 0):
                errors.append("%s: %s must be a non-negative int" % (name, k))
        if ("min_colors" in exp and "max_colors" in exp and _is_int(exp["min_colors"])
                and _is_int(exp["max_colors"]) and exp["min_colors"] > exp["max_colors"]):
            errors.append("%s: min_colors > max_colors" % name)
        samples = exp.get("samples", [])
        if not isinstance(samples, (list, tuple)):
            errors.append("%s: samples must be a list" % name)
        else:
            for i, s in enumerate(samples):
                if not isinstance(s, (list, tuple)) or len(s) != 3:
                    errors.append("%s: sample[%d] must be (x, y, (r, g, b))" % (name, i))
                    continue
                x, y, rgb = s
                if not _is_int(x) or not _is_int(y) or not (0 <= x < FRAME_W and 0 <= y < FRAME_H):
                    errors.append("%s: sample[%d] pixel (%r, %r) outside the %dx%d frame"
                                  % (name, i, x, y, FRAME_W, FRAME_H))
                if (not isinstance(rgb, (list, tuple)) or len(rgb) != 3
                        or not all(_is_int(c) and 0 <= c <= 255 for c in rgb)):
                    errors.append("%s: sample[%d] colour %r is not 3 ints in 0..255" % (name, i, rgb))
        regions = exp.get("regions", {})
        if not isinstance(regions, dict):
            errors.append("%s: regions must be a dict of label -> (x, y, w, h)" % name)
        else:
            for label, box in regions.items():
                if not isinstance(label, str) or not label:
                    errors.append("%s: region label %r is not a non-empty string" % (name, label))
                    continue
                if (not isinstance(box, (list, tuple)) or len(box) != 4
                        or not all(_is_int(v) for v in box)):
                    errors.append("%s: region '%s' must be 4 ints (x, y, w, h)" % (name, label))
                    continue
                x, y, w, h = box
                if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > FRAME_W or y + h > FRAME_H:
                    errors.append("%s: region '%s' (%d,%d,%d,%d) is outside the %dx%d frame"
                                  % (name, label, x, y, w, h, FRAME_W, FRAME_H))
    return errors


def validate_run_dir(run_dir=None):
    """Validate the run directory handed to the client (E07 D3).

    The client writes the capture as a relative .tga basename under
    <run_dir>/captures, where run_dir is OPENMT2_TESTROOM_RUN_DIR.  The driver
    only hands out an absolute, existing, real directory (never a symlink,
    never / or $HOME) whose capture directory is not a symlink or a file.
    Returns an error string, or None when the directory is valid.
    """
    rd = RUN_DIR if run_dir is None else Path(run_dir)
    if not rd.is_absolute():
        return "run dir is not an absolute path: %s" % rd
    if rd.is_symlink():
        return "run dir is a symlink: %s" % rd
    if not rd.is_dir():
        return "run dir does not exist or is not a directory: %s" % rd
    if rd == Path("/") or rd == Path.home():
        return "refusing broad run dir: %s" % rd
    cap = rd / CAPTURE_DIR
    if cap.is_symlink():
        return "capture dir is a symlink: %s" % cap
    if cap.exists() and not cap.is_dir():
        return "capture path is not a directory: %s" % cap
    return None


def prepare():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "frames").mkdir(exist_ok=True)
    (RUN_DIR / "logs").mkdir(exist_ok=True)
    problem = validate_run_dir()
    if problem:
        sys.exit("e06_testroom: %s" % problem)
    # the client creates <run_dir>/captures itself; the driver only makes sure
    # it is a real directory before a run starts
    (RUN_DIR / CAPTURE_DIR).mkdir(exist_ok=True)
    if not LIB_REAL.exists():
        sys.exit("missing CPython 2.7 stdlib at %s (E06_STDLIB)" % LIB_REAL)
    for name, target in (("openmt2", BUILD), ("pack", PACK), ("runtime", RUNTIME)):
        link = RUN_DIR / name
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(target)
    lib = RUN_DIR / "lib"
    if lib.is_symlink() or lib.exists():
        lib.unlink()
    lib.symlink_to(LIB_REAL)
    # MapSetting.txt resolves TextureSet through the pack manager (loose
    # files are CWD-relative); the map fixture keeps it under
    # pack/testroom/textureset and Setting.txt names textureset/<file>.
    texlink = RUN_DIR / "textureset"
    if texlink.is_symlink() or texlink.exists():
        texlink.unlink()
    texset = PACK / "testroom" / "textureset"
    if texset.is_dir():
        texlink.symlink_to(texset)


def similarity(a_path, b_path):
    from PIL import Image, ImageChops
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    if a.size != b.size:
        return 0.0, {"size_mismatch": [list(a.size), list(b.size)]}
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = worst.histogram()
    total = a.size[0] * a.size[1]
    differing = sum(hist[TOLERANCE + 1:])
    return 100.0 * (total - differing) / total, {"differing_pixels": differing, "total_pixels": total}


def check_expectations(name, png):
    """Assert the rendered content, not just similarity to a stored picture."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    exp = EXPECTATIONS.get(name, {})
    colors = im.getcolors(maxcolors=1 << 24) or []
    problems = []
    samples = []
    if "min_colors" in exp and len(colors) < exp["min_colors"]:
        problems.append("only %d colour(s), expected >= %d" % (len(colors), exp["min_colors"]))
    if "max_colors" in exp and len(colors) > exp["max_colors"]:
        problems.append("%d colours, expected <= %d" % (len(colors), exp["max_colors"]))
    for x, y, want in exp.get("samples", []):
        want = tuple(want)
        got = tuple(im.getpixel((x, y)))
        delta = tuple(got[i] - want[i] for i in range(3))
        max_delta = max(abs(d) for d in delta)
        ok = max_delta <= SAMPLE_TOLERANCE
        samples.append({"pixel": [x, y], "expected": list(want), "actual": list(got),
                        "delta": list(delta), "max_delta": max_delta, "ok": ok})
        if not ok:
            problems.append("pixel (%d,%d) is %s, expected %s +/-%d per channel (delta %s)"
                            % (x, y, got, want, SAMPLE_TOLERANCE, delta))
    for label, (x, y, w, h) in exp.get("regions", {}).items():
        crop = im.crop((x, y, x + w, y + h))
        colours = crop.getcolors(maxcolors=1 << 24) or []
        # a region is blank when every pixel in it is still the clear colour
        if colours and len(colours) == 1 and colours[0][1] == tuple(BG):
            problems.append("region %s is still background" % label)
    return problems, samples


# N-08: every control the driver gives a child process is an EXPLICIT argument
# of that invocation, never inherited from the parent environment.  A child
# env starts as a copy of os.environ with all testroom control variables
# removed; only an explicitly requested control is added back.  This is what
# keeps OPENMT2_TESTROOM_FIXED_STEP / MUTATE out of legacy E06/E07 replays and
# launcher-style runs even when the operator's shell exports them.
CHILD_ENV_CONTROLS = (
    "OPENMT2_TESTROOM_FIXED_STEP", "OPENMT2_TESTROOM_MUTATE",
    "OPENMT2_TESTROOM_BREAK", "OPENMT2_TESTROOM_RENDER_FAULT",
    "OPENMT2_TESTROOM_SCENARIO", "OPENMT2_TESTROOM_SHOT",
    "OPENMT2_E07_MODE", "OPENMT2_E07_SEQUENCE", "OPENMT2_E07_MUTATE",
    "OPENMT2_E07_BREAK", "OPENMT2_E07_TICKS", "OPENMT2_E07_SHOT",
    "OPENMT2_E07_FAIL_AFTER_CREATE",
)


def child_env(controls=None):
    """Child environment with all testroom controls stripped, plus `controls`.

    `controls` values of None leave the variable unset.  Callers pass only the
    controls they intend this child to receive (fixed-step and mutate are set
    on the native child alone, the E06/E07 negative controls only on the
    specific legacy negative that asks for them).
    """
    env = dict(os.environ)
    for name in CHILD_ENV_CONTROLS:
        env.pop(name, None)
    for name, value in (controls or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = str(value)
    return env


def run_scenario(name, accept=False, mutate=False, break_=False, extra_env=None):
    """Legacy E06 scenario run.

    The legacy mutation/break negative controls are explicit arguments
    (`mutate=True`, `break_=True`), never read from the parent environment;
    `extra_env` exists only for the selftest that checks the pack's parsing of
    explicit control values.
    """
    from PIL import Image
    problem = validate_run_dir()
    if problem:
        print("e06_testroom: %s" % problem, file=sys.stderr)
        return {"scenario": name, "exit_code": -1, "timed_out": False, "seconds": 0.0,
                "screenshot": None, "script_errors": [], "callback_failures": [],
                "assertions": {"ok": False, "problems": [problem], "samples": []},
                "ok": False, "error": problem}
    # E07 D3 contract: a RELATIVE capture name, written by the client under
    # <run_dir>/captures inside the validated run dir (never an absolute path).
    shot_name = name + ".tga"
    shot = RUN_DIR / CAPTURE_DIR / shot_name
    if shot.is_symlink() or shot.exists():
        shot.unlink()
    log = RUN_DIR / "logs" / (name + ".log")
    controls = {
        "LD_LIBRARY_PATH": str(RUN_DIR / "runtime"),
        "OPENMT2_TESTROOM": "1",
        "OPENMT2_PYTHON_STDLIB": str(LIB_REAL),
        "OPENMT2_TESTROOM_SCENARIO": name,
        "OPENMT2_TESTROOM_RUN_DIR": str(RUN_DIR),
        "OPENMT2_TESTROOM_SHOT": shot_name,
    }
    if mutate:
        controls["OPENMT2_TESTROOM_MUTATE"] = "1"
    if break_:
        controls["OPENMT2_TESTROOM_BREAK"] = "1"
    if extra_env:
        controls.update(extra_env)
    env = child_env(controls)
    started = time.time()
    timed_out = False
    with open(log, "wb") as out:
        proc = subprocess.Popen(["./openmt2"], cwd=str(RUN_DIR), env=env, stdout=out, stderr=out,
                                start_new_session=True)
        try:
            proc.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            # only the process group this invocation created
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    log_text = log.read_text(errors="replace")
    script_errors = [l for l in log_text.splitlines() if ":: script call " in l]
    callback_failures = [l for l in log_text.splitlines() if "script callback failure" in l]
    res = {"scenario": name, "exit_code": proc.returncode, "timed_out": timed_out,
           "seconds": round(time.time() - started, 2), "screenshot": None,
           "script_errors": script_errors, "callback_failures": callback_failures}
    # E07 R1-04: re-validate the run dir AFTER the client exited, before
    # reading the capture.  captures/ must be a real directory (not a symlink,
    # not missing) and the capture itself must not be a symlink; a swap made
    # while the client ran makes the scenario red without reading outside.
    post_problem = validate_run_dir()
    cap = RUN_DIR / CAPTURE_DIR
    if post_problem is None:
        if not cap.is_dir():
            post_problem = "capture dir is not a real directory after the run: %s" % cap
    if post_problem is None and shot.is_symlink():
        post_problem = "capture is a symlink after the run: %s" % shot
    if post_problem is not None:
        res["error"] = post_problem
    png = None
    if post_problem is None and shot.exists():
        png = RUN_DIR / "frames" / (name + ".png")
        Image.open(shot).convert("RGB").save(png)
        colors = Image.open(png).convert("RGB").getcolors(maxcolors=1 << 24) or []
        res["screenshot"] = {"png": str(png), "bytes": shot.stat().st_size,
                             "capture": "%s/%s" % (CAPTURE_DIR, shot_name),
                             "distinct_colors": len(colors)}
        problems, samples = check_expectations(name, png)
        res["assertions"] = {"ok": not problems, "problems": problems,
                             "sample_tolerance": SAMPLE_TOLERANCE, "samples": samples}

    # Hard gates: a golden may only be written when every one of them passed
    # (process exit, timeout, script errors, callback failures, assertions).
    # Accept refusal is decided BEFORE any write.
    refusal = []
    if post_problem is not None:
        refusal.append(post_problem)
    if res["screenshot"] is None:
        refusal.append("no screenshot captured")
    if timed_out:
        refusal.append("timed out")
    if res["exit_code"] != 0:
        refusal.append("client exit code %s" % res["exit_code"])
    if script_errors:
        refusal.append("%d script error line(s)" % len(script_errors))
    if callback_failures:
        refusal.append("%d script callback failure line(s)" % len(callback_failures))
    if res["screenshot"] is not None and not res.get("assertions", {}).get("ok", False):
        refusal.append("assertions failed: %s" % "; ".join(res["assertions"].get("problems", [])))

    if accept:
        if refusal:
            res["golden"] = "refused: " + "; ".join(refusal)
        else:
            golden = GOLDEN_DIR / (name + ".png")
            GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
            Image.open(png).save(golden)
            res["golden"] = "written"
    elif png is not None:
        golden = GOLDEN_DIR / (name + ".png")
        if golden.exists():
            sim, extra = similarity(golden, png)
            res["similarity"] = round(sim, 3)
            res["matches_golden"] = sim >= MIN_SIMILARITY
            res["diff"] = extra
        else:
            res["matches_golden"] = False
            res["note"] = "no golden for %s" % name
    res["ok"] = (res["exit_code"] == 0 and not res["timed_out"] and res.get("screenshot") is not None
                 and res["assertions"]["ok"] and not callback_failures and not script_errors
                 and res.get("matches_golden", res.get("golden") == "written"))
    return res


# ===========================================================================
# E07 Stage B: the four automated 3C scenarios (c3_move, c3_camera, c3_anim,
# c3_interactive).
#
# Each scenario runs the real client in replay mode against a committed
# sequence (pack/testroom/sequences/<name>.json) and is validated on three
# independent fronts:
#   1. the deterministic trace the scene wrote to $RUN_DIR/state/<name>.json
#      (schema, sequence identity/hash, no wall clock or host path),
#   2. an independent kinematic model written from the documented rules (this
#      file, never the scene) replayed over the same sequence,
#   3. the rendered frames: named image checks and the one canonical golden.
# The scene asserts its own invariants too and records them as named
# assertions in the trace; the driver requires every one of them to pass.
#
# E07 Stage B2: all four c3 scenarios are part of the default run list and the
# E06 headless CI selection (9 E06 + 4 c3 = 13 scenarios per backend, 39 runs).
# SCENARIOS stays the nine E06 scenarios for EXPECTATIONS validation; c3 has
# its own C3_IMAGES / C3_CHECKPOINTS tables.
# ===========================================================================
C3_SCENARIOS = ["c3_move", "c3_camera", "c3_anim", "c3_interactive"]
C3_SEQUENCE_SCHEMA = "e07-3c-replay-1"
C3_TRACE_SCHEMA = "e07-3c-trace-1"
C3_SEQUENCE_DIR = "sequences"
C3_STATE_DIR = "state"
C3_DT = 1.0 / 30.0
C3_ENGINE_TIME_OFFSET = 1.0 / 60.0
C3_SCENE_ASSERTIONS = [
    "framebuffer_dims", "camera_lag_target", "camera_readback",
    "actor_transform_getter", "dispatch_observed_edges", "local_time_progression",
    "local_time_offset", "zero_motion_when_idle", "clip_follows_motion",
    "no_penetration", "contacts_match_clamping", "camera_limits", "replay_counts",
    "capture_schedule",
]
C3_FORBIDDEN_KEYS = frozenset((
    "timestamp", "wall_clock", "wallclock", "fps", "hostname", "host", "machine",
    "abs_path", "run_dir", "cwd", "date", "unix_time", "started_at", "elapsed",
    "duration_s", "now",
))
C3_TICK_KEYS = ("index", "dispatched", "dropped", "observed", "pointer", "held",
                "drag", "actor", "transform", "motion", "collision", "clip",
                "camera", "captures")


class C3Model(object):
    """Independent state machine of the replay scene (documented rules only).

    Constants and update order come from the design (D1/D5) and the Stage A2
    scene documentation: fixed 1/30 s tick, WASD relative to the camera yaw,
    Shift run 260 u/s else walk 120 u/s, yaw 0 faces -Y and turns at 540 deg/s
    to the movement direction (shortest angle), box footprint half extent 34
    with at most 4-unit substeps and axis-separated edge slide against the
    arena (-900,-700,900,700) and the two solid boxes, camera distance 900 /
    pitch 24 / rotation 0 / look height 95, Q/E +-90 deg/s, R/F +-60 deg/s,
    +/- zoom 1.4/s, drag 0.35 deg/px x and 0.25 deg/px y, clamps distance
    [300,1500] and pitch [-10,70], and the camera target lagging the actor by
    one frame.
    """

    DT = 1.0 / 30.0
    WALK_SPEED = 120.0
    RUN_SPEED = 260.0
    TURN_RATE = 540.0
    MOVE_SUBSTEP = 4.0
    ACTOR_HALF = 34.0
    ARENA_LIMIT = (-900.0, -700.0, 900.0, 700.0)
    SOLIDS = (("pillar_a", -420.0, 100.0, -260.0, 260.0),
              ("block_b", 240.0, -260.0, 420.0, -100.0))
    CAM_DISTANCE = 900.0
    CAM_DISTANCE_MIN = 300.0
    CAM_DISTANCE_MAX = 1500.0
    CAM_PITCH = 24.0
    CAM_PITCH_MIN = -10.0
    CAM_PITCH_MAX = 70.0
    CAM_ROTATION = 0.0
    CAM_LOOK_HEIGHT = 95.0
    CAM_ZOOM_RATE = 1.4
    CAM_ROT_RATE = 90.0
    CAM_PITCH_RATE = 60.0
    DRAG_ROT_PER_PX = 0.35
    DRAG_PITCH_PER_PX = 0.25
    DIK_Q, DIK_W, DIK_E, DIK_R = 0x10, 0x11, 0x12, 0x13
    DIK_A, DIK_S, DIK_D, DIK_F = 0x1E, 0x1F, 0x20, 0x21
    DIK_LSHIFT, DIK_RSHIFT = 0x2A, 0x36
    DIK_MINUS, DIK_EQUALS, DIK_SUBTRACT, DIK_ADD = 0x0C, 0x0D, 0x4A, 0x4E

    def __init__(self):
        self.held = {}
        self.drag = False
        self.drag_x = 0
        self.drag_y = 0
        self.pointer = (0, 0)
        self.pointer_known = False
        self.x = 0.0
        self.y = 0.0
        self.yaw = 0.0
        self.anim_time = 0.0
        self.motion_key = None
        self.moving = False
        self.applied_speed = 0.0
        self.contacts = []
        self.cam_distance = self.CAM_DISTANCE
        self.cam_pitch = self.CAM_PITCH
        self.cam_rotation = self.CAM_ROTATION
        self.center_applied = (0.0, 0.0)

    @staticmethod
    def angle_delta(delta):
        while delta > 180.0:
            delta -= 360.0
        while delta <= -180.0:
            delta += 360.0
        return delta

    @staticmethod
    def wrap_angle(angle):
        while angle > 360.0:
            angle -= 360.0
        while angle <= -360.0:
            angle += 360.0
        return angle

    @staticmethod
    def camera_eye(tgt, distance, pitch, rotation):
        tp = math.radians(pitch)
        tr = math.radians(rotation)
        horiz = distance * math.cos(tp)
        return (tgt[0] - horiz * math.sin(tr),
                tgt[1] - horiz * math.cos(tr),
                tgt[2] + distance * math.sin(tp))

    @classmethod
    def move_actor(cls, x, y, dx, dy):
        x0, y0, x1, y1 = cls.ARENA_LIMIT
        h = cls.ACTOR_HALF
        dist = math.hypot(dx, dy)
        steps = 1
        if dist > cls.MOVE_SUBSTEP:
            steps = int(math.ceil(dist / cls.MOVE_SUBSTEP))
        sx = dx / steps
        sy = dy / steps
        applied_x = 0.0
        applied_y = 0.0
        contacts = []

        def note(entry):
            if entry not in contacts:
                contacts.append(entry)

        for _step in range(steps):
            if sx != 0.0:
                nx = x + sx
                for pid, bx0, by0, bx1, by1 in cls.SOLIDS:
                    if y + h > by0 and y - h < by1 and nx + h > bx0 and nx - h < bx1:
                        if sx > 0.0:
                            nx = min(nx, bx0 - h)
                            note(pid + ".-x")
                        else:
                            nx = max(nx, bx1 + h)
                            note(pid + ".+x")
                clamped = nx
                if clamped < x0 + h:
                    clamped = x0 + h
                    note("arena.-x")
                elif clamped > x1 - h:
                    clamped = x1 - h
                    note("arena.+x")
                applied_x += clamped - x
                x = clamped
            if sy != 0.0:
                ny = y + sy
                for pid, bx0, by0, bx1, by1 in cls.SOLIDS:
                    if x + h > bx0 and x - h < bx1 and ny + h > by0 and ny - h < by1:
                        if sy > 0.0:
                            ny = min(ny, by0 - h)
                            note(pid + ".-y")
                        else:
                            ny = max(ny, by1 + h)
                            note(pid + ".+y")
                clamped = ny
                if clamped < y0 + h:
                    clamped = y0 + h
                    note("arena.-y")
                elif clamped > y1 - h:
                    clamped = y1 - h
                    note("arena.+y")
                applied_y += clamped - y
                y = clamped
        return x, y, applied_x, applied_y, contacts

    def dispatch(self, commands):
        edges = []
        for command in commands:
            name = command[0]
            if name == "key_down":
                self.held[int(command[1])] = True
                edges.append(["key_down", int(command[1])])
            elif name == "key_up":
                self.held.pop(int(command[1]), None)
                edges.append(["key_up", int(command[1])])
            elif name == "mouse_move":
                self.pointer = (int(command[1]), int(command[2]))
                self.pointer_known = True
            elif name == "mouse_left_down":
                self.pointer = (int(command[1]), int(command[2]))
                self.pointer_known = True
                self.drag = True
                self.drag_x, self.drag_y = self.pointer
                edges.append(["mouse_left_down", 0])
            elif name == "mouse_left_up":
                self.pointer = (int(command[1]), int(command[2]))
                self.pointer_known = True
                self.drag = False
                edges.append(["mouse_left_up", 0])
            elif name == "focus_lost":
                self.held.clear()
                self.drag = False
                edges.append(["focus_lost", 0])
            else:
                raise ValueError("unknown replay command %r" % (name,))
        return edges

    def step(self, edges):
        dt = self.DT
        rot = math.radians(self.cam_rotation)
        fx, fy = math.sin(rot), math.cos(rot)
        rx, ry = math.cos(rot), -math.sin(rot)
        ix = iy = 0.0
        if self.held.get(self.DIK_W):
            ix += fx
            iy += fy
        if self.held.get(self.DIK_S):
            ix -= fx
            iy -= fy
        if self.held.get(self.DIK_D):
            ix += rx
            iy += ry
        if self.held.get(self.DIK_A):
            ix -= rx
            iy -= ry
        norm = math.hypot(ix, iy)
        if norm > 0.0:
            ix /= norm
            iy /= norm
        running = bool(self.held.get(self.DIK_LSHIFT) or self.held.get(self.DIK_RSHIFT))
        speed = self.RUN_SPEED if running else self.WALK_SPEED
        self.moving = (ix != 0.0 or iy != 0.0)
        dx = dy = 0.0
        if self.moving:
            dx = ix * speed * dt
            dy = iy * speed * dt
            want_yaw = math.degrees(math.atan2(ix, -iy))
            delta = self.angle_delta(want_yaw - self.yaw)
            step = self.TURN_RATE * dt
            if delta > step:
                delta = step
            elif delta < -step:
                delta = -step
            self.yaw = self.wrap_angle(self.yaw + delta)
        attempted = (dx, dy)
        nx, ny, ax, ay, contacts = self.move_actor(self.x, self.y, dx, dy)
        self.x, self.y = nx, ny
        self.contacts = contacts
        self.applied_speed = math.hypot(ax, ay) / dt if dt > 0.0 else 0.0
        self.anim_time += dt
        wrapped = False
        if self.anim_time >= 600.0:
            self.anim_time -= 600.0
            wrapped = True
        want_key = 1 if self.moving else 0
        # a clip switch at a non-increasing local time blends the incoming clip
        # with the rest pose (D1): the wrap tick keeps the clip that is playing
        # and the switch is re-armed on the next, strictly increasing tick
        if not wrapped and want_key != self.motion_key:
            self.motion_key = want_key
        requested_time = self.anim_time
        if self.held.get(self.DIK_E):
            self.cam_rotation += self.CAM_ROT_RATE * dt
        if self.held.get(self.DIK_Q):
            self.cam_rotation -= self.CAM_ROT_RATE * dt
        if self.held.get(self.DIK_R):
            self.cam_pitch += self.CAM_PITCH_RATE * dt
        if self.held.get(self.DIK_F):
            self.cam_pitch -= self.CAM_PITCH_RATE * dt
        if self.held.get(self.DIK_EQUALS) or self.held.get(self.DIK_ADD):
            self.cam_distance /= (1.0 + self.CAM_ZOOM_RATE * dt)
        if self.held.get(self.DIK_MINUS) or self.held.get(self.DIK_SUBTRACT):
            self.cam_distance *= (1.0 + self.CAM_ZOOM_RATE * dt)
        mx, my = self.pointer
        if self.drag:
            ddx = mx - self.drag_x
            ddy = my - self.drag_y
            self.drag_x, self.drag_y = mx, my
            if ddx != 0 or ddy != 0:
                self.cam_rotation += ddx * self.DRAG_ROT_PER_PX
                self.cam_pitch += ddy * self.DRAG_PITCH_PER_PX
        self.cam_pitch = min(max(self.cam_pitch, self.CAM_PITCH_MIN), self.CAM_PITCH_MAX)
        self.cam_distance = min(max(self.cam_distance, self.CAM_DISTANCE_MIN),
                                self.CAM_DISTANCE_MAX)
        self.cam_rotation = self.wrap_angle(self.cam_rotation)
        target = (self.center_applied[0], self.center_applied[1], self.CAM_LOOK_HEIGHT)
        distance, pitch, rotation = self.cam_distance, self.cam_pitch, self.cam_rotation
        self.center_applied = (self.x, self.y)
        eye = self.camera_eye(target, distance, pitch, rotation)
        return {
            "observed": edges,
            "held": sorted(self.held.keys()),
            "drag": self.drag,
            "pointer": [mx, my],
            "pointer_known": self.pointer_known,
            "attempted": attempted,
            "applied": (ax, ay),
            "contacts": contacts,
            "x": self.x, "y": self.y, "yaw": self.yaw,
            "speed": self.applied_speed,
            "clip": self.motion_key if self.motion_key is not None else -1,
            "requested_time": requested_time,
            "observed_time": requested_time + C3_ENGINE_TIME_OFFSET,
            "target": [target[0], target[1]],
            "tangent": {"distance": distance, "pitch": pitch, "rotation": rotation},
            "eye": [eye[0], eye[1], eye[2]],
        }

    def replay(self, sequence):
        rows = []
        for entry in sequence["ticks"]:
            edges = self.dispatch(entry.get("commands", []))
            row = self.step(edges)
            row["index"] = entry["tick"]
            rows.append(row)
        row = self.step([])
        row["index"] = len(sequence["ticks"])
        rows.append(row)
        return rows


C3_CHECKPOINTS = {
    "c3_move": [
        # name, kind, spec  (values hand-derived from the frozen initial pose)
        ("initial_pose", "value", {"tick": 0, "path": ("actor",), "expected":
                                   {"x": 0.0, "y": 0.0, "yaw": 0.0, "speed": 0.0}, "tolerance": 1e-6}),
        ("walk_distance_10_ticks", "value", {"tick": 10, "path": ("actor", "y"),
                                             "expected": 40.0, "tolerance": 1e-3}),
        ("walk_yaw_shortest_turn", "value", {"tick": 10, "path": ("actor", "yaw"),
                                             "expected": 180.0, "tolerance": 0.05, "angle": True}),
        ("walk_speed", "value", {"tick": 10, "path": ("actor", "speed"),
                                 "expected": 120.0, "tolerance": 1e-3}),
        ("release_zero_motion", "range", {"ticks": [11, 13], "path": ("motion", "applied"),
                                          "expected": [0.0, 0.0], "tolerance": 1e-9}),
        ("release_holds_position", "range", {"ticks": [11, 13], "path": ("actor", "y"),
                                             "expected": 40.0, "tolerance": 1e-3}),
        ("strafe_distance", "value", {"tick": 18, "path": ("actor",),
                                      "expected": {"x": 20.0, "y": 40.0, "yaw": 90.0},
                                      "tolerance": 1e-2, "angle": True}),
        ("reverse_distance", "value", {"tick": 23, "path": ("actor",),
                                       "expected": {"x": 20.0, "y": 20.0, "yaw": 0.0},
                                       "tolerance": 1e-2, "angle": True}),
        ("walk_west_distance", "value", {"tick": 113, "path": ("actor",),
                                         "expected": {"x": -340.0, "y": 20.0, "yaw": -90.0},
                                         "tolerance": 1e-2, "angle": True}),
        ("run_distance_per_tick", "value", {"tick": 118, "path": ("actor", "y"),
                                            "expected": 63.333333, "tolerance": 1e-3}),
        ("run_speed", "value", {"tick": 118, "path": ("actor", "speed"),
                                "expected": 260.0, "tolerance": 1e-3}),
        ("contact_attempted_vs_applied", "value", {"tick": 119, "path": ("motion",),
                                                   "expected": {"attempted": [0.0, 8.666667],
                                                                "applied": [0.0, 2.666667]},
                                                   "tolerance": 1e-3}),
        ("contact_id_and_face", "list", {"tick": 119, "path": ("collision", "contacts"),
                                         "expected": ["pillar_a.-y"]}),
        ("contact_clamped", "range", {"ticks": [120, 123], "path": ("motion", "applied"),
                                      "expected": [0.0, 0.0], "tolerance": 1e-9}),
        ("contact_face_held", "range", {"ticks": [120, 123], "path": ("collision", "contacts"),
                                        "expected": ["pillar_a.-y"]}),
        # the actor stays on the -y face while it is pressed against it; the
        # tail of the sequence walks around the pillar (x < -454) and legally
        # reaches y > 66 there, so this is the contact window, not a global max
        ("no_penetration_behind_face", "range", {"ticks": [119, 123], "path": ("actor", "y"),
                                                 "expected": 66.0, "tolerance": 1e-6}),
        ("run_applied_sum", "sum", {"ticks": [114, 123], "path": ("motion", "applied"),
                                    "index": 1, "expected": 46.0, "tolerance": 1e-3}),
        ("escape_face", "value", {"tick": 133, "path": ("actor",),
                                  "expected": {"x": -340.0, "y": 38.0}, "tolerance": 1e-3}),
        ("escape_contacts_clear", "list", {"tick": 133, "path": ("collision", "contacts"),
                                           "expected": []}),
        ("final_position", "value", {"tick": 144, "path": ("actor", "y"),
                                     "expected": 58.0, "tolerance": 1e-3}),
        ("final_stopped", "value", {"tick": 144, "path": ("actor", "speed"),
                                    "expected": 0.0, "tolerance": 1e-9}),
        # the tail presses W (17) once more (tick 179, released 195) and holds
        # Shift (42) for the run to the arena corner (195 -> 322)
        ("edge_count_W", "edges", {"key": 17, "down": 4, "up": 4}),
        ("edge_count_shift", "edges", {"key": 42, "down": 2, "up": 2}),
        # --- E07-R2-06: two anchors that do not come from the controller's
        # code path.  Both are paper arithmetic from ARENA_LIMIT (-900,-700,
        # 900,700), ACTOR_HALF (34), MOVE_SUBSTEP (4), the fixed 1/30 s tick
        # and the documented speeds (walk 120, run 260 u/s), never from the
        # trace or from either implementation:
        #
        # (a) edge slide.  Walk A from x=-340 for 33 ticks at 120/30 = 4 u/tick
        #     -> x = -340 - 132 = -472 (tick 177); walk W 4 ticks -> y = 58 + 16
        #     = 74 (tick 182, the footprint now overlaps pillar_a in y: 74+34 >
        #     100); diagonal W+D -> 120/30/sqrt(2) = 2.828427 per axis.  The
        #     pillar_a -x face is at x = -420 - 34 = -454.  From -472 the
        #     diagonal crosses it on the 7th tick (k > 18/2.828427 = 6.364):
        #     tick 189 clamps x to -454 (applied_x = -454 + 455.029437 =
        #     1.029437) and tick 190 is a full slide: applied = (0, 2.828427),
        #     y = 74 + 8*2.828427 = 96.627417.  y keeps its full diagonal step
        #     for 12 ticks in total: tick 194 y = 74 + 12*2.828427 = 107.941125.
        ("edge_slide_diag_step", "value", {"tick": 190, "path": ("motion", "applied", 1),
                                           "expected": 2.828427, "tolerance": 1e-3}),
        ("edge_slide_clamp_x", "value", {"tick": 190, "path": ("actor", "x"),
                                         "expected": -454.0, "tolerance": 1e-6}),
        ("edge_slide_clamp_y", "value", {"tick": 190, "path": ("actor", "y"),
                                         "expected": 96.627417, "tolerance": 1e-3}),
        ("edge_slide_zero_x_step", "value", {"tick": 190, "path": ("motion", "applied", 0),
                                             "expected": 0.0, "tolerance": 1e-9}),
        ("edge_slide_contact_face", "list", {"tick": 190, "path": ("collision", "contacts"),
                                             "expected": ["pillar_a.-x"]}),
        ("edge_slide_contact_window", "range", {"ticks": [189, 194],
                                                "path": ("collision", "contacts"),
                                                "expected": ["pillar_a.-x"]}),
        ("edge_slide_y_full", "value", {"tick": 194, "path": ("actor", "y"),
                                        "expected": 107.941125, "tolerance": 1e-3}),
        # (b) arena corner clamp.  Run S+A from (-454, 107.941125): 260/30/
        #     sqrt(2) = 6.128259 per axis.  The arena limits are x = -900 + 34
        #     = -866 and y = -700 + 34 = -666.  y covers 107.941125 + 666 =
        #     773.941125 units, which needs 773.941125/6.128259 = 126.29 run
        #     ticks from tick 195 -> tick 321 (x clamps earlier, at tick 262).
        #     On tick 321 the run step (8.666667 = ceil(8.669/4) = 3 substeps
        #     of 2.042753 per axis) crosses the limit in the first substep:
        #     the remaining -1.780520 (-664.219480 -> -666) is all that applies,
        #     so applied = (0, -1.780520) with both faces reported.  The corner
        #     is then held to tick 325 with no keys held.
        ("arena_corner_position", "value", {"tick": 321, "path": ("actor",),
                                            "expected": {"x": -866.0, "y": -666.0},
                                            "tolerance": 1e-6}),
        ("arena_corner_contacts", "list", {"tick": 321, "path": ("collision", "contacts"),
                                           "expected": ["arena.-x", "arena.-y"]}),
        ("arena_corner_applied_y", "value", {"tick": 321, "path": ("motion", "applied", 1),
                                             "expected": -1.78052, "tolerance": 1e-3}),
        ("arena_corner_applied_x", "value", {"tick": 321, "path": ("motion", "applied", 0),
                                             "expected": 0.0, "tolerance": 1e-9}),
        ("arena_corner_hold", "range", {"ticks": [322, 325], "path": ("actor", "y"),
                                        "expected": -666.0, "tolerance": 1e-6}),
    ],
    "c3_camera": [
        ("hover_no_orbit", "range", {"ticks": [1, 2], "path": ("camera", "observed", "rotation"),
                                     "expected": 0.0, "tolerance": 1e-6}),
        ("hover_pitch_unchanged", "range", {"ticks": [1, 2], "path": ("camera", "observed", "pitch"),
                                            "expected": 24.0, "tolerance": 0.01}),
        ("drag_orbit_signed", "value", {"tick": 4, "path": ("camera", "observed", "rotation"),
                                        "expected": -52.5, "tolerance": 0.01, "angle": True}),
        ("drag_pitch_signed", "value", {"tick": 6, "path": ("camera", "observed", "pitch"),
                                        "expected": 49.0, "tolerance": 0.01}),
        ("release_then_hover_no_orbit", "value", {"tick": 8, "path": ("camera", "observed"),
                                                  "expected": {"rotation": -52.5, "pitch": 49.0},
                                                  "tolerance": 0.01, "angle": True}),
        ("release_drag_cleared", "value", {"tick": 8, "path": ("drag",),
                                           "expected": 0, "tolerance": 0}),
        ("move_both_axes", "value", {"tick": 18, "path": ("actor",),
                                     "expected": {"x": -5.221048, "y": 39.657842},
                                     "tolerance": 1e-3}),
        ("follow_target_one_frame_lag", "value", {"tick": 19, "path": ("camera", "observed", "target"),
                                                  "expected": [-5.221048, 39.657842, 95.0],
                                                  "tolerance": 1e-3}),
        ("rotate_key_signed", "value", {"tick": 27, "path": ("camera", "observed", "rotation"),
                                        "expected": -67.5, "tolerance": 0.01, "angle": True}),
        ("pitch_limit_hit", "range", {"ticks": [40, 43], "path": ("camera", "observed", "pitch"),
                                      "expected": 70.0, "tolerance": 0.01}),
        ("zoom_out_distance", "value", {"tick": 53, "path": ("camera", "observed", "distance"),
                                        "expected": 1420.125, "tolerance": 0.05}),
        ("zoom_in_distance", "value", {"tick": 61, "path": ("camera", "observed", "distance"),
                                       "expected": 1130.536, "tolerance": 0.05}),
        ("eye_relative_to_target", "value", {"tick": 21, "path": ("camera", "observed", "eye"),
                                             "expected": [463.2169, -319.7873, 774.2386],
                                             "tolerance": 0.05}),
    ],
    "c3_anim": [
        ("idle_pinned_clip", "range", {"ticks": [0, 34], "path": ("clip", "key"),
                                       "expected": 0, "tolerance": 0}),
        ("idle_pinned_position", "range", {"ticks": [0, 34], "path": ("actor",),
                                           "expected": {"x": 0.0, "y": 0.0, "speed": 0.0},
                                           "tolerance": 1e-9}),
        ("transition_clip_move", "value", {"tick": 35, "path": ("clip", "key"),
                                           "expected": 1, "tolerance": 0}),
        ("transition_time_no_reset", "value", {"tick": 35, "path": ("clip", "requested_time"),
                                               "expected": 1.2, "tolerance": 1e-5}),
        ("mid_cycle_tick_39", "value", {"tick": 39, "path": ("clip",),
                                        "expected": {"key": 1, "requested_time": 1.333333},
                                        "tolerance": 1e-5}),
        ("mid_cycle_tick_46", "value", {"tick": 46, "path": ("clip",),
                                        "expected": {"key": 1, "requested_time": 1.566667},
                                        "tolerance": 1e-5}),
        ("return_to_idle_clip", "value", {"tick": 50, "path": ("clip",),
                                          "expected": {"key": 0, "requested_time": 1.7},
                                          "tolerance": 1e-5}),
        ("return_to_idle_position", "value", {"tick": 50, "path": ("actor",),
                                              "expected": {"y": -60.0, "speed": 0.0},
                                              "tolerance": 1e-3}),
        ("post_idle_clip", "range", {"ticks": [50, 55], "path": ("clip", "key"),
                                     "expected": 0, "tolerance": 0}),
        ("capture_clip_idle_start", "capture_clip", {"capture": "idle_start", "expected": 0}),
        ("capture_clip_idle_late", "capture_clip", {"capture": "idle_late", "expected": 0}),
        ("capture_clip_move_mid1", "capture_clip", {"capture": "move_mid1", "expected": 1}),
        ("capture_clip_move_mid2", "capture_clip", {"capture": "move_mid2", "expected": 1}),
        ("capture_clip_idle_back", "capture_clip", {"capture": "idle_back", "expected": 0}),
    ],
    "c3_interactive": [
        ("counts_updates", "doc", {"path": ("counts", "updates"),
                                   "expected": 33, "tolerance": 0}),
        ("counts_renders", "doc", {"path": ("counts", "renders"),
                                   "expected": 34, "tolerance": 0}),
        ("counts_captures", "doc", {"path": ("counts", "captures"),
                                    "expected": 3, "tolerance": 0}),
        ("exit_reason_sequence", "doc", {"path": ("exit", "reason"),
                                         "expected": "sequence", "tolerance": 0}),
        ("walk_tick_8", "value", {"tick": 8, "path": ("actor",),
                                  "expected": {"y": 32.0, "yaw": 144.0},
                                  "tolerance": 1e-2, "angle": True}),
        ("release_tick_10", "value", {"tick": 10, "path": ("actor",),
                                      "expected": {"y": 36.0, "speed": 0.0},
                                      "tolerance": 1e-3}),
        ("drag_orbit_tick_13", "value", {"tick": 13, "path": ("camera", "observed", "rotation"),
                                         "expected": -21.0, "tolerance": 0.01, "angle": True}),
        ("drag_pitch_tick_14", "value", {"tick": 14, "path": ("camera", "observed", "pitch"),
                                         "expected": 33.0, "tolerance": 0.01}),
        ("reverse_tick_27", "value", {"tick": 27, "path": ("actor",),
                                      "expected": {"x": 12.901213, "y": 2.391096, "yaw": 21.0},
                                      "tolerance": 1e-2, "angle": True}),
    ],
}

# Image checks per capture (all measured on the GL reference frame and
# re-derived by the driver on every run):
#   samples: exact pixel probes checked with SAMPLE_TOLERANCE (flat prop
#            colours, +/-1 LSB cross-backend)
#   actor_min_px / marker_min_px / marker_max_px: colour-class pixel counts
#            (actor = the tile red/blue families under the omni light, marker =
#            the flat landmark colour 219,204,71)
#   centroid shift: fixed-landmark shift between two captures
C3_IMAGES = {
    "c3_move": {
        "golden_capture": "contact",
        "captures": {
            "walk_done": {"samples": [(512, 600, (76, 81, 96)), (2, 2, (25, 30, 40))],
                          "actor_min_px": 8000, "marker_max_px": 0},
            "contact": {"samples": [(512, 600, (76, 81, 96)), (640, 600, (76, 81, 96))],
                        "actor_min_px": 8000, "marker_min_px": 12000},
            "end": {"samples": [(512, 600, (76, 81, 96))],
                    "actor_min_px": 8000, "marker_min_px": 12000},
        },
        "relations": [],
    },
    "c3_camera": {
        "golden_capture": "orbit",
        "captures": {
            "hover": {"samples": [(512, 600, (76, 81, 96))],
                      "actor_min_px": 8000, "marker_max_px": 0},
            "orbit": {"samples": [(512, 600, (66, 142, 91))],
                      "actor_min_px": 6000, "marker_min_px": 7000},
            "orbit_pitch": {"samples": [(512, 600, (76, 81, 96))],
                            "actor_min_px": 5000, "marker_min_px": 8000},
            "moved": {"samples": [(512, 600, (76, 81, 96))],
                      "actor_min_px": 5000, "marker_min_px": 8000},
            "turn": {"samples": [(512, 600, (76, 81, 96))],
                     "actor_min_px": 4000, "marker_min_px": 6000},
            "zoom": {"samples": [(512, 600, (76, 81, 96))],
                     "actor_min_px": 1200, "marker_min_px": 2500},
        },
        # fixed landmark shift: same pitch (49), only the Q rotation changed
        # (-52.5 -> -67.5 deg) moved marker_w 93.5 px to the right
        "relations": [{"name": "landmark_shift_right", "from": "orbit_pitch",
                       "to": "turn", "axis": "marker_centroid_x", "min_delta": 60.0}],
    },
    "c3_anim": {
        "golden_capture": "move_mid2",
        # E07-RF2: each capture also probes one flat pixel inside the lit actor
        # quad (interior of a tile texel, stable +-1 LSB across GL/VK/GLES).
        # The colour-class floor alone only counts pixels; the exact probe pins
        # the lit colour of all three channels, so a single channel that stops
        # being lit (the RF c3_anim green-channel flake) fails on the capture.
        # Re-derivation: the five actor sample tuples must be re-derived if a
        # c3_anim golden is ever re-promoted.
        "captures": {
            "idle_start": {"samples": [(512, 600, (76, 81, 96)), (508, 389, (59, 12, 12))],
                           "actor_min_px": 8000, "marker_max_px": 0},
            "idle_late": {"samples": [(512, 600, (76, 81, 96)), (508, 390, (12, 19, 62))],
                          "actor_min_px": 8000, "marker_max_px": 0},
            "move_mid1": {"samples": [(512, 600, (76, 81, 96)), (513, 390, (11, 17, 57))],
                          "actor_min_px": 8000, "marker_max_px": 0},
            "move_mid2": {"samples": [(512, 600, (76, 81, 96)), (508, 390, (54, 11, 11))],
                          "actor_min_px": 8000, "marker_max_px": 0},
            "idle_back": {"samples": [(512, 600, (76, 81, 96)), (508, 388, (53, 11, 11))],
                          "actor_min_px": 8000, "marker_max_px": 0},
        },
        "relations": [
            # idle clip: the bone rises 0 -> 16 units in z over 1.2 s, so the
            # actor silhouette moves up by ~15 px between local time 1/30 and
            # 1.133 (the two fixed idle captures)
            {"name": "idle_pose_rises", "from": "idle_start", "to": "idle_late",
             "axis": "centroid_y", "max_delta": -10.0},
            # move clip: the bone x curve (-42 -> +42 over 0.8 s) puts the quad
            # at local phase 0.533 (tick 39) vs 0.767 (tick 46), 24.5 units
            # apart = ~25 px on screen
            {"name": "move_poses_differ", "from": "move_mid1", "to": "move_mid2",
             "axis": "centroid_x", "abs_min_delta": 12.0},
            # back at idle, same world position: the silhouette matches the
            # first idle capture (post-idle frame is not a mid-stride frame)
            {"name": "idle_back_matches_idle_start", "from": "idle_start", "to": "idle_back",
             "axis": "bbox_origin", "abs_max_delta": 6.0},
        ],
    },
    "c3_interactive": {
        "golden_capture": "orbit",
        "captures": {
            "walk": {"samples": [(512, 600, (76, 81, 96))],
                     "actor_min_px": 8000, "marker_max_px": 0},
            "orbit": {"samples": [(512, 600, (76, 81, 96))],
                      "actor_min_px": 7000, "marker_min_px": 2000},
            "reverse": {"samples": [(512, 600, (76, 81, 96))],
                        "actor_min_px": 8000, "marker_min_px": 4000},
        },
        "relations": [],
    },
}

C3_LOG_CHECKS = {
    "c3_interactive": {
        "init_lines": 1, "loop_enter": 1, "loop_exit": 1,
        "trace_lines": 1, "done_lines": 1, "min_tick_lines": 30,
    },
}

# Similarity / sample floors per c3 scenario.  Rule: the E06 floors apply
# unchanged (TOLERANCE=2 per channel, MIN_SIMILARITY=99.5 % of pixels,
# SAMPLE_TOLERANCE=1 LSB on the exact probes).  Every c3 frame is flat-coloured
# (no text, no glyph-edge blend); measured in Stage B2: same-backend re-run is
# bit-identical (0 differing pixels, 100.000 %) and every backend (VK, GLES)
# matches the GL golden at 100.000 % (0 differing pixels).  The floors stay at
# the E06 values, never lowered.
C3_FLOORS = {
    "rule": ("TOLERANCE=%d per channel, MIN_SIMILARITY=%.1f %%, SAMPLE_TOLERANCE=%d LSB; "
             "observed same-backend re-run and cross-backend floor: 100.000 %% / 0 px" % (
                 TOLERANCE, MIN_SIMILARITY, SAMPLE_TOLERANCE)),
}


def c3_path(node, path):
    cur = node
    for key in path:
        if isinstance(cur, dict):
            if key not in cur:
                raise KeyError("missing key %r" % (key,))
            cur = cur[key]
        elif isinstance(cur, list):
            cur = cur[key]
        else:
            raise KeyError("cannot index %r" % (cur,))
    return cur


def c3_scan_forbidden(node, problems, where="$"):
    """Fail on wall-clock or host-path fields in the deterministic trace."""
    if isinstance(node, dict):
        for key in node:
            if str(key).lower() in C3_FORBIDDEN_KEYS:
                problems.append("%s.%s: forbidden key in the deterministic trace" % (where, key))
            c3_scan_forbidden(node[key], problems, "%s.%s" % (where, key))
    elif isinstance(node, list):
        for index, item in enumerate(node):
            c3_scan_forbidden(item, problems, "%s[%d]" % (where, index))
    elif isinstance(node, str):
        if node.startswith("/") or (len(node) > 1 and node[1] == ":" and node[0].isalpha()):
            problems.append("%s: absolute path in the trace (%r)" % (where, node))
        elif RUN_DIR is not None and str(RUN_DIR) in node:
            problems.append("%s: host run dir path in the trace" % where)


def c3_sequence_paths(name):
    """Committed sequence for a scenario: manifest entry + pack checksum."""
    seq_name = name + ".json"
    problems = []
    manifest = PACK / "testroom" / "manifest"
    if not manifest.is_file():
        return None, None, ["pack manifest not found: %s" % manifest]
    listed = None
    for line in manifest.read_text(errors="replace").splitlines():
        line = line.strip()
        if line.startswith("sequences") and "=" in line:
            key, value = line.split("=", 1)
            if key.strip() == "sequences":
                listed = value.split()
    if not listed:
        problems.append("pack manifest has no sequences line")
    elif seq_name not in listed:
        problems.append("sequence %s is not listed in the pack manifest" % seq_name)
    seq_file = PACK / "testroom" / C3_SEQUENCE_DIR / seq_name
    if not seq_file.is_file():
        problems.append("sequence file not found: %s" % seq_file)
        return seq_file, None, problems
    digest = hashlib.sha256(seq_file.read_bytes()).hexdigest()
    sums = HARNESS / "ci" / "pack.SHA256SUMS"
    if not sums.is_file():
        problems.append("pack checksum manifest missing: %s" % sums)
    else:
        rel = "testroom/sequences/" + seq_name
        found = None
        for line in sums.read_text(errors="replace").splitlines():
            parts = line.split()
            if len(parts) == 2:
                if parts[1].lstrip("*") == rel:
                    found = parts[0]
        if found is None:
            problems.append("sequence %s has no ci/pack.SHA256SUMS entry" % seq_name)
        elif found != digest:
            problems.append("sequence sha256 %s != ci/pack.SHA256SUMS %s" % (digest, found))
    return seq_file, digest, problems


def validate_c3_trace(doc, scenario, sequence, seq_sha):
    """Independent validation of the D6 trace schema and identity."""
    problems = []
    if not isinstance(doc, dict):
        return ["trace is not a JSON object"]
    if doc.get("schema") != C3_TRACE_SCHEMA:
        problems.append("trace schema %r is not %r" % (doc.get("schema"), C3_TRACE_SCHEMA))
    if doc.get("scenario") != scenario:
        problems.append("trace scenario %r is not %r" % (doc.get("scenario"), scenario))
    info = doc.get("sequence") or {}
    expect_id = "pack/testroom/sequences/" + scenario + ".json"
    if info.get("id") != expect_id:
        problems.append("trace sequence id %r is not %r" % (info.get("id"), expect_id))
    if info.get("sha256") != seq_sha:
        problems.append("trace sequence sha256 != committed sequence (%r)" % (info.get("sha256"),))
    try:
        dt = float(doc.get("dt"))
    except (TypeError, ValueError):
        dt = -1.0
    if abs(dt - C3_DT) > 1e-6:
        problems.append("trace dt %r is not 1/30 s" % (doc.get("dt"),))
    if doc.get("framebuffer") != [FRAME_W, FRAME_H]:
        problems.append("trace framebuffer %r is not %dx%d" % (doc.get("framebuffer"), FRAME_W, FRAME_H))
    if doc.get("mode") != "replay":
        problems.append("trace mode %r is not replay" % (doc.get("mode"),))
    ticks = doc.get("ticks")
    if not isinstance(ticks, list) or len(ticks) != len(sequence["ticks"]) + 1:
        problems.append("trace has %s ticks, expected %d (sequence + terminal)"
                        % (len(ticks) if isinstance(ticks, list) else None,
                           len(sequence["ticks"]) + 1))
    else:
        for index, rec in enumerate(ticks):
            if not isinstance(rec, dict):
                problems.append("tick %d is not an object" % index)
                continue
            if rec.get("index") != index:
                problems.append("tick %d declares index %r" % (index, rec.get("index")))
            for key in C3_TICK_KEYS:
                if key not in rec:
                    problems.append("tick %d has no %r" % (index, key))
            cam = rec.get("camera") or {}
            for key in ("requested", "observed", "lagged_target"):
                if key not in cam:
                    problems.append("tick %d camera has no %r" % (index, key))
    counts = doc.get("counts") or {}
    if counts.get("ticks") != len(sequence["ticks"]) + 1:
        problems.append("trace counts.ticks %r" % (counts.get("ticks"),))
    if counts.get("updates") != len(sequence["ticks"]) + 1:
        problems.append("trace counts.updates %r" % (counts.get("updates"),))
    if counts.get("renders") != len(sequence["ticks"]) + 2:
        problems.append("trace counts.renders %r" % (counts.get("renders"),))
    if counts.get("captures") != len(sequence.get("captures", [])):
        problems.append("trace counts.captures %r" % (counts.get("captures"),))
    if counts.get("dropped") != 0:
        problems.append("trace counts.dropped %r (a negative control is not a valid run)"
                        % (counts.get("dropped"),))
    # capture alignment: the trace schedule must be the sequence schedule
    want_caps = [{"tick": entry["tick"], "id": entry["id"], "name": entry["name"]}
                 for entry in sequence.get("captures", [])]
    if doc.get("captures") != want_caps:
        problems.append("trace capture schedule %r != sequence %r" % (doc.get("captures"), want_caps))
    exit_info = doc.get("exit") or {}
    if exit_info.get("reason") != "sequence":
        problems.append("trace exit reason %r is not sequence" % (exit_info.get("reason"),))
    if exit_info.get("failed"):
        problems.append("trace exit failed assertions: %r" % (exit_info.get("failed"),))
    c3_scan_forbidden(doc, problems)
    # the scene's named assertions: all present, all pass
    assertions = doc.get("assertions")
    if not isinstance(assertions, list) or not assertions:
        problems.append("trace has no named assertions")
    else:
        seen = {}
        for item in assertions:
            if not isinstance(item, dict) or not item.get("name"):
                problems.append("malformed assertion entry %r" % (item,))
                continue
            seen[item["name"]] = item
            for key in ("expected", "actual", "tolerance", "pass"):
                if key not in item:
                    problems.append("assertion %s has no %r" % (item["name"], key))
        for name in C3_SCENE_ASSERTIONS:
            if name not in seen:
                problems.append("required scene assertion %r missing" % name)
            elif seen[name].get("pass") is not True:
                problems.append("scene assertion %r failed: actual=%r"
                                % (name, seen[name].get("actual")))
    return problems


def c3_compare_model(doc, rows):
    """Compare every trace tick with the independent model (documented rules)."""
    problems = []
    ticks = doc.get("ticks") or []
    if len(rows) != len(ticks):
        return ["model produced %d ticks, trace has %d" % (len(rows), len(ticks))]
    for index, (want, got) in enumerate(zip(rows, ticks)):
        issues = []
        actor = got.get("actor") or {}
        for key in ("x", "y", "yaw", "speed"):
            if abs(float(want[key]) - float(actor.get(key, 1e9))) > 1e-3:
                issues.append("%s want %.6f got %r" % (key, want[key], actor.get(key)))
        motion = got.get("motion") or {}
        for name, key in (("attempted", "attempted"), ("applied", "applied")):
            got_vec = motion.get(name) or [1e9, 1e9]
            for j in (0, 1):
                if abs(want[key][j] - float(got_vec[j])) > 1e-3:
                    issues.append("%s[%d] want %.6f got %r" % (name, j, want[key][j], got_vec[j]))
        contacts = (got.get("collision") or {}).get("contacts")
        if list(want["contacts"]) != list(contacts or []):
            issues.append("contacts want %s got %s" % (want["contacts"], contacts))
        clip = got.get("clip") or {}
        if clip.get("key") != want["clip"]:
            issues.append("clip want %d got %r" % (want["clip"], clip.get("key")))
        if abs(want["requested_time"] - float(clip.get("requested_time", -1))) > 1e-5:
            issues.append("requested_time want %.6f got %r" % (want["requested_time"],
                                                               clip.get("requested_time")))
        # the engine advances the clip clock by its own frame step (16-17 ms at
        # 60 Hz); the trace records it at 10 ms resolution
        obs_offset = clip.get("observed_offset")
        if obs_offset is None or abs(float(obs_offset) - C3_ENGINE_TIME_OFFSET) > 0.011:
            issues.append("observed_offset want ~%.3f got %r" % (C3_ENGINE_TIME_OFFSET, obs_offset))
        want_obs_time = round(want["requested_time"] + C3_ENGINE_TIME_OFFSET, 2)
        if abs(want_obs_time - float(clip.get("observed_time", -1))) > 0.011:
            issues.append("observed_time want ~%.2f got %r" % (want_obs_time,
                                                               clip.get("observed_time")))
        cam = got.get("camera") or {}
        req = cam.get("requested") or {}
        obs = cam.get("observed") or {}
        for key in ("distance", "pitch", "rotation"):
            if abs(want["tangent"][key] - float(req.get(key, 1e9))) > 0.01:
                issues.append("requested.%s want %.4f got %r" % (key, want["tangent"][key],
                                                                 req.get(key)))
        for j, axis in ((0, "x"), (1, "y")):
            if abs(want[axis] - float((req.get("target") or [1e9])[j])) > 1e-3:
                issues.append("requested.target[%d] want %.4f got %r"
                              % (j, want[axis], req.get("target")))
            if abs(want["target"][j] - float((obs.get("target") or [1e9])[j])) > 0.01:
                issues.append("observed.target[%d] want %.4f got %r"
                              % (j, want["target"][j], obs.get("target")))
            if abs(want["eye"][j] - float((obs.get("eye") or [1e9])[j])) > 0.01:
                issues.append("observed.eye[%d] want %.4f got %r"
                              % (j, want["eye"][j], obs.get("eye")))
        if abs(want["eye"][2] - float((obs.get("eye") or [0, 0, 1e9])[2])) > 0.01:
            issues.append("observed.eye[2] want %.4f got %r" % (want["eye"][2], obs.get("eye")))
        if list(want["held"]) != list(got.get("held") or []):
            issues.append("held want %s got %r" % (want["held"], got.get("held")))
        if int(want["drag"]) != int(got.get("drag", -1)):
            issues.append("drag want %d got %r" % (want["drag"], got.get("drag")))
        if want.get("pointer_known") and list(want["pointer"]) != list(got.get("pointer") or []):
            issues.append("pointer want %s got %r" % (want["pointer"], got.get("pointer")))
        if [list(e) for e in want["observed"]] != [list(e) for e in got.get("observed") or []]:
            issues.append("observed edges want %s got %r" % (want["observed"], got.get("observed")))
        if issues:
            problems.append("tick %d: %s" % (index, "; ".join(issues)))
            if len(problems) >= 12:
                break
    return problems


def c3_check_checkpoints(doc, name):
    """Evaluate the hand-derived named checkpoints against the trace."""
    ticks = doc.get("ticks") or []
    results = []
    for cname, kind, spec in C3_CHECKPOINTS[name]:
        expected = spec.get("expected")
        tolerance = spec.get("tolerance", 0.0)
        entry = {"name": cname, "kind": kind, "expected": expected,
                 "tolerance": tolerance, "actual": None, "pass": False}
        try:
            if kind == "value":
                actual = c3_path(doc["ticks"][spec["tick"]], spec["path"])
                entry["actual"] = actual
                if isinstance(expected, dict):
                    ok = True
                    for key, want in expected.items():
                        got = actual.get(key) if isinstance(actual, dict) else None
                        if got is None:
                            ok = False
                            continue
                        if isinstance(want, (int, float)) and not isinstance(want, bool):
                            diff = float(got) - float(want)
                            if spec.get("angle"):
                                diff = C3Model.angle_delta(diff)
                            if abs(diff) > tolerance:
                                ok = False
                        elif got != want:
                            ok = False
                    entry["pass"] = ok
                elif isinstance(expected, list):
                    ok = len(actual) == len(expected) and all(
                        abs(float(g) - float(w)) <= tolerance for g, w in zip(actual, expected))
                    entry["pass"] = ok
                elif isinstance(expected, str) or isinstance(expected, bool):
                    entry["pass"] = actual == expected
                else:
                    diff = float(actual) - float(expected)
                    if spec.get("angle"):
                        diff = C3Model.angle_delta(diff)
                    entry["pass"] = abs(diff) <= tolerance
            elif kind == "range":
                ok = True
                actual = []
                str_list = (isinstance(expected, list)
                            and all(isinstance(item, str) for item in expected))
                for index in range(spec["ticks"][0], spec["ticks"][1] + 1):
                    got = c3_path(ticks[index], spec["path"])
                    actual.append(got)
                    if str_list:
                        if list(got) != list(expected):
                            ok = False
                    elif isinstance(expected, list):
                        if len(got) != len(expected) or any(
                                abs(float(g) - float(w)) > tolerance
                                for g, w in zip(got, expected)):
                            ok = False
                    elif isinstance(expected, dict):
                        if not isinstance(got, dict) or any(
                                abs(float(got.get(k, 1e9)) - float(v)) > tolerance
                                for k, v in expected.items()):
                            ok = False
                    elif isinstance(expected, bool) or isinstance(expected, str):
                        if got != expected:
                            ok = False
                    else:
                        if abs(float(got) - float(expected)) > tolerance:
                            ok = False
                entry["actual"] = actual[:3] if len(actual) > 3 else actual
                entry["ticks"] = spec["ticks"]
                entry["pass"] = ok
            elif kind == "doc":
                actual = c3_path(doc, spec["path"])
                entry["actual"] = actual
                if isinstance(expected, str) or isinstance(expected, bool):
                    entry["pass"] = actual == expected
                else:
                    entry["pass"] = abs(float(actual) - float(expected)) <= tolerance
            elif kind == "list":
                actual = c3_path(ticks[spec["tick"]], spec["path"])
                entry["actual"] = actual
                entry["pass"] = list(actual) == list(expected)
            elif kind == "max":
                values = [float(c3_path(t, spec["path"])) for t in ticks]
                entry["actual"] = max(values)
                entry["pass"] = max(values) <= float(expected) + tolerance
            elif kind == "sum":
                total = 0.0
                for index in range(spec["ticks"][0], spec["ticks"][1] + 1):
                    total += float(c3_path(ticks[index], spec["path"])[spec["index"]])
                entry["actual"] = round(total, 6)
                entry["pass"] = abs(total - float(expected)) <= tolerance
            elif kind == "edges":
                down = up = 0
                for rec in ticks:
                    for edge in rec.get("dispatched") or []:
                        if edge[0] == "key_down" and int(edge[1]) == spec["key"]:
                            down += 1
                        elif edge[0] == "key_up" and int(edge[1]) == spec["key"]:
                            up += 1
                entry["actual"] = {"down": down, "up": up}
                entry["pass"] = (down == spec["down"] and up == spec["up"])
            elif kind == "capture_clip":
                entry["actual"] = None
                for rec in ticks:
                    for cap in rec.get("captures") or []:
                        if cap.get("id") == spec["capture"]:
                            entry["actual"] = {"tick": rec["index"],
                                               "clip": rec["clip"]["key"]}
                entry["pass"] = (entry["actual"] is not None
                                 and entry["actual"]["clip"] == spec["expected"])
            else:
                raise ValueError("unknown checkpoint kind %r" % (kind,))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            entry["error"] = "%s: %s" % (exc.__class__.__name__, exc)
            entry["pass"] = False
        results.append(entry)
    return results


C3_ACTOR_MARKER = (219, 204, 71)


def c3_frame_stats(png):
    """Actor/marker pixel census of a capture (TGA -> PNG converted frame)."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    w, h = im.size
    px = im.load()
    stats = {"size": [w, h], "colors": len(im.getcolors(maxcolors=1 << 24) or []),
             "actor_px": 0, "marker_px": 0, "actor_bbox": None, "marker_bbox": None,
             "centroid_x": None, "centroid_y": None, "marker_centroid_x": None,
             "bbox_origin": None}
    ax0 = ay0 = 1 << 30
    ax1 = ay1 = -1
    mx0 = my0 = 1 << 30
    mx1 = my1 = -1
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if (r > 25 and r > 2.0 * g and b < 60 and g < 60) or \
               (b > 25 and b > 2.0 * r and g < 60):
                stats["actor_px"] += 1
                if x < ax0:
                    ax0 = x
                if y < ay0:
                    ay0 = y
                if x > ax1:
                    ax1 = x
                if y > ay1:
                    ay1 = y
            elif (abs(r - C3_ACTOR_MARKER[0]) <= 1 and abs(g - C3_ACTOR_MARKER[1]) <= 1
                  and abs(b - C3_ACTOR_MARKER[2]) <= 1):
                stats["marker_px"] += 1
                if x < mx0:
                    mx0 = x
                if y < my0:
                    my0 = y
                if x > mx1:
                    mx1 = x
                if y > my1:
                    my1 = y
    if stats["actor_px"]:
        stats["actor_bbox"] = [ax0, ay0, ax1 - ax0 + 1, ay1 - ay0 + 1]
        stats["bbox_origin"] = [ax0, ay0]
        stats["centroid_x"] = round((ax0 + ax1) / 2.0, 2)
        stats["centroid_y"] = round((ay0 + ay1) / 2.0, 2)
    if stats["marker_px"]:
        stats["marker_bbox"] = [mx0, my0, mx1 - mx0 + 1, my1 - my0 + 1]
        stats["marker_centroid_x"] = round((mx0 + mx1) / 2.0, 2)
    return stats


def c3_image_checks(name, pngs, stats):
    """Named image checks for one scenario: probes, counts, relations."""
    from PIL import Image
    problems = []
    checks = []
    spec = C3_IMAGES[name]
    for cap_id, want in spec["captures"].items():
        if cap_id not in pngs:
            problems.append("capture %s missing" % cap_id)
            continue
        im = Image.open(pngs[cap_id]).convert("RGB")
        for (x, y, rgb) in want.get("samples", []):
            got = tuple(im.getpixel((x, y)))
            delta = [got[i] - rgb[i] for i in range(3)]
            ok = max(abs(d) for d in delta) <= SAMPLE_TOLERANCE
            checks.append({"capture": cap_id, "name": "sample_%d_%d" % (x, y),
                           "expected": list(rgb), "actual": list(got),
                           "tolerance": SAMPLE_TOLERANCE, "pass": ok})
            if not ok:
                problems.append("%s pixel (%d,%d) is %s, expected %s +/-%d"
                                % (cap_id, x, y, got, rgb, SAMPLE_TOLERANCE))
        st = stats[cap_id]
        if "actor_min_px" in want:
            ok = st["actor_px"] >= want["actor_min_px"]
            checks.append({"capture": cap_id, "name": "actor_pixels",
                           "expected": ">= %d" % want["actor_min_px"],
                           "actual": st["actor_px"], "pass": ok})
            if not ok:
                problems.append("%s has %d actor pixels, expected >= %d"
                                % (cap_id, st["actor_px"], want["actor_min_px"]))
        if "marker_min_px" in want:
            ok = st["marker_px"] >= want["marker_min_px"]
            checks.append({"capture": cap_id, "name": "marker_pixels",
                           "expected": ">= %d" % want["marker_min_px"],
                           "actual": st["marker_px"], "pass": ok})
            if not ok:
                problems.append("%s has %d marker pixels, expected >= %d"
                                % (cap_id, st["marker_px"], want["marker_min_px"]))
        if "marker_max_px" in want:
            ok = st["marker_px"] <= want["marker_max_px"]
            checks.append({"capture": cap_id, "name": "marker_absent",
                           "expected": "<= %d" % want["marker_max_px"],
                           "actual": st["marker_px"], "pass": ok})
            if not ok:
                problems.append("%s has %d marker pixels, expected <= %d"
                                % (cap_id, st["marker_px"], want["marker_max_px"]))
    for rel in spec.get("relations", []):
        a = stats.get(rel["from"], {}).get(rel["axis"])
        b = stats.get(rel["to"], {}).get(rel["axis"])
        if a is None or b is None:
            checks.append({"name": rel["name"], "expected": rel,
                           "actual": None, "pass": False})
            problems.append("%s: %s/%s has no %s"
                            % (rel["name"], rel["from"], rel["to"], rel["axis"]))
            continue
        if isinstance(a, list) and isinstance(b, list):
            # vector value: compare the worst component
            deltas = [float(bb) - float(aa) for aa, bb in zip(a, b)]
            delta = max(deltas, key=lambda d: abs(d)) if deltas else 0.0
        else:
            deltas = None
            delta = float(b) - float(a)
        if "min_delta" in rel:
            ok = delta >= rel["min_delta"]
        elif "max_delta" in rel:
            ok = delta <= rel["max_delta"]
        elif "abs_min_delta" in rel:
            ok = abs(delta) >= rel["abs_min_delta"]
        elif "abs_max_delta" in rel:
            ok = abs(delta) <= rel["abs_max_delta"]
        else:
            raise ValueError("relation %r has no delta rule" % (rel["name"],))
        checks.append({"name": rel["name"], "expected": rel,
                       "actual": {"%s.%s" % (rel["from"], rel["axis"]): a,
                                  "%s.%s" % (rel["to"], rel["axis"]): b,
                                  "delta": round(delta, 3)}, "pass": ok})
        if not ok:
            problems.append("%s: %r -> %r (delta %.3f)" % (rel["name"], a, b, delta))
    return problems, checks


def run_c3(name, accept=False, candidate=False, mutate=None, break_=False):
    """Run one c3 scenario: client replay, trace validation, checkpoints, frames.

    The E07 negative controls are explicit arguments (`mutate="draw"|"pose"`,
    `break_=True`), never inherited from the parent environment (N-08).
    """
    from PIL import Image
    res = {"scenario": name, "kind": "c3", "exit_code": -1, "timed_out": False,
           "seconds": 0.0, "checkpoints": [], "captures": [], "trace": None,
           "image_checks": [], "problems": []}
    problem = validate_run_dir()
    if problem:
        res["problems"].append(problem)
        res["ok"] = False
        res["error"] = problem
        return res
    seq_file, seq_sha, seq_problems = c3_sequence_paths(name)
    if seq_problems:
        res["problems"].extend(seq_problems)
        res["ok"] = False
        res["error"] = seq_problems[0]
        return res
    sequence = json.loads(seq_file.read_text())
    if sequence.get("schema") != C3_SEQUENCE_SCHEMA or sequence.get("sequence") != name:
        res["problems"].append("sequence %s schema/id mismatch" % seq_file.name)
        res["ok"] = False
        return res
    state_dir = RUN_DIR / C3_STATE_DIR
    state_dir.mkdir(exist_ok=True)
    trace_path = state_dir / (name + ".json")
    if trace_path.is_symlink() or trace_path.exists():
        trace_path.unlink()          # a stale trace must never pass as fresh
    # stale captures of this scenario must never pass as captures of this run
    # (the client refuses to overwrite an existing capture file)
    for entry in sequence.get("captures", []):
        old = RUN_DIR / CAPTURE_DIR / entry["name"]
        if old.is_symlink() or old.exists():
            try:
                old.unlink()
            except OSError as exc:
                res["problems"].append("cannot remove stale capture %s: %s"
                                       % (entry["name"], exc))
    log = RUN_DIR / "logs" / (name + ".log")
    controls = {
        "LD_LIBRARY_PATH": str(RUN_DIR / "runtime"),
        "OPENMT2_TESTROOM": "1",
        "OPENMT2_PYTHON_STDLIB": str(LIB_REAL),
        "OPENMT2_TESTROOM_RUN_DIR": str(RUN_DIR),
        "OPENMT2_E07_MODE": "replay",
        "OPENMT2_E07_SEQUENCE": seq_file.name,
    }
    if mutate:
        controls["OPENMT2_E07_MUTATE"] = mutate
    if break_:
        controls["OPENMT2_E07_BREAK"] = "1"
    env = child_env(controls)
    started = time.time()
    timed_out = False
    with open(log, "wb") as out:
        proc = subprocess.Popen(["./openmt2"], cwd=str(RUN_DIR), env=env, stdout=out,
                                stderr=out, start_new_session=True)
        try:
            proc.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    log_text = log.read_text(errors="replace")
    res["exit_code"] = proc.returncode
    res["timed_out"] = timed_out
    res["seconds"] = round(time.time() - started, 2)
    script_errors = [l for l in log_text.splitlines() if ":: script call " in l]
    callback_failures = [l for l in log_text.splitlines() if "script callback failure" in l]
    res["script_errors"] = script_errors
    res["callback_failures"] = callback_failures
    if timed_out:
        res["problems"].append("timed out")
    if res["exit_code"] != 0:
        res["problems"].append("client exit code %s" % res["exit_code"])
    if script_errors:
        res["problems"].append("%d script error line(s)" % len(script_errors))
    if callback_failures:
        res["problems"].append("%d script callback failure line(s)" % len(callback_failures))
    post_problem = validate_run_dir()
    cap_dir = RUN_DIR / CAPTURE_DIR
    if post_problem is None and not cap_dir.is_dir():
        post_problem = "capture dir is not a real directory after the run: %s" % cap_dir
    if post_problem is not None:
        res["problems"].append(post_problem)

    trace = None
    trace_sha = None
    if trace_path.is_symlink():
        res["problems"].append("trace is a symlink")
    elif not trace_path.is_file():
        res["problems"].append("missing trace: state/%s.json was not written" % name)
    elif trace_path.stat().st_mtime < started - 1.0:
        res["problems"].append("stale trace: state/%s.json predates this run" % name)
    else:
        raw = trace_path.read_bytes()
        trace_sha = hashlib.sha256(raw).hexdigest()
        res["trace"] = {"path": "state/%s.json" % name, "bytes": len(raw),
                        "sha256": trace_sha}
        try:
            trace = json.loads(raw)
        except ValueError as exc:
            res["problems"].append("trace is not valid JSON: %s" % exc)

    trace_problems = []
    if trace is not None:
        trace_problems = validate_c3_trace(trace, name, sequence, seq_sha)
        res["trace"]["problems"] = trace_problems
        res["trace"]["valid"] = not trace_problems
        res["problems"].extend(trace_problems)
        # the oracle and the checkpoints are evaluated even when the trace
        # failed validation: a negative-control run must still show which
        # state checkpoints failed (the trace has to be useful)
        try:
            model = C3Model()
            rows = model.replay(sequence)
            model_problems = c3_compare_model(trace, rows)
            res["oracle"] = {"ticks": len(rows), "mismatched": model_problems}
            res["problems"].extend("oracle: " + p for p in model_problems)
        except Exception as exc:
            res["problems"].append("oracle comparison failed: %s: %s"
                                   % (exc.__class__.__name__, exc))
        try:
            res["checkpoints"] = c3_check_checkpoints(trace, name)
        except Exception as exc:
            res["problems"].append("checkpoints could not be evaluated: %s: %s"
                                   % (exc.__class__.__name__, exc))
            res["checkpoints"] = []
        for cp in res["checkpoints"]:
            if not cp["pass"]:
                res["problems"].append("checkpoint %s failed (expected %r, actual %r%s)"
                                       % (cp["name"], cp["expected"], cp["actual"],
                                          " error=" + cp["error"] if cp.get("error") else ""))

    # captures: alignment with the trace/sequence, convert, census, image checks
    pngs = {}
    stats = {}
    capture_problems = []
    for entry in sequence.get("captures", []):
        shot_path = cap_dir / entry["name"]
        if shot_path.is_symlink():
            capture_problems.append("capture %s is a symlink" % entry["name"])
            continue
        if not shot_path.is_file():
            capture_problems.append("capture %s was not written" % entry["name"])
            continue
        png = RUN_DIR / "frames" / (name + "__" + entry["id"] + ".png")
        try:
            Image.open(shot_path).convert("RGB").save(png)
        except Exception as exc:
            capture_problems.append("capture %s is not a readable TGA: %s: %s"
                                    % (entry["name"], exc.__class__.__name__, exc))
            continue
        st = c3_frame_stats(png)
        pngs[entry["id"]] = png
        stats[entry["id"]] = st
        res["captures"].append({"id": entry["id"], "tick": entry["tick"],
                                "name": entry["name"], "png": str(png),
                                "bytes": shot_path.stat().st_size,
                                "colors": st["colors"], "actor_px": st["actor_px"],
                                "marker_px": st["marker_px"],
                                "actor_bbox": st["actor_bbox"],
                                "centroid": [st["centroid_x"], st["centroid_y"]],
                                "marker_centroid_x": st["marker_centroid_x"]})
    res["problems"].extend(capture_problems)
    if len(pngs) == len(sequence.get("captures", [])):
        image_problems, image_checks = c3_image_checks(name, pngs, stats)
        res["image_checks"] = image_checks
        res["problems"].extend(image_problems)
    else:
        res["problems"].append("captures incomplete: %d of %d"
                               % (len(pngs), len(sequence.get("captures", []))))

    # client log diagnostics (evidence metadata, not deterministic state)
    diag = {
        "tick_lines": sum(1 for l in log_text.splitlines() if l.startswith("3C tick=")),
        "init_lines": sum(1 for l in log_text.splitlines() if l.startswith("3C init ")),
        "loop_enter": sum(1 for l in log_text.splitlines() if "Entering main engine loop" in l),
        "loop_exit": sum(1 for l in log_text.splitlines() if "Main engine loop terminated" in l),
        "trace_lines": sum(1 for l in log_text.splitlines() if l.startswith("3C trace ")),
        "done_lines": sum(1 for l in log_text.splitlines() if l.startswith("3C done ")),
        "captured_lines": sum(1 for l in log_text.splitlines() if "frame captured" in l),
        "sdl_lines": [l for l in log_text.splitlines() if l.startswith("[SDL2]")][:4],
        "present_errors": [l for l in log_text.splitlines()
                           if "present" in l.lower() and ("fail" in l.lower()
                                                          or "error" in l.lower())],
    }
    res["client_log"] = diag
    if name in C3_LOG_CHECKS:
        want = C3_LOG_CHECKS[name]
        for key, expected in want.items():
            actual = diag.get("tick_lines" if key == "min_tick_lines" else key)
            if key == "min_tick_lines":
                ok = actual is not None and actual >= expected
            else:
                ok = actual == expected
            res["image_checks"].append({"name": "log_" + key, "expected": expected,
                                        "actual": actual, "pass": ok})
            if not ok:
                res["problems"].append("client log %s=%r, expected %r" % (key, actual, expected))
    if diag["present_errors"]:
        res["problems"].append("present errors in the client log: %r" % diag["present_errors"][:2])
    res["diagnostics"] = {
        "sdl_driver": [l for l in log_text.splitlines() if "video driver" in l][:1],
        "renderer_lines": diag["sdl_lines"],
    }

    # gates: a golden may only be written when every one of them passed
    refusal = list(res["problems"])
    if timed_out:
        refusal.append("timed out")
    if res["exit_code"] != 0:
        refusal.append("client exit code %s" % res["exit_code"])
    if script_errors:
        refusal.append("%d script error line(s)" % len(script_errors))
    if callback_failures:
        refusal.append("%d script callback failure line(s)" % len(callback_failures))

    golden_id = C3_IMAGES[name]["golden_capture"]
    golden_png = pngs.get(golden_id)
    golden_file = GOLDEN_DIR / (name + ".png")
    res["golden_capture"] = golden_id
    if accept:
        if refusal:
            res["golden"] = "refused: " + "; ".join(refusal)
        elif golden_png is None:
            res["golden"] = "refused: golden capture %s missing" % golden_id
            refusal.append("golden capture missing")
        else:
            GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
            Image.open(golden_png).save(golden_file)
            res["golden"] = "written"
    elif golden_png is not None:
        if golden_file.is_file():
            sim, extra = similarity(golden_file, golden_png)
            res["similarity"] = round(sim, 3)
            res["matches_golden"] = sim >= MIN_SIMILARITY
            res["diff"] = extra
            # a golden was found and compared: a failed comparison is a
            # mismatched golden, not an unaccepted candidate (E07-R2-03)
            res["golden"] = "matched" if res["matches_golden"] else "mismatched"
        else:
            res["matches_golden"] = None
            res["note"] = ("no golden for %s (candidate stage)" % name if candidate
                           else "no golden for %s" % name)
    res["floors"] = {"similarity": MIN_SIMILARITY, "tolerance": TOLERANCE,
                     "sample_tolerance": SAMPLE_TOLERANCE, "rule": C3_FLOORS["rule"]}
    golden_ok = True
    if accept:
        golden_ok = (res.get("golden") == "written")
    else:
        golden_ok = res.get("matches_golden", None)
        if golden_ok is None:
            golden_ok = candidate
    res["ok"] = (not res["problems"] and res["exit_code"] == 0 and not timed_out
                 and not script_errors and not callback_failures and bool(golden_ok))
    return res


# ===========================================================================
# P3-1/R10 step 1: the native 3C witness (c3_native_move).
#
# One real client race instance on the engine's own path (chrmgr/chr/player +
# CPythonApplication::UpdateGame).  The scene (pack/testroom/testroom.py,
# OPENMT2_E07_MODE=native) reads its phase schedule from
# pack/testroom/sequences/c3_native_move.json and writes a deterministic
# trace of engine observables to $RUN_DIR/state/c3_native_move.json.  This
# runner validates the trace, re-evaluates the movement/stop/turn/camera
# checks from the trace alone, checks the captured frames and compares the
# canonical frame against the golden.
# ===========================================================================
NATIVE_SCENARIOS = ["c3_native_move", "c3_native_map", "c3_native_map_open"]
NATIVE_SEQUENCE_SCHEMA = "e07-native-replay-1"
# trace schema 4 = schema 3 (one trace row per OnUpdate, key edges and goto
# dispatches logged and bound to the plan, B-01 animation readback per tick:
# motion index/key/type, clip_time, bone pose) plus B-03 RENDER OWNERSHIP: each
# row carries `renders`, the number of drawn frames owned by that update (a
# fresh fixed-step trace must have exactly 1 per tick) and counts carries
# `renders_unowned` (must be 0).  Schema 1/2/3 stay valid read-only archives:
# the later fields are optional there.
NATIVE_TRACE_SCHEMA = "e07-native-trace-4"
NATIVE_TRACE_SCHEMAS = ("e07-native-trace-1", "e07-native-trace-2",
                        "e07-native-trace-3", "e07-native-trace-4")
NATIVE_ANIM_SCENE_ASSERTIONS = [
    "motion_identity", "clip_time_advances", "pose_advances",
    "locomotion_with_clip",
]
NATIVE_RENDER_ASSERTION = "render_ownership"
NATIVE_WAIT_INDEX = 1
NATIVE_RUN_INDEX = 3
NATIVE_CLIP_STEP = (0.010, 0.020)
NATIVE_FRAME_SIZE = [1024, 768]
NATIVE_SCENE_ASSERTIONS = [
    "framebuffer_dims", "actor_vid_present", "spawn_position",
    "idle_stationary", "hold_a_advances", "release_a_stops",
    "camera_orbit_applied", "yaw_responds_90", "hold_b_turns",
    "release_b_stops", "idle_move_idle_transitions",
    "camera_target_follows_actor", "offline_not_connected", "tick_counts",
]
# P3-1/R10 step 2: synthetic one-tile outdoor map witnesses (plateau height,
# ATTRIBUTE_BLOCK wall on/off, free-floor hold/release, turn-away, goto).
# camera_target_follows_actor and camera_relative_steer are re-evaluated from
# the trace below; they are not listed here so the archived schema-1 spike
# traces (which predate them) still validate as scene-assertion complete.
NATIVE_MAP_SCENE_ASSERTIONS = [
    "framebuffer_dims", "actor_vid_present", "spawn_position",
    "map_height_probes", "idle_stationary", "plateau_height_on_actor",
    "release_plateau_stops", "height_crosses_to_floor", "release_floor_stops",
    "free_floor_hold_advances", "release_floor_2_stops", "wall_blocks_advance",
    "wall_open_crosses", "camera_orbit_applied", "turn_away_moves",
    "release_away_stops", "goto_arrives_without_snap",
    "offline_not_connected", "tick_counts",
]


def native_plan(sequence):
    plan = []
    for phase in sequence["phases"]:
        plan.extend([phase["id"]] * phase["ticks"])
    return plan


def native_plan_rows(sequence):
    """One row per plan tick: phase, keys, camera rotation, goto dispatch."""
    rows = []
    for phase_index in range(len(sequence["phases"])):
        phase = sequence["phases"][phase_index]
        goto = phase.get("goto")
        if goto is not None:
            goto = [int(goto[0]), int(goto[1])]
        keys = [str(k) for k in phase.get("keys", [])]
        for offset in range(int(phase["ticks"])):
            rows.append({
                "phase": str(phase["id"]),
                "phase_index": phase_index,
                "keys": keys,
                "rotation": float(phase.get("camera_rotation", 0.0)),
                "goto": goto,
                # the goto is dispatched on the first update of its phase
                "goto_dispatch": goto if (goto is not None and offset == 0) else None,
            })
    return rows


def native_expected_edges(prev_keys, keys):
    """Adapter edges for a held-set change: releases first, then presses."""
    edges = []
    for name in prev_keys:
        if name not in keys:
            edges.append([name, 0])
    for name in keys:
        if name not in prev_keys:
            edges.append([name, 1])
    return edges


def native_expected_goto(sequence):
    """The single goto dispatch the plan authorises (or None)."""
    calls = []
    for phase_index in range(len(sequence["phases"])):
        phase = sequence["phases"][phase_index]
        goto = phase.get("goto")
        if goto is None:
            continue
        tick = sum(int(p["ticks"]) for p in sequence["phases"][:phase_index])
        calls.append({"tick": tick, "phase": str(phase["id"]),
                      "dest": [int(goto[0]), int(goto[1])]})
    return calls


def native_expected_captures(sequence):
    captures = []
    for entry in sequence.get("captures", []):
        captures.append({"tick": int(entry["tick"]), "id": str(entry["id"]),
                         "name": str(entry["name"])})
    return captures


def native_is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(float(value)))


def native_is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def native_strict_equal(got, want):
    """Type-strict structural equality: True is never 1 and 17.0 is never 17."""
    if isinstance(want, list):
        if not isinstance(got, list) or len(got) != len(want):
            return False
        return all(native_strict_equal(g, w) for g, w in zip(got, want))
    if want is None:
        return got is None
    if isinstance(want, bool):
        return isinstance(got, bool) and got == want
    if isinstance(want, str):
        return isinstance(got, str) and got == want
    if isinstance(want, int):
        return native_is_int(got) and got == want
    if isinstance(want, float):
        return native_is_number(got) and float(got) == want
    return type(got) is type(want) and got == want


def native_expected_time_ms(index):
    """Engine custom clock (ms) after `index + 1` fixed steps: 17/16 alternating."""
    return int(16.5 * index + 17.0 - 0.5 * (index % 2))


def native_expected_time(index):
    return round(native_expected_time_ms(index) / 1000.0, 6)


def native_capture_plan_problems(sequence):
    """N-05 preflight: capture plan must have unique, in-range ticks."""
    problems = []
    captures = sequence.get("captures", [])
    if not isinstance(captures, list):
        return ["sequence captures is not a list"]
    total = sum(int(ph["ticks"]) for ph in sequence.get("phases", []))
    last = -1
    seen_ids = {}
    seen_names = {}
    for entry in captures:
        if not isinstance(entry, dict):
            problems.append("capture entry %r is not an object" % (entry,))
            continue
        tick = entry.get("tick")
        if not native_is_int(tick) or tick < 0 or tick >= total:
            problems.append("capture %r has an out-of-range tick %r"
                            % (entry.get("id"), tick))
            continue
        if tick == last:
            problems.append("capture tick %d is used twice (duplicate tick rejected)"
                            % tick)
        elif tick < last:
            problems.append("capture tick %d is not increasing" % tick)
        last = tick
        if entry.get("id") in seen_ids:
            problems.append("capture id %r is used twice" % (entry.get("id"),))
        seen_ids[entry.get("id")] = True
        if entry.get("name") in seen_names:
            problems.append("capture name %r is used twice" % (entry.get("name"),))
        seen_names[entry.get("name")] = True
    return problems


def native_phase_rows(ticks, sequence, phase_id):
    index = 0
    for phase in sequence["phases"]:
        rows = ticks[index:index + phase["ticks"]]
        if phase["id"] == phase_id:
            return rows
        index += phase["ticks"]
    return []


def native_wrap(angle):
    while angle <= -180.0:
        angle += 360.0
    while angle > 180.0:
        angle -= 360.0
    return angle


def native_frame_stats(png):
    from PIL import Image
    im = Image.open(png).convert("RGB")
    w, h = im.size
    colors = im.getcolors(maxcolors=1 << 24) or []
    colors.sort(key=lambda entry: entry[0], reverse=True)
    bg = colors[0][1] if colors else (0, 0, 0)
    px = im.load()
    content = 0
    x0 = y0 = 1 << 30
    x1 = y1 = -1
    for y in range(h):
        for x in range(w):
            c = px[x, y]
            if abs(c[0] - bg[0]) + abs(c[1] - bg[1]) + abs(c[2] - bg[2]) > 12:
                content += 1
                if x < x0:
                    x0 = x
                if y < y0:
                    y0 = y
                if x > x1:
                    x1 = x
                if y > y1:
                    y1 = y
    bbox = [x0, y0, x1 - x0 + 1, y1 - y0 + 1] if content else None
    centroid = [round((x0 + x1) / 2.0, 2), round((y0 + y1) / 2.0, 2)] if content else None
    return {"size": [w, h], "colors": len(colors), "bg": list(bg),
            "content_px": content, "bbox": bbox, "centroid": centroid}


def native_frame_diff(a_png, b_png, tol=8):
    from PIL import Image, ImageChops
    a = Image.open(a_png).convert("RGB")
    b = Image.open(b_png).convert("RGB")
    if a.size != b.size:
        return -1
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = worst.histogram()
    return sum(hist[tol + 1:])


def validate_native_trace(doc, name, sequence, seq_sha, archived=False):
    """Schema, identity and the plan-bound replay contract (N-02, B-03).

    A FRESH run (archived=False: run/accept) must produce schema
    `e07-native-trace-3`; schema 1/2 are refused for fresh execution and are
    only read through the explicit archive path (archived=True), where the
    later fields stay optional.  Every logged input/capture/dispatch field the
    driver later reasons about is bound here to the committed sequence plan:
    key states and key edges (type-strict: True is not 1), goto dispatches
    (the null goto_dispatch field must be PRESENT on every row) and
    destination, capture ids/ticks/names; a fresh trace must also follow the
    exact 17/16 ms fixed-step engine clock from tick zero.
    """
    problems = []
    if not isinstance(doc, dict):
        return ["trace is not a JSON object"]
    schema = doc.get("schema")
    if archived:
        if schema not in NATIVE_TRACE_SCHEMAS:
            problems.append("trace schema %r is not one of %r"
                            % (schema, list(NATIVE_TRACE_SCHEMAS)))
        strict = schema in ("e07-native-trace-2", "e07-native-trace-3",
                            "e07-native-trace-4")
        schema3 = schema in ("e07-native-trace-3", "e07-native-trace-4")
        schema4 = (schema == "e07-native-trace-4")
    else:
        if schema != NATIVE_TRACE_SCHEMA:
            problems.append("fresh native execution requires trace schema %r, got %r "
                            "(schemas 1/2/3 are archive-only)"
                            % (NATIVE_TRACE_SCHEMA, schema))
        strict = True
        schema3 = True
        schema4 = True
    if doc.get("scenario") != name:
        problems.append("trace scenario %r is not %r" % (doc.get("scenario"), name))
    meta = doc.get("sequence") or {}
    if meta.get("sha256") != seq_sha:
        problems.append("trace sequence sha256 %r does not match the committed sequence"
                        % (meta.get("sha256"),))
    c3_scan_forbidden(doc, problems)
    rows = native_plan_rows(sequence)
    ticks = doc.get("ticks")
    if not isinstance(ticks, list):
        problems.append("trace ticks is not a list")
        return problems
    if len(ticks) != len(rows):
        problems.append("trace has %d ticks, the sequence plan has %d"
                        % (len(ticks), len(rows)))
    expected_caps = native_expected_captures(sequence)
    caps_by_tick = {}
    seen_plan_ids = {}
    for cap in expected_caps:
        if cap["id"] in seen_plan_ids:
            problems.append("sequence capture id %r is used twice" % cap["id"])
        seen_plan_ids[cap["id"]] = True
        caps_by_tick.setdefault(cap["tick"], []).append(
            {"id": cap["id"], "name": cap["name"]})
    prev_time = None
    prev_keys = []
    for index, rec in enumerate(ticks):
        if not isinstance(rec, dict):
            problems.append("tick %d is not an object" % index)
            continue
        if not native_is_int(rec.get("index")) or rec.get("index") != index:
            problems.append("tick %d declares index %r" % (index, rec.get("index")))
        plan = rows[index] if index < len(rows) else None
        if plan is not None:
            if rec.get("phase") != plan["phase"]:
                problems.append("tick %d phase %r is not %r"
                                % (index, rec.get("phase"), plan["phase"]))
            if not native_strict_equal(rec.get("key_state"), plan["keys"]):
                problems.append("tick %d key_state %r is not the plan keys %r"
                                % (index, rec.get("key_state"), plan["keys"]))
            if strict or "key_edges" in rec:
                want_edges = native_expected_edges(prev_keys, plan["keys"])
                if not native_strict_equal(rec.get("key_edges"), want_edges):
                    problems.append("tick %d key_edges %r are not the plan edges %r"
                                    % (index, rec.get("key_edges"), want_edges))
            if strict and "goto_dispatch" not in rec:
                problems.append("tick %d has no goto_dispatch field (must be present, "
                                "null when no dispatch)" % index)
            elif strict or "goto_dispatch" in rec:
                got_dispatch = rec.get("goto_dispatch")
                if got_dispatch is not None and (
                        not isinstance(got_dispatch, list) or len(got_dispatch) != 2
                        or not all(native_is_int(v) for v in got_dispatch)):
                    problems.append("tick %d goto_dispatch %r is not null or [x, y] "
                                    "integers" % (index, got_dispatch))
                elif not native_strict_equal(got_dispatch, plan["goto_dispatch"]):
                    problems.append("tick %d goto_dispatch %r is not the plan dispatch %r"
                                    % (index, got_dispatch,
                                       plan["goto_dispatch"]))
            prev_keys = plan["keys"]
        actor = rec.get("actor")
        if not isinstance(actor, dict):
            problems.append("tick %d has no actor record" % index)
        else:
            if not native_is_int(actor.get("vid")) or not native_is_int(actor.get("has")):
                problems.append("tick %d actor vid/has is not an integer" % index)
            for key in ("x", "y", "z", "yaw"):
                if not native_is_number(actor.get(key)):
                    problems.append("tick %d actor %s is not a finite number (%r)"
                                    % (index, key, actor.get(key)))
        camera = rec.get("camera")
        if not isinstance(camera, dict):
            problems.append("tick %d has no camera record" % index)
        else:
            for key, size in (("params", 4), ("eye", 3), ("target", 3)):
                value = camera.get(key)
                if (not isinstance(value, list) or len(value) != size
                        or not all(native_is_number(v) for v in value)):
                    problems.append("tick %d camera.%s is not a finite %d-list"
                                    % (index, key, size))
        if schema3:
            motion = rec.get("motion")
            if (not isinstance(motion, dict)
                    or not native_is_int(motion.get("index"))
                    or not native_is_int(motion.get("key"))
                    or not native_is_int(motion.get("type"))):
                problems.append("tick %d motion %r is not {index,key,type} ints"
                                % (index, motion))
            if not native_is_number(rec.get("clip_time")):
                problems.append("tick %d clip_time is not a finite number (%r)"
                                % (index, rec.get("clip_time")))
            pose = rec.get("pose")
            if (not isinstance(pose, list) or len(pose) != 3
                    or not all(native_is_number(v) for v in pose)):
                problems.append("tick %d pose %r is not a finite 3-list"
                                % (index, pose))
        if schema4:
            renders = rec.get("renders")
            if not native_is_int(renders) or renders < 0:
                problems.append("tick %d renders %r is not a non-negative integer"
                                % (index, renders))
            elif renders != 1:
                problems.append("tick %d render ownership: %d drawn frame(s), "
                                "expected exactly 1 owned by this update"
                                % (index, renders))
        etime = rec.get("engine_time")
        if not native_is_number(etime):
            problems.append("tick %d engine_time is not a finite number (%r)"
                            % (index, etime))
        else:
            if prev_time is not None and etime < prev_time:
                problems.append("tick %d engine_time %r goes backwards" % (index, etime))
            if not archived:
                want_time = native_expected_time(index)
                if abs(float(etime) - want_time) > 2e-6:
                    problems.append("tick %d engine_time %r is not the fixed-step "
                                    "17/16 ms schedule (%r)"
                                    % (index, etime, want_time))
            prev_time = etime
        offline = rec.get("offline")
        if not isinstance(offline, dict) or not native_is_int(offline.get("connected")):
            problems.append("tick %d has no offline.connected integer" % index)
        caps = rec.get("captures")
        if not isinstance(caps, list):
            problems.append("tick %d captures is not a list" % index)
        else:
            got = []
            for entry in caps:
                if not isinstance(entry, dict):
                    problems.append("tick %d capture entry is not an object" % index)
                    continue
                got.append({"id": entry.get("id"), "name": entry.get("name")})
            want = caps_by_tick.get(index, [])
            if got != want:
                problems.append("tick %d captures %r are not the plan captures %r"
                                % (index, got, want))
    want_goto = native_expected_goto(sequence)
    doc_goto = doc.get("goto")
    if doc_goto is None:
        if want_goto:
            problems.append("trace has no goto record; the plan dispatches %r"
                            % (want_goto,))
    elif not isinstance(doc_goto, list):
        problems.append("trace goto is not a list")
    else:
        got_goto = []
        for entry in doc_goto:
            if not isinstance(entry, dict):
                problems.append("trace goto entry %r is not an object" % (entry,))
                continue
            dest = entry.get("dest")
            if (not isinstance(dest, list) or len(dest) != 2
                    or not all(native_is_int(v) for v in dest)):
                problems.append("trace goto dest %r is not [x, y] integers" % (dest,))
                continue
            if not native_is_int(entry.get("tick")):
                problems.append("trace goto tick %r is not an integer"
                                % (entry.get("tick"),))
                continue
            got_goto.append({"tick": entry.get("tick"), "phase": entry.get("phase"),
                             "dest": list(dest)})
        if got_goto != want_goto:
            problems.append("trace goto dispatches %r are not the plan dispatches %r"
                            % (got_goto, want_goto))
    doc_caps = doc.get("captures")
    if not isinstance(doc_caps, list):
        problems.append("trace captures is not a list")
    else:
        got = []
        seen_ids = {}
        for entry in doc_caps:
            if not isinstance(entry, dict):
                problems.append("trace capture entry %r is not an object" % (entry,))
                continue
            if not native_is_int(entry.get("tick")):
                problems.append("trace capture tick %r is not an integer"
                                % (entry.get("tick"),))
                continue
            got.append({"tick": entry["tick"], "id": entry.get("id"),
                        "name": entry.get("name")})
            if entry.get("id") in seen_ids:
                problems.append("trace capture id %r appears twice" % (entry.get("id"),))
            seen_ids[entry.get("id")] = True
        if got != expected_caps:
            problems.append("trace captures %r are not the plan captures %r"
                            % (got, expected_caps))
        if len(doc_caps) != len(expected_caps):
            problems.append("trace has %d captures, the plan has %d"
                            % (len(doc_caps), len(expected_caps)))
    fb = doc.get("framebuffer")
    if (not isinstance(fb, list) or len(fb) != 2
            or not all(native_is_int(v) for v in fb)):
        problems.append("trace framebuffer %r is not [w, h]" % (fb,))
    return problems


def native_expected_motion_rows(ticks, sequence):
    """Plan-derived expected loop motion index: WAIT idle, RUN hold, and in a
    goto phase RUN while the actor still moves (WAIT once arrived)."""
    rows = []
    index = 0
    for phase in sequence["phases"]:
        keys = [str(k) for k in phase.get("keys", [])]
        goto = phase.get("goto")
        for offset in range(phase["ticks"]):
            tick = index + offset
            if goto is not None:
                moved = True
                if tick > 0 and tick < len(ticks):
                    a = ticks[tick - 1]["actor"]
                    b = ticks[tick]["actor"]
                    moved = math.hypot(b["x"] - a["x"],
                                       b["y"] - a["y"]) > 0.5
                rows.append(NATIVE_RUN_INDEX if moved else NATIVE_WAIT_INDEX)
            else:
                rows.append(NATIVE_RUN_INDEX if keys else NATIVE_WAIT_INDEX)
        index += phase["ticks"]
    return rows


def native_anim_trace_checks(doc, ticks, sequence, add):
    """B-01: re-evaluate the native animation witness from the trace alone."""
    expected = native_expected_motion_rows(ticks, sequence)
    bad_motion = []
    keys_by_index = {}
    types_by_index = {}
    for i, rec in enumerate(ticks):
        motion = rec.get("motion")
        if not isinstance(motion, dict):
            bad_motion.append({"tick": i, "motion": motion})
            continue
        idx = motion.get("index")
        if idx != (expected[i] if i < len(expected) else None):
            bad_motion.append({"tick": i, "index": idx,
                               "expected": expected[i] if i < len(expected) else None})
        keys_by_index.setdefault(idx, set()).add(motion.get("key"))
        types_by_index.setdefault(idx, set()).add(motion.get("type"))
    wait_keys = keys_by_index.get(NATIVE_WAIT_INDEX, set())
    run_keys = keys_by_index.get(NATIVE_RUN_INDEX, set())
    wait_types = types_by_index.get(NATIVE_WAIT_INDEX, set())
    run_types = types_by_index.get(NATIVE_RUN_INDEX, set())
    stable = (len(wait_keys) == 1 and len(run_keys) == 1
              and len(wait_types) == 1 and len(run_types) == 1
              and wait_keys != run_keys
              and set(keys_by_index) <= {NATIVE_WAIT_INDEX, NATIVE_RUN_INDEX})
    add("motion_identity",
        {"order": "WAIT idle, RUN hold, WAIT release",
         "wait_index": NATIVE_WAIT_INDEX, "run_index": NATIVE_RUN_INDEX},
        {"bad": bad_motion[:4],
         "keys": {str(k): sorted(v) for k, v in keys_by_index.items()},
         "types": {str(k): sorted(v) for k, v in types_by_index.items()}},
        not bad_motion and stable)

    clip = [rec.get("clip_time") for rec in ticks]
    clip_numeric = bool(clip) and all(native_is_number(v) for v in clip)
    monotonic = clip_numeric and all(
        clip[i] > clip[i - 1] for i in range(1, len(clip)))
    # B-03: the clip clock is the engine fixed-step clock: first sample 17 ms,
    # then alternating 16/17 ms steps (the same schedule as engine_time).
    schedule = (clip_numeric
                and all(abs(float(clip[i]) - native_expected_time(i)) <= 2e-6
                        for i in range(len(clip))))
    aligned = (clip_numeric and all(
        abs(float(clip[i]) - float(ticks[i].get("engine_time", -1.0))) <= 2e-6
        for i in range(len(clip))))
    phases = []
    pos = 0
    for phase in sequence["phases"]:
        rows = ticks[pos:pos + phase["ticks"]]
        pos += phase["ticks"]
        if not rows:
            continue
        vals = [r.get("clip_time") for r in rows]
        numeric = all(native_is_number(v) for v in vals)
        steps_ok = numeric and all(
            NATIVE_CLIP_STEP[0] <= (vals[i] - vals[i - 1]) <= NATIVE_CLIP_STEP[1]
            for i in range(1, len(vals)))
        advance = (vals[-1] - vals[0]) if numeric else None
        ranges = [0.0, 0.0, 0.0]
        poses = [r.get("pose") for r in rows]
        if all(isinstance(q, list) and len(q) == 3
               and all(native_is_number(v) for v in q) for q in poses):
            for axis in range(3):
                col = [q[axis] for q in poses]
                ranges[axis] = max(col) - min(col)
        phases.append({"phase": str(phase["id"]), "ticks": len(rows),
                       "keys": [str(k) for k in phase.get("keys", [])],
                       "goto": phase.get("goto") is not None,
                       "clip_advance": round(advance, 6) if advance is not None else None,
                       "steps_ok": steps_ok,
                       "pose_range": round(max(ranges), 6)})
    moving = [q for q in phases if q["keys"] or q["goto"]]
    moving_ok = bool(moving) and all(
        q["steps_ok"] and q["clip_advance"] is not None
        and q["clip_advance"] >= 0.15 for q in moving)
    add("clip_time_advances",
        {"monotonic": True, "step_seconds": list(NATIVE_CLIP_STEP),
         "fixed_step_schedule": "17,16 ms from tick zero",
         "clip_equals_engine_time": True, "min_hold_advance": 0.15},
        {"monotonic": monotonic, "schedule": schedule, "aligned": aligned,
         "phases": phases},
        monotonic and schedule and aligned
        and all(q["steps_ok"] for q in phases) and moving_ok)

    pose_ok = bool(phases) and all(
        q["pose_range"] >= 0.5 for q in phases if q["ticks"] >= 4)
    add("pose_advances", {"min_range_units": 0.5},
        {"phases": [{"phase": q["phase"], "pose_range": q["pose_range"]}
                    for q in phases]}, pose_ok)

    def disp(rows):
        if len(rows) < 2:
            return 0.0
        a = rows[0]["actor"]
        b = rows[-1]["actor"]
        return math.hypot(b["x"] - a["x"], b["y"] - a["y"])
    pos = 0
    together = []
    for phase in sequence["phases"]:
        rows = ticks[pos:pos + phase["ticks"]]
        pos += phase["ticks"]
        if not rows:
            continue
        vals = [r.get("clip_time") for r in rows]
        adv = 0.0
        if all(native_is_number(v) for v in vals):
            adv = vals[-1] - vals[0]
        d = disp(rows)
        together.append({"phase": str(phase["id"]), "distance": round(d, 4),
                         "clip_advance": round(adv, 6),
                         "advances": bool(d >= 5.0 and adv >= 0.15)})
    add("locomotion_with_clip",
        {"min_distance": 5.0, "min_clip_advance": 0.15},
        {"phases": together}, any(q["advances"] for q in together))


def native_render_trace_check(doc, add):
    """B-03: render ownership re-evaluated from the trace alone.

    Schema 4: every tick row owns exactly one drawn frame (`renders` == 1) and
    `counts.renders_unowned` is 0.  An omitted render (0) or a duplicate (2)
    fails here as well as in the fresh validator/evidence gate.
    """
    ticks = doc.get("ticks") or []
    bad = []
    for rec in ticks:
        if not isinstance(rec, dict):
            bad.append({"tick": None, "renders": "row is not an object"})
            continue
        n = rec.get("renders")
        if not (native_is_int(n) and n == 1):
            bad.append({"tick": rec.get("index"), "renders": n})
    counts = doc.get("counts") or {}
    unowned = counts.get("renders_unowned")
    add("render_ownership",
        {"renders_per_tick": 1, "renders_unowned": 0},
        {"bad_ticks": bad[:6], "bad_count": len(bad),
         "renders_unowned": unowned, "ticks": len(ticks)},
        bool(ticks) and not bad and native_is_int(unowned) and unowned == 0)


def native_trace_checks(doc, name, sequence, archived=False):
    """Independent assertions re-evaluated from the trace alone.

    A fresh run (archived=False) always evaluates the animation witness and
    the render-ownership check; the archived path (archived=True) keeps
    schema-1/2/3 traces readable without the schema-4 fields."""
    if isinstance(sequence.get("map"), dict):
        return native_map_trace_checks(doc, name, sequence, archived=archived)
    checks = []

    def add(label, expected, actual, passed):
        checks.append({"name": label, "expected": expected, "actual": actual,
                       "pass": bool(passed)})

    ticks = doc.get("ticks") or []
    if not ticks:
        add("trace_ticks", {"min": 1}, {"ticks": 0}, False)
        return checks
    spawn = sequence.get("actor", {}).get("spawn", [20000, 20000, 0])
    look_height = float(sequence.get("camera", {}).get("height", 95.0))

    bad_vid = [rec["index"] for rec in ticks
               if rec["actor"].get("has") != 1 or rec["actor"].get("vid") != 1]
    add("actor_vid_exists", {"vid": 1, "has": 1}, {"bad_ticks": bad_vid}, not bad_vid)

    first = ticks[0]["actor"]
    add("spawn_position", spawn,
        [first.get("x"), first.get("y"), first.get("z")],
        abs(first["x"] - spawn[0]) <= 0.01 and abs(first["y"] - spawn[1]) <= 0.01
        and abs(first["z"] - spawn[2]) <= 0.01)

    idle = native_phase_rows(ticks, sequence, "idle_start")
    idle_range = [0.0, 0.0, 0.0]
    for axis, key in ((0, "x"), (1, "y"), (2, "z")):
        values = [row["actor"][key] for row in idle]
        if values:
            idle_range[axis] = max(values) - min(values)
    add("idle_stationary", {"max_range": 0.01}, {"range": idle_range},
        bool(idle) and max(idle_range) <= 0.01)

    def phase_move(phase_id):
        rows = native_phase_rows(ticks, sequence, phase_id)
        if len(rows) < 2:
            return 0.0, 0.0, (0.0, 0.0)
        a = rows[0]["actor"]
        b = rows[-1]["actor"]
        dx = b["x"] - a["x"]
        dy = b["y"] - a["y"]
        dist = math.hypot(dx, dy)
        duration = rows[-1]["engine_time"] - rows[0]["engine_time"]
        speed = dist / duration if duration > 0 else 0.0
        return dist, speed, (dx, dy)

    a_dist, a_speed, a_vec = phase_move("hold_a")
    add("hold_a_advances", {"min_distance": 5.0, "min_speed": 20.0},
        {"distance": round(a_dist, 4), "speed": round(a_speed, 4)},
        a_dist >= 5.0 and a_speed >= 20.0)

    s_a_dist, _s_a_speed, _s_a_vec = phase_move("settle_a")
    tol_a = max(0.5, 0.02 * a_dist)
    add("release_a_stops", {"max_distance": round(tol_a, 4)},
        {"distance": round(s_a_dist, 4)}, s_a_dist <= tol_a)

    rotate = native_phase_rows(ticks, sequence, "rotate_cam")
    add("camera_orbit_applied", {"start": 0.0, "orbit": 90.0},
        {"start": ticks[0]["camera"]["params"][2],
         "orbit": rotate[-1]["camera"]["params"][2] if rotate else None},
        abs(ticks[0]["camera"]["params"][2]) <= 0.5
        and bool(rotate) and abs(rotate[-1]["camera"]["params"][2] - 90.0) <= 0.5)

    hold_a = native_phase_rows(ticks, sequence, "hold_a")
    hold_b = native_phase_rows(ticks, sequence, "hold_b")
    yaw_a = hold_a[-1]["actor"]["yaw"] if hold_a else None
    yaw_b = hold_b[-1]["actor"]["yaw"] if hold_b else None
    yaw_delta = native_wrap(yaw_b - yaw_a) if (yaw_a is not None and yaw_b is not None) else None
    add("yaw_responds_90", {"abs_delta_deg": [60.0, 120.0]},
        {"yaw_a": yaw_a, "yaw_b": yaw_b,
         "delta": round(yaw_delta, 3) if yaw_delta is not None else None},
        yaw_delta is not None and 60.0 <= abs(yaw_delta) <= 120.0)

    b_dist, b_speed, b_vec = phase_move("hold_b")
    dot = None
    if a_dist > 0 and b_dist > 0:
        dot = (a_vec[0] * b_vec[0] + a_vec[1] * b_vec[1]) / (a_dist * b_dist)
    add("hold_b_turns", {"min_distance": 5.0, "min_speed": 20.0, "max_dot": 0.5},
        {"distance": round(b_dist, 4), "speed": round(b_speed, 4),
         "dot": round(dot, 4) if dot is not None else None},
        b_dist >= 5.0 and b_speed >= 20.0 and dot is not None and dot <= 0.5)

    s_b_dist, _s_b_speed, _s_b_vec = phase_move("settle_b")
    tol_b = max(0.5, 0.02 * b_dist)
    add("release_b_stops", {"max_distance": round(tol_b, 4)},
        {"distance": round(s_b_dist, 4)}, s_b_dist <= tol_b)

    add("motion_sequence", {"order": ["idle_start", "hold_a", "settle_a", "hold_b", "settle_b"]},
        {"idle": 0.0, "hold_a": round(a_dist, 3), "settle_a": round(s_a_dist, 3),
         "hold_b": round(b_dist, 3), "settle_b": round(s_b_dist, 3)},
        bool(idle) and a_dist >= 5.0 and b_dist >= 5.0
        and s_a_dist <= tol_a and s_b_dist <= tol_b)

    follow_bad = []
    for index in range(1, len(ticks)):
        prev = ticks[index - 1]["actor"]
        target = ticks[index]["camera"]["target"]
        if (abs(target[0] - prev["x"]) > 2.0
                or abs(target[1] + prev["y"]) > 2.0
                or abs(target[2] - look_height) > 2.0):
            follow_bad.append({"tick": index, "target": target,
                               "previous_actor": [prev["x"], prev["y"]]})
    add("camera_target_follows_actor",
        {"target": "previous tick actor (x, -y), z = camera height", "tolerance": 2.0},
        {"checked": len(ticks) - 1, "bad": follow_bad[:4]}, not follow_bad)

    offline_bad = [rec["index"] for rec in ticks if rec["offline"]["connected"] != 0]
    add("offline_not_connected", {"connected": 0}, {"bad_ticks": offline_bad},
        not offline_bad)

    dispatches = [rec["index"] for rec in ticks if rec.get("goto_dispatch")]
    add("no_goto_dispatch", {"dispatches": 0, "recorded": 0},
        {"dispatches": dispatches, "recorded": len(doc.get("goto") or [])},
        not dispatches and not (doc.get("goto") or []))

    times = [rec["engine_time"] for rec in ticks]
    monotonic = all(times[i + 1] >= times[i] for i in range(len(times) - 1))
    add("engine_time_monotonic", {"seconds": ">= 0.5"}, {"elapsed": round(times[-1] - times[0], 4)},
        monotonic and (times[-1] - times[0]) >= 0.5)

    render_required = (not archived) or doc.get("schema") == NATIVE_TRACE_SCHEMA
    anim_required = (not archived) or doc.get("schema") in (
        "e07-native-trace-3", "e07-native-trace-4")
    if anim_required:
        native_anim_trace_checks(doc, ticks, sequence, add)
    if render_required:
        native_render_trace_check(doc, add)
    required = list(NATIVE_SCENE_ASSERTIONS)
    if anim_required:
        required += NATIVE_ANIM_SCENE_ASSERTIONS
    if render_required:
        required.append(NATIVE_RENDER_ASSERTION)
    scene_failed = [a["name"] for a in doc.get("assertions", []) if not a.get("pass")]
    present = {a.get("name") for a in doc.get("assertions", [])}
    missing = [n for n in required if n not in present]
    add("scene_assertions", {"required": len(required)},
        {"failed": scene_failed, "missing": missing},
        not scene_failed and not missing)
    return checks


def native_map_trace_checks(doc, name, sequence, archived=False):
    """Independent assertions re-evaluated from the map trace alone."""
    checks = []

    def add(label, expected, actual, passed):
        checks.append({"name": label, "expected": expected, "actual": actual,
                       "pass": bool(passed)})

    ticks = doc.get("ticks") or []
    if not ticks:
        add("trace_ticks", {"min": 1}, {"ticks": 0}, False)
        return checks
    mcfg = sequence.get("map") or {}
    plateau = mcfg.get("plateau") or {}
    wall = mcfg.get("wall") or {}
    block_line = float(wall.get("block_line_y", 0.0))
    block = bool(mcfg.get("block"))
    spawn = sequence.get("actor", {}).get("spawn", [0, 0, 0])

    def rows(phase_id):
        out = []
        index = 0
        for phase in sequence["phases"]:
            chunk = ticks[index:index + phase["ticks"]]
            if phase["id"] == phase_id:
                out = chunk
            index += phase["ticks"]
        return out

    def move(rows_list):
        if len(rows_list) < 2:
            return 0.0, (0.0, 0.0)
        a = rows_list[0]["actor"]
        b = rows_list[-1]["actor"]
        dx = b["x"] - a["x"]
        dy = b["y"] - a["y"]
        return math.hypot(dx, dy), (dx, dy)

    bad_vid = [rec["index"] for rec in ticks
               if rec["actor"].get("has") != 1 or rec["actor"].get("vid") != 1]
    add("actor_vid_exists", {"vid": 1, "has": 1}, {"bad_ticks": bad_vid}, not bad_vid)

    first = ticks[0]["actor"]
    add("spawn_position", spawn, [first.get("x"), first.get("y"), first.get("z")],
        abs(first["x"] - spawn[0]) <= 0.01 and abs(first["y"] - spawn[1]) <= 0.01
        and abs(first["z"] - spawn[2]) <= 0.01)

    probes = (doc.get("map") or {}).get("probes") or {}
    pz = probes.get("plateau")
    fz = probes.get("floor")
    add("map_height_probes",
        {"plateau": plateau.get("z"), "floor": 0.0},
        {"plateau": pz[2] if isinstance(pz, list) and len(pz) == 3 else None,
         "floor": fz[2] if isinstance(fz, list) and len(fz) == 3 else None},
        isinstance(pz, list) and isinstance(fz, list)
        and abs(pz[2] - plateau.get("z", 0.0)) <= 1.0 and abs(fz[2]) <= 1.0)

    idle = rows("idle_start")
    idle_range = [0.0, 0.0, 0.0]
    for axis, key in ((0, "x"), (1, "y"), (2, "z")):
        values = [row["actor"][key] for row in idle]
        if values:
            idle_range[axis] = max(values) - min(values)
    add("idle_stationary", {"max_range": 0.05}, {"range": idle_range},
        bool(idle) and max(idle_range) <= 0.05)

    hp = rows("hold_plateau")
    hp_dist, _hp_vec = move(hp)
    hp_z = [row["actor"]["z"] for row in hp]
    add("plateau_height_on_actor",
        {"z": plateau.get("z"), "min_distance": 40.0},
        {"z_min": min(hp_z) if hp_z else None, "z_max": max(hp_z) if hp_z else None,
         "distance": round(hp_dist, 4)},
        bool(hp) and hp_dist >= 40.0
        and min(hp_z) >= plateau.get("z", 0.0) - 1.5
        and max(hp_z) <= plateau.get("z", 0.0) + 1.5
        and hp[-1]["actor"]["y"] >= plateau.get("y0", 0.0))

    sp_dist, _sp_vec = move(rows("settle_plateau"))
    sp_tol = max(0.5, 0.03 * hp_dist)
    add("release_plateau_stops", {"max_distance": round(sp_tol, 4)},
        {"distance": round(sp_dist, 4)}, sp_dist <= sp_tol)

    hf = rows("hold_to_floor")
    hf_dist, _hf_vec = move(hf)
    hf_end = hf[-1]["actor"] if hf else None
    add("height_crosses_to_floor",
        {"end_z": 0.0, "min_distance": 120.0},
        {"z": hf_end["z"] if hf_end else None,
         "y": hf_end["y"] if hf_end else None,
         "distance": round(hf_dist, 4)},
        hf_end is not None and abs(hf_end["z"]) <= 1.0
        and hf_end["y"] <= plateau.get("y0", 0.0) - 100.0 and hf_dist >= 120.0)

    sf_dist, _sf_vec = move(rows("settle_floor"))
    sf_tol = max(0.5, 0.03 * hf_dist)
    add("release_floor_stops", {"max_distance": round(sf_tol, 4)},
        {"distance": round(sf_dist, 4)}, sf_dist <= sf_tol)

    fl = rows("hold_floor")
    fl_dist, _fl_vec = move(fl)
    fl_z = [abs(row["actor"]["z"]) for row in fl]
    add("free_floor_hold_advances",
        {"min_distance": 60.0, "max_abs_z": 1.0,
         "end_y_at_least": round(block_line + 30.0, 4)},
        {"distance": round(fl_dist, 4),
         "max_abs_z": max(fl_z) if fl_z else None,
         "end_y": fl[-1]["actor"]["y"] if fl else None},
        bool(fl) and fl_dist >= 60.0 and max(fl_z) <= 1.0
        and fl[-1]["actor"]["y"] >= block_line + 30.0)

    sf2_dist, _sf2_vec = move(rows("settle_floor_2"))
    sf2_tol = max(0.5, 0.03 * fl_dist)
    add("release_floor_2_stops", {"max_distance": round(sf2_tol, 4)},
        {"distance": round(sf2_dist, 4)}, sf2_dist <= sf2_tol)

    hw = rows("hold_wall")
    hw_dist, _hw_vec = move(hw)
    hw_y = [row["actor"]["y"] for row in hw]
    tail = hw[-10:] if len(hw) >= 10 else hw
    tail_range = 0.0
    if tail:
        ys = [row["actor"]["y"] for row in tail]
        tail_range = max(ys) - min(ys)
    if block:
        add("wall_blocks_advance",
            {"min_y_at_least": round(block_line - 0.5, 4),
             "min_y_at_most": round(block_line + 30.0, 4),
             "stop_tail_range": 0.5, "min_distance": 80.0},
            {"min_y": min(hw_y) if hw_y else None,
             "end_y": hw[-1]["actor"]["y"] if hw else None,
             "tail_range": round(tail_range, 4),
             "distance": round(hw_dist, 4)},
            bool(hw) and min(hw_y) >= block_line - 0.5
            and min(hw_y) <= block_line + 30.0 and tail_range <= 0.5
            and hw_dist >= 80.0)
    else:
        add("wall_open_crosses",
            {"min_y_at_most": round(block_line - 40.0, 4), "min_distance": 250.0},
            {"min_y": min(hw_y) if hw_y else None,
             "end_y": hw[-1]["actor"]["y"] if hw else None,
             "distance": round(hw_dist, 4)},
            bool(hw) and min(hw_y) <= block_line - 40.0 and hw_dist >= 250.0)

    rc = rows("rotate_cam")
    rc_dist, _rc_vec = move(rc)
    add("camera_orbit_applied", {"start": 0.0, "orbit": 180.0},
        {"start": ticks[0]["camera"]["params"][2],
         "orbit": rc[-1]["camera"]["params"][2] if rc else None,
         "actor_move": round(rc_dist, 4)},
        ticks[0]["camera"]["params"][2] == 0.0
        and bool(rc) and abs(rc[-1]["camera"]["params"][2] - 180.0) <= 0.5
        and rc_dist <= 0.5)

    aw = rows("hold_away")
    aw_dist, aw_vec = move(aw)
    wall_end_y = hw[-1]["actor"]["y"] if hw else None
    add("turn_away_moves", {"min_distance": 60.0, "min_dy": 50.0},
        {"distance": round(aw_dist, 4), "dy": round(aw_vec[1], 4),
         "wall_end_y": wall_end_y,
         "end_y": aw[-1]["actor"]["y"] if aw else None},
        bool(aw) and aw_dist >= 60.0 and aw_vec[1] >= 50.0
        and wall_end_y is not None and aw[-1]["actor"]["y"] >= wall_end_y + 50.0)

    sa_dist, _sa_vec = move(rows("settle_away"))
    sa_tol = max(0.5, 0.03 * aw_dist)
    add("release_away_stops", {"max_distance": round(sa_tol, 4)},
        {"distance": round(sa_dist, 4)}, sa_dist <= sa_tol)

    goto_phase = None
    goto_index = None
    offset = 0
    for phase in sequence["phases"]:
        if phase["id"] == "goto":
            goto_phase = phase
            goto_index = offset
            break
        offset += phase["ticks"]
    if goto_phase is not None:
        gt = rows("goto")
        dest = goto_phase["goto"]
        # N-01: the goto is dispatched on the first update of the phase; the
        # last pre-command sample is the row just before it and sets the
        # first-step budget (a partial first-sample jump must fail).
        pre = ticks[goto_index - 1]["actor"] if goto_index else None
        start = gt[0]["actor"] if gt else None
        end = gt[-1]["actor"] if gt else None
        pre_d = (math.hypot(pre["x"] - dest[0], pre["y"] - dest[1])
                 if pre else 0.0)
        end_d = (math.hypot(end["x"] - dest[0], end["y"] - dest[1])
                 if end else None)
        first_step = (math.hypot(start["x"] - pre["x"], start["y"] - pre["y"])
                      if (start is not None and pre is not None) else None)
        steps = []
        for idx in range(1, len(gt)):
            a = gt[idx - 1]["actor"]
            b = gt[idx]["actor"]
            steps.append(math.hypot(b["x"] - a["x"], b["y"] - a["y"]))
        max_step = max(steps) if steps else 0.0
        want_calls = native_expected_goto(sequence)
        doc_calls = doc.get("goto")
        got_calls = []
        for entry in doc_calls if isinstance(doc_calls, list) else []:
            if isinstance(entry, dict):
                got_calls.append({"tick": entry.get("tick"),
                                  "phase": entry.get("phase"),
                                  "dest": entry.get("dest")})
        tick_dispatches = [rec["index"] for rec in ticks if rec.get("goto_dispatch")]
        strict_trace = (doc.get("schema") == "e07-native-trace-2"
                        or any("goto_dispatch" in rec for rec in ticks))
        dispatch_ok = (got_calls == want_calls and len(want_calls) == 1
                       and (not strict_trace or tick_dispatches == [goto_index]))
        add("goto_arrives_without_snap",
            {"dest": [int(dest[0]), int(dest[1])], "max_end_distance": 12.0,
             "min_pre_distance": 100.0, "max_subsequent_step": 15.0,
             "max_first_step": 20.0, "goto_calls": 1},
            {"pre_distance": round(pre_d, 4),
             "end_distance": round(end_d, 4) if end_d is not None else None,
             "max_subsequent_step": round(max_step, 4),
             "first_step": round(first_step, 4) if first_step is not None else None,
             "goto_calls": len(got_calls),
             "dispatch_tick": tick_dispatches},
            pre is not None and start is not None and end is not None
            and pre_d >= 100.0 and end_d is not None and end_d <= 12.0
            and first_step is not None and first_step <= 20.0
            and max_step <= 15.0 and dispatch_ok)

    # B-02: camera target follows the actor including its engine Z (plateau,
    # descent, floor): the Z delta target_z - prev_actor_z must stay constant,
    # and the target Z must actually rise by the plateau height.  An explicit
    # camera re-submit (rotation change) re-seeds the height for a tick or two
    # (engine behaviour), so those rows are excluded from the delta check.
    rot_changes = set()
    for index in range(1, len(ticks)):
        if (ticks[index]["camera"]["params"][2]
                != ticks[index - 1]["camera"]["params"][2]):
            rot_changes.add(index)
    follow_bad = []
    base_dz = None
    max_target_z = None
    for index in range(1, len(ticks)):
        prev = ticks[index - 1]["actor"]
        target = ticks[index]["camera"]["target"]
        if max_target_z is None or target[2] > max_target_z:
            max_target_z = target[2]
        if (abs(target[0] - prev["x"]) > 2.0 or abs(target[1] + prev["y"]) > 2.0):
            follow_bad.append({"tick": index, "target": target,
                               "prev_actor": [prev["x"], prev["y"]]})
        settling = (index in rot_changes or (index - 1) in rot_changes
                    or (index - 2) in rot_changes)
        if index >= 2 and not settling:
            dz = target[2] - prev["z"]
            if base_dz is None:
                base_dz = dz
            elif abs(dz - base_dz) > 2.0:
                follow_bad.append({"tick": index, "target_z": target[2],
                                   "actor_z": prev["z"], "dz": round(dz, 4),
                                   "base_dz": round(base_dz, 4)})
    look_height = float(sequence.get("camera", {}).get("height", 95.0))
    plateau_z = float(((sequence.get("map") or {}).get("plateau") or {}).get("z", 0.0))
    plateau_ok = (plateau_z <= 0.0 or (max_target_z is not None
                                       and max_target_z >= plateau_z + look_height - 2.0))
    add("camera_target_follows_actor",
        {"target": "previous update actor (x, -y, z) + constant height",
         "tolerance": 2.0, "min_base_dz": round(look_height - 2.0, 4),
         "max_target_z_at_least": round(plateau_z + look_height - 2.0, 4),
         "camera_resubmit_rows_excluded": sorted(rot_changes)},
        {"base_dz": round(base_dz, 4) if base_dz is not None else None,
         "max_target_z": max_target_z,
         "bad": follow_bad[:4]},
        len(ticks) > 2 and base_dz is not None
        and base_dz >= look_height - 2.0 and plateau_ok and not follow_bad)

    # B-02: camera-relative steering on the map: the same "up" key moves the
    # actor one way at camera rotation 0 and the opposite way after the 180
    # degree orbit.
    hp_rows = rows("hold_plateau")
    aw_rows = rows("hold_away")
    hp_dist_v, hp_vec = move(hp_rows)
    aw_dist_v, aw_vec = move(aw_rows)
    steer_dot = None
    if hp_dist_v > 0.0 and aw_dist_v > 0.0:
        steer_dot = (hp_vec[0] * aw_vec[0] + hp_vec[1] * aw_vec[1]) / (
            hp_dist_v * aw_dist_v)
    rc_rows = rows("rotate_cam")
    add("camera_relative_steer",
        {"key": "up", "camera_rotation": [0.0, 180.0], "max_direction_dot": -0.5},
        {"direction_dot": round(steer_dot, 4) if steer_dot is not None else None,
         "orbit_end": rc_rows[-1]["camera"]["params"][2] if rc_rows else None},
        steer_dot is not None and steer_dot <= -0.5 and bool(rc_rows)
        and abs(rc_rows[-1]["camera"]["params"][2] - 180.0) <= 0.5)

    offline_bad = [rec["index"] for rec in ticks if rec["offline"]["connected"] != 0]
    add("offline_not_connected", {"connected": 0}, {"bad_ticks": offline_bad},
        not offline_bad)

    times = [rec["engine_time"] for rec in ticks]
    monotonic = all(times[i + 1] >= times[i] for i in range(len(times) - 1))
    add("engine_time_monotonic", {"seconds": ">= 2.0"},
        {"elapsed": round(times[-1] - times[0], 4)},
        monotonic and (times[-1] - times[0]) >= 2.0)

    render_required = (not archived) or doc.get("schema") == NATIVE_TRACE_SCHEMA
    anim_required = (not archived) or doc.get("schema") in (
        "e07-native-trace-3", "e07-native-trace-4")
    if anim_required:
        native_anim_trace_checks(doc, ticks, sequence, add)
    if render_required:
        native_render_trace_check(doc, add)
    required = [n for n in NATIVE_MAP_SCENE_ASSERTIONS
                if n not in ("wall_blocks_advance", "wall_open_crosses")]
    required.append("wall_blocks_advance" if block else "wall_open_crosses")
    if anim_required:
        required += NATIVE_ANIM_SCENE_ASSERTIONS
    if render_required:
        required.append(NATIVE_RENDER_ASSERTION)
    scene_failed = [a["name"] for a in doc.get("assertions", []) if not a.get("pass")]
    present = {a.get("name") for a in doc.get("assertions", [])}
    missing = [n for n in required if n not in present]
    add("scene_assertions", {"required": len(required)},
        {"failed": scene_failed, "missing": missing},
        not scene_failed and not missing)
    return checks


FROZEN_CLIP_EXPECTED_FAILED = ["clip_time_advances", "locomotion_with_clip",
                               "pose_advances", "scene_assertions"]


def native_evidence_checks(trace, sequence, log_text):
    """B-03 runtime gate: the schema-4 evidence contract on every fresh run.

    Render ownership (B-03): every trace row records its own drawn frames
    (`renders`) and must have exactly 1 in fixed-step, capture ticks included;
    counts.renders must equal the sum of the per-tick counts and be equal to
    plan/ticks/updates; counts.renders_unowned (drawn frames no update owned)
    must be 0.  Captures requested == completed == planned with no misses; the
    process log reports the same counters plus exactly one extra exit-only
    render after trace finalization.  The exact 17/16 ms engine clock and the
    clip clock alignment are enforced by validate_native_trace and
    clip_time_advances.
    """
    checks = []

    def add(label, expected, actual, passed):
        checks.append({"name": label, "expected": expected, "actual": actual,
                       "pass": bool(passed)})

    add("trace_schema_fresh", {"schema": NATIVE_TRACE_SCHEMA},
        {"schema": trace.get("schema")},
        trace.get("schema") == NATIVE_TRACE_SCHEMA)

    plan_caps = len(sequence.get("captures", []))
    plan_ticks = sum(int(ph["ticks"]) for ph in sequence.get("phases", []))
    rows = trace.get("ticks") or []
    bad_render = []
    row_renders = 0
    for rec in rows:
        if not isinstance(rec, dict):
            bad_render.append({"tick": None, "renders": "row is not an object"})
            continue
        n = rec.get("renders")
        if not native_is_int(n) or n != 1:
            bad_render.append({"tick": rec.get("index"), "renders": n})
        else:
            row_renders += n
    counts = trace.get("counts")
    counts_ok = False
    if isinstance(counts, dict):
        keys = ("ticks", "plan", "updates", "renders", "renders_unowned",
                "captures", "captures_requested", "captures_completed",
                "captures_missed")
        if all(native_is_int(counts.get(k)) for k in keys):
            counts_ok = (counts["ticks"] == plan_ticks == counts["plan"]
                         == counts["updates"] == counts["renders"]
                         == len(rows)
                         == counts["renders_unowned"] + row_renders
                         and counts["captures"] == counts["captures_completed"]
                         == counts["captures_requested"] == plan_caps
                         and counts["captures_missed"] == 0)
    ownership_ok = (not bad_render and row_renders == plan_ticks and counts_ok)
    add("render_ownership_per_tick",
        {"renders_per_tick": 1, "ticks": plan_ticks, "renders": plan_ticks,
         "renders_unowned": 0, "captures_requested": plan_caps,
         "captures_completed": plan_caps, "captures_missed": 0},
        {"bad_ticks": bad_render[:6], "bad_count": len(bad_render),
         "sum_tick_renders": row_renders, "counts": counts},
        ownership_ok)

    done = [l for l in log_text.splitlines() if l.startswith("NATIVE done ")]
    parsed = None
    if len(done) == 1:
        m = re.match(r"^NATIVE done ticks=(\d+) renders=(\d+) updates=(\d+) "
                     r"captures=(\d+) requested=(\d+) completed=(\d+) "
                     r"missed=(\d+) reason=(\S*)$", done[0])
        if m:
            parsed = {k: int(m.group(i + 1)) for i, k in enumerate(
                ("ticks", "renders", "updates", "captures", "requested",
                 "completed", "missed"))}
    log_ok = False
    if parsed is not None and isinstance(counts, dict):
        log_ok = (parsed["ticks"] == counts.get("ticks")
                  and parsed["updates"] == counts.get("updates")
                  and parsed["renders"] == counts.get("renders", -1) + 1
                  and parsed["captures"] == counts.get("captures_completed")
                  and parsed["requested"] == plan_caps
                  and parsed["completed"] == plan_caps
                  and parsed["missed"] == 0)
    add("done_log_counts",
        {"exit_only_extra_render": 1,
         "log": "ticks=updates, renders=counts.renders+1, captures=completed"},
        {"lines": done[:1], "parsed": parsed}, log_ok)
    return checks


def run_native(name, accept=False, candidate=False, mutate=False,
               render_fault=None, fail_after_create=None):
    """Run one native witness scenario: client run, trace validation, checks.

    Fresh execution is fail-closed (B-03): the trace must be schema 4, the
    plan/capture/clock/render-ownership contract and the animation witness are
    mandatory, and the golden may be staged (accept) only when every gate
    passed.  N-08: the controls are explicit arguments, never inherited:
    mutate=True sets OPENMT2_TESTROOM_MUTATE=1 for this child only (the
    frozen-clip negative), render_fault="omit:<tick>"|"dup:<tick>" and
    fail_after_create="after_create"|"after_select" are the negative-control
    injections; fixed-step is always set on the native child."""
    from PIL import Image
    res = {"scenario": name, "kind": "native", "exit_code": -1, "timed_out": False,
           "seconds": 0.0, "checks": [], "captures": [], "trace": None,
           "scene_assertions": [], "problems": [], "mutate": bool(mutate)}
    problem = validate_run_dir()
    if problem:
        res["problems"].append(problem)
        res["ok"] = False
        res["error"] = problem
        return res
    seq_file, seq_sha, seq_problems = c3_sequence_paths(name)
    if seq_problems:
        res["problems"].extend(seq_problems)
        res["ok"] = False
        res["error"] = seq_problems[0]
        return res
    sequence = json.loads(seq_file.read_text())
    if (sequence.get("schema") != NATIVE_SEQUENCE_SCHEMA
            or sequence.get("sequence") != name):
        res["problems"].append("sequence %s schema/id mismatch" % seq_file.name)
        res["ok"] = False
        return res
    plan_problems = native_capture_plan_problems(sequence)
    if plan_problems:
        res["problems"].extend("capture plan: " + p for p in plan_problems)
        res["ok"] = False
        res["error"] = plan_problems[0]
        return res
    state_dir = RUN_DIR / C3_STATE_DIR
    state_dir.mkdir(exist_ok=True)
    trace_path = state_dir / (name + ".json")
    if trace_path.is_symlink() or trace_path.exists():
        trace_path.unlink()
    for entry in sequence.get("captures", []):
        old = RUN_DIR / CAPTURE_DIR / entry["name"]
        if old.is_symlink() or old.exists():
            try:
                old.unlink()
            except OSError as exc:
                res["problems"].append("cannot remove stale capture %s: %s"
                                       % (entry["name"], exc))
    log = RUN_DIR / "logs" / (name + ".log")
    controls = {
        "LD_LIBRARY_PATH": str(RUN_DIR / "runtime"),
        "OPENMT2_TESTROOM": "1",
        "OPENMT2_PYTHON_STDLIB": str(LIB_REAL),
        "OPENMT2_TESTROOM_RUN_DIR": str(RUN_DIR),
        "OPENMT2_E07_MODE": "native",
        "OPENMT2_E07_SEQUENCE": seq_file.name,
        # the native fixed-step contract is scoped to this child only
        "OPENMT2_TESTROOM_FIXED_STEP": "1",
    }
    if mutate:
        controls["OPENMT2_TESTROOM_MUTATE"] = "1"
    if render_fault:
        controls["OPENMT2_TESTROOM_RENDER_FAULT"] = render_fault
    if fail_after_create:
        controls["OPENMT2_E07_FAIL_AFTER_CREATE"] = fail_after_create
    env = child_env(controls)
    started = time.time()
    timed_out = False
    with open(log, "wb") as out:
        proc = subprocess.Popen(["./openmt2"], cwd=str(RUN_DIR), env=env, stdout=out,
                                stderr=out, start_new_session=True)
        try:
            proc.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    log_text = log.read_text(errors="replace")
    res["exit_code"] = proc.returncode
    res["timed_out"] = timed_out
    res["seconds"] = round(time.time() - started, 2)
    script_errors = [l for l in log_text.splitlines() if ":: script call " in l]
    callback_failures = [l for l in log_text.splitlines() if "script callback failure" in l]
    res["script_errors"] = script_errors
    res["callback_failures"] = callback_failures
    if timed_out:
        res["problems"].append("timed out")
    if res["exit_code"] != 0:
        res["problems"].append("client exit code %s" % res["exit_code"])
    if script_errors:
        res["problems"].append("%d script error line(s)" % len(script_errors))
    if callback_failures:
        res["problems"].append("%d script callback failure line(s)" % len(callback_failures))
    post_problem = validate_run_dir()
    cap_dir = RUN_DIR / CAPTURE_DIR
    if post_problem is None and not cap_dir.is_dir():
        post_problem = "capture dir is not a real directory after the run: %s" % cap_dir
    if post_problem is not None:
        res["problems"].append(post_problem)

    trace = None
    if trace_path.is_symlink():
        res["problems"].append("trace is a symlink")
    elif not trace_path.is_file():
        res["problems"].append("missing trace: state/%s.json was not written" % name)
    elif trace_path.stat().st_mtime < started - 1.0:
        res["problems"].append("stale trace: state/%s.json predates this run" % name)
    else:
        raw = trace_path.read_bytes()
        res["trace"] = {"path": "state/%s.json" % name, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest()}
        try:
            trace = json.loads(raw)
        except ValueError as exc:
            res["problems"].append("trace is not valid JSON: %s" % exc)
    if trace is not None:
        # B-03: a fresh execution must be schema 4; the archive path is the
        # only reader for schema 1/2/3 traces (check-archive).
        trace_problems = validate_native_trace(trace, name, sequence, seq_sha)
        res["trace"]["problems"] = trace_problems
        res["trace"]["valid"] = not trace_problems
        res["problems"].extend(trace_problems)
        res["scene_assertions"] = trace.get("assertions", [])
        res["checkpoints"] = trace.get("checkpoints", {})
        res["input_plan"] = [
            [str(ph["id"]), int(ph["ticks"]), [str(k) for k in ph.get("keys", [])],
             float(ph.get("camera_rotation", 0.0)),
             [int(ph["goto"][0]), int(ph["goto"][1])] if ph.get("goto") else None]
            for ph in sequence.get("phases", [])]
        doc_map = trace.get("map")
        if isinstance(doc_map, dict):
            wall_rows = [rec["actor"]["y"] for rec in (trace.get("ticks") or [])
                         if rec.get("phase") == "hold_wall"]
            res["map_summary"] = {
                "block": bool(doc_map.get("block")),
                "block_line_y": float(doc_map["wall"]["block_line_y"]),
                "hold_wall_min_y": min(wall_rows) if wall_rows else None,
                "hold_wall_end_y": wall_rows[-1] if wall_rows else None,
            }
        checks = native_trace_checks(trace, name, sequence)
        checks.extend(native_evidence_checks(trace, sequence, log_text))
        res["checks"] = checks
        for check in checks:
            if not check["pass"]:
                res["problems"].append("check %s failed (expected %r, actual %r)"
                                       % (check["name"], check["expected"], check["actual"]))

    pngs = {}
    stats = {}
    for entry in sequence.get("captures", []):
        shot_path = cap_dir / entry["name"]
        if shot_path.is_symlink():
            res["problems"].append("capture %s is a symlink" % entry["name"])
            continue
        if not shot_path.is_file():
            res["problems"].append("capture %s was not written" % entry["name"])
            continue
        png = RUN_DIR / "frames" / (name + "__" + entry["id"] + ".png")
        try:
            shot = Image.open(shot_path)
            dims = list(shot.size)
            if dims != NATIVE_FRAME_SIZE:
                res["problems"].append("capture %s is %dx%d, not the pinned %dx%d"
                                       % (entry["name"], dims[0], dims[1],
                                          NATIVE_FRAME_SIZE[0], NATIVE_FRAME_SIZE[1]))
            shot.convert("RGB").save(png)
        except Exception as exc:
            res["problems"].append("capture %s is not a readable TGA: %s: %s"
                                   % (entry["name"], exc.__class__.__name__, exc))
            continue
        st = native_frame_stats(png)
        if st["size"] != NATIVE_FRAME_SIZE:
            res["problems"].append("capture %s png size %r is not %r"
                                   % (entry["name"], st["size"], NATIVE_FRAME_SIZE))
        pngs[entry["id"]] = png
        stats[entry["id"]] = st
        res["captures"].append({"id": entry["id"], "tick": entry["tick"],
                                "name": entry["name"], "png": str(png),
                                "bytes": shot_path.stat().st_size,
                                "colors": st["colors"], "content_px": st["content_px"],
                                "bbox": st["bbox"], "centroid": st["centroid"]})
    if len(pngs) != len(sequence.get("captures", [])):
        res["problems"].append("captures incomplete: %d of %d"
                               % (len(pngs), len(sequence.get("captures", []))))
    else:
        image_checks = []
        for cap_id, st in sorted(stats.items()):
            image_checks.append({"name": "frame_%s_has_actor" % cap_id,
                                 "expected": {"min_content_px": 40},
                                 "actual": {"content_px": st["content_px"],
                                            "colors": st["colors"]},
                                 "pass": st["content_px"] >= 40})
        if "idle" in pngs and "hold_a" in pngs:
            d = native_frame_diff(pngs["idle"], pngs["hold_a"])
            image_checks.append({"name": "frame_idle_differs_from_hold",
                                 "expected": {"min_differing_px": 20},
                                 "actual": {"differing_px": d}, "pass": d >= 20})
        # No raw pixel diff between hold_a and hold_b: after the 90 degree
        # orbit the yaw-270 symmetric flat quad lands at the same screen
        # position and can render pixel-identical to hold_a.  The turn is
        # asserted from engine observables in the trace instead:
        # camera_orbit_applied (orbit 90), yaw_responds_90 (yaw delta
        # 60..120 deg) and hold_b_turns (movement direction dot <= 0.5).
        if "idle" in pngs and "plateau" in pngs:
            d = native_frame_diff(pngs["idle"], pngs["plateau"])
            image_checks.append({"name": "frame_idle_differs_from_plateau",
                                 "expected": {"min_differing_px": 20},
                                 "actual": {"differing_px": d}, "pass": d >= 20})
        res["image_checks"] = image_checks
        for check in image_checks:
            if not check["pass"]:
                res["problems"].append("image check %s failed (expected %r, actual %r)"
                                       % (check["name"], check["expected"], check["actual"]))

    diag = {
        "init_lines": sum(1 for l in log_text.splitlines() if l.startswith("NATIVE init ")),
        "done_lines": sum(1 for l in log_text.splitlines() if l.startswith("NATIVE done ")),
        "trace_lines": sum(1 for l in log_text.splitlines() if l.startswith("NATIVE trace ")),
        "loop_enter": sum(1 for l in log_text.splitlines() if "Entering main engine loop" in l),
        "loop_exit": sum(1 for l in log_text.splitlines() if "Main engine loop terminated" in l),
        "captured_lines": sum(1 for l in log_text.splitlines() if "frame captured" in l),
        "connect_lines": [l for l in log_text.splitlines()
                          if "connected" in l.lower() or "ConnectToAccountServer" in l
                          or "socket" in l.lower()][:4],
        "sdl_lines": [l for l in log_text.splitlines() if l.startswith("[SDL2]")][:4],
        "present_errors": [l for l in log_text.splitlines()
                           if "present" in l.lower() and ("fail" in l.lower()
                                                          or "error" in l.lower())],
    }
    res["client_log"] = diag
    if diag["connect_lines"]:
        res["problems"].append("client log shows connection lines: %r" % diag["connect_lines"][:2])
    if diag["present_errors"]:
        res["problems"].append("present errors in the client log: %r" % diag["present_errors"][:2])
    for key, want in (("init_lines", 1), ("done_lines", 1), ("trace_lines", 1),
                      ("loop_enter", 1), ("loop_exit", 1)):
        if diag[key] != want:
            res["problems"].append("client log %s=%r, expected %r" % (key, diag[key], want))

    refusal = list(res["problems"])
    if timed_out:
        refusal.append("timed out")
    if res["exit_code"] != 0:
        refusal.append("client exit code %s" % res["exit_code"])
    if script_errors:
        refusal.append("%d script error line(s)" % len(script_errors))
    if callback_failures:
        refusal.append("%d script callback failure line(s)" % len(callback_failures))

    golden_id = sequence.get("golden_capture", "hold_a")
    golden_png = pngs.get(golden_id)
    golden_file = GOLDEN_DIR / (name + ".png")
    res["golden_capture"] = golden_id
    if accept:
        if refusal:
            res["golden"] = "refused: " + "; ".join(refusal)
        elif golden_png is None:
            res["golden"] = "refused: golden capture %s missing" % golden_id
        else:
            # N-04/N-07: stage the candidate with a manifest (sha256, bytes);
            # main() promotes the validated whole set only after every gate.
            stage_dir = RUN_DIR / "golden-candidates"
            stage_dir.mkdir(parents=True, exist_ok=True)
            staged = stage_dir / (name + ".png")
            Image.open(golden_png).save(staged)
            manifest = {"scenario": name, "candidate": staged.name,
                        "sha256": hashlib.sha256(staged.read_bytes()).hexdigest(),
                        "bytes": staged.stat().st_size,
                        "golden_capture": golden_id}
            (stage_dir / (name + ".manifest.json")).write_text(
                json.dumps(manifest, indent=1, sort_keys=True))
            res["golden_candidate"] = str(staged)
            res["golden_manifest"] = manifest
            res["golden"] = "staged"
    elif golden_png is not None:
        if golden_file.is_file():
            sim, extra = similarity(golden_file, golden_png)
            res["similarity"] = round(sim, 3)
            res["matches_golden"] = sim >= MIN_SIMILARITY
            res["diff"] = extra
            res["golden"] = "matched" if res["matches_golden"] else "mismatched"
        else:
            res["matches_golden"] = None
            res["note"] = "no golden for %s (candidate stage)" % name
    golden_ok = True
    if accept:
        golden_ok = res.get("golden") == "staged"
    else:
        golden_ok = res.get("matches_golden", None)
        if golden_ok is None:
            golden_ok = candidate
    res["ok"] = (not res["problems"] and res["exit_code"] == 0 and not timed_out
                 and not script_errors and not callback_failures and bool(golden_ok))
    return res


def native_state_rows(doc):
    """Rows that must be identical between the positive and frozen-clip runs."""
    rows = []
    for rec in doc.get("ticks", []):
        rows.append({
            "index": rec.get("index"), "phase": rec.get("phase"),
            "key_state": rec.get("key_state"), "key_edges": rec.get("key_edges"),
            "goto_dispatch": rec.get("goto_dispatch"),
            "engine_time": rec.get("engine_time"),
            "actor": rec.get("actor"), "camera": rec.get("camera"),
            "motion": rec.get("motion"), "offline": rec.get("offline"),
        })
    return rows


def frozen_clip_negative(name="c3_native_move"):
    """Required regression: the real frozen-clip negative (B-01/N-08).

    Runs the positive scenario, then the same scenario with the native clip
    freeze (OPENMT2_TESTROOM_MUTATE=1, fixed-step) and asserts:
      * the frozen trace is a valid fresh schema-4 trace;
      * exactly the expected check IDs fail: clip_time_advances, pose_advances,
        locomotion_with_clip and the aggregate scene_assertions;
      * actor, camera, engine clock, key edges, goto dispatch and motion identity
        are identical to the positive run (actor state preserved);
      * the frozen run is red (exit 3, ok False, golden not matched).
    Writes <run_dir>/frozen-clip-negative.json and returns 0 only when all hold.
    """
    # The regression runs in its own scratch run dir under <run_dir> so the
    # positive trace/captures/log of the normal run step are never overwritten.
    global RUN_DIR
    main_run_dir = RUN_DIR
    scratch = main_run_dir / "frozen-clip-negative"
    if scratch.exists():
        shutil.rmtree(scratch)
    (scratch / "logs").mkdir(parents=True)
    (scratch / "frames").mkdir(exist_ok=True)
    (scratch / CAPTURE_DIR).mkdir(exist_ok=True)
    for link, target in (("openmt2", BUILD), ("pack", PACK),
                         ("runtime", RUNTIME), ("lib", LIB_REAL)):
        (scratch / link).symlink_to(target)
    texset = PACK / "testroom" / "textureset"
    if texset.is_dir():
        (scratch / "textureset").symlink_to(texset)
    RUN_DIR = scratch
    pos_doc = None
    neg_doc = None
    try:
        res_pos = run_native(name)
        pos_trace_path = RUN_DIR / C3_STATE_DIR / (name + ".json")
        pos_raw = pos_trace_path.read_bytes() if pos_trace_path.is_file() else None
        if pos_raw is not None:
            (RUN_DIR / C3_STATE_DIR / (name + ".positive.json")).write_bytes(pos_raw)
            try:
                pos_doc = json.loads(pos_raw)
            except ValueError:
                pos_doc = None
        pos_log = RUN_DIR / "logs" / (name + ".log")
        if pos_log.is_file():
            shutil.copyfile(pos_log, RUN_DIR / "logs" / (name + ".positive.log"))
        res_neg = run_native(name, mutate=True)
        neg_trace_path = RUN_DIR / C3_STATE_DIR / (name + ".json")
        neg_raw = neg_trace_path.read_bytes() if neg_trace_path.is_file() else None
        if neg_raw is not None:
            (RUN_DIR / C3_STATE_DIR / (name + ".frozen-clip.json")).write_bytes(neg_raw)
            try:
                neg_doc = json.loads(neg_raw)
            except ValueError:
                neg_doc = None
        neg_log = RUN_DIR / "logs" / (name + ".log")
        if neg_log.is_file():
            shutil.copyfile(neg_log, RUN_DIR / "logs" / (name + ".frozen-clip.log"))
        # the canonical state/ and logs/ names stay the positive run
        if pos_raw is not None:
            (RUN_DIR / C3_STATE_DIR / (name + ".json")).write_bytes(pos_raw)
        if (RUN_DIR / "logs" / (name + ".positive.log")).is_file():
            shutil.copyfile(RUN_DIR / "logs" / (name + ".positive.log"),
                            RUN_DIR / "logs" / (name + ".log"))
    finally:
        RUN_DIR = main_run_dir
    checks = []

    def add(label, passed, detail):
        checks.append({"name": label, "pass": bool(passed), "detail": detail})

    pos_checks = {c["name"]: c for c in res_pos.get("checks", [])}
    neg_checks = {c["name"]: c for c in res_neg.get("checks", [])}
    neg_failed = sorted(n for n, c in neg_checks.items() if not c.get("pass"))
    pos_failed = sorted(n for n, c in pos_checks.items() if not c.get("pass"))
    add("positive_green",
        res_pos.get("ok") is True and (res_pos.get("trace") or {}).get("valid") is True
        and not pos_failed,
        {"ok": res_pos.get("ok"), "exit": res_pos.get("exit_code"),
         "failed": pos_failed, "golden": res_pos.get("golden")})
    add("negative_trace_valid_schema4",
        (res_neg.get("trace") or {}).get("valid") is True and isinstance(neg_doc, dict)
        and neg_doc.get("schema") == NATIVE_TRACE_SCHEMA,
        {"valid": (res_neg.get("trace") or {}).get("valid"),
         "problems": (res_neg.get("trace") or {}).get("problems")})
    add("negative_failed_check_ids", neg_failed == FROZEN_CLIP_EXPECTED_FAILED,
        {"failed": neg_failed, "expected": FROZEN_CLIP_EXPECTED_FAILED})
    add("negative_scene_assertions_failed",
        isinstance(neg_doc, dict)
        and sorted((neg_doc.get("exit") or {}).get("failed") or [])
        == sorted(FROZEN_CLIP_EXPECTED_FAILED[:3])
        and (neg_doc.get("exit") or {}).get("reason") in ("phases", "assertions_failed"),
        {"exit": (neg_doc or {}).get("exit")})
    add("negative_red",
        res_neg.get("exit_code") == 3 and res_neg.get("ok") is False
        and res_neg.get("golden") not in ("matched", "written")
        and res_neg.get("matches_golden") is not True,
        {"exit": res_neg.get("exit_code"), "ok": res_neg.get("ok"),
         "golden": res_neg.get("golden"), "sim": res_neg.get("similarity")})
    state_ok = (isinstance(pos_doc, dict) and isinstance(neg_doc, dict)
                and native_state_rows(pos_doc) == native_state_rows(neg_doc)
                and bool(neg_doc.get("ticks")))
    add("actor_state_preserved", state_ok,
        {"rows": len((pos_doc or {}).get("ticks", [])),
         "negative_rows": len((neg_doc or {}).get("ticks", [])),
         "clip_time_negative_ticks": sorted({r.get("clip_time")
                                             for r in (neg_doc or {}).get("ticks", [])})[:3]})
    ok = all(c["pass"] for c in checks)
    out = {"scenario": name, "ok": ok,
           "positive_trace_sha256": (res_pos.get("trace") or {}).get("sha256"),
           "negative_trace_sha256": (res_neg.get("trace") or {}).get("sha256"),
           "checks": checks}
    (main_run_dir / "frozen-clip-negative.json").write_text(json.dumps(out, indent=1))
    print("FROZEN-CLIP negative scenario=%s: %s" % (name, "PASS" if ok else "FAIL"))
    for c in checks:
        print("  %-32s %s%s" % (c["name"], "PASS" if c["pass"] else "FAIL",
                                "" if c["pass"] else "  %r" % (c["detail"],)))
    return 0 if ok else 1


def check_archived_traces(name, paths):
    """Read-only validation of archived native traces (schemas 1/2/3).

    The ONLY reader that accepts schema-1/2 traces: fresh run/accept refuse
    them (B-03)."""
    seq_file, seq_sha, seq_problems = c3_sequence_paths(name)
    if seq_problems:
        print("archive-check: %s" % seq_problems[0], file=sys.stderr)
        return 2
    sequence = json.loads(seq_file.read_text())
    rc = 0
    for path in paths:
        doc = None
        try:
            doc = json.loads(Path(path).read_text())
        except (OSError, ValueError) as exc:
            print("archive-check %s: unreadable (%s)" % (path, exc))
            rc = 1
            continue
        problems = validate_native_trace(doc, name, sequence, seq_sha, archived=True)
        checks = native_trace_checks(doc, name, sequence, archived=True)
        failed = [c["name"] for c in checks if not c.get("pass")]
        ok = not problems and not failed
        print("archive-check %-60s schema=%-18s %s%s"
              % (path, doc.get("schema") if isinstance(doc, dict) else None,
                 "PASS" if ok else "FAIL",
                 "" if ok else " problems=%s failed=%s" % (problems[:2], failed[:4])))
        if not ok:
            rc = 1
    return rc

def selftest_c3_accept_refusals():
    """accept must refuse a c3 golden unless every gate passed."""
    global GOLDEN_DIR, TIMEOUT, RUN_DIR
    import shutil
    checks = []
    saved_golden = GOLDEN_DIR
    saved_timeout = TIMEOUT
    saved_run_dir = RUN_DIR
    tmpdir = RUN_DIR / "selftest-c3-goldens"
    if tmpdir.is_dir():
        shutil.rmtree(tmpdir)
    tmpdir.mkdir(parents=True, exist_ok=True)
    golden_file = tmpdir / "c3_move.png"
    golden_file.write_bytes(b"selftest-c3-placeholder-golden")

    def digest():
        return hashlib.sha256(golden_file.read_bytes()).hexdigest() if golden_file.exists() else None

    before = digest()
    GOLDEN_DIR = tmpdir
    try:
        r = run_c3("c3_move", accept=True, break_=True)
        checks.append(("c3 accept refuses valid PNG + callback failure",
                       str(r.get("golden", "")).startswith("refused")
                       and digest() == before
                       and any(c.get("actor_px", 0) > 0 for c in r.get("captures", [])),
                       r.get("golden", "")))

        TIMEOUT = 0.02
        try:
            r = run_c3("c3_move", accept=True)
        finally:
            TIMEOUT = saved_timeout
        checks.append(("c3 accept refuses a timed-out run",
                       r.get("timed_out") is True
                       and str(r.get("golden", "")).startswith("refused")
                       and digest() == before, r.get("golden", "")))

        # bad trace: a fake client writes a valid capture but a malformed trace
        scratch = saved_run_dir / "selftest-c3-badtrace"
        if scratch.exists():
            shutil.rmtree(scratch)
        (scratch / CAPTURE_DIR).mkdir(parents=True, exist_ok=True)
        (scratch / "logs").mkdir(exist_ok=True)
        (scratch / "frames").mkdir(exist_ok=True)
        (scratch / C3_STATE_DIR).mkdir(exist_ok=True)
        fake = scratch / "openmt2"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys, time\n"
            "run = os.getcwd()\n"
            "caps = os.path.join(run, 'captures')\n"
            "openmt2 = os.path.join(run, 'openmt2_real')\n"
            "src = %r\n"
            "for name in os.listdir(src):\n"
            "    if name.endswith('.tga'):\n"
            "        with open(os.path.join(src, name), 'rb') as fh:\n"
            "            data = fh.read()\n"
            "        with open(os.path.join(caps, name), 'wb') as fh:\n"
            "            fh.write(data)\n"
            "trace = {'schema': 'e07-3c-trace-1', 'scenario': 'c3_move',\n"
            "         'ticks': [], 'timestamp': 1}\n"
            "with open(os.path.join(run, 'state', 'c3_move.json'), 'w') as fh:\n"
            "    json.dump(trace, fh)\n"
            "sys.exit(0)\n" % (str(RUN_DIR / CAPTURE_DIR),))
        fake.chmod(0o755)
        (scratch / "runtime").symlink_to(RUNTIME)
        RUN_DIR = scratch
        try:
            # the fake client must find the real capture dir of this run
            r = run_c3("c3_move", accept=True)
        finally:
            RUN_DIR = saved_run_dir
        checks.append(("c3 accept refuses a bad trace",
                       str(r.get("golden", "")).startswith("refused")
                       and r.get("trace") is not None
                       and r["trace"].get("valid") is False
                       and digest() == before,
                       "; ".join(r.get("problems", [])[:2])))
    finally:
        GOLDEN_DIR = saved_golden
        TIMEOUT = saved_timeout
        RUN_DIR = saved_run_dir
    return checks


def selftest_c3():
    """Negative controls for the c3 suite (E06 BREAK/MUTATE untouched)."""
    global RUN_DIR
    checks = []
    # 1. dropped movement event: dispatch/state failure, useful trace, rc 3
    r = run_c3("c3_move", candidate=True, break_=True)
    trace = None
    trace_path = RUN_DIR / C3_STATE_DIR / "c3_move.json"
    if trace_path.is_file():
        trace = json.loads(trace_path.read_text())
    failed_assertions = []
    if trace:
        failed_assertions = [a["name"] for a in trace.get("assertions", []) if not a.get("pass")]
    cps = dict((c["name"], c) for c in r.get("checkpoints", []))
    checks.append((
        "c3 dropped movement event: rc 3 + named failure + useful trace",
        r["exit_code"] == 3 and r["ok"] is False
        and bool(r.get("callback_failures") or r.get("script_errors"))
        and trace is not None
        and "dispatch_observed_edges" in failed_assertions
        and trace.get("exit", {}).get("reason") in ("assertions_failed", "error")
        and bool(trace.get("ticks"))
        and any(t.get("dropped") for t in trace.get("ticks", []))
        and cps.get("walk_distance_10_ticks", {}).get("pass") is False,
        "failed=%s golden=%s" % (failed_assertions, r.get("golden"))))
    # 2. actor not drawn: state/trace valid, targeted image check fails
    r = run_c3("c3_move", candidate=True, mutate="draw")
    img = dict((c["name"], c) for c in r.get("image_checks", []))
    checks.append((
        "c3 suppressed actor draw: trace valid, image assertion fails",
        r["exit_code"] == 0
        and r.get("trace", {}).get("valid") is True
        and all(c["pass"] for c in r.get("checkpoints", []))
        and any(not c["pass"] and "actor" in c["name"] for c in r.get("image_checks", []))
        and r["ok"] is False,
        "ok=%s exit=%s invalid=%s trace=%s caps=%s problems=%s"
        % (r["ok"], r["exit_code"],
           [c["name"] for c in r.get("image_checks", []) if not c["pass"]][:3],
           (r.get("trace") or {}).get("valid"), len(r.get("captures", [])),
           r.get("problems", [])[:2])))
    # 3. frozen pose: state/trace valid, the pose-difference check fails
    r = run_c3("c3_anim", candidate=True, mutate="pose")
    checks.append((
        "c3 frozen pose: trace valid, pose landmark check fails",
        r["exit_code"] == 0
        and r.get("trace", {}).get("valid") is True
        and all(c["pass"] for c in r.get("checkpoints", []))
        and any(not c["pass"] and c["name"] in ("move_poses_differ", "idle_pose_rises")
                for c in r.get("image_checks", []))
        and r["ok"] is False,
        "ok=%s failed=%s" % (r["ok"], [c["name"] for c in r.get("image_checks", [])
                                       if not c["pass"]][:3])))
    # 4. accept refusals
    for label, passed, note in selftest_c3_accept_refusals():
        checks.append((label, passed, note))
    # 5. missing / stale trace is red (fake client)
    saved_run_dir = RUN_DIR
    for mode in ("missing", "stale"):
        scratch = saved_run_dir / ("selftest-c3-" + mode)
        if scratch.exists():
            shutil.rmtree(scratch)
        (scratch / CAPTURE_DIR).mkdir(parents=True, exist_ok=True)
        (scratch / "logs").mkdir(exist_ok=True)
        (scratch / "frames").mkdir(exist_ok=True)
        (scratch / C3_STATE_DIR).mkdir(exist_ok=True)
        (scratch / "runtime").symlink_to(RUNTIME)
        fake = scratch / "openmt2"
        if mode == "stale":
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys, time\n"
                "run = os.getcwd()\n"
                "path = os.path.join(run, 'state', 'c3_move.json')\n"
                "with open(path, 'w') as fh:\n"
                "    json.dump({'schema': 'e07-3c-trace-1', 'scenario': 'c3_move'}, fh)\n"
                "old = time.time() - 3600\n"
                "os.utime(path, (old, old))\n"
                "sys.exit(0)\n")
        else:
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "run = os.getcwd()\n"
                "open(os.path.join(run, 'captures', 'c3_move_walk.tga'), 'wb').write(b'x')\n"
                "sys.exit(0)\n")
        fake.chmod(0o755)
        RUN_DIR = scratch
        try:
            r = run_c3("c3_move", candidate=True)
        finally:
            RUN_DIR = saved_run_dir
        checks.append(("c3 %s trace is red" % mode,
                       r["ok"] is False
                       and any(mode + " trace" in p for p in r.get("problems", [])),
                       "; ".join(r.get("problems", [])[:1])))
    for label, passed, note in checks:
        print("selftest %-58s %s%s" % (label, "PASS" if passed else "FAIL",
                                       "" if passed else "  [%s]" % note))
    return 0 if all(p for _, p, _ in checks) else 1


def selftest_accept_refusals():
    """accept must not touch a golden unless every gate passed (E07 P5).

    Uses a scratch golden directory under RUN_DIR with a copy of the real
    golden, hashes it before/after and checks that a refused accept leaves the
    bytes untouched:
      1. valid PNG + script callback failure (BREAK)
      2. valid PNG + failed pixel assertion (MUTATE)
      3. timed-out run (no PNG)
    """
    import hashlib
    import shutil
    global GOLDEN_DIR, TIMEOUT
    checks = []
    saved_golden = GOLDEN_DIR
    saved_timeout = TIMEOUT
    tmpdir = RUN_DIR / "selftest-accept-goldens"
    if tmpdir.is_dir():
        shutil.rmtree(tmpdir)
    tmpdir.mkdir(parents=True, exist_ok=True)
    golden_file = tmpdir / "ui_2d.png"
    src = saved_golden / "ui_2d.png"
    if src.is_file():
        shutil.copyfile(src, golden_file)
    else:
        golden_file.write_bytes(b"selftest-placeholder-golden")

    def digest():
        return hashlib.sha256(golden_file.read_bytes()).hexdigest() if golden_file.exists() else None

    before = digest()
    GOLDEN_DIR = tmpdir
    try:
        r = run_scenario("ui_2d", accept=True, break_=True)
        checks.append(("accept refuses valid PNG + callback failure",
                       str(r.get("golden", "")).startswith("refused")
                       and r.get("screenshot") is not None and digest() == before))

        r = run_scenario("ui_2d", accept=True, mutate=True)
        checks.append(("accept refuses failed assertions",
                       str(r.get("golden", "")).startswith("refused")
                       and r.get("screenshot") is not None and digest() == before))

        TIMEOUT = 0.05
        try:
            r = run_scenario("ui_2d", accept=True)
        finally:
            TIMEOUT = saved_timeout
        checks.append(("accept refuses a timed-out run",
                       r.get("timed_out") is True
                       and str(r.get("golden", "")).startswith("refused")
                       and digest() == before))
    finally:
        GOLDEN_DIR = saved_golden
        TIMEOUT = saved_timeout
    return checks


def selftest_expectations_schema():
    """The strict EXPECTATIONS schema rejects unknown/malformed declarations."""
    checks = [("expectations schema accepts the committed table",
               not validate_expectations())]
    bad = dict(EXPECTATIONS)
    bad["ui_2d"] = dict(EXPECTATIONS["ui_2d"], unknown_key=1)
    checks.append(("schema rejects an unknown expectation key",
                   bool(validate_expectations(bad, SCENARIOS))))
    bad = dict(EXPECTATIONS)
    bad["no_such_scenario"] = {"min_colors": 1}
    checks.append(("schema rejects an unknown scenario section",
                   bool(validate_expectations(bad, SCENARIOS))))
    bad = dict(EXPECTATIONS)
    bad["ui_2d"] = {"samples": [(512, FRAME_H + 1, (1, 2, 3))]}
    checks.append(("schema rejects an out-of-frame sample",
                   bool(validate_expectations(bad, SCENARIOS))))
    bad = dict(EXPECTATIONS)
    bad["ui_2d"] = {"regions": {"bar": (900, 600, 400, 300)}}
    checks.append(("schema rejects an out-of-frame region",
                   bool(validate_expectations(bad, SCENARIOS))))
    return checks


def selftest_postrun_validation():
    """E07 R1-04: the run dir is re-validated after the client exits.

    A fake client swaps captures/ for a symlink to an outside directory with a
    planted TGA between start and read.  run_scenario must refuse the capture
    (scenario red, no PNG converted, nothing written outside).
    """
    import shutil
    global RUN_DIR
    checks = []
    saved_run_dir = RUN_DIR
    scratch = saved_run_dir / "selftest-postrun"
    outside = saved_run_dir / "selftest-postrun-outside"
    if scratch.exists():
        shutil.rmtree(scratch)
    if outside.exists():
        shutil.rmtree(outside)
    (scratch / CAPTURE_DIR).mkdir(parents=True, exist_ok=True)
    (scratch / "logs").mkdir(exist_ok=True)
    (scratch / "frames").mkdir(exist_ok=True)
    outside.mkdir(parents=True)
    planted = b"outside-planted-tga"
    (outside / "ui_2d.tga").write_bytes(planted)
    fake = scratch / "openmt2"
    fake.write_text(
        "#!/usr/bin/env python3\n"
        "import os, shutil, sys\n"
        "run = os.getcwd()\n"
        "cap = os.path.join(run, 'captures')\n"
        "outside = %r\n"
        "if os.path.islink(cap) or os.path.isfile(cap):\n"
        "    os.unlink(cap)\n"
        "elif os.path.isdir(cap):\n"
        "    shutil.rmtree(cap)\n"
        "os.symlink(outside, cap)\n"
        "with open(os.path.join(outside, 'ui_2d.tga'), 'wb') as handle:\n"
        "    handle.write(%r)\n"
        "sys.exit(0)\n" % (str(outside), planted))
    fake.chmod(0o755)
    RUN_DIR = scratch
    try:
        r = run_scenario("ui_2d")
    finally:
        RUN_DIR = saved_run_dir
    frames_png = scratch / "frames" / "ui_2d.png"
    checks.append(("post-run symlinked captures dir is refused",
                   r["ok"] is False and r["screenshot"] is None
                   and str(r.get("error", "")).startswith("capture dir is a symlink")
                   and not frames_png.exists()
                   and (outside / "ui_2d.tga").read_bytes() == planted
                   and sorted(p.name for p in outside.iterdir()) == ["ui_2d.tga"]))
    return checks


NATIVE_PAIR = ("c3_native_map", "c3_native_map_open")


def spawn_native_probe_child(label, controls, timeout=None):
    """Run ./openmt2 in RUN_DIR with ONLY the explicit controls (N-08).

    Returns (returncode, timed_out, log_text, leaked) where `leaked` is True
    when the child's process group still exists after the wait (a leaked
    grandchild).  Never inherits fixed-step/mutate/fault controls from the
    parent environment: every control is passed explicitly here.
    """
    log = RUN_DIR / "logs" / label
    full = {
        "LD_LIBRARY_PATH": str(RUN_DIR / "runtime"),
        "OPENMT2_TESTROOM": "1",
        "OPENMT2_PYTHON_STDLIB": str(LIB_REAL),
        "OPENMT2_TESTROOM_RUN_DIR": str(RUN_DIR),
    }
    full.update(controls or {})
    env = child_env(full)
    timed_out = False
    with open(log, "wb") as out:
        proc = subprocess.Popen(["./openmt2"], cwd=str(RUN_DIR), env=env, stdout=out,
                                stderr=out, start_new_session=True)
        try:
            proc.wait(timeout=timeout or TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    leaked = False
    try:
        os.killpg(proc.pid, 0)
        leaked = True
    except OSError:
        leaked = False
    if leaked:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    return proc.returncode, timed_out, log.read_text(errors="replace"), leaked


def selftest_native_probe():
    """Real-client probe: N-06 getter contract and the B-02 alias stub.

    chr.GetBonePosition: pre-deform returns the engine's initialized (0,0,0)
    pose (not None); 99, -1, unknown bone, 2**31, 2**32 and -2**32 return None
    (2**32 must NOT alias model 0 after Deform); float/None/string/bool and
    missing arguments raise TypeError with no pending exception left behind;
    a valid call after the TypeErrors still works; the actor is torn down by
    the guard (created=1 deleted=1 has_after=0); the shared adapter keeps the
    logical "up" action held while Up is down after W is released.
    """
    checks = []
    rc, timed_out, text, leaked = spawn_native_probe_child(
        "native-probe.log", {"OPENMT2_E07_MODE": "native-probe"})
    lines = [l for l in text.splitlines() if l.startswith("NATIVE probe ")]
    ok_line = lines[-1] if lines else ""
    want = ("before_deform=(0.0, 0.0, 0.0)", "large_model=None",
            "negative_model=None", "missing_bone=None",
            "alias_2p32_pre=None", "alias_2p32_post=None", "alias_neg_post=None",
            "int_max_plus=None", "alias_ok=1", "types_ok=1", "teardown_ok=1",
            "ok=1")
    teardown = "NATIVE teardown created=1 deleted=1 has_after=0" in text
    passed = (not timed_out and rc == 0 and not leaked and teardown
              and bool(ok_line) and all(w in ok_line for w in want))
    if not passed:
        print("native probe detail: rc=%s timed_out=%s leaked=%s teardown=%s line=%s"
              % (rc, timed_out, leaked, teardown, ok_line or text[-300:]))
    checks.append(("native probe: N-06 getter contract, alias stub, teardown",
                   passed))
    return checks


def selftest_native_teardown():
    """B-02: a failure injected right after CreateInstance or SelectInstance
    must still delete the actor exactly once, on every entry path (replay,
    live, probe), and leave no child process behind."""
    checks = []
    cases = [
        ("replay-after-select", {"OPENMT2_E07_MODE": "native",
                                 "OPENMT2_E07_SEQUENCE": "c3_native_move.json",
                                 "OPENMT2_E07_FAIL_AFTER_CREATE": "after_select"}),
        ("replay-after-create", {"OPENMT2_E07_MODE": "native",
                                 "OPENMT2_E07_SEQUENCE": "c3_native_move.json",
                                 "OPENMT2_E07_FAIL_AFTER_CREATE": "after_create"}),
        ("live-after-select", {"OPENMT2_E07_MODE": "native-interactive",
                               "OPENMT2_E07_FAIL_AFTER_CREATE": "after_select"}),
        ("probe-after-select", {"OPENMT2_E07_MODE": "native-probe",
                                "OPENMT2_E07_FAIL_AFTER_CREATE": "after_select"}),
    ]
    for label, controls in cases:
        rc, timed_out, text, leaked = spawn_native_probe_child(
            "teardown-%s.log" % label, controls)
        record = "NATIVE teardown created=1 deleted=1 has_after=0" in text
        injected = "injected failure right after" in text
        passed = (not timed_out and rc not in (0, None) and record
                  and injected and not leaked)
        if not passed:
            print("teardown %s detail: rc=%s timed_out=%s leaked=%s record=%s injected=%s"
                  % (label, rc, timed_out, leaked, record, injected))
        checks.append(("native teardown %s: actor deleted once, no leak" % label,
                       passed))
    return checks


def selftest_native_render_fault():
    """B-03 run-time negative: the real client with an injected render fault
    (an omitted draw at tick 2, a duplicate draw at tick 13) must FAIL the
    fresh gate, both on the trace and on the scene's own assertion."""
    global RUN_DIR
    checks = []
    saved = RUN_DIR
    scratch = saved / "selftest-native-render-fault"
    if scratch.exists():
        shutil.rmtree(scratch)
    (scratch / "logs").mkdir(parents=True)
    (scratch / "frames").mkdir(exist_ok=True)
    (scratch / CAPTURE_DIR).mkdir(exist_ok=True)
    for link, target in (("openmt2", BUILD), ("pack", PACK),
                         ("runtime", RUNTIME), ("lib", LIB_REAL)):
        (scratch / link).symlink_to(target)
    RUN_DIR = scratch
    try:
        for fault, bad_tick, want_renders in (("omit:2", 2, 0),
                                              ("dup:13", 13, 2)):
            res = run_native("c3_native_move", render_fault=fault)
            trace_problems = (res.get("trace") or {}).get("problems") or []
            failed_checks = [c["name"] for c in res.get("checks", [])
                             if not c.get("pass")]
            trace_doc = None
            tpath = scratch / C3_STATE_DIR / "c3_native_move.json"
            if tpath.is_file():
                trace_doc = json.loads(tpath.read_text())
            row = None
            if isinstance(trace_doc, dict) and len(trace_doc.get("ticks", [])) > bad_tick:
                row = trace_doc["ticks"][bad_tick].get("renders")
            scene_failed = []
            if isinstance(trace_doc, dict):
                scene_failed = (trace_doc.get("exit") or {}).get("failed") or []
            log_path = scratch / "logs" / "c3_native_move.log"
            log_text = log_path.read_text(errors="replace") if log_path.is_file() else ""
            passed = (res.get("ok") is False
                      and (res.get("trace") or {}).get("valid") is False
                      and any("render ownership" in p for p in trace_problems)
                      and "render_ownership_per_tick" in failed_checks
                      and row == want_renders
                      and "render_ownership" in scene_failed
                      and "NATIVE teardown created=1 deleted=1 has_after=0" in log_text)
            if not passed:
                print("render fault %s detail: ok=%s valid=%s row=%r failed=%s scene=%s"
                      % (fault, res.get("ok"), (res.get("trace") or {}).get("valid"),
                         row, failed_checks[:6], scene_failed))
            checks.append(("native render fault %s: fresh gate fails tick %d"
                           % (fault, bad_tick), passed))
    finally:
        RUN_DIR = saved
    return checks


def selftest_legacy_env_scoping():
    """N-08: parent-exported native controls never reach a legacy E06/E07
    child; only explicit arguments are passed to a negative."""
    global RUN_DIR
    checks = []
    poisoned = {"OPENMT2_TESTROOM_FIXED_STEP": "1",
                "OPENMT2_TESTROOM_MUTATE": "1",
                "OPENMT2_TESTROOM_BREAK": "1",
                "OPENMT2_E07_MUTATE": "draw",
                "OPENMT2_E07_BREAK": "1",
                "OPENMT2_E07_FAIL_AFTER_CREATE": "after_select",
                "OPENMT2_TESTROOM_RENDER_FAULT": "omit:1"}
    saved_env = dict((k, os.environ.get(k)) for k in poisoned)
    saved_run = RUN_DIR
    try:
        os.environ.update(poisoned)
        env = child_env({"OPENMT2_E07_MODE": "replay"})
        env_explicit = child_env({"OPENMT2_TESTROOM_MUTATE": "1"})
        stripped = all(k not in env for k in poisoned)
        explicit = (env_explicit.get("OPENMT2_TESTROOM_MUTATE") == "1"
                    and "OPENMT2_TESTROOM_FIXED_STEP" not in env_explicit
                    and "OPENMT2_E07_MUTATE" not in env_explicit)
        checks.append(("legacy env: parent native controls stripped, explicit kept",
                       stripped and explicit))
        # real child: fake client dumps the env it received
        scratch = saved_run / "selftest-legacy-env"
        if scratch.exists():
            shutil.rmtree(scratch)
        (scratch / CAPTURE_DIR).mkdir(parents=True)
        (scratch / "logs").mkdir()
        (scratch / "frames").mkdir()
        (scratch / "runtime").symlink_to(RUNTIME)
        fake = scratch / "openmt2"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "keys = ['OPENMT2_TESTROOM_FIXED_STEP', 'OPENMT2_TESTROOM_MUTATE',\n"
            "        'OPENMT2_TESTROOM_BREAK', 'OPENMT2_E07_MUTATE',\n"
            "        'OPENMT2_E07_BREAK', 'OPENMT2_E07_MODE',\n"
            "        'OPENMT2_E07_SEQUENCE', 'OPENMT2_TESTROOM_RENDER_FAULT',\n"
            "        'OPENMT2_E07_FAIL_AFTER_CREATE', 'OPENMT2_TESTROOM_SCENARIO']\n"
            "with open(os.path.join(os.getcwd(), 'child-env.json'), 'w') as fh:\n"
            "    json.dump({k: os.environ.get(k) for k in keys}, fh, sort_keys=True)\n"
            "sys.exit(0)\n")
        fake.chmod(0o755)
        RUN_DIR = scratch
        run_scenario("ui_2d")
        legacy_e06 = json.loads((scratch / "child-env.json").read_text())
        run_c3("c3_move")
        legacy_c3 = json.loads((scratch / "child-env.json").read_text())
        bad_e06 = [k for k in ("OPENMT2_TESTROOM_FIXED_STEP",
                               "OPENMT2_TESTROOM_MUTATE",
                               "OPENMT2_TESTROOM_BREAK",
                               "OPENMT2_E07_MUTATE", "OPENMT2_E07_BREAK",
                               "OPENMT2_TESTROOM_RENDER_FAULT",
                               "OPENMT2_E07_FAIL_AFTER_CREATE")
                   if legacy_e06.get(k) is not None]
        bad_c3 = [k for k in ("OPENMT2_TESTROOM_FIXED_STEP",
                              "OPENMT2_TESTROOM_MUTATE",
                              "OPENMT2_TESTROOM_BREAK",
                              "OPENMT2_E07_MUTATE", "OPENMT2_E07_BREAK",
                              "OPENMT2_TESTROOM_RENDER_FAULT",
                              "OPENMT2_E07_FAIL_AFTER_CREATE")
                  if legacy_c3.get(k) is not None]
        checks.append(("legacy E06 child ignores parent fixed-step/mutate/break",
                       not bad_e06
                       and legacy_e06.get("OPENMT2_TESTROOM_SCENARIO") == "ui_2d"))
        checks.append(("legacy E07 replay child ignores parent fixed-step/mutate",
                       not bad_c3 and legacy_c3.get("OPENMT2_E07_MODE") == "replay"
                       and legacy_c3.get("OPENMT2_E07_SEQUENCE") == "c3_move.json"))
        # intentional legacy negative: the control is passed explicitly
        run_c3("c3_move", mutate="draw")
        explicit_c3 = json.loads((scratch / "child-env.json").read_text())
        RUN_DIR = saved_run
        checks.append(("legacy negative passes its control explicitly only",
                       explicit_c3.get("OPENMT2_E07_MUTATE") == "draw"
                       and explicit_c3.get("OPENMT2_TESTROOM_FIXED_STEP") is None
                       and explicit_c3.get("OPENMT2_TESTROOM_MUTATE") is None))
    finally:
        RUN_DIR = saved_run
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return checks


def selftest_native_promotion():
    """N-07: stage-only accept, approval boundary, staged-byte verification,
    serialized recoverable publication and rollback-failure reporting."""
    import tempfile
    from PIL import Image as _Image
    checks = []
    tmp = Path(tempfile.mkdtemp(prefix="selftest-native-promote-"))
    try:
        stage = tmp / "stage"
        stage.mkdir()
        colors = {"c3_native_move": (255, 0, 0), "c3_native_map": (0, 255, 0),
                  "c3_native_map_open": (0, 0, 255)}
        for name, color in colors.items():
            _Image.new("RGB", tuple(NATIVE_FRAME_SIZE), color).save(stage / (name + ".png"))

        def staged_results(ok=True, drop=None):
            out = []
            for name in sorted(colors):
                if drop and name in drop:
                    continue
                path = stage / (name + ".png")
                raw = path.read_bytes()
                out.append({"scenario": name, "kind": "native", "ok": ok,
                            "golden": "staged",
                            "golden_candidate": str(path),
                            "golden_manifest": {
                                "scenario": name, "candidate": path.name,
                                "sha256": hashlib.sha256(raw).hexdigest(),
                                "bytes": len(raw),
                                "golden_capture": "idle"}})
            return out

        def fresh_goldens(label, color=(64, 64, 64)):
            gdir = tmp / ("goldens-" + label)
            gdir.mkdir()
            for name in sorted(colors):
                _Image.new("RGB", tuple(NATIVE_FRAME_SIZE), color).save(gdir / (name + ".png"))
            return gdir

        def gsha(gdir):
            return dict((n, hashlib.sha256((gdir / (n + ".png")).read_bytes()).hexdigest())
                        for n in sorted(colors))

        # --- stage manifest: unique names, pair required, staged bytes verified
        results = staged_results()
        mpath, msha = write_native_stage_manifest(results, stage)
        manifest = json.loads(mpath.read_text())
        checks.append(("stage manifest: unique set + sha written",
                       msha == hashlib.sha256(mpath.read_bytes()).hexdigest()
                       and sorted(manifest["candidates"]) == sorted(colors)))
        dup = staged_results()
        dup.append(dict(dup[0]))
        try:
            write_native_stage_manifest(dup, stage / "cand-dup")
            dup_ok = False
        except ValueError as exc:
            dup_ok = "duplicate" in str(exc)
        checks.append(("stage manifest: duplicate scenario name refused", dup_ok))
        try:
            write_native_stage_manifest(staged_results(drop=("c3_native_map_open",)),
                                        stage / "cand-pair")
            pair_ok = False
        except ValueError as exc:
            pair_ok = "wall pair" in str(exc)
        checks.append(("stage manifest: single-map set refused (pair required)", pair_ok))
        # staged candidate bytes changed after staging are refused at stage time
        tampered = stage / "tamper-stage"
        tampered.mkdir()
        for name in colors:
            shutil.copyfile(stage / (name + ".png"), tampered / (name + ".png"))
        bad_results = staged_results()
        for r in bad_results:
            r["golden_candidate"] = str(tampered / (r["scenario"] + ".png"))
        (tampered / "c3_native_map.png").write_bytes(b"not a png")
        try:
            write_native_stage_manifest(bad_results, tampered)
            stage_bytes_ok = False
        except ValueError:
            stage_bytes_ok = True
        checks.append(("stage manifest: changed staged bytes refused at stage time",
                       stage_bytes_ok))

        # --- approval boundary and staged-byte verification at promote time
        gdir = fresh_goldens("approve")
        before = gsha(gdir)
        ok, out = promote_native_goldens(mpath, gdir, "0" * 64)
        checks.append(("promote: wrong approval digest refused, goldens intact",
                       ok is False and "not approved" in out.get("reason", "")
                       and gsha(gdir) == before))
        # duplicate scenario keys in a manifest JSON refused (strict JSON)
        raw = mpath.read_text()
        dup_json = tmp / "dup-manifest.json"
        dup_json.write_text(raw.replace('"c3_native_map": {',
                                        '"c3_native_move": {"candidate": "c3_native_move.png",'
                                        ' "sha256": "0", "bytes": 0}, "c3_native_map": {'))
        ok, out = promote_native_goldens(dup_json, gdir,
                                         hashlib.sha256(dup_json.read_bytes()).hexdigest())
        checks.append(("promote: duplicate scenario key in manifest refused",
                       ok is False and "duplicate key" in out.get("reason", "")))
        # staged bytes changed after the manifest was approved
        cand_stage = mpath.parent
        saved = (cand_stage / "c3_native_move.png").read_bytes()
        (cand_stage / "c3_native_move.png").write_bytes(saved + b"junk")
        ok, out = promote_native_goldens(mpath, gdir, msha)
        (cand_stage / "c3_native_move.png").write_bytes(saved)
        checks.append(("promote: changed staged bytes refused, goldens intact",
                       ok is False and "staged bytes do not match" in out.get("reason", "")
                       and gsha(gdir) == before))
        # staged candidate that is not a 1024x768 PNG but matches the manifest
        bad_manifest = tmp / "badfmt" / "manifest.json"
        bad_doc = json.loads(raw)
        bad_dir = tmp / "badfmt"
        bad_dir.mkdir()
        for name in colors:
            shutil.copyfile(stage / (name + ".png"), bad_dir / (name + ".png"))
        (bad_dir / "c3_native_map.png").write_bytes(b"plain text, not a png")
        bad_doc["candidates"]["c3_native_map"]["sha256"] = hashlib.sha256(
            b"plain text, not a png").hexdigest()
        bad_doc["candidates"]["c3_native_map"]["bytes"] = len(b"plain text, not a png")
        bad_manifest.write_text(json.dumps(bad_doc, indent=1, sort_keys=True))
        ok, out = promote_native_goldens(bad_manifest, gdir,
                                         hashlib.sha256(bad_manifest.read_bytes()).hexdigest())
        checks.append(("promote: staged non-PNG candidate refused (bytes read + decoded)",
                       ok is False and "not a readable" in out.get("reason", "")
                       and gsha(gdir) == before))

        # --- happy path from an approved manifest
        ok, out = promote_native_goldens(mpath, gdir, msha)
        after = gsha(gdir)
        pdir_clean = (not (gdir / NATIVE_PROMOTE_JOURNAL).exists()
                      and not (gdir / NATIVE_PROMOTE_LOCK).exists()
                      and not list(gdir.glob(".*.bak-*"))
                      and not list(gdir.glob(".*.new-*")))
        pman = gdir / NATIVE_PROMOTE_MANIFEST
        checks.append(("promote: approved manifest publishes the whole set + manifest",
                       ok is True and after != before
                       and all(after[n] == manifest["candidates"][n]["sha256"] for n in colors)
                       and pman.is_file() and pdir_clean))

        # lock already held: a concurrent promotion is refused
        gdir_l = fresh_goldens("lock")
        (gdir_l / NATIVE_PROMOTE_LOCK).write_text("busy")
        ok, out = promote_native_goldens(mpath, gdir_l, msha)
        checks.append(("promote: concurrent promotion refused by the lock",
                       ok is False and "in progress" in out.get("reason", "")
                       and gsha(gdir_l) == gsha(gdir_l)))

        # --- crash before the durable manifest: backups still exist -> rollback
        for label, fault_step in (("crash-after-journal", "after_journal"),
                                  ("crash-after-backup", "after_backup"),
                                  ("crash-after-first-replace",
                                   "after_replace:c3_native_map"),
                                  ("crash-before-manifest", "before_manifest")):
            gdir_c = fresh_goldens(label)
            prior = gsha(gdir_c)

            def boom(step, target_step=fault_step):
                if step == target_step:
                    raise PromotionInterrupted(step)

            ok, out = promote_native_goldens(mpath, gdir_c, msha, fault=boom)
            checks.append(("promote %s: rolled back, previous goldens restored"
                           % label,
                           ok is False and out.get("recovery") == "rolled_back"
                           and gsha(gdir_c) == prior
                           and not (gdir_c / NATIVE_PROMOTE_JOURNAL).exists()
                           and not (gdir_c / NATIVE_PROMOTE_LOCK).exists()
                           and not list(gdir_c.glob(".*.bak-*"))))

        # --- crash after the durable manifest: publication is committed
        gdir_m = fresh_goldens("crash-after-manifest")
        def boom_after_manifest(step):
            if step == "after_manifest":
                raise PromotionInterrupted(step)
        ok, out = promote_native_goldens(mpath, gdir_m, msha,
                                         fault=boom_after_manifest)
        checks.append(("promote crash-after-manifest: durable commit, cleanup finished",
                       ok is True and out.get("committed_after_crash") is True
                       and all(gsha(gdir_m)[n] == manifest["candidates"][n]["sha256"]
                               for n in colors)
                       and not (gdir_m / NATIVE_PROMOTE_JOURNAL).exists()
                       and not list(gdir_m.glob(".*.bak-*"))))

        # --- rollback failure: a backup disappears before recovery
        gdir_r = fresh_goldens("rollback-fail")
        prior_r = gsha(gdir_r)
        def boom_and_drop_backup(step):
            if step == "after_replace:c3_native_map":
                for p in gdir_r.glob(".c3_native_map.png.bak-*"):
                    p.unlink()
                raise PromotionInterrupted(step)
        ok, out = promote_native_goldens(mpath, gdir_r, msha,
                                         fault=boom_and_drop_backup)
        if not (ok is False and out.get("rollback_failed") is True
                and out.get("recovery") == "rollback_failed"):
            print("rollback-fail detail: ok=%s out=%s" % (ok, json.dumps(out)[:400]))
        checks.append(("promote rollback failure: reported, journal kept, not restored",
                       ok is False and out.get("rollback_failed") is True
                       and out.get("recovery") == "rollback_failed"
                       and (gdir_r / NATIVE_PROMOTE_JOURNAL).is_file()
                       and gsha(gdir_r) != prior_r
                       and detail_mentions(out.get("detail"), "c3_native_map")))
        # and a later promote refuses until the journal is resolved
        ok2, out2 = promote_native_goldens(mpath, gdir_r, msha)
        checks.append(("promote: unresolved rollback failure blocks the next promotion",
                       ok2 is False and "manual recovery" in out2.get("reason", "")))

        # --- direct recovery of a hand-built interrupted state (no manifest)
        gdir_d = fresh_goldens("direct-recover")
        prior_d = gsha(gdir_d)
        jid = "deadbeef00000001"
        entries = []
        for name in sorted(colors):
            new_sha = manifest["candidates"][name]["sha256"]
            bak = ".%s.png.bak-x" % name
            shutil.copyfile(gdir_d / (name + ".png"), gdir_d / bak)
            entries.append({"scenario": name, "target": name + ".png",
                            "temp": ".%s.png.new-x" % name, "backup": bak,
                            "had_previous": True, "previous_sha256": prior_d[name],
                            "sha256": new_sha,
                            "bytes": manifest["candidates"][name]["bytes"]})
        (gdir_d / ".c3_native_move.png.new-x").write_bytes(b"leftover")
        (gdir_d / "c3_native_map.png").write_bytes(
            (stage / "c3_native_map.png").read_bytes())
        (gdir_d / NATIVE_PROMOTE_JOURNAL).write_text(json.dumps(
            {"schema": "e06-native-golden-journal-1", "id": jid,
             "entries": entries}))
        state, detail = recover_native_promotion(gdir_d)
        checks.append(("recover: journal without durable manifest rolls back",
                       state == "rolled_back" and gsha(gdir_d) == prior_d
                       and not (gdir_d / NATIVE_PROMOTE_JOURNAL).exists()
                       and not list(gdir_d.glob(".*.bak-*"))))
        # direct recovery: journal WITH a matching durable manifest commits
        gdir_k = fresh_goldens("direct-commit")
        jid = "deadbeef00000002"
        entries = []
        for name in sorted(colors):
            new_sha = manifest["candidates"][name]["sha256"]
            bak = ".%s.png.bak-y" % name
            shutil.copyfile(gdir_k / (name + ".png"), gdir_k / bak)
            shutil.copyfile(stage / (name + ".png"), gdir_k / (name + ".png"))
            entries.append({"scenario": name, "target": name + ".png",
                            "temp": ".%s.png.new-y" % name, "backup": bak,
                            "had_previous": True, "previous_sha256": None,
                            "sha256": new_sha,
                            "bytes": manifest["candidates"][name]["bytes"]})
        (gdir_k / NATIVE_PROMOTE_JOURNAL).write_text(json.dumps(
            {"schema": "e06-native-golden-journal-1", "id": jid,
             "entries": entries}))
        (gdir_k / NATIVE_PROMOTE_MANIFEST).write_text(json.dumps(
            {"schema": "e06-native-golden-promotion-1", "journal_id": jid,
             "promoted": dict((n, {"sha256": manifest["candidates"][n]["sha256"],
                                   "bytes": manifest["candidates"][n]["bytes"]})
                              for n in colors)}))
        state, detail = recover_native_promotion(gdir_k)
        checks.append(("recover: durable manifest commits and cleans up",
                       state == "committed"
                       and all(gsha(gdir_k)[n] == manifest["candidates"][n]["sha256"]
                               for n in colors)
                       and not (gdir_k / NATIVE_PROMOTE_JOURNAL).exists()
                       and not list(gdir_k.glob(".*.bak-*"))))
        # stale lock without a journal is cleared (nothing was touched)
        gdir_s = fresh_goldens("stale-lock")
        (gdir_s / NATIVE_PROMOTE_LOCK).write_text("stale")
        state, detail = recover_native_promotion(gdir_s)
        checks.append(("recover: stale lock without journal is cleared",
                       state == "clean" and not (gdir_s / NATIVE_PROMOTE_LOCK).exists()))
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    return checks


def detail_mentions(detail, needle):
    if isinstance(detail, dict):
        return needle in json.dumps(detail)
    return False


# ---------------------------------------------------------------------------
# N-07: native golden staging, review boundary and recoverable publication.
#
# accept (native) is STAGE-ONLY: it writes the validated candidates plus a
# stage manifest under <run_dir>/golden-candidates and never touches the
# golden directory.  The operator reviews the staged PNGs/diff, then promotes
# explicitly:
#     python3 e06_testroom.py promote <stage-manifest.json> --approved <sha256>
# where <sha256> is the digest of the manifest file the reviewer approved.
# Promotion re-reads the STAGED bytes: sha256, size and PNG format/1024x768
# are verified from the file content, not from metadata; scenario names must
# be unique and the full wall pair must be present.
#
# Publication is serialized by a lock file and journaled:
#   1. verify staged bytes/format for the whole set;
#   2. take golden_dir/.promote.lock (O_EXCL, refuses a concurrent promotion);
#   3. write golden_dir/.promote-journal.json (fsync, atomic rename) naming
#      the new sha256/size, the temp and backup names and the previous digest;
#   4. copy previous goldens to backups, copy candidates to temp files
#      (fsync each);
#   5. os.replace(temp, target) one file at a time;
#   6. write golden_dir/promotion-manifest.json (fsync + atomic rename + dir
#      fsync) - the durable commit record;
#   7. ONLY THEN delete the backups, the journal and the lock.
# A crash between 3 and 6 is recovered by rollback (backups -> targets); a
# crash after the durable manifest is recovered by completing the cleanup.
# recover_native_promotion() runs at the start of promote: a crash left with
# missing backups or mismatching targets is reported as rollback_failed with
# the journal kept and the unresolved entries listed; it never pretends the
# previous goldens were restored.
# Per-file os.replace is atomic for one file but not across files; the
# journal + durable manifest make the multi-file publication recoverable, and
# a promotion in progress or needing recovery refuses to start another.
# ---------------------------------------------------------------------------
NATIVE_STAGE_SCHEMA = "e06-native-golden-stage-1"
NATIVE_PROMOTE_LOCK = ".promote.lock"
NATIVE_PROMOTE_JOURNAL = ".promote-journal.json"
NATIVE_PROMOTE_MANIFEST = "promotion-manifest.json"


class PromotionInterrupted(Exception):
    """Simulated crash raised by a fault hook in the promotion selftests."""


def _fsync_dir(path):
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_durable(path, data):
    """Atomic durable write: temp in the same dir, fsync, rename, fsync dir."""
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    _fsync_dir(Path(path).parent)


def _load_json_strict(raw):
    """JSON load that refuses duplicate object keys (unique scenario names)."""
    def hook(pairs):
        seen = {}
        for key, value in pairs:
            if key in seen:
                raise ValueError("duplicate key %r" % (key,))
            seen[key] = value
        return seen
    return json.loads(raw, object_pairs_hook=hook)


def write_native_stage_manifest(results, stage_dir):
    """Build and verify the stage manifest for a set of native accept results.

    Every staged candidate is re-read BY BYTES: sha256/size must match what
    run_native recorded and the bytes must decode as a 1024x768 PNG.  Scenario
    names must be unique and the full wall pair must be staged green.
    Returns (manifest_path, manifest_sha256); raises ValueError on any problem.
    """
    import io
    from PIL import Image
    by_name = {}
    for r in results:
        if r.get("kind") != "native":
            raise ValueError("non-native result in a native promotion set: %r"
                             % (r.get("scenario"),))
        name = r.get("scenario")
        if name in by_name:
            raise ValueError("duplicate native scenario name %r in the promotion set"
                             % (name,))
        by_name[name] = r
    if not all(r.get("ok") for r in results):
        raise ValueError("aggregate/scenario gates failed")
    missing_pair = [n for n in NATIVE_PAIR
                    if n not in by_name or by_name[n].get("golden") != "staged"]
    if missing_pair:
        raise ValueError("native promotion requires the full wall pair "
                         "(unstaged or not green: %s)" % ", ".join(missing_pair))
    candidates = {}
    for name, r in sorted(by_name.items()):
        if r.get("golden") != "staged":
            raise ValueError("%s: not staged" % name)
        cand = r.get("golden_candidate")
        path = Path(cand) if cand else None
        if path is None or not path.is_file():
            raise ValueError("%s: staged candidate missing (%r)" % (name, cand))
        if path.name != name + ".png":
            raise ValueError("%s: staged candidate name %r" % (name, path.name))
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        recorded = r.get("golden_manifest") or {}
        if recorded.get("sha256") != sha or recorded.get("bytes") != len(raw):
            raise ValueError("%s: staged bytes do not match the staging record" % name)
        try:
            im = Image.open(io.BytesIO(raw))
            im.load()
            if im.format != "PNG" or list(im.size) != NATIVE_FRAME_SIZE:
                raise ValueError("format/size %r %r" % (im.format, list(im.size)))
        except Exception as exc:
            raise ValueError("%s: staged candidate is not a readable %s PNG (%s)"
                             % (name, NATIVE_FRAME_SIZE, exc.__class__.__name__))
        candidates[name] = {"candidate": path.name, "sha256": sha,
                            "bytes": len(raw),
                            "golden_capture": r.get("golden_capture")}
    doc = {"schema": NATIVE_STAGE_SCHEMA, "candidates": candidates}
    stage_dir = Path(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    path = stage_dir / "manifest.json"
    raw = (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode()
    _write_durable(path, raw)
    return path, hashlib.sha256(raw).hexdigest()


def recover_native_promotion(golden_dir):
    """Recover an interrupted native promotion; returns (state, detail).

    state: "clean" (nothing to do), "committed" (a durable promotion manifest
    covers the journal: cleanup finished), "rolled_back" (previous goldens
    restored), "rollback_failed" (manual action needed: the journal and lock
    are kept and detail lists the unresolved entries).
    """
    golden_dir = Path(golden_dir)
    journal_path = golden_dir / NATIVE_PROMOTE_JOURNAL
    lock_path = golden_dir / NATIVE_PROMOTE_LOCK
    junk = [Path(str(p) + ".tmp") for p in (journal_path, golden_dir / NATIVE_PROMOTE_MANIFEST)]
    if not journal_path.is_file():
        if lock_path.exists():
            # crash before the journal existed: no golden was touched yet
            try:
                lock_path.unlink()
            except OSError:
                pass
            return "clean", {"cleared_stale_lock": True}
        return "clean", {}
    try:
        journal = json.loads(journal_path.read_text())
        entries = journal["entries"]
        journal_id = journal["id"]
    except Exception as exc:
        return "rollback_failed", {"error": "unreadable journal: %s" % exc,
                                   "journal": str(journal_path)}
    manifest_path = golden_dir / NATIVE_PROMOTE_MANIFEST
    manifest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text())
        except Exception:
            manifest = None
    committed = False
    if isinstance(manifest, dict) and manifest.get("journal_id") == journal_id:
        promoted = manifest.get("promoted") or {}
        committed = True
        for entry in entries:
            got = promoted.get(entry["scenario"])
            target = golden_dir / entry["target"]
            if not isinstance(got, dict) or got.get("sha256") != entry["sha256"]:
                committed = False
                break
            try:
                if hashlib.sha256(target.read_bytes()).hexdigest() != entry["sha256"]:
                    committed = False
                    break
            except OSError:
                committed = False
                break

    def cleanup():
        for entry in entries:
            for name in (entry.get("backup"), entry.get("temp")):
                if not name:
                    continue
                p = golden_dir / name
                try:
                    if p.is_file() or p.is_symlink():
                        p.unlink()
                except OSError:
                    pass
        for p in [journal_path, lock_path] + junk:
            try:
                if p.exists() or p.is_symlink():
                    p.unlink()
            except OSError:
                pass
        _fsync_dir(golden_dir)

    if committed:
        cleanup()
        return "committed", {"scenarios": sorted((manifest or {}).get("promoted", {}))}
    # rollback: restore every previous golden from its backup
    problems = []
    for entry in entries:
        target = golden_dir / entry["target"]
        backup = golden_dir / entry["backup"] if entry.get("backup") else None
        try:
            if backup is not None and backup.is_file():
                os.replace(backup, target)
            elif entry.get("had_previous"):
                prev = entry.get("previous_sha256")
                try:
                    cur = hashlib.sha256(target.read_bytes()).hexdigest()
                except OSError:
                    cur = None
                if cur is not None and prev is not None and cur == prev:
                    continue  # the target never left the previous state
                problems.append("%s: backup %s is missing (target %s)"
                                % (entry["scenario"], entry.get("backup"),
                                   "missing" if cur is None else cur))
                continue
            else:
                if target.is_file() and hashlib.sha256(
                        target.read_bytes()).hexdigest() == entry["sha256"]:
                    target.unlink()
                elif target.exists():
                    problems.append("%s: target %s is not in the previous state"
                                    % (entry["scenario"], target))
        except OSError as exc:
            problems.append("%s: rollback failed: %s" % (entry["scenario"], exc))
    if problems:
        return "rollback_failed", {"problems": problems, "journal": str(journal_path)}
    if isinstance(manifest, dict) and manifest.get("journal_id") == journal_id:
        try:
            manifest_path.unlink()
        except OSError:
            pass
    cleanup()
    return "rolled_back", {"scenarios": [e["scenario"] for e in entries]}


def promote_native_goldens(manifest_path, golden_dir, approved_sha, fault=None):
    """Publish a reviewed native stage manifest (N-07).

    Returns (True, summary) or (False, summary).  `fault(name)` is a test hook
    called at each publication step; raising from it simulates a crash and the
    publication is then healed through recover_native_promotion (rollback
    before the durable manifest, committed after it).
    """
    import io
    from PIL import Image
    golden_dir = Path(golden_dir)
    manifest_path = Path(manifest_path)

    def fail(reason, **extra):
        out = {"ok": False, "reason": reason}
        out.update(extra)
        return False, out

    if not manifest_path.is_file():
        return fail("stage manifest not found: %s" % manifest_path)
    raw = manifest_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    approved = (approved_sha or "").strip().lower()
    if approved != actual_sha:
        return fail("manifest not approved: the approval digest does not match the "
                    "stage manifest sha256 %s (review it and pass its digest)"
                    % actual_sha)
    try:
        doc = _load_json_strict(raw)
    except ValueError as exc:
        return fail("stage manifest is not valid JSON: %s" % exc)
    if not isinstance(doc, dict) or doc.get("schema") != NATIVE_STAGE_SCHEMA:
        return fail("stage manifest schema %r is not %r"
                    % (doc.get("schema") if isinstance(doc, dict) else None,
                       NATIVE_STAGE_SCHEMA))
    candidates = doc.get("candidates")
    if not isinstance(candidates, dict) or not candidates:
        return fail("stage manifest has no candidates")
    missing_pair = [n for n in NATIVE_PAIR if n not in candidates]
    if missing_pair:
        return fail("native promotion requires the full wall pair (missing: %s)"
                    % ", ".join(missing_pair))
    stage_dir = manifest_path.parent
    plan = []
    for name in sorted(candidates):
        entry = candidates[name]
        if not isinstance(entry, dict):
            return fail("%s: candidate entry is not an object" % name)
        if (not isinstance(name, str) or not name or "/" in name or ".." in name
                or name.startswith(".")):
            return fail("bad scenario name %r" % (name,))
        cand_name = entry.get("candidate")
        if (not isinstance(cand_name, str) or "/" in cand_name or ".." in cand_name
                or cand_name != name + ".png"):
            return fail("%s: staged candidate name %r is not %s.png"
                        % (name, cand_name, name))
        cand_path = stage_dir / cand_name
        if cand_path.is_symlink() or not cand_path.is_file():
            return fail("%s: staged candidate missing: %s" % (name, cand_path))
        data = cand_path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if (sha != entry.get("sha256") or not native_is_int(entry.get("bytes"))
                or len(data) != entry.get("bytes")):
            return fail("%s: staged bytes do not match the manifest (sha %s, %d bytes)"
                        % (name, sha, len(data)))
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
            if im.format != "PNG" or list(im.size) != NATIVE_FRAME_SIZE:
                return fail("%s: staged candidate is %s %r, not a %r PNG"
                            % (name, im.format, list(im.size), NATIVE_FRAME_SIZE))
        except Exception as exc:
            return fail("%s: staged candidate is not a readable PNG (%s)"
                        % (name, exc.__class__.__name__))
        plan.append({"scenario": name, "data": data, "sha256": sha,
                     "bytes": len(data)})
    # serialized recoverable publication
    golden_dir.mkdir(parents=True, exist_ok=True)
    if (golden_dir / NATIVE_PROMOTE_JOURNAL).exists():
        # a crashed promotion left a journal: heal it before starting
        state, detail = recover_native_promotion(golden_dir)
        if state == "rollback_failed":
            return fail("a previous promotion needs manual recovery (rollback failed)",
                        rollback_failed=True, detail=detail)
    lock_path = golden_dir / NATIVE_PROMOTE_LOCK
    if lock_path.exists():
        return fail("another promotion is in progress (lock %s exists); if no "
                    "promotion is running, a crash happened before the journal was "
                    "written (no golden was changed): remove the lock after checking"
                    % lock_path)
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return fail("another promotion is in progress (lock %s exists)" % lock_path)
    os.close(fd)
    token = "%s-%d" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.getpid())
    journal_id = hashlib.sha256((token + actual_sha).encode()).hexdigest()[:16]
    entries = []
    for item in plan:
        target = item["scenario"] + ".png"
        tpath = golden_dir / target
        had_prev = tpath.is_file()
        prev_sha = hashlib.sha256(tpath.read_bytes()).hexdigest() if had_prev else None
        entries.append({
            "scenario": item["scenario"], "target": target,
            "temp": ".%s.new-%s" % (target, token),
            "backup": ".%s.bak-%s" % (target, token),
            "had_previous": had_prev, "previous_sha256": prev_sha,
            "sha256": item["sha256"], "bytes": item["bytes"],
        })
    journal = {"schema": "e06-native-golden-journal-1", "id": journal_id,
               "manifest_sha256": actual_sha, "entries": entries}
    ops = []

    def step(name):
        ops.append(name)
        if fault is not None:
            fault(name)

    manifest_durable = False
    try:
        _write_durable(golden_dir / NATIVE_PROMOTE_JOURNAL,
                       json.dumps(journal, indent=1, sort_keys=True).encode())
        step("after_journal")
        for entry, item in zip(entries, plan):
            if entry["had_previous"]:
                bpath = golden_dir / entry["backup"]
                with open(bpath, "wb") as fh:
                    fh.write((golden_dir / entry["target"]).read_bytes())
                    fh.flush()
                    os.fsync(fh.fileno())
            with open(golden_dir / entry["temp"], "wb") as fh:
                fh.write(item["data"])
                fh.flush()
                os.fsync(fh.fileno())
        _fsync_dir(golden_dir)
        step("after_backup")
        for entry in entries:
            os.replace(golden_dir / entry["temp"], golden_dir / entry["target"])
            _fsync_dir(golden_dir)
            step("after_replace:%s" % entry["scenario"])
        manifest = {"schema": "e06-native-golden-promotion-1",
                    "journal_id": journal_id, "manifest_sha256": actual_sha,
                    "approved_sha256": approved,
                    "promoted": {e["scenario"]: {"sha256": e["sha256"],
                                                 "bytes": e["bytes"]}
                                 for e in entries}}
        step("before_manifest")
        _write_durable(golden_dir / NATIVE_PROMOTE_MANIFEST,
                       json.dumps(manifest, indent=1, sort_keys=True).encode())
        manifest_durable = True
        step("after_manifest")
        for entry in entries:
            bpath = golden_dir / entry["backup"]
            if bpath.exists():
                bpath.unlink()
        step("before_cleanup_journal")
        (golden_dir / NATIVE_PROMOTE_JOURNAL).unlink()
        lock_path.unlink()
        _fsync_dir(golden_dir)
        step("after_publish")
        return True, {"ok": True, "scenarios": [e["scenario"] for e in entries],
                      "manifest_sha256": actual_sha,
                      "promotion_manifest": str(golden_dir / NATIVE_PROMOTE_MANIFEST),
                      "steps": ops}
    except BaseException as exc:
        state, detail = recover_native_promotion(golden_dir)
        out = {"ok": False, "steps": ops, "error": str(exc),
               "recovery": state, "detail": detail,
               "manifest_durable": manifest_durable,
               "reason": "promotion failed (%s)" % exc.__class__.__name__}
        if state == "committed":
            # the durable promotion manifest already exists: by contract the
            # publication is committed and only the cleanup was interrupted
            out["ok"] = True
            out["committed_after_crash"] = True
            return True, out
        if state == "rollback_failed":
            out["rollback_failed"] = True
        return False, out


def native_synthetic_trace(name, sequence, seq_sha):
    """Plan-derived synthetic schema-4 trace used only by the selftest."""
    rows = native_plan_rows(sequence)
    caps_by_tick = {}
    for cap in native_expected_captures(sequence):
        caps_by_tick.setdefault(cap["tick"], []).append(
            {"id": cap["id"], "name": cap["name"]})
    ticks = []
    prev_keys = []
    for index, plan in enumerate(rows):
        ticks.append({
            "index": index,
            "phase": plan["phase"],
            "key_state": plan["keys"],
            "key_edges": native_expected_edges(prev_keys, plan["keys"]),
            "goto_dispatch": plan["goto_dispatch"],
            "engine_time": native_expected_time(index),
            "actor": {"vid": 1, "has": 1, "x": 100.0, "y": 200.0, "z": 0.0,
                      "yaw": 0.0},
            "camera": {"params": [700.0, 24.0, 0.0, 95.0],
                       "eye": [0.0, 0.0, 400.0],
                       "target": [100.0, -200.0, 95.0]},
            "offline": {"connected": 0},
            "motion": ({"index": 3 if plan["keys"] else 1,
                        "key": 16777984 if plan["keys"] else 16777472,
                        "type": 2 if plan["keys"] else 1}),
            "clip_time": native_expected_time(index),
            "pose": [0.0, 0.0, round(0.25 * index, 6)],
            "captures": list(caps_by_tick.get(index, [])),
            "renders": 1,
        })
        prev_keys = plan["keys"]
    planned = len(native_expected_captures(sequence))
    return {
        "schema": NATIVE_TRACE_SCHEMA,
        "scenario": name,
        "sequence": {"id": "pack/testroom/sequences/" + name + ".json",
                     "sha256": seq_sha, "bytes": 1},
        "framebuffer": list(NATIVE_FRAME_SIZE),
        "goto": native_expected_goto(sequence),
        "captures": native_expected_captures(sequence),
        "counts": {"ticks": len(rows), "plan": len(rows),
                   "updates": len(rows), "renders": len(rows),
                   "renders_unowned": 0,
                   "captures": planned, "captures_requested": planned,
                   "captures_completed": planned, "captures_missed": 0},
        "ticks": ticks,
    }


def selftest_native_trace_contract():
    """N-02: the trace validator binds the plan; tampering must fail."""
    checks = []
    for name in ("c3_native_move", "c3_native_map"):
        seq_file, seq_sha, seq_problems = c3_sequence_paths(name)
        if seq_problems:
            checks.append(("native trace contract %s: sequence" % name, False))
            continue
        sequence = json.loads(seq_file.read_text())
        base = native_synthetic_trace(name, sequence, seq_sha)

        def clone():
            return json.loads(json.dumps(base))

        def bad(doc):
            return bool(validate_native_trace(doc, name, sequence, seq_sha))

        def archived_bad(doc):
            return bool(validate_native_trace(doc, name, sequence, seq_sha,
                                              archived=True))

        checks.append(("native trace contract %s: plan trace validates" % name,
                       not bad(clone())))
        # key state tampering
        doc = clone()
        target = None
        for rec in doc["ticks"]:
            if rec["key_state"]:
                target = rec
                break
        tampered = False
        if target is not None:
            target["key_state"] = ["down"] if target["key_state"] != ["down"] else ["up"]
            tampered = bad(doc)
        checks.append(("native trace contract %s: key_state tamper fails" % name,
                       target is not None and tampered))
        # key edges tampering: cleared and removed
        doc = clone()
        target = None
        for rec in doc["ticks"]:
            if rec["key_edges"]:
                rec["key_edges"] = []
                target = rec
                break
        checks.append(("native trace contract %s: key_edges tamper fails" % name,
                       target is not None and bad(doc)))
        doc = clone()
        del doc["ticks"][0]["key_edges"]
        checks.append(("native trace contract %s: missing key_edges fails" % name,
                       bad(doc)))
        # goto dispatch tampering (map only)
        if native_expected_goto(sequence):
            doc = clone()
            doc["goto"][0]["dest"] = [0, 0]
            checks.append(("native trace contract %s: goto dest tamper fails" % name,
                           bad(doc)))
            doc = clone()
            doc["goto"] = []
            checks.append(("native trace contract %s: goto removed fails" % name,
                           bad(doc)))
            doc = clone()
            for rec in doc["ticks"]:
                if rec["goto_dispatch"]:
                    rec["goto_dispatch"] = None
                    break
            checks.append(("native trace contract %s: tick goto_dispatch tamper fails"
                           % name, bad(doc)))
        # capture id/tick tampering and duplicate ids
        doc = clone()
        doc["captures"][0]["tick"] = doc["captures"][0]["tick"] + 7
        checks.append(("native trace contract %s: capture tick tamper fails" % name,
                       bad(doc)))
        doc = clone()
        doc["captures"][1]["id"] = doc["captures"][0]["id"]
        checks.append(("native trace contract %s: duplicate capture id fails" % name,
                       bad(doc)))
        doc = clone()
        cap_tick = doc["captures"][0]["tick"]
        doc["ticks"][cap_tick]["captures"] = []
        checks.append(("native trace contract %s: tick capture tamper fails" % name,
                       bad(doc)))
        # non-finite / wrong-type numbers
        doc = clone()
        doc["ticks"][0]["actor"]["x"] = float("nan")
        checks.append(("native trace contract %s: non-finite number fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][0]["camera"]["target"] = [1.0, 2.0, "3.0"]
        checks.append(("native trace contract %s: bad camera type fails" % name,
                       bad(doc)))
        # schema-3 animation readback fields: type tampering fails
        doc = clone()
        doc["ticks"][0]["motion"]["index"] = "wait"
        checks.append(("native trace contract %s: motion type tamper fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][0]["clip_time"] = float("nan")
        checks.append(("native trace contract %s: clip_time NaN fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][0]["pose"] = [0.0, 0.0]
        checks.append(("native trace contract %s: pose shape tamper fails" % name,
                       bad(doc)))
        # archived schema-1 traces: refused for fresh execution, readable
        # only through the explicit archive path (B-03)
        doc = clone()
        doc["schema"] = "e07-native-trace-1"
        for rec in doc["ticks"]:
            rec.pop("key_edges", None)
            rec.pop("goto_dispatch", None)
            rec.pop("motion", None)
            rec.pop("clip_time", None)
            rec.pop("pose", None)
        checks.append(("native trace contract %s: schema-1 refused fresh" % name,
                       bad(doc)))
        checks.append(("native trace contract %s: schema-1 reads as archive" % name,
                       not archived_bad(doc)))
        # schema-2 downgrade of a fresh trace (B-03: strip the animation
        # fields and set counts.renders=1): fresh execution must refuse it,
        # the archive reader may still read it.
        doc = clone()
        doc["schema"] = "e07-native-trace-2"
        for rec in doc["ticks"]:
            rec.pop("motion", None)
            rec.pop("clip_time", None)
            rec.pop("pose", None)
        doc["counts"]["renders"] = 1
        checks.append(("native trace contract %s: schema-2 downgrade refused fresh" % name,
                       bad(doc)))
        checks.append(("native trace contract %s: schema-2 downgrade reads as archive" % name,
                       not archived_bad(doc)))
        # strictness: bool is not an integer key edge
        doc = clone()
        target = None
        for rec in doc["ticks"]:
            if rec["key_edges"]:
                rec["key_edges"][0][1] = True
                target = rec
                break
        checks.append(("native trace contract %s: bool key edge fails" % name,
                       target is not None and bad(doc)))
        # strictness: the null goto_dispatch field must be PRESENT
        doc = clone()
        target = None
        for rec in doc["ticks"]:
            if rec["goto_dispatch"] is None:
                del rec["goto_dispatch"]
                target = rec
                break
        checks.append(("native trace contract %s: missing null goto_dispatch fails" % name,
                       target is not None and bad(doc)))
        # strictness: bool in a goto destination fails
        if native_expected_goto(sequence):
            doc = clone()
            for rec in doc["ticks"]:
                if rec["goto_dispatch"] is not None:
                    rec["goto_dispatch"] = [True, 0]
                    break
            checks.append(("native trace contract %s: bool goto dispatch fails" % name,
                           bad(doc)))
        # exact 17/16 ms engine clock tamper
        doc = clone()
        doc["ticks"][3]["engine_time"] = round(doc["ticks"][3]["engine_time"] + 0.005, 6)
        checks.append(("native trace contract %s: engine clock off-schedule fails" % name,
                       bad(doc)))
        # clip clock: the same exact schedule is mandatory in the anim checks
        doc = clone()
        doc["ticks"][10]["clip_time"] = round(doc["ticks"][10]["clip_time"] + 0.004, 6)
        got = []
        native_anim_trace_checks(doc, doc["ticks"], sequence,
                                 lambda *args: got.append(args))
        anim_failed = [a[0] for a in got if not a[3]]
        checks.append(("native trace contract %s: clip clock off-schedule fails "
                       "clip_time_advances" % name,
                       "clip_time_advances" in anim_failed))
        # B-03 evidence gate: counts renders==updates==ticks and the exit-only
        # extra render in the log
        log = ("NATIVE done ticks=%d renders=%d updates=%d captures=%d requested=%d "
               "completed=%d missed=%d reason=phases\n"
               % (len(base["ticks"]), base["counts"]["renders"] + 1,
                  base["counts"]["updates"], len(base["captures"]),
                  len(base["captures"]), len(base["captures"]), 0))
        ev = native_evidence_checks(base, sequence, log)
        checks.append(("native evidence %s: clean synthetic evidence passes" % name,
                       all(c["pass"] for c in ev)))
        doc = clone()
        doc["counts"]["renders"] = 1
        ev = native_evidence_checks(doc, sequence, log)
        checks.append(("native evidence %s: counts renders tamper fails" % name,
                       any(not c["pass"] for c in ev)))
        bad_log = log.replace("renders=%d" % (base["counts"]["renders"] + 1),
                              "renders=%d" % base["counts"]["renders"])
        ev = native_evidence_checks(base, sequence, bad_log)
        checks.append(("native evidence %s: missing exit-only render in log fails" % name,
                       any(not c["pass"] for c in ev)))
        # N-05: duplicate capture ticks are rejected in preflight
        seq_dup = json.loads(json.dumps(sequence))
        caps = seq_dup.get("captures") or []
        if len(caps) >= 2:
            caps[1]["tick"] = caps[0]["tick"]
        checks.append(("native capture plan %s: duplicate capture tick refused" % name,
                       bool(native_capture_plan_problems(seq_dup))
                       if len(caps) >= 2 else True))
        # B-03 render ownership (schema 4): an omitted render at tick 2 and a
        # duplicate render at tick 13 must fail the fresh trace validator AND
        # the evidence gate, with totals unchanged in the duplicate case.
        doc = clone()
        doc["ticks"][2]["renders"] = 0
        checks.append(("native trace contract %s: omitted render at tick 2 fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][13]["renders"] = 2
        checks.append(("native trace contract %s: duplicate render at tick 13 fails" % name,
                       bad(doc)))
        doc = clone()
        del doc["ticks"][5]["renders"]
        checks.append(("native trace contract %s: missing renders field fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][5]["renders"] = True
        checks.append(("native trace contract %s: bool renders fails" % name,
                       bad(doc)))
        doc = clone()
        doc["ticks"][2]["renders"] = 0
        got = []
        native_render_trace_check(doc, lambda label, exp, act, ok: got.append((label, ok)))
        checks.append(("native trace check %s: render_ownership flags tick 2" % name,
                       got == [("render_ownership", False)]))
        doc = clone()
        doc["ticks"][13]["renders"] = 2
        doc["ticks"][2]["renders"] = 0
        ev = native_evidence_checks(doc, sequence, log)
        ev_failed = [c["name"] for c in ev if not c["pass"]]
        checks.append(("native evidence %s: duplicate+omitted renders fail "
                       "render_ownership_per_tick" % name,
                       "render_ownership_per_tick" in ev_failed))
        doc = clone()
        doc["counts"]["renders_unowned"] = 1
        ev = native_evidence_checks(doc, sequence, log)
        ev_bad = [c for c in ev if c["name"] == "render_ownership_per_tick"]
        checks.append(("native evidence %s: unowned render fails" % name,
                       bool(ev_bad) and not ev_bad[0]["pass"]))
        # schema-3 (pre-ownership) archive: refused fresh, readable as archive
        doc = clone()
        doc["schema"] = "e07-native-trace-3"
        for rec in doc["ticks"]:
            rec.pop("renders", None)
        doc["counts"].pop("renders_unowned", None)
        checks.append(("native trace contract %s: schema-3 refused fresh" % name,
                       bad(doc)))
        checks.append(("native trace contract %s: schema-3 reads as archive" % name,
                       not validate_native_trace(doc, name, sequence, seq_sha,
                                                 archived=True)))


    # archived reads: the explicit archive path accepts schema 1/2 traces
    seq_file, seq_sha, seq_problems = c3_sequence_paths("c3_native_move")
    if not seq_problems:
        seq = json.loads(seq_file.read_text())
        arch = native_synthetic_trace("c3_native_move", seq, seq_sha)
        arch1 = json.loads(json.dumps(arch))
        arch1["schema"] = "e07-native-trace-1"
        for rec in arch1["ticks"]:
            rec.pop("key_edges", None)
            rec.pop("goto_dispatch", None)
            rec.pop("motion", None)
            rec.pop("clip_time", None)
            rec.pop("pose", None)
        checks.append(("archive path reads a schema-1 trace",
                       not validate_native_trace(arch1, "c3_native_move", seq, seq_sha,
                                                 archived=True)
                       and bool(validate_native_trace(arch1, "c3_native_move", seq,
                                                      seq_sha))))

    return checks


def selftest():
    """Negative controls: the harness must fail when the client breaks on purpose."""
    checks = selftest_expectations_schema()
    prepare()
    r = run_scenario("ui_2d", break_=True)
    checks.append(("swallowed script callback fails the run", r["ok"] is False
                   and r["exit_code"] == 3 and bool(r.get("callback_failures"))))
    r = run_scenario("ui_2d", mutate=True)
    checks.append(("deliberate visual regression fails the golden", r["ok"] is False
                   and r.get("matches_golden") is False
                   and r.get("similarity", 100.0) < MIN_SIMILARITY))
    # N-08: the pack's explicit env parsing: "false", "0", whitespace, ASCII
    # VT/FF and an unknown value are OFF.  These are explicit control VALUES
    # passed to the child (extra_env), never ambient parent controls.
    for label, value in (("false", "false"), ("0", "0"), ("whitespace", "   "),
                         ("vt_ff", "\x0b\x0c"), ("bogus", "bogus")):
        r = run_scenario("ui_2d", extra_env={"OPENMT2_TESTROOM_MUTATE": value,
                                              "OPENMT2_TESTROOM_BREAK": value})
        checks.append(("env value %r is off for legacy mutate/break" % label,
                       r["ok"] is True and r.get("matches_golden") is True))
    checks.extend(selftest_accept_refusals())
    checks.extend(selftest_postrun_validation())
    checks.extend(selftest_legacy_env_scoping())
    checks.extend(selftest_native_probe())
    checks.extend(selftest_native_teardown())
    checks.extend(selftest_native_render_fault())
    checks.extend(selftest_native_trace_contract())
    checks.extend(selftest_native_promotion())
    for label, passed in checks:
        print("selftest %-44s %s" % (label, "PASS" if passed else "FAIL"))
    return 0 if all(p for _, p in checks) else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    args = list(sys.argv[2:])
    candidate = False
    if "--candidate" in args:
        # c3 candidate stage: a missing golden does not make the run red (the
        # trace, checkpoints, image checks and the oracle still gate it)
        candidate = True
        args.remove("--candidate")
    approved_sha = None
    if "--approved" in args:
        idx = args.index("--approved")
        if idx + 1 >= len(args):
            print("e06_testroom: --approved needs the approved manifest sha256",
                  file=sys.stderr)
            return 2
        approved_sha = args[idx + 1]
        del args[idx:idx + 2]
    names = args or (SCENARIOS + C3_SCENARIOS)
    # strict expectation schema (P6): a typo or malformed declaration fails
    # before any client process is started
    errors = validate_expectations()
    if errors:
        for e in errors:
            print("e06_testroom: expectations schema: %s" % e, file=sys.stderr)
        return 2
    if mode == "selftest":
        return selftest()
    if mode == "selftest-c3":
        prepare()
        return selftest_c3()
    if mode == "frozen-clip-negative":
        prepare()
        target = args[0] if args else "c3_native_move"
        if target not in NATIVE_SCENARIOS:
            print("e06_testroom: frozen-clip-negative needs a native scenario, got %r"
                  % target, file=sys.stderr)
            return 2
        return frozen_clip_negative(target)
    if mode == "archive-check":
        if len(args) < 2:
            print("usage: e06_testroom.py archive-check <native-scenario> <trace.json> [...]",
                  file=sys.stderr)
            return 2
        return check_archived_traces(args[0], args[1:])
    if mode == "promote":
        # N-07: explicit promotion of a reviewed native stage manifest.  The
        # approval boundary is the manifest digest the reviewer read: the
        # manifest bytes must hash to --approved, every staged candidate is
        # re-read and re-decoded, and the publication is serialized,
        # journaled and recoverable.
        if len(args) != 1 or not approved_sha:
            print("usage: e06_testroom.py promote <stage-manifest.json> "
                  "--approved <manifest sha256>", file=sys.stderr)
            return 2
        prepare()
        ok, out = promote_native_goldens(Path(args[0]).resolve(), GOLDEN_DIR,
                                         approved_sha)
        try:
            (RUN_DIR / "golden-promotion-result.json").write_text(
                json.dumps(out, indent=1, sort_keys=True))
        except OSError:
            pass
        print("promote %s: %s" % (args[0], "OK" if ok else "REFUSED"))
        for key in ("reason", "recovery", "rollback_failed", "scenarios",
                    "manifest_sha256", "steps", "detail"):
            if key in out:
                print("  %s: %s" % (key, out[key]))
        return 0 if ok else 1
    if mode not in ("run", "accept"):
        sys.exit("usage: e06_testroom.py run|accept|promote|selftest|selftest-c3|"
                 "frozen-clip-negative|archive-check [--candidate] [--approved SHA] "
                 "[scenario ...]")
    known = list(SCENARIOS) + list(C3_SCENARIOS) + list(NATIVE_SCENARIOS)
    unknown = [n for n in names if n not in known]
    if unknown:
        print("e06_testroom: unknown scenario(s): %s (known: %s)"
              % (", ".join(unknown), ", ".join(known)), file=sys.stderr)
        return 2
    if len(set(names)) != len(names):
        dups = sorted(n for n in set(names) if names.count(n) > 1)
        print("e06_testroom: duplicate scenario name(s) in one invocation: %s"
              % ", ".join(dups), file=sys.stderr)
        return 2
    # N-07: promotion scope.  accept is legacy-only or native-only, never a
    # mixed set, and any native promotion requires the full wall pair so a
    # single-map accept can never bypass the pair gate.
    if mode == "accept":
        native_req = [n for n in names if n in NATIVE_SCENARIOS]
        other_req = [n for n in names if n not in NATIVE_SCENARIOS]
        if native_req and other_req:
            print("e06_testroom: accept is legacy-only or native-only; refusing the "
                  "mixed set: %s" % ", ".join(names), file=sys.stderr)
            return 2
        if native_req:
            missing = [n for n in ("c3_native_map", "c3_native_map_open")
                       if n not in native_req]
            if missing:
                print("e06_testroom: native accept requires the full wall pair "
                      "c3_native_map + c3_native_map_open (missing: %s); N-07 "
                      "single-map accept is refused" % ", ".join(missing),
                      file=sys.stderr)
                return 2
        if native_req:
            print("e06_testroom: native accept set %s is STAGE-ONLY (N-07): the "
                  "candidates are written under %s/golden-candidates and the golden "
                  "directory is NOT touched.  Review the staged manifest, then run "
                  "'e06_testroom.py promote <manifest> --approved <sha256>'."
                  % (", ".join(names), RUN_DIR))
    prepare()
    results = []
    for name in names:
        if name in C3_SCENARIOS:
            results.append(run_c3(name, accept=(mode == "accept"), candidate=candidate))
        elif name in NATIVE_SCENARIOS:
            results.append(run_native(name, accept=(mode == "accept"), candidate=candidate))
        else:
            results.append(run_scenario(name, accept=(mode == "accept")))
    by_name = {r["scenario"]: r for r in results}
    if "c3_native_map" in by_name and "c3_native_map_open" in by_name:
        wall = by_name["c3_native_map"]
        opn = by_name["c3_native_map_open"]
        ws = wall.get("map_summary") or {}
        osu = opn.get("map_summary") or {}
        same_input = (wall.get("input_plan") is not None
                      and wall.get("input_plan") == opn.get("input_plan"))
        line = ws.get("block_line_y", 17400.0)
        pair_ok = (ws.get("block") is True and osu.get("block") is False
                   and same_input
                   and ws.get("hold_wall_min_y") is not None
                   and osu.get("hold_wall_min_y") is not None
                   and ws["hold_wall_min_y"] >= line - 0.5
                   and osu["hold_wall_min_y"] <= line - 40.0)
        pair_check = {"name": "wall_pair_same_input_blocks_vs_open",
                      "expected": {"blocked_min_y_at_least": round(line - 0.5, 4),
                                   "open_min_y_at_most": round(line - 40.0, 4),
                                   "same_input": True},
                      "actual": {"blocked_min_y": ws.get("hold_wall_min_y"),
                                 "open_min_y": osu.get("hold_wall_min_y"),
                                 "same_input": same_input},
                      "pass": bool(pair_ok)}
        opn.setdefault("checks", []).append(pair_check)
        if not pair_ok:
            opn.setdefault("problems", []).append(
                "check wall_pair_same_input_blocks_vs_open failed")
            opn["ok"] = False
    summary = {"mode": mode, "tolerance": TOLERANCE, "min_similarity": MIN_SIMILARITY,
               "sample_tolerance": SAMPLE_TOLERANCE, "candidate": candidate,
               "ok": all(r["ok"] for r in results), "results": results}
    if mode == "accept":
        native_results = [r for r in results if r.get("kind") == "native"]
        if native_results:
            # N-07: native accept is STAGE-ONLY.  The candidates and their
            # verified manifest are written under <run_dir>/golden-candidates;
            # the golden directory stays untouched until an explicit
            # `promote <manifest> --approved <sha256>`.
            stage_dir = RUN_DIR / "golden-candidates"
            try:
                mpath, msha = write_native_stage_manifest(native_results, stage_dir)
                summary["staged_manifest"] = str(mpath)
                summary["staged_manifest_sha256"] = msha
                summary["ok"] = all(r["ok"] for r in results)
                print("e06_testroom: native accept staged %d candidate(s) under %s"
                      % (len(native_results), stage_dir))
                print("e06_testroom: review the staged PNGs and %s (sha256 %s), then:"
                      % (mpath, msha))
                print("  python3 e06_testroom.py promote %s --approved %s"
                      % (mpath, msha))
            except ValueError as exc:
                for r in native_results:
                    r["golden"] = ("refused: %s; candidate kept at %s"
                                   % (exc, r.get("golden_candidate")))
                summary["ok"] = False
                summary["stage_error"] = str(exc)
                print("e06_testroom: native accept refused at staging: %s" % exc)
            summary["results"] = results
        else:
            # legacy accept keeps its direct per-scenario golden write
            summary["ok"] = all(r["ok"] for r in results)
    (RUN_DIR / "result.json").write_text(json.dumps(summary, indent=1))
    for r in results:
        if r.get("kind") == "c3":
            cps = r.get("checkpoints", [])
            passed = sum(1 for c in cps if c.get("pass"))
            img = r.get("image_checks", [])
            img_pass = sum(1 for c in img if c.get("pass"))
            cps_failed = ",".join(c["name"] for c in cps if not c.get("pass")) or "-"
            print("%-15s ok=%-5s exit=%-3s trace=%-5s cp=%d/%d img=%d/%d sim=%-7s golden=%-10s %s"
                  % (r["scenario"], r["ok"], r["exit_code"],
                     (r.get("trace") or {}).get("valid", "-"), passed, len(cps),
                     img_pass, len(img), r.get("similarity", "-"),
                     r.get("golden") or r.get("note", "pending"),
                     ("cp_failed=" + cps_failed) if cps_failed != "-" else ""))
            continue
        if r.get("kind") == "native":
            cks = r.get("checks", [])
            ck_pass = sum(1 for c in cks if c.get("pass"))
            img = r.get("image_checks", [])
            img_pass = sum(1 for c in img if c.get("pass"))
            ck_failed = ",".join(c["name"] for c in cks if not c.get("pass")) or "-"
            print("%-15s ok=%-5s exit=%-3s trace=%-5s checks=%d/%d img=%d/%d sim=%-7s golden=%-10s %s"
                  % (r["scenario"], r["ok"], r["exit_code"],
                     (r.get("trace") or {}).get("valid", "-"), ck_pass, len(cks),
                     img_pass, len(img), r.get("similarity", "-"),
                     r.get("golden") or r.get("note", "pending"),
                     ("ck_failed=" + ck_failed) if ck_failed != "-" else ""))
            continue
        shot = r.get("screenshot") or {}
        note = "TIMEOUT" if r["timed_out"] else ""
        if r.get("callback_failures") or r.get("script_errors"):
            note = "SCRIPT-ERROR"
        print("%-8s ok=%-5s exit=%-3s sim=%-7s colors=%-5s %s" % (
            r["scenario"], r["ok"], r["exit_code"], r.get("similarity", "-"),
            shot.get("distinct_colors", "-"), note))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
