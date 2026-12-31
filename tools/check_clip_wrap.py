#!/usr/bin/env python2.7
# Unit-style check of the 3C clip-clock wrap policy (E07-R2-07).
#
# Reads pack/testroom/testroom.py, pulls TESTROOM_ANIM_WRAP / TESTROOM_TICK_DT out of
# its syntax tree and executes only the two pure helpers of the 600 s clip
# wrap (testroom_advance_clip_time, testroom_clip_switch) in an empty namespace: the
# pack entry cannot be imported here (it creates the window at module level).
# No automated scenario reaches the wrap (the longest committed replay is 327
# ticks = 10.9 s), so this is the check for the wrap tick itself: the clip
# that is playing is kept on the tick where the local clock jumps back and the
# switch is re-armed on the next, strictly increasing tick.
#
# The scene is a Python 2.7 pack entry: run this with the 2.7 interpreter of
# the pinned headless image:
#   docker run --rm --entrypoint bash -v "$HARNESS:/h:ro" \
#     openmt2-devkit-headless:local -lc "python2.7 /h/tools/check_clip_wrap.py"
# Exit code 0 when every check passes.
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.join(os.path.dirname(HERE), "pack", "testroom", "testroom.py")
SOURCE = open(SCENE).read()
TREE = ast.parse(SOURCE)


def constant(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if getattr(target, "id", None) == name:
                    return eval(compile(ast.Expression(node.value), SCENE, "eval"), {})
    raise SystemExit("constant %s not found in %s" % (name, SCENE))


def function(name):
    lines = SOURCE.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("def %s(" % name):
            body = [line]
            for rest in lines[index + 1:]:
                if rest.strip() and not rest[:1].isspace():
                    break
                body.append(rest)
            return "\n".join(body)
    raise SystemExit("function %s not found in %s" % (name, SCENE))


WRAP = constant("TESTROOM_ANIM_WRAP")
DT = constant("TESTROOM_TICK_DT")
NAMESPACE = {"TESTROOM_ANIM_WRAP": WRAP}
exec(function("testroom_advance_clip_time") + "\n"
     + function("testroom_clip_switch"), NAMESPACE)
advance = NAMESPACE["testroom_advance_clip_time"]
switch = NAMESPACE["testroom_clip_switch"]

checks = []


def check(name, cond, note=""):
    checks.append((name, bool(cond), note))


# 0. the scene still calls the helpers (the policy is the one in the pack)
check("scene calls testroom_clip_switch(wrapped, want_key, motion_key)",
      "switch_to = testroom_clip_switch(wrapped, want_key, self.motion_key)" in SOURCE)
check("scene no longer resets motion_key on the wrap",
      "self.motion_key = None\n        want_key" not in SOURCE)

# 1. one tick advances the clock by dt and never wraps below the limit
t, wrapped = advance(0.0, DT)
check("first tick advances by dt, no wrap", abs(t - DT) < 1e-12 and not wrapped)
t, wrapped = advance(WRAP - 2.0 * DT, DT)
check("pre-wrap tick stays below the wrap", t < WRAP and not wrapped, repr(t))

# 2. the wrap tick: the clock lands just above 0, the flag is set and the clip
#    that is playing is kept whatever clip the movement wants
t_wrap, wrapped = advance(WRAP - DT / 2.0, DT)
check("wrap tick lands just above 0", wrapped and abs(t_wrap - DT / 2.0) < 1e-9,
      repr(t_wrap))
check("wrap tick keeps the clip (want move)", switch(wrapped, 1, 0) is None)
check("wrap tick keeps the clip (want idle)", switch(wrapped, 0, 1) is None)
check("wrap tick keeps the same clip", switch(wrapped, 1, 1) is None)

# 3. the next tick is strictly increasing again: the switch is re-armed
t_next, wrapped_next = advance(t_wrap, DT)
check("next tick increases and does not wrap",
      (not wrapped_next) and t_next > t_wrap, "%r > %r" % (t_next, t_wrap))
check("switch re-armed on the next tick", switch(wrapped_next, 1, 0) == 1)
check("idle switch re-armed on the next tick", switch(wrapped_next, 0, 1) == 0)
check("no switch when the wanted clip is playing", switch(False, 1, 1) is None)

# 4. 600 s of ticks: exactly one wrap, the clock stays inside [0, wrap) and no
#    clip switch is ever requested at a local time that did not increase
ticks = int(round(WRAP / DT)) + 5
t = 0.0
prev_t = -1.0
wraps = 0
switches = 0
motion = 0
monotonic = True
for tick in range(ticks):
    t, w = advance(t, DT)
    if w:
        wraps += 1
    sw = switch(w, 1 if tick % 7 else 0, motion)
    if sw is not None:
        switches += 1
        if t <= prev_t:
            monotonic = False
        motion = sw
    prev_t = t
check("one wrap in %d ticks" % ticks, wraps == 1, str(wraps))
check("clock stays inside [0, wrap)", 0.0 <= t < WRAP, repr(t))
check("switches happened", switches > 50, str(switches))
check("every switch at a strictly increasing local time", monotonic)

failed = 0
for name, ok, note in checks:
    if not ok:
        failed += 1
    print("check_clip_wrap %-56s %s%s" % (name, "PASS" if ok else "FAIL",
                                         "" if ok else "  [%s]" % note))
print("check_clip_wrap: %d/%d" % (len(checks) - failed, len(checks)))
sys.exit(1 if failed else 0)
