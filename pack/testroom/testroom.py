# E06 serverless testroom - scenario entry script (M2).
# The scenario is chosen with OPENMT2_TESTROOM_SCENARIO (default: clear) and
# the captured frame is written to OPENMT2_TESTROOM_SHOT.
# Everything here is synthetic: no server, no login, no game assets.
import os
import app
import grp
import grpImage
import grpText
import grpThing
import wndMgr

SCENARIO = os.environ.get("OPENMT2_TESTROOM_SCENARIO", "clear")
SHOT = os.environ.get("OPENMT2_TESTROOM_SHOT", "testroom-frame.tga")


def draw_2d_panel():
    """Filled bars and an outline in the interface pass (real renderer path)."""
    if os.environ.get("OPENMT2_TESTROOM_BREAK"):
        # negative control: a callback that raises must fail the scenario
        grpImage.SetScale(None, 1.0, 1.0)
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(1.0, 0.25, 0.30, 1.0)
    grp.RenderBar(80, 80, 320, 180)
    if not os.environ.get("OPENMT2_TESTROOM_MUTATE"):
        grp.SetDiffuseColor(0.15, 0.80, 0.50, 1.0)
        grp.RenderBar(240, 200, 320, 180)
    grp.SetDiffuseColor(1.0, 0.85, 0.25, 1.0)
    grp.RenderBar(420, 140, 200, 200)
    grp.SetDiffuseColor(0.90, 0.90, 1.0, 1.0)
    grp.RenderBox(40, 40, 940, 600)


def scenario_clear():
    return 1


class Panel(object):
    """UI window whose OnRender draws; the engine calls it inside a frame."""

    def __init__(self, draw):
        self.draw = draw
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "TestroomPanel")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, 1024, 768)
        wndMgr.Show(self.hWnd)

    def OnRender(self):
        self.draw()


PANEL = None


def run_panel(draw):
    global PANEL
    PANEL = Panel(draw)
    return 1


def draw_texture():
    img = grpImage.Generate("tile.tga")
    if img is None:
        print("testroom: texture not loaded")
        return
    print("testroom: image %sx%s" % (grpImage.GetWidth(img), grpImage.GetHeight(img)))
    grpImage.SetPosition(img, 128, 128)
    grpImage.Render(img)


TEXT = None


def draw_text():
    if TEXT is None:
        return
    if os.environ.get("OPENMT2_TESTROOM_MUTATE"):
        # negative control: a frame without the text must fail the exact sample
        return
    grpText.Render(TEXT)


def scenario_text():
    global TEXT
    TEXT = grpText.Generate()
    grpText.SetText(TEXT, "OpenMT2 testroom")
    grpText.SetFontName(TEXT, "Arial")
    grpText.SetFontColor(TEXT, 1.0, 0.9, 0.3)
    grpText.SetPosition(TEXT, 200, 500)
    grpText.Update(TEXT)
    print("testroom: text size %s" % (grpText.GetSize(TEXT),))
    return run_panel(draw_text)


def scenario_texture():
    return run_panel(draw_texture)


def scenario_ui_2d():
    # keep the handler alive: the window holds a raw script object pointer
    return run_panel(draw_2d_panel)


def scenario_camera():
    # second camera: same axis family (-Y), closer and higher, to check that
    # SetPerspective/SetEyeCamera actually drive the projection and view.
    return run_panel(lambda: draw_3d(-350.0, 600.0))


def draw_3d(eye_y, eye_z):
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    # 9 floats: eye, centre, up. Up must not be parallel to the view direction:
    # an eye on the Z axis with up (0,0,1) yields a degenerate view matrix.
    grp.SetEyeCamera(0.0, eye_y, eye_z, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetDiffuseColor(0.90, 0.55, 0.20, 1.0)
    # The engine default state is D3DCULL_CW (cull clockwise = cull front faces,
    # D3D front faces being clockwise on screen). A quad must therefore be wound
    # counter-clockwise on screen from this eye; the mirrored X bar below is.
    grp.RenderBar3d(150, -150, 0, -150, 150, 0)
    grp.SetDiffuseColor(1.0, 1.0, 1.0, 1.0)
    grp.RenderBox3d(-150.0, -150.0, 0.0, 150.0, 150.0, 100.0, 1.0, 1.0, 1.0)


def scenario_ui_3d():
    return run_panel(lambda: draw_3d(-500.0, 700.0))


MODEL = None


def draw_model():
    if MODEL is None:
        return
    if os.environ.get("OPENMT2_TESTROOM_MUTATE"):
        # negative control: a frame without the model must fail the assertions
        return
    # Same camera as ui_3d, plus the scene lights the real client installs at
    # startup: SetGameRenderState turns lighting on, and a PNT mesh is shaded
    # by the two lights SetOmniLight enables (with none the lit colour is 0).
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetOmniLight()
    grpThing.Update(MODEL)      # Update() then Deform(): Render() needs m_bUpdated
    grpThing.Render(MODEL)


def scenario_model():
    global MODEL
    MODEL = grpThing.Generate("model.gr2")
    print("testroom: thing %r" % (MODEL,))
    if MODEL is None:
        return 0
    return run_panel(draw_model)


# --- animation scenario (M2): synthetic anim_quad.gr2, 2-bone skeleton, one
# --- position track on Bip01_arm, x 0 -> 200 over 2.0 s.  The quad follows
# --- Bip01_arm, so at local time 0 it is centred on the origin and at local
# --- time 1.0 it is shifted 100 units to +x.  The panel draws the SAME thing
# --- twice per frame at two fixed local times: the union silhouette has a
# --- left lobe only reachable at t=0 and a right lobe only reachable at t=1.
ANIM = None


def draw_animation():
    if ANIM is None:
        return
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetOmniLight()
    grpThing.SetLocalTime(ANIM, 0.0)
    grpThing.Update(ANIM)
    grpThing.Render(ANIM)
    grpThing.SetLocalTime(ANIM, 1.0)
    grpThing.Update(ANIM)
    grpThing.Render(ANIM)


def scenario_animation():
    global ANIM
    ANIM = grpThing.Generate("anim_quad.gr2")
    print("testroom: thing %r" % (ANIM,))
    if ANIM is None:
        return 0
    if not os.environ.get("OPENMT2_TESTROOM_MUTATE"):
        grpThing.RegisterMotion(ANIM, 0, "anim_quad.gr2")
        grpThing.SetMotion(ANIM, 0, 0.0, 0, 1.0)
    # negative control (OPENMT2_TESTROOM_MUTATE): no motion control is bound,
    # so SetLocalTime advances the clock but the rig stays in rest pose and the
    # right lobe never renders.
    print("testroom: local time %r" % (grpThing.GetLocalTime(ANIM),))
    return run_panel(draw_animation)


# --- input scenario (M2): deterministic scripted input through the real
# --- window-manager dispatch.  wndMgr.RunKeyDown/RunKeyUp and
# --- RunMouseLeftButtonDown/Up are thin forwards to CWindowManager::Run*,
# --- the same calls CPythonApplication makes from the platform input path.
# --- The probe window's Python handlers record what arrived; the scenario
# --- asserts the recorded state and only then draws the marker bar.
class InputProbe(object):
    def __init__(self):
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "InputProbe")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, 1024, 768)
        wndMgr.Show(self.hWnd)
        self.key = 0
        self.key_ups = 0
        self.over_in = 0
        self.clicks = 0
        self.releases = 0

    def OnKeyDown(self, key):
        self.key = key
        return True

    def OnKeyUp(self, key):
        self.key_ups += 1
        return True

    def OnMouseOverIn(self):
        self.over_in += 1
        return True

    def OnMouseLeftButtonDown(self):
        self.clicks += 1
        return True

    def OnMouseLeftButtonUp(self):
        self.releases += 1
        return True


PROBE = None
KEY_SAMPLE = 0x4B  # SDLK_K


def draw_input():
    # Fixed marker drawn only after the handler-state assertions passed.
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(0.15, 0.80, 0.50, 1.0)
    grp.RenderBar(312, 284, 400, 200)


def scenario_input():
    global PROBE
    PROBE = InputProbe()
    if not os.environ.get("OPENMT2_TESTROOM_MUTATE"):
        # negative control (OPENMT2_TESTROOM_MUTATE): dispatch nothing
        wndMgr.RunKeyDown(KEY_SAMPLE)
        wndMgr.RunKeyUp(KEY_SAMPLE)
        # the platform path moves the pointer every frame before a click, so
        # the same order is used here: RunMouseMove picks the point window
        wndMgr.RunMouseMove(300, 240)
        wndMgr.RunMouseLeftButtonDown(300, 240)
        wndMgr.RunMouseLeftButtonUp(300, 240)
    print("testroom: input key=%#x key_ups=%d over_in=%d clicks=%d releases=%d" % (
        PROBE.key, PROBE.key_ups, PROBE.over_in, PROBE.clicks, PROBE.releases))
    if (PROBE.key != KEY_SAMPLE or PROBE.key_ups != 1 or PROBE.over_in != 1
            or PROBE.clicks != 1 or PROBE.releases != 1):
        raise RuntimeError("input scenario: handler state mismatch "
                           "(key=%#x key_ups=%d over_in=%d clicks=%d releases=%d)" % (
                               PROBE.key, PROBE.key_ups, PROBE.over_in,
                               PROBE.clicks, PROBE.releases))
    return run_panel(draw_input)


SCENARIOS = {
    "clear": scenario_clear,
    "texture": scenario_texture,
    "text": scenario_text,
    "ui_2d": scenario_ui_2d,
    "camera": scenario_camera,
    "ui_3d": scenario_ui_3d,
    "model": scenario_model,
    "animation": scenario_animation,
    "input": scenario_input,
}


# ===========================================================================
# E07 3C scene (interactive / replay) - Stage A part 2.
#
# ONE scene, two entry modes selected by OPENMT2_E07_MODE:
#   interactive  real window, real input through the window callbacks, real
#                elapsed time clamped per tick, 2D HUD legend, Esc quits.
#   replay       the same scene, the same window callbacks and the same
#                simulation, driven by a committed sequence JSON read from
#                RUN_DIR/pack/testroom/sequences/<OPENMT2_E07_SEQUENCE>:
#                fixed 1/30 s tick, no wall clock, no HUD, captures per the
#                sequence schedule.  Every replay command is dispatched with
#                wndMgr.Run* (the same window-manager path as the platform
#                input); no Python handler is ever called directly.
#
# Input seam (design D1) - one route, the window callbacks only:
#   OnKeyDown/OnKeyUp maintain the held-key set, OnMouseLeftButtonDown
#   captures the drag and anchors it at the current pointer position,
#   OnMouseLeftButtonUp and OnFocusLost release it, OnFocusLost also clears
#   the held set.  The pointer is polled once per tick with
#   wndMgr.GetMousePosition() (there is no OnMouseMove script callback), so
#   pointer motion before the button down and hover motion never orbit.
#
# Camera (design D5) - written ONLY with app.SetCenterPosition + app.SetCamera
#   and read back with app.GetCamera / grp.GetCameraPosition /
#   grp.GetTargetPosition; grp.SetEyeCamera is never called here.  The client
#   camera is applied by CPythonApplication::Process before OnUIUpdate, so a
#   submission made in tick N is visible in tick N+1 (one frame of lag) and
#   every tick below checks the readback against what it submitted.
#
# Actor - one grpThing handle.  Two single-clip GR2 files are registered on
#   motion keys 0 (idle) and 1 (move); the clip is switched only at a strictly
#   increasing local time, with a zero blend, and the sampled local time is
#   written back with SetLocalTime before Update/deform/render.
#
# Scene data - PROPS below is the single table (id, kind, box, height,
#   colour): the rendered props and the script-side collision both read it,
#   and the four walls are derived from ARENA_LIMIT so they cannot drift.
# ===========================================================================
import json
import math
import time

try:
    import hashlib
except ImportError:
    hashlib = None

E07_SCREEN_W = 1024
E07_SCREEN_H = 768
E07_TICK_DT = 1.0 / 30.0
E07_ANIM_WRAP = 600.0
E07_BG = (0.10, 0.12, 0.16)
E07_RUN_DIR = os.environ.get("OPENMT2_TESTROOM_RUN_DIR", "")
E07_SEQUENCE = os.environ.get("OPENMT2_E07_SEQUENCE", "")
E07_SEQUENCE_SCHEMA = "e07-3c-replay-1"
# interactive smoke knobs: OPENMT2_E07_TICKS > 0 bounds the manual loop and
# OPENMT2_E07_SHOT arms one capture on its last tick (both off by default, so
# a manual run is unbounded and captures nothing)
E07_TICKS = int(os.environ.get("OPENMT2_E07_TICKS", "0") or "0")
E07_SHOT = os.environ.get("OPENMT2_E07_SHOT", "")

# --- DIK codes: the values the client hands to OnKeyDown/OnKeyUp -----------
DIK_ESCAPE = 0x01
DIK_MINUS = 0x0C
DIK_EQUALS = 0x0D
DIK_Q = 0x10
DIK_W = 0x11
DIK_E = 0x12
DIK_R = 0x13
DIK_A = 0x1E
DIK_S = 0x1F
DIK_D = 0x20
DIK_F = 0x21
DIK_LSHIFT = 0x2A
DIK_RSHIFT = 0x36
DIK_SUBTRACT = 0x4A
DIK_ADD = 0x4E

# --- scene table -----------------------------------------------------------
ARENA_LIMIT = (-900.0, -700.0, 900.0, 700.0)   # walkable rect x0, y0, x1, y1
WALL_THICK = 20.0
WALL_HEIGHT = 90.0
WALL_COLOR = (0.38, 0.40, 0.48)
FLOOR_COLOR = (0.30, 0.32, 0.38)
BG_COLOR = E07_BG


def e07_props():
    """The one scene table: id, kind, box (x0, y0, x1, y1), z0, z1, colour.

    kind: floor | wall | solid | landmark.  The four walls are derived from
    ARENA_LIMIT and the two solid obstacles (pillar_a, block_b) are the only
    collision boxes; floor, walls and landmarks are rendered only.  Rendered
    props and collision read this same table.
    """
    x0, y0, x1, y1 = ARENA_LIMIT
    t = WALL_THICK
    return [
        ("floor", "floor", x0, y0, x1, y1, 0.0, 0.0, FLOOR_COLOR),
        ("wall_n", "wall", x0 - t, y1, x1 + t, y1 + t, 0.0, WALL_HEIGHT, WALL_COLOR),
        ("wall_s", "wall", x0 - t, y0 - t, x1 + t, y0, 0.0, WALL_HEIGHT, WALL_COLOR),
        ("wall_w", "wall", x0 - t, y0, x0, y1, 0.0, WALL_HEIGHT, WALL_COLOR),
        ("wall_e", "wall", x1, y0, x1 + t, y1, 0.0, WALL_HEIGHT, WALL_COLOR),
        ("pillar_a", "solid", -420.0, 100.0, -260.0, 260.0, 0.0, 150.0, (0.72, 0.32, 0.26)),
        ("block_b", "solid", 240.0, -260.0, 420.0, -100.0, 0.0, 120.0, (0.26, 0.56, 0.36)),
        ("marker_w", "landmark", -650.0, -35.0, -615.0, 35.0, 0.0, 230.0, (0.86, 0.80, 0.28)),
        ("marker_e", "landmark", 615.0, -35.0, 650.0, 35.0, 0.0, 230.0, (0.86, 0.80, 0.28)),
    ]


E07_PROPS = e07_props()
# collision boxes: the two solid obstacles only (the arena boundary is
# ARENA_LIMIT and the walls render exactly on its outer edge)
E07_SOLIDS = [(p[0], p[2], p[3], p[4], p[5]) for p in E07_PROPS if p[1] == "solid"]

# --- actor -----------------------------------------------------------------
ACTOR_MODEL = "e07_actor.gr2"
ACTOR_MOTION = ((0, "e07_actor_idle.gr2"), (1, "e07_actor_move.gr2"))
ACTOR_IDLE_KEY = 0
ACTOR_MOVE_KEY = 1
ACTOR_HALF = 34.0          # footprint half extent on x and y (collision)
WALK_SPEED = 120.0         # units/s
RUN_SPEED = 260.0          # units/s (Shift)
TURN_RATE = 540.0          # deg/s, shortest angle
MOVE_SUBSTEP = 4.0         # max displacement per collision substep (units)

# --- camera ----------------------------------------------------------------
CAM_DISTANCE = 900.0
CAM_DISTANCE_MIN = 300.0
CAM_DISTANCE_MAX = 1500.0
CAM_PITCH = 24.0
CAM_PITCH_MIN = -10.0
CAM_PITCH_MAX = 70.0
CAM_ROTATION = 0.0
CAM_LOOK_HEIGHT = 95.0     # camera target height (actor mid height)
CAM_ZOOM_RATE = 1.4        # fraction of the distance per second
CAM_ROT_RATE = 90.0        # deg/s on Q/E
CAM_PITCH_RATE = 60.0      # deg/s on R/F
DRAG_ROT_PER_PX = 0.35     # deg per pointer pixel (drag orbit)
DRAG_PITCH_PER_PX = 0.25   # deg per pointer pixel (drag pitch)
CAM_TOLERANCE = 0.75       # readback tolerance for the camera check (units)


def e07_angle_delta(delta):
    """Wrap an angle difference into (-180, 180] (shortest turn)."""
    while delta > 180.0:
        delta -= 360.0
    while delta <= -180.0:
        delta += 360.0
    return delta


def e07_wrap_angle(angle):
    while angle > 360.0:
        angle -= 360.0
    while angle <= -360.0:
        angle += 360.0
    return angle


def e07_note(contacts, entry):
    if entry not in contacts:
        contacts.append(entry)


def e07_move_actor(x, y, dx, dy):
    """Bounded-substep, axis-separated move with edge slide.

    The actor footprint is a box of ACTOR_HALF half extents.  A tick is split
    into substeps of at most MOVE_SUBSTEP units (a run tick is 8.67 units, so
    3 substeps), which is what keeps a run-speed tick from tunnelling through
    a wall or an obstacle.  The x and y axes are resolved in separate passes,
    which is the edge-slide policy: a blocked x keeps the y motion and vice
    versa.  Returns (new_x, new_y, applied_dx, applied_dy, contacts) with
    contacts a list of '<id>.<face>' strings.
    """
    x0, y0, x1, y1 = ARENA_LIMIT
    h = ACTOR_HALF
    dist = math.hypot(dx, dy)
    steps = 1
    if dist > MOVE_SUBSTEP:
        steps = int(math.ceil(dist / MOVE_SUBSTEP))
    sx = dx / steps
    sy = dy / steps
    applied_x = 0.0
    applied_y = 0.0
    contacts = []
    for _step in range(steps):
        if sx != 0.0:
            nx = x + sx
            for pid, bx0, by0, bx1, by1 in E07_SOLIDS:
                if y + h > by0 and y - h < by1 and nx + h > bx0 and nx - h < bx1:
                    if sx > 0.0:
                        nx = min(nx, bx0 - h)
                        e07_note(contacts, pid + ".-x")
                    else:
                        nx = max(nx, bx1 + h)
                        e07_note(contacts, pid + ".+x")
            clamped = nx
            if clamped < x0 + h:
                clamped = x0 + h
                e07_note(contacts, "arena.-x")
            elif clamped > x1 - h:
                clamped = x1 - h
                e07_note(contacts, "arena.+x")
            applied_x += clamped - x
            x = clamped
        if sy != 0.0:
            ny = y + sy
            for pid, bx0, by0, bx1, by1 in E07_SOLIDS:
                if x + h > bx0 and x - h < bx1 and ny + h > by0 and ny - h < by1:
                    if sy > 0.0:
                        ny = min(ny, by0 - h)
                        e07_note(contacts, pid + ".-y")
                    else:
                        ny = max(ny, by1 + h)
                        e07_note(contacts, pid + ".+y")
            clamped = ny
            if clamped < y0 + h:
                clamped = y0 + h
                e07_note(contacts, "arena.-y")
            elif clamped > y1 - h:
                clamped = y1 - h
                e07_note(contacts, "arena.+y")
            applied_y += clamped - y
            y = clamped
    return x, y, applied_x, applied_y, contacts


def e07_camera_expected(tgt, distance, pitch, rotation):
    """Eye implied by (target, distance, pitch, rotation), from the engine's
    SetPositionCamera convention: eye = tgt + d*cos(p)*(-sin r, -cos r, 0)
    + d*sin(p)*(0, 0, 1); pitch > 0 lifts the eye, rotation > 0 turns the
    camera clockwise seen from above (rotation 0 looks along +Y)."""
    tp = math.radians(pitch)
    tr = math.radians(rotation)
    horiz = distance * math.cos(tp)
    return (tgt[0] - horiz * math.sin(tr),
            tgt[1] - horiz * math.cos(tr),
            tgt[2] + distance * math.sin(tp))


def e07_check_camera(tick, submitted, cam, eye, tgt):
    """Fail closed when the engine camera does not match the submission.

    Verifies, on every tick, the target height, the centre x/y signs and the
    eye position implied by the submitted tuple (D5: eye/target height and
    coordinate signs checked before the HUD is drawn).
    """
    sx, sy, distance, pitch, rotation = submitted
    problems = []
    if abs(tgt[0] - sx) > CAM_TOLERANCE:
        problems.append("target.x %.3f != submitted %.3f" % (tgt[0], sx))
    if abs(tgt[1] - sy) > CAM_TOLERANCE:
        problems.append("target.y %.3f != submitted %.3f" % (tgt[1], sy))
    if abs(tgt[2] - CAM_LOOK_HEIGHT) > CAM_TOLERANCE:
        problems.append("target.z %.3f != look height %.3f" % (tgt[2], CAM_LOOK_HEIGHT))
    want = e07_camera_expected(tgt, distance, pitch, rotation)
    for axis, name in ((0, "x"), (1, "y"), (2, "z")):
        if abs(eye[axis] - want[axis]) > CAM_TOLERANCE:
            problems.append("eye.%s %.3f != expected %.3f" % (name, eye[axis], want[axis]))
    if abs(cam[0] - distance) > CAM_TOLERANCE:
        problems.append("app.GetCamera distance %.3f != %.3f" % (cam[0], distance))
    if abs(cam[1] - pitch) > CAM_TOLERANCE:
        problems.append("app.GetCamera pitch %.3f != %.3f" % (cam[1], pitch))
    if abs(cam[3] - CAM_LOOK_HEIGHT) > CAM_TOLERANCE:
        problems.append("app.GetCamera height %.3f != %.3f" % (cam[3], CAM_LOOK_HEIGHT))
    if problems:
        raise RuntimeError("3C camera check failed at tick %d: %s"
                           % (tick, "; ".join(problems)))


E07_DISPATCH = [0]


def e07_int_arg(command, index, low, high):
    value = command[index]
    if isinstance(value, bool) or not isinstance(value, int):
        raise RuntimeError("3C: replay command %r argument %d is not an int"
                           % (command, index))
    if value < low or value > high:
        raise RuntimeError("3C: replay command %r argument %d = %r out of range %d..%d"
                           % (command, index, value, low, high))
    return value


def e07_dispatch(commands):
    """Dispatch one replay tick: wndMgr.Run* only, the platform input path."""
    for command in commands:
        if not isinstance(command, list) or not command:
            raise RuntimeError("3C: malformed replay command %r" % (command,))
        name = command[0]
        if name == "key_down":
            wndMgr.RunKeyDown(e07_int_arg(command, 1, 0, 255))
        elif name == "key_up":
            wndMgr.RunKeyUp(e07_int_arg(command, 1, 0, 255))
        elif name == "mouse_move":
            wndMgr.RunMouseMove(e07_int_arg(command, 1, 0, E07_SCREEN_W - 1),
                                e07_int_arg(command, 2, 0, E07_SCREEN_H - 1))
        elif name == "mouse_left_down":
            wndMgr.RunMouseLeftButtonDown(e07_int_arg(command, 1, 0, E07_SCREEN_W - 1),
                                          e07_int_arg(command, 2, 0, E07_SCREEN_H - 1))
        elif name == "mouse_left_up":
            wndMgr.RunMouseLeftButtonUp(e07_int_arg(command, 1, 0, E07_SCREEN_W - 1),
                                        e07_int_arg(command, 2, 0, E07_SCREEN_H - 1))
        elif name == "focus_lost":
            wndMgr.RunFocusLost()
        else:
            raise RuntimeError("3C: unknown replay command %r" % (name,))
        E07_DISPATCH[0] += 1


def e07_read_sequence(name):
    """Read the committed sequence from RUN_DIR/pack/testroom/sequences.

    No __file__ inference and no writable fallback: the path is the read-only
    pack mounted under the run dir handed over by the driver, and a missing,
    malformed or unsupported sequence fails closed.
    """
    if not name:
        raise RuntimeError("3C: replay mode needs OPENMT2_E07_SEQUENCE")
    if not E07_RUN_DIR:
        raise RuntimeError("3C: replay mode needs OPENMT2_TESTROOM_RUN_DIR")
    if "/" in name or ".." in name or not name.endswith(".json"):
        raise RuntimeError("3C: bad sequence name %r" % (name,))
    path = os.path.join(E07_RUN_DIR, "pack", "testroom", "sequences", name)
    if not os.path.isfile(path):
        raise RuntimeError("3C: sequence not found: %s" % path)
    handle = open(path, "rb")
    try:
        data = handle.read()
    finally:
        handle.close()
    digest = ""
    if hashlib is not None:
        digest = hashlib.sha256(data).hexdigest()
    parsed = json.loads(data)
    if not isinstance(parsed, dict) or parsed.get("schema") != E07_SEQUENCE_SCHEMA:
        raise RuntimeError("3C: sequence schema %r is not %r"
                           % (parsed.get("schema") if isinstance(parsed, dict) else None,
                              E07_SEQUENCE_SCHEMA))
    ticks = parsed.get("ticks")
    if not isinstance(ticks, list) or not ticks:
        raise RuntimeError("3C: sequence has no ticks")
    for index in range(len(ticks)):
        entry = ticks[index]
        if not isinstance(entry, dict):
            raise RuntimeError("3C: sequence tick %d is not an object" % index)
        if "tick" in entry and entry["tick"] != index:
            raise RuntimeError("3C: sequence tick %d declares tick %r"
                               % (index, entry["tick"]))
        commands = entry.get("commands", [])
        if not isinstance(commands, list):
            raise RuntimeError("3C: sequence tick %d commands is not a list" % index)
    dt = float(parsed.get("dt", E07_TICK_DT))
    if abs(dt - E07_TICK_DT) > 0.000001:
        raise RuntimeError("3C: sequence dt %r is not the 1/30 s tick" % (dt,))
    captures = parsed.get("captures", [])
    if not isinstance(captures, list):
        raise RuntimeError("3C: sequence captures is not a list")
    for entry in captures:
        if not isinstance(entry, dict):
            raise RuntimeError("3C: malformed capture entry %r" % (entry,))
        tick = entry.get("tick")
        shot = entry.get("name")
        if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
            raise RuntimeError("3C: capture tick %r is not a tick index" % (tick,))
        if tick > len(ticks):
            raise RuntimeError("3C: capture tick %d is past the terminal tick %d"
                               % (tick, len(ticks)))
        # json gives unicode strings on Python 2.7: basestring, not str
        if (not isinstance(shot, basestring) or "/" in shot or ".." in shot
                or not shot.endswith(".tga")):
            raise RuntimeError("3C: capture name %r must be a relative .tga basename"
                               % (shot,))
    print("3C sequence name=%s schema=%s path=%s realpath=%s bytes=%d sha256=%s "
          "ticks=%d captures=%d dt=%.6f"
          % (name, parsed.get("schema"), path, os.path.realpath(path), len(data),
             digest, len(ticks), len(captures), dt))
    return parsed


E07_HUD = {}


def e07_hud_init():
    legend = grpText.Generate()
    grpText.SetText(legend, "WASD move  Shift run  LMB drag orbit  Q/E rotate  R/F pitch  +/- zoom  Esc quit")
    grpText.SetFontName(legend, "Arial")
    grpText.SetFontColor(legend, 0.95, 0.95, 0.95)
    grpText.SetPosition(legend, 16, 14)
    grpText.Update(legend)
    state = grpText.Generate()
    grpText.SetText(state, "3C")
    grpText.SetFontName(state, "Arial")
    grpText.SetFontColor(state, 0.85, 0.90, 0.55)
    grpText.SetPosition(state, 16, 40)
    grpText.Update(state)
    E07_HUD["legend"] = legend
    E07_HUD["state"] = state
    E07_HUD["text"] = ""


def e07_hud_update(window, tick):
    text = ("pos=(%.0f,%.0f) yaw=%.0f clip=%s t=%.2f cam=(%.0f,%.0f,%.0f) drag=%d held=%d tick=%d"
            % (window.x, window.y, window.yaw,
               "move" if window.motion_key == ACTOR_MOVE_KEY else "idle",
               window.anim_time, window.cam_distance, window.cam_pitch,
               window.cam_rotation, 1 if window.drag else 0, len(window.held), tick))
    if text != E07_HUD.get("text"):
        grpText.SetText(E07_HUD["state"], text)
        grpText.Update(E07_HUD["state"])
        E07_HUD["text"] = text
    grpText.Render(E07_HUD["legend"])
    grpText.Render(E07_HUD["state"])


def e07_render(window, tick):
    """Draw one frame: opaque background, 3D pass, interface HUD (manual)."""
    eye = grp.GetCameraPosition()
    target = grp.GetTargetPosition()
    cam = app.GetCamera()
    e07_check_camera(tick, window.expected_now, cam, eye, target)
    # 1. opaque background, drawn by the scene (E06 FrameClear is untouched)
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(BG_COLOR[0], BG_COLOR[1], BG_COLOR[2], 1.0)
    grp.RenderBar(-1, -1, E07_SCREEN_W + 2, E07_SCREEN_H + 2)
    # 2. clear depth only: the background stays in the colour buffer
    grp.ClearDepthBuffer()
    # 3. 3D pass.  The interface pass left identity view/projection transforms.
    #    PushState saves them; SetPerspective installs the scene projection;
    #    the second PushState/PopState pair makes CGraphicBase::
    #    UpdatePipeLineMatrix re-read the CURRENT engine camera view matrix, so
    #    the frame shows exactly the camera app.SetCamera/app.SetCenterPosition
    #    submitted one tick earlier.  No grp.SetEyeCamera anywhere.
    grp.PushState()
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(E07_SCREEN_W) / float(E07_SCREEN_H), 100.0, 6000.0)
    grp.PushState()
    grp.PopState()
    for prop in E07_PROPS:
        # table columns: id, kind, x0, y0, x1, y1, z0, z1, colour
        grp.SetDiffuseColor(prop[8][0], prop[8][1], prop[8][2], 1.0)
        if prop[1] == "floor":
            # reversed corner order: the engine culls clockwise faces and the
            # (x0,y0)->(x1,y1) order is culled from the 3C camera
            grp.RenderBar3d(prop[4], prop[3], prop[6], prop[2], prop[5], prop[6])
        else:
            grp.RenderCube(prop[2], prop[3], prop[6], prop[4], prop[5], prop[7])
    grp.SetOmniLight()
    grpThing.Update(window.thing)
    grpThing.Render(window.thing)
    grp.PopState()
    grp.SetInterfaceRenderState()
    if window.mode == "interactive":
        e07_hud_update(window, tick)
    return eye, target, cam


class E07Window(object):
    """The 3C window: the only input seam, and the scene tick."""

    def __init__(self, thing, mode, sequence):
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "E07Scene3C")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, E07_SCREEN_W, E07_SCREEN_H)
        wndMgr.Show(self.hWnd)
        self.thing = thing
        self.mode = mode
        self.sequence = sequence
        # input state (callbacks only)
        self.held = {}
        self.drag = False
        self.drag_x = 0
        self.drag_y = 0
        self.focus_lost = 0
        self.drag_events = 0
        self.key_events = 0
        # actor state
        self.x = 0.0
        self.y = 0.0
        self.yaw = 0.0
        self.motion_key = None
        self.anim_time = 0.0
        self.moving = False
        self.applied_speed = 0.0
        self.contacts = []
        # camera state
        self.cam_distance = CAM_DISTANCE
        self.cam_pitch = CAM_PITCH
        self.cam_rotation = CAM_ROTATION
        # submitted: the tuple written by the last update; expected_now: the
        # tuple the engine camera holds during this frame.  app.SetCamera
        # takes effect at once, app.SetCenterPosition only at the next
        # Process (one frame of lag), which is why the centre lags by a tick.
        self.submitted = (0.0, 0.0, CAM_DISTANCE, CAM_PITCH, CAM_ROTATION)
        self.expected_now = self.submitted
        self.center_applied = (0.0, 0.0)
        # bookkeeping
        self.tick = 0
        self.renders = 0
        self.updates = 0
        self.captures = 0
        self.quit = False
        self.exit_requested = False
        self.exit_reason = "window"
        self.last_time = None
        self.seq_count = len(sequence["ticks"]) if sequence else 0
        self.captures_by_tick = {}
        if sequence:
            for entry in sequence.get("captures", []):
                self.captures_by_tick.setdefault(entry["tick"], []).append(entry["name"])

    # --- window callbacks: the ONLY route into the input state -------------
    def OnKeyDown(self, key):
        self.held[int(key)] = True
        self.key_events += 1
        if int(key) == DIK_ESCAPE:
            self.quit = True
        return True

    def OnKeyUp(self, key):
        self.held.pop(int(key), None)
        return True

    def OnMouseLeftButtonDown(self):
        # drag is captured here and anchored at the pointer position of this
        # moment, so pointer motion before the button down cannot orbit
        mx, my = wndMgr.GetMousePosition()
        self.drag = True
        self.drag_x = mx
        self.drag_y = my
        self.drag_events += 1
        return True

    def OnMouseLeftButtonUp(self):
        self.drag = False
        return True

    def OnFocusLost(self):
        # focus loss clears the held keys and releases the drag
        self.held.clear()
        self.drag = False
        self.focus_lost += 1
        return True

    # --- simulation --------------------------------------------------------
    def step_dt(self):
        if self.mode == "replay":
            return E07_TICK_DT
        now = time.time()
        if self.last_time is None:
            dt = E07_TICK_DT
        else:
            dt = now - self.last_time
            if dt < 0.0:
                dt = 0.0
            elif dt > 0.1:
                dt = 0.1
        self.last_time = now
        return dt

    def move_input(self):
        # camera-relative ground axes from the camera rotation: rotation 0
        # looks along +Y with +X on screen right
        rot = math.radians(self.cam_rotation)
        fx = math.sin(rot)
        fy = math.cos(rot)
        rx = math.cos(rot)
        ry = -math.sin(rot)
        ix = 0.0
        iy = 0.0
        if self.held.get(DIK_W):
            ix += fx
            iy += fy
        if self.held.get(DIK_S):
            ix -= fx
            iy -= fy
        if self.held.get(DIK_D):
            ix += rx
            iy += ry
        if self.held.get(DIK_A):
            ix -= rx
            iy -= ry
        norm = math.hypot(ix, iy)
        if norm > 0.0:
            ix /= norm
            iy /= norm
        return ix, iy

    def update_actor(self, dt):
        ix, iy = self.move_input()
        running = bool(self.held.get(DIK_LSHIFT) or self.held.get(DIK_RSHIFT))
        speed = RUN_SPEED if running else WALK_SPEED
        self.moving = (ix != 0.0 or iy != 0.0)
        dx = 0.0
        dy = 0.0
        if self.moving:
            dx = ix * speed * dt
            dy = iy * speed * dt
            # face the movement direction, shortest turn; yaw 0 faces -Y
            want_yaw = math.degrees(math.atan2(ix, -iy))
            delta = e07_angle_delta(want_yaw - self.yaw)
            step = TURN_RATE * dt
            if delta > step:
                delta = step
            elif delta < -step:
                delta = -step
            self.yaw = e07_wrap_angle(self.yaw + delta)
        attempted = (dx, dy)
        new_x, new_y, applied_x, applied_y, contacts = e07_move_actor(
            self.x, self.y, dx, dy)
        self.x = new_x
        self.y = new_y
        self.contacts = contacts
        self.applied_speed = math.hypot(applied_x, applied_y) / dt if dt > 0.0 else 0.0
        # animation: fixed tick, clip switch only at a strictly increasing
        # local time, zero blend, wrap with a clip re-arm
        self.anim_time += dt
        if self.anim_time >= E07_ANIM_WRAP:
            self.anim_time -= E07_ANIM_WRAP
            self.motion_key = None
        want_key = ACTOR_MOVE_KEY if self.moving else ACTOR_IDLE_KEY
        if want_key != self.motion_key:
            grpThing.SetMotion(self.thing, want_key, 0.0, 0, 1.0)
            self.motion_key = want_key
        grpThing.SetLocalTime(self.thing, self.anim_time)
        grpThing.SetPosition(self.thing, self.x, self.y, 0.0)
        grpThing.SetRotation(self.thing, self.yaw)
        return attempted, (applied_x, applied_y)

    def update_camera(self, dt):
        if self.held.get(DIK_E):
            self.cam_rotation += CAM_ROT_RATE * dt
        if self.held.get(DIK_Q):
            self.cam_rotation -= CAM_ROT_RATE * dt
        if self.held.get(DIK_R):
            self.cam_pitch += CAM_PITCH_RATE * dt
        if self.held.get(DIK_F):
            self.cam_pitch -= CAM_PITCH_RATE * dt
        if self.held.get(DIK_EQUALS) or self.held.get(DIK_ADD):
            self.cam_distance /= (1.0 + CAM_ZOOM_RATE * dt)
        if self.held.get(DIK_MINUS) or self.held.get(DIK_SUBTRACT):
            self.cam_distance *= (1.0 + CAM_ZOOM_RATE * dt)
        # drag orbit: the pointer is polled once per tick, and only a captured
        # drag (button down, no focus loss) consumes the delta
        mx, my = wndMgr.GetMousePosition()
        if self.drag:
            ddx = mx - self.drag_x
            ddy = my - self.drag_y
            self.drag_x = mx
            self.drag_y = my
            if ddx != 0 or ddy != 0:
                self.cam_rotation += ddx * DRAG_ROT_PER_PX
                self.cam_pitch += ddy * DRAG_PITCH_PER_PX
        if self.cam_pitch < CAM_PITCH_MIN:
            self.cam_pitch = CAM_PITCH_MIN
        elif self.cam_pitch > CAM_PITCH_MAX:
            self.cam_pitch = CAM_PITCH_MAX
        if self.cam_distance < CAM_DISTANCE_MIN:
            self.cam_distance = CAM_DISTANCE_MIN
        elif self.cam_distance > CAM_DISTANCE_MAX:
            self.cam_distance = CAM_DISTANCE_MAX
        self.cam_rotation = e07_wrap_angle(self.cam_rotation)
        # the only camera writers: SetCenterPosition + SetCamera.  The script
        # y is the world y: the binding negates it and CApplicationCamera
        # negates it again, so the engine target is app.SetCenterPosition(x, y).
        app.SetCenterPosition(self.x, self.y, 0.0)
        app.SetCamera(self.cam_distance, self.cam_pitch, self.cam_rotation,
                      CAM_LOOK_HEIGHT)
        self.expected_now = (self.center_applied[0], self.center_applied[1],
                             self.cam_distance, self.cam_pitch, self.cam_rotation)
        self.center_applied = (self.x, self.y)
        self.submitted = (self.x, self.y, self.cam_distance, self.cam_pitch,
                          self.cam_rotation)

    def log_tick(self, tick, dt, attempt, applied, eye, target, cam):
        sub = self.submitted
        print("3C tick=%d mode=%s dt=%.5f pos=(%.3f,%.3f) yaw=%.3f moving=%d key=%d "
              "t=%.4f obs_t=%.4f attempt=(%.3f,%.3f) applied=(%.3f,%.3f) "
              "contact=%s held=%s drag=%d cam=(%.3f,%.3f,%.3f,%.3f) "
              "sub=(%.3f,%.3f,%.3f,%.3f,%.3f) "
              "center=(%.3f,%.3f) eye=(%.3f,%.3f,%.3f) target=(%.3f,%.3f,%.3f) "
              "renders=%d captures=%d"
              % (tick, self.mode, dt, self.x, self.y, self.yaw, 1 if self.moving else 0,
                 self.motion_key, self.anim_time, grpThing.GetLocalTime(self.thing),
                 attempt[0], attempt[1], applied[0], applied[1],
                 ",".join(self.contacts) if self.contacts else "-",
                 ",".join(str(k) for k in sorted(self.held.keys())) or "-",
                 1 if self.drag else 0,
                 cam[0], cam[1], cam[2], cam[3],
                 sub[0], sub[1], sub[2], sub[3], sub[4],
                 self.x, self.y,
                 eye[0], eye[1], eye[2], target[0], target[1], target[2],
                 self.renders, self.captures))

    def OnRender(self):
        self.renders += 1
        if self.exit_requested:
            app.Exit()
            return
        tick = self.tick
        self.tick += 1
        if self.mode == "replay":
            if tick > self.seq_count:
                # the sequence plus its terminal tick are done: the exit is
                # requested one frame after the last render/capture
                self.exit_requested = True
                self.exit_reason = "sequence"
                app.Exit()
                return
            if tick < self.seq_count:
                e07_dispatch(self.sequence["ticks"][tick].get("commands", []))
        elif E07_TICKS > 0 and tick >= E07_TICKS:
            # bounded interactive smoke: exit one frame after the last render
            self.exit_requested = True
            self.exit_reason = "ticks"
            app.Exit()
            return
        if self.quit:
            self.exit_requested = True
            self.exit_reason = "escape"
            app.Exit()
            return
        dt = self.step_dt()
        attempted, applied = self.update_actor(dt)
        self.update_camera(dt)
        eye, target, cam = e07_render(self, tick)
        self.updates += 1
        self.log_tick(tick, dt, attempted, applied, eye, target, cam)
        if self.mode == "replay":
            for shot in self.captures_by_tick.get(tick, ()):
                # json gives unicode strings; the capture API takes a str
                app.Screenshot(str(shot))
                self.captures += 1
        elif E07_SHOT and E07_TICKS > 0 and tick == E07_TICKS - 1:
            # interactive smoke capture: manual path only, HUD included
            app.Screenshot(str(E07_SHOT))
            self.captures += 1


def e07_run(mode):
    if mode not in ("interactive", "replay"):
        raise RuntimeError("3C: unknown OPENMT2_E07_MODE %r" % (mode,))
    sequence = None
    if mode == "replay":
        sequence = e07_read_sequence(E07_SEQUENCE)
    app.Create("OpenMT2 Testroom 3C", E07_SCREEN_W, E07_SCREEN_H, 1)
    wndMgr.SetScreenSize(E07_SCREEN_W, E07_SCREEN_H)
    thing = grpThing.Generate(ACTOR_MODEL)
    if thing is None:
        raise RuntimeError("3C: the actor model %s did not load" % ACTOR_MODEL)
    for key, filename in ACTOR_MOTION:
        grpThing.RegisterMotion(thing, key, filename)
    window = E07Window(thing, mode, sequence)
    screen = (wndMgr.GetScreenWidth(), wndMgr.GetScreenHeight())
    win = (wndMgr.GetWindowWidth(window.hWnd), wndMgr.GetWindowHeight(window.hWnd))
    print("3C init mode=%s actor=%s motions=%s props=%d solids=%d bounds=%s "
          "framebuffer=%dx%d screen=%s window=%s"
          % (mode, ACTOR_MODEL, ",".join(str(k) for k, _f in ACTOR_MOTION),
             len(E07_PROPS), len(E07_SOLIDS), str(ARENA_LIMIT),
             E07_SCREEN_W, E07_SCREEN_H, str(screen), str(win)))
    if screen != (E07_SCREEN_W, E07_SCREEN_H):
        raise RuntimeError("3C: wndMgr screen size %s is not %dx%d"
                           % (str(screen), E07_SCREEN_W, E07_SCREEN_H))
    if mode == "interactive":
        e07_hud_init()
    # first camera submission before the loop so tick 0 already renders with it
    app.SetCenterPosition(0.0, 0.0, 0.0)
    app.SetCamera(window.cam_distance, window.cam_pitch, window.cam_rotation,
                  CAM_LOOK_HEIGHT)
    app.Loop()
    print("3C done mode=%s ticks=%d renders=%d updates=%d captures=%d dispatches=%d "
          "key_events=%d drag_events=%d focus_lost=%d reason=%s pos=(%.3f,%.3f) "
          "yaw=%.3f clip=%d t=%.4f cam=(%.3f,%.3f,%.3f)"
          % (mode, window.tick, window.renders, window.updates, window.captures,
             E07_DISPATCH[0], window.key_events, window.drag_events,
             window.focus_lost, window.exit_reason, window.x, window.y, window.yaw,
             window.motion_key if window.motion_key is not None else -1,
             window.anim_time, window.cam_distance, window.cam_pitch,
             window.cam_rotation))


E07_MODE = os.environ.get("OPENMT2_E07_MODE", "")

if E07_MODE:
    try:
        e07_run(E07_MODE)
    except Exception:
        # the client's Traceback() helper only prints string exceptions, so a
        # RuntimeError from the scene would otherwise be reported as an empty
        # "the pack entry failed"; print the real traceback and re-raise
        import sys
        import traceback
        traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
        raise
else:
    app.Create("OpenMT2 Testroom", 1024, 786, 1)
    result = SCENARIOS.get(SCENARIO, scenario_clear)()
    app.Screenshot(SHOT)
    app.Process()
    ok = 1
    print("testroom scenario=%s result=%d screenshot=%d" % (SCENARIO, result, ok))
    app.Exit()
