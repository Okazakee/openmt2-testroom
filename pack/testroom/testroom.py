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


app.Create("OpenMT2 Testroom", 1024, 786, 1)
result = SCENARIOS.get(SCENARIO, scenario_clear)()
app.Screenshot(SHOT)
app.Process()
ok = 1
print("testroom scenario=%s result=%d screenshot=%d" % (SCENARIO, result, ok))
app.Exit()
