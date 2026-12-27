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
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("OPENMT2_ROOT") or (Path.home() / "openmt2"))
RUN_DIR = Path(os.environ.get("E06_RUN_DIR", ROOT / "test-results" / "e06-run"))
GOLDEN_DIR = Path(os.environ.get("E06_GOLDEN_DIR", ROOT / "test-results" / "e06-golden"))
BUILD = Path(os.environ.get("E06_BUILD", ROOT / "builds" / "client-dotnet-scripting" / "openmt2"))
LIB_REAL = Path(os.environ.get("E06_STDLIB", RUN_DIR / "lib_real"))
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


def prepare():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "frames").mkdir(exist_ok=True)
    (RUN_DIR / "logs").mkdir(exist_ok=True)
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


def run_scenario(name, accept=False):
    from PIL import Image
    shot = RUN_DIR / (name + ".tga")
    if shot.exists():
        shot.unlink()
    log = RUN_DIR / "logs" / (name + ".log")
    env = dict(os.environ)
    env.update({
        "LD_LIBRARY_PATH": str(RUN_DIR / "runtime"),
        "OPENMT2_TESTROOM": "1",
        "OPENMT2_PYTHON_STDLIB": str(LIB_REAL),
        "OPENMT2_TESTROOM_SCENARIO": name,
        "OPENMT2_TESTROOM_SHOT": str(shot),
    })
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
    png = None
    if shot.exists():
        png = RUN_DIR / "frames" / (name + ".png")
        Image.open(shot).convert("RGB").save(png)
        colors = Image.open(png).convert("RGB").getcolors(maxcolors=1 << 24) or []
        res["screenshot"] = {"png": str(png), "bytes": shot.stat().st_size,
                             "distinct_colors": len(colors)}
        problems, samples = check_expectations(name, png)
        res["assertions"] = {"ok": not problems, "problems": problems,
                             "sample_tolerance": SAMPLE_TOLERANCE, "samples": samples}

    # Hard gates: a golden may only be written when every one of them passed
    # (process exit, timeout, script errors, callback failures, assertions).
    # Accept refusal is decided BEFORE any write.
    refusal = []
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
        os.environ["OPENMT2_TESTROOM_BREAK"] = "1"
        try:
            r = run_scenario("ui_2d", accept=True)
        finally:
            del os.environ["OPENMT2_TESTROOM_BREAK"]
        checks.append(("accept refuses valid PNG + callback failure",
                       str(r.get("golden", "")).startswith("refused")
                       and r.get("screenshot") is not None and digest() == before))

        os.environ["OPENMT2_TESTROOM_MUTATE"] = "1"
        try:
            r = run_scenario("ui_2d", accept=True)
        finally:
            del os.environ["OPENMT2_TESTROOM_MUTATE"]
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


def selftest():
    """Negative controls: the harness must fail when the client breaks on purpose."""
    prepare()
    checks = []
    os.environ["OPENMT2_TESTROOM_BREAK"] = "1"
    try:
        r = run_scenario("ui_2d")
    finally:
        del os.environ["OPENMT2_TESTROOM_BREAK"]
    checks.append(("swallowed script callback fails the run", r["ok"] is False
                   and r["exit_code"] == 3 and bool(r.get("callback_failures"))))
    os.environ["OPENMT2_TESTROOM_MUTATE"] = "1"
    try:
        r = run_scenario("ui_2d")
    finally:
        del os.environ["OPENMT2_TESTROOM_MUTATE"]
    checks.append(("deliberate visual regression fails the golden", r["ok"] is False
                   and r.get("matches_golden") is False
                   and r.get("similarity", 100.0) < MIN_SIMILARITY))
    checks.extend(selftest_accept_refusals())
    for label, passed in checks:
        print("selftest %-44s %s" % (label, "PASS" if passed else "FAIL"))
    return 0 if all(p for _, p in checks) else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    names = sys.argv[2:] or SCENARIOS
    if mode == "selftest":
        return selftest()
    if mode not in ("run", "accept"):
        sys.exit("usage: e06_testroom.py run|accept|selftest [scenario ...]")
    prepare()
    results = [run_scenario(n, accept=(mode == "accept")) for n in names]
    summary = {"mode": mode, "tolerance": TOLERANCE, "min_similarity": MIN_SIMILARITY,
               "sample_tolerance": SAMPLE_TOLERANCE,
               "ok": all(r["ok"] for r in results), "results": results}
    (RUN_DIR / "result.json").write_text(json.dumps(summary, indent=1))
    for r in results:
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
