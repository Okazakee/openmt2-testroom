# E06 serverless testroom - scenario entry script (M2).
# The scenario is chosen with OPENMT2_TESTROOM_SCENARIO (default: clear) and
# the captured frame is written to OPENMT2_TESTROOM_SHOT.
# Everything here is synthetic: no server, no login, no game assets.
import os
import sys
import app
import grp
import grpImage
import grpText
import grpThing
import wndMgr

SCENARIO = os.environ.get("OPENMT2_TESTROOM_SCENARIO", "clear")
SHOT = os.environ.get("OPENMT2_TESTROOM_SHOT", "testroom-frame.tga")


def env_flag(name):
    """N-08 explicit env boolean: unset, empty, whitespace-only, 0, false,
    no, off and any unrecognised value are off; only 1, true, yes and on
    (case-insensitive, surrounding whitespace ignored) are on.  Latched once
    at script startup by the module constants below."""
    raw = os.environ.get(name)
    if raw is None:
        return False
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


LEGACY_BREAK = env_flag("OPENMT2_TESTROOM_BREAK")
LEGACY_MUTATE = env_flag("OPENMT2_TESTROOM_MUTATE")


def draw_2d_panel():
    """Filled bars and an outline in the interface pass (real renderer path)."""
    if LEGACY_BREAK:
        # negative control: a callback that raises must fail the scenario
        grpImage.SetScale(None, 1.0, 1.0)
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(1.0, 0.25, 0.30, 1.0)
    grp.RenderBar(80, 80, 320, 180)
    if not LEGACY_MUTATE:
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
    if LEGACY_MUTATE:
        # negative control: a frame without the text must fail the exact sample
        return
    grpText.Render(TEXT)


def scenario_text():
    global TEXT
    TEXT = grpText.Generate()
    grpText.SetText(TEXT, "OpenMT2 testroom")
    # P3-2b: the bundled font replaces the system-font lookup ("Arial" was
    # resolved by fontconfig to the image's NotoSans, so the old golden
    # depended on the host font set); see bundled_font() above.
    grpText.SetFontName(TEXT, bundled_font())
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
    if LEGACY_MUTATE:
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
    if not LEGACY_MUTATE:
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
    if not LEGACY_MUTATE:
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


# --- P3-2a fixture scenarios (opt-in: not in the default 13-scenario list).
# All four draw original synthetic fixtures generated by tools/make_*.py.
# fx_multimaterial: one GR2 mesh with two material bindings / two triangle
# groups (fx_red.tga, fx_cyan.tga) drawn through grpThing in the lit 3D pass.
FX_MULTI = None


def draw_fx_multimaterial():
    if FX_MULTI is None:
        return
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetOmniLight()
    grpThing.Update(FX_MULTI)
    grpThing.Render(FX_MULTI)


def scenario_fx_multimaterial():
    global FX_MULTI
    FX_MULTI = grpThing.Generate("fx_multi.gr2")
    print("testroom: fx_multi thing %r" % (FX_MULTI,))
    if FX_MULTI is None:
        return 0
    return run_panel(draw_fx_multimaterial)


# fx_alpha_test: cutout actor (fx_cutout.gr2 / fx_cutout.msm) whose material
# "BlendCutout" has two maps, so the engine classifies it TYPE_BLEND_PNT and
# the actor opacity pass draws it with ALPHATESTENABLE TRUE, ALPHAREF 0,
# ALPHAFUNC D3DCMP_GREATER (client ActorInstanceRender.cpp BeginOpacityRender).
FX_CUTOUT_VID = 7


def draw_fx_cutout():
    charmod = __import__("chr")
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetOmniLight()
    charmod.Deform()
    charmod.Render()


def scenario_fx_cutout():
    charmod = __import__("chr")
    chrmgr.CreateRace(0)
    chrmgr.SelectRace(0)
    chrmgr.LoadLocalRaceData("pack/testroom/fx_cutout.msm")
    chrmgr.RegisterMotionMode(charmod.MOTION_MODE_GENERAL)
    chrmgr.RegisterMotionData(charmod.MOTION_MODE_GENERAL, charmod.MOTION_WAIT,
                              "pack/testroom/actor_wait.msa", 100)
    charmod.CreateInstance(FX_CUTOUT_VID, {})
    if not charmod.HasInstance(FX_CUTOUT_VID):
        raise RuntimeError("fx_alpha_test: actor was not created")
    charmod.SelectInstance(FX_CUTOUT_VID)
    charmod.SetPixelPosition(0, 0, 0)
    charmod.SetDirection(charmod.DIR_NORTH)
    # CInstanceBase::Create starts actors at alpha 0 and fades them to 1 over
    # 0.5 s (BlendAlphaValue(1.0, 0.5), RENDER_MODE_BLEND); advance the fixed
    # step clock past the fade so the actor is in RENDER_MODE_NORMAL (alpha 1)
    # and the cutout is drawn through the engine's alpha-test opacity pass.
    for _i in range(40):
        app.UpdateGame()
    return run_panel(draw_fx_cutout)


# fx_alpha_blend: 32-bit TGA with alpha 128 drawn by grpImage in the interface
# pass (ALPHABLENDENABLE TRUE, SRCALPHA / INVSRCALPHA) over an opaque bar.
FX_BLEND = None


def draw_fx_alpha_blend():
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(64.0 / 255.0, 128.0 / 255.0, 192.0 / 255.0, 1.0)
    grp.RenderBar(256, 192, 512, 384)
    if FX_BLEND is None:
        return
    grpImage.SetPosition(FX_BLEND, 384, 288)
    grpImage.Render(FX_BLEND)


def scenario_fx_alpha_blend():
    global FX_BLEND
    FX_BLEND = grpImage.Generate("fx_blend.tga")
    print("testroom: fx_blend image %r" % (FX_BLEND,))
    return run_panel(draw_fx_alpha_blend)


# fx_lighting: the same tile.tga quad drawn twice side by side, once lit
# (SetGameRenderState + SetOmniLight per-vertex lighting) and once with
# lighting off (interface render state LIGHTING FALSE after restoring the 3D
# camera).
FX_LIT = None
FX_UNLIT = None


def draw_fx_lighting():
    if FX_LIT is None or FX_UNLIT is None:
        return
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grp.SetOmniLight()
    grpThing.Update(FX_LIT)
    grpThing.Render(FX_LIT)
    grp.SetInterfaceRenderState()
    grp.SetPerspective(45.0, float(1024) / 768.0, 100.0, 5000.0)
    grp.SetEyeCamera(0.0, -500.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    grpThing.Update(FX_UNLIT)
    grpThing.Render(FX_UNLIT)


def scenario_fx_lighting():
    global FX_LIT, FX_UNLIT
    FX_LIT = grpThing.Generate("fx_lit.gr2")
    FX_UNLIT = grpThing.Generate("fx_unlit.gr2")
    print("testroom: fx_lighting things %r %r" % (FX_LIT, FX_UNLIT))
    if FX_LIT is None or FX_UNLIT is None:
        return 0
    return run_panel(draw_fx_lighting)
# fx_terrain (P3-2b): the synthetic outdoor map tile rendered by the client's
# own terrain renderer, driven from a panel callback:
#   app.RenderGame -> CPythonBackground::Render -> CMapOutdoor::Render ->
#   CMapOutdoorRender::RenderTerrain -> __RenderTerrain_RenderHardwareTransformPatch
#   -> __HardwareTransformPatch_RenderPatchSplat (per-patch splat pass).
# The fixture map pack/testroom/fx_terrain (tools/make_terrain_fixture.py)
# selects texture 1 (ground) on the west eight patch columns and texture 2
# (rock) on the rest, both flat-colour generated TGAs, so one frame shows two
# distinct terrain materials.  The camera keeps the world origin inside the
# view frustum because the terrain quadtree nodes carry zero bounding spheres
# (MapOutdoorQuadtree.cpp AllocQuadTreeNode), so every node passes the cull
# check and all patches are drawn (documented client gap, no client edit).
FX_TERRAIN = {"map": "pack/testroom/fx_terrain", "splat": None}


def draw_fx_terrain():
    import background
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(0.10, 0.10, 0.15, 1.0)
    grp.RenderBar(-1, -1, 1026, 770)
    grp.ClearDepthBuffer()
    app.RenderGame()
    splat = background.GetRenderedSplatNum()
    FX_TERRAIN["splat"] = splat
    textures = splat[3].split()
    if splat[0] < 1 or splat[1] < 2:
        raise RuntimeError("fx_terrain: terrain splat pass drew %r" % (splat,))
    if "1" not in textures or "2" not in textures:
        raise RuntimeError("fx_terrain: both materials must render, got %r" % (splat,))


def scenario_fx_terrain():
    import background
    background.Initialize()
    background.LoadMap(FX_TERRAIN["map"], 0.0, 0.0, 0.0)
    app.SetCenterPosition(0.0, 0.0, 0.0)
    app.SetCameraMaxDistance(20000.0)
    app.SetCamera(12000.0, 45.0, 0.0, 0.0)
    for _i in range(3):
        background.Update(0.0, 0.0, 0.0)
    return run_panel(draw_fx_terrain)


# --- P3-2b bundled font: deterministic text rendering without any system
# --- font lookup.  FontLocator (neoeter src/render/font/freetype/
# --- FontLocator.cpp) resolves the face name in this order: the name as a
# --- readable file path, $OPENMT2_FONT, fontconfig(family), fontconfig
# --- sans-serif, the FHS fallback list.  CResourceManager lowercases every
# --- resource name and maps '/' to '\\' (__GetFileCRC), so a pack path cannot
# --- be used as the face name; instead the scenario points $OPENMT2_FONT at
# --- the bundled DejaVu Sans (pack/testroom/fonts/DejaVuSans.ttf, Bitstream
# --- Vera / Arev license, see fonts/DejaVuSans-LICENSE.txt) and passes a
# --- slash-free face name the locator has not cached yet (its cache is per
# --- name; the startup UI font was resolved before this script runs).  The
# --- value is made absolute because the client cwd is the RUN_DIR copy.
FONT_FACE = "OpenMT2BundledDejaVu"
FONT_FILE = "pack/testroom/fonts/DejaVuSans.ttf"


def bundled_font(size=0):
    os.environ["OPENMT2_FONT"] = os.path.abspath(FONT_FILE)
    if size:
        return "%s:%d" % (FONT_FACE, size)
    return FONT_FACE


FX_FONT_SMALL = None
FX_FONT_LARGE = None


def draw_fx_font():
    if FX_FONT_SMALL is None or FX_FONT_LARGE is None:
        return
    grpText.Render(FX_FONT_SMALL)
    grpText.Render(FX_FONT_LARGE)


def scenario_fx_font():
    global FX_FONT_SMALL, FX_FONT_LARGE
    FX_FONT_SMALL = grpText.Generate()
    grpText.SetText(FX_FONT_SMALL, "OpenMT2 font 12")
    grpText.SetFontName(FX_FONT_SMALL, bundled_font())
    grpText.SetFontColor(FX_FONT_SMALL, 1.0, 0.9, 0.3)
    grpText.SetPosition(FX_FONT_SMALL, 200, 480)
    grpText.Update(FX_FONT_SMALL)
    FX_FONT_LARGE = grpText.Generate()
    grpText.SetText(FX_FONT_LARGE, "OpenMT2 font 24")
    grpText.SetFontName(FX_FONT_LARGE, bundled_font(24))
    grpText.SetFontColor(FX_FONT_LARGE, 0.85, 0.95, 1.0)
    grpText.SetPosition(FX_FONT_LARGE, 200, 520)
    grpText.Update(FX_FONT_LARGE)
    print("testroom: fx_font sizes %s %s" % (
        grpText.GetSize(FX_FONT_SMALL), grpText.GetSize(FX_FONT_LARGE)))
    return run_panel(draw_fx_font)



SCENARIOS = {
    "clear": scenario_clear,
    "fx_terrain": scenario_fx_terrain,
    "fx_font": scenario_fx_font,
    "texture": scenario_texture,
    "text": scenario_text,
    "ui_2d": scenario_ui_2d,
    "camera": scenario_camera,
    "ui_3d": scenario_ui_3d,
    "model": scenario_model,
    "animation": scenario_animation,
    "input": scenario_input,
    "fx_multimaterial": scenario_fx_multimaterial,
    "fx_alpha_test": scenario_fx_cutout,
    "fx_alpha_blend": scenario_fx_alpha_blend,
    "fx_lighting": scenario_fx_lighting,
}


# ===========================================================================
# E07 3C scene (interactive / replay) - Stage A part 2.
#
# ONE scene, two entry modes selected by OPENMT2_TESTROOM_MODE:
#   interactive  real window, real input through the window callbacks, real
#                elapsed time clamped per tick, 2D HUD legend, Esc quits.
#   replay       the same scene, the same window callbacks and the same
#                simulation, driven by a committed sequence JSON read from
#                RUN_DIR/pack/testroom/sequences/<OPENMT2_TESTROOM_SEQUENCE>:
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
import sys
import time
import traceback

try:
    import hashlib
except ImportError:
    hashlib = None

TESTROOM_SCREEN_W = 1024
TESTROOM_SCREEN_H = 768
TESTROOM_TICK_DT = 1.0 / 30.0
TESTROOM_ANIM_WRAP = 600.0
TESTROOM_BG = (0.10, 0.12, 0.16)
TESTROOM_RUN_DIR = os.environ.get("OPENMT2_TESTROOM_RUN_DIR", "")


def testroom_env(name, default=None):
    """Read OPENMT2_TESTROOM_<name>.

    The historical OPENMT2_E07_<name> control name is accepted as a deprecated
    alias with a one-line stderr warning; the new name wins when both are set.
    """
    value = os.environ.get("OPENMT2_TESTROOM_" + name)
    if value is not None:
        return value
    legacy = os.environ.get("OPENMT2_E07_" + name)
    if legacy is not None:
        try:
            sys.stderr.write("testroom: OPENMT2_E07_%s is a deprecated alias"
                             " of OPENMT2_TESTROOM_%s" % (name, name) + chr(10))
        except Exception:
            pass
    return legacy if legacy is not None else default


def testroom_flag(name):
    """Boolean scene control (same truth table as env_flag) with the same
    deprecated OPENMT2_E07_<name> alias handling as testroom_env."""
    raw = testroom_env(name)
    if raw is None:
        return False
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


TESTROOM_SEQUENCE = testroom_env("SEQUENCE", "")
# 3C replay/trace schemas: new files use these names, the historical
# e07-3c-* strings stay readable when loading archived replay data/traces.
TESTROOM_SEQUENCE_SCHEMA = "testroom-3c-replay-1"
LEGACY_SEQUENCE_SCHEMA = "e07-3c-replay-1"
# Stage B: deterministic state trace of an automated run, written next to the
# captures (D6): $RUN_DIR/state/<scenario>.json.  Schema version is part of the
# contract the driver validates.
TESTROOM_TRACE_SCHEMA = "testroom-3c-trace-1"
LEGACY_TRACE_SCHEMA = "e07-3c-trace-1"
TESTROOM_STATE_DIR = "state"
# Negative controls (selftest only; the driver never sets them for a real
# run):
#   OPENMT2_TESTROOM_BREAK=1     drop the first dispatched movement key_down
#   OPENMT2_TESTROOM_MUTATE=draw do not draw the actor (state stays valid)
#   OPENMT2_TESTROOM_MUTATE=pose freeze the sampled animation local time at 0
TESTROOM_BREAK = testroom_flag("BREAK")
_TESTROOM_MUTATE_RAW = testroom_env("MUTATE")
TESTROOM_MUTATE = "" if _TESTROOM_MUTATE_RAW is None else str(_TESTROOM_MUTATE_RAW).strip().lower()
# interactive smoke knobs: OPENMT2_TESTROOM_TICKS > 0 bounds the manual loop and
# OPENMT2_TESTROOM_SHOT arms one capture on its last tick (both off by default,
# so a manual run is unbounded and captures nothing)
TESTROOM_TICKS = int(testroom_env("TICKS", "0") or "0")
TESTROOM_SHOT = testroom_env("SHOT", "")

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
BG_COLOR = TESTROOM_BG


def testroom_props():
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


TESTROOM_PROPS = testroom_props()
# collision boxes: the two solid obstacles only (the arena boundary is
# ARENA_LIMIT and the walls render exactly on its outer edge)
TESTROOM_SOLIDS = [(p[0], p[2], p[3], p[4], p[5]) for p in TESTROOM_PROPS if p[1] == "solid"]

# --- actor -----------------------------------------------------------------
ACTOR_MODEL = "actor.gr2"
ACTOR_MOTION = ((0, "actor_idle.gr2"), (1, "actor_move.gr2"))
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


def testroom_angle_delta(delta):
    """Wrap an angle difference into (-180, 180] (shortest turn)."""
    while delta > 180.0:
        delta -= 360.0
    while delta <= -180.0:
        delta += 360.0
    return delta


def testroom_wrap_angle(angle):
    while angle > 360.0:
        angle -= 360.0
    while angle <= -360.0:
        angle += 360.0
    return angle


def testroom_advance_clip_time(anim_time, dt):
    """Advance the local clip clock one tick, wrapping at TESTROOM_ANIM_WRAP.

    Returns (anim_time, wrapped): the clock is kept in [0, TESTROOM_ANIM_WRAP) and
    the flag says that this tick's local time is smaller than the previous
    tick's, so no clip switch may be made on it (E07-R2-07).
    """
    anim_time += dt
    wrapped = False
    if anim_time >= TESTROOM_ANIM_WRAP:
        anim_time -= TESTROOM_ANIM_WRAP
        wrapped = True
    return anim_time, wrapped


def testroom_clip_switch(wrapped, want_key, motion_key):
    """Key to bind on this tick, or None to keep the clip that is playing.

    D1: a clip switch happens only at a strictly increasing local time (a
    switch at a non-increasing local time blends the incoming clip with the
    rest pose).  On the tick where the clock wraps the clip that is playing is
    kept and the decision is re-armed on the next tick, whose local time is
    strictly greater again.  Only that post-wrap tick can differ from
    clip_follows_motion, and no automated replay reaches 600 s.
    """
    if wrapped:
        return None
    if want_key != motion_key:
        return want_key
    return None


def testroom_note(contacts, entry):
    if entry not in contacts:
        contacts.append(entry)


def testroom_move_actor(x, y, dx, dy):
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
            for pid, bx0, by0, bx1, by1 in TESTROOM_SOLIDS:
                if y + h > by0 and y - h < by1 and nx + h > bx0 and nx - h < bx1:
                    if sx > 0.0:
                        nx = min(nx, bx0 - h)
                        testroom_note(contacts, pid + ".-x")
                    else:
                        nx = max(nx, bx1 + h)
                        testroom_note(contacts, pid + ".+x")
            clamped = nx
            if clamped < x0 + h:
                clamped = x0 + h
                testroom_note(contacts, "arena.-x")
            elif clamped > x1 - h:
                clamped = x1 - h
                testroom_note(contacts, "arena.+x")
            applied_x += clamped - x
            x = clamped
        if sy != 0.0:
            ny = y + sy
            for pid, bx0, by0, bx1, by1 in TESTROOM_SOLIDS:
                if x + h > bx0 and x - h < bx1 and ny + h > by0 and ny - h < by1:
                    if sy > 0.0:
                        ny = min(ny, by0 - h)
                        testroom_note(contacts, pid + ".-y")
                    else:
                        ny = max(ny, by1 + h)
                        testroom_note(contacts, pid + ".+y")
            clamped = ny
            if clamped < y0 + h:
                clamped = y0 + h
                testroom_note(contacts, "arena.-y")
            elif clamped > y1 - h:
                clamped = y1 - h
                testroom_note(contacts, "arena.+y")
            applied_y += clamped - y
            y = clamped
    return x, y, applied_x, applied_y, contacts


def testroom_camera_expected(tgt, distance, pitch, rotation):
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


def testroom_check_camera(tick, submitted, cam, eye, tgt):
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
    want = testroom_camera_expected(tgt, distance, pitch, rotation)
    for axis, name in ((0, "x"), (1, "y"), (2, "z")):
        if abs(eye[axis] - want[axis]) > CAM_TOLERANCE:
            problems.append("eye.%s %.3f != expected %.3f" % (name, eye[axis], want[axis]))
    if abs(cam[0] - distance) > CAM_TOLERANCE:
        problems.append("app.GetCamera distance %.3f != %.3f" % (cam[0], distance))
    if abs(cam[1] - pitch) > CAM_TOLERANCE:
        problems.append("app.GetCamera pitch %.3f != %.3f" % (cam[1], pitch))
    if abs(cam[3] - CAM_LOOK_HEIGHT) > CAM_TOLERANCE:
        problems.append("app.GetCamera height %.3f != %.3f" % (cam[3], CAM_LOOK_HEIGHT))
    if abs(testroom_angle_delta(cam[2] - rotation)) > CAM_TOLERANCE:
        problems.append("app.GetCamera rotation %.3f != %.3f" % (cam[2], rotation))
    if problems:
        raise RuntimeError("3C camera check failed at tick %d: %s"
                           % (tick, "; ".join(problems)))


# --- Stage B: deterministic observation helpers ----------------------------

def testroom_r6(value):
    """Round a measured value to 6 decimals for the deterministic trace."""
    return round(float(value), 6)


def testroom_read_transform(thing):
    """Observed actor transform from the engine world matrix.

    Uses the testroom-only grpThing.GetPosition/GetRotation getters, which
    read CGraphicObjectInstance's world matrix (what the deformed model is
    rendered with), never the values the scene submitted.  When the getters
    are not present the observation is reported as unsupported, distinct from
    a measured value.
    """
    get_position = getattr(grpThing, "GetPosition", None)
    get_rotation = getattr(grpThing, "GetRotation", None)
    if get_position is None or get_rotation is None:
        return {"supported": False, "x": None, "y": None, "z": None, "yaw": None}
    pos = get_position(thing)
    return {"supported": True, "x": testroom_r6(pos[0]), "y": testroom_r6(pos[1]),
            "z": testroom_r6(pos[2]), "yaw": testroom_r6(get_rotation(thing))}


TESTROOM_DISPATCH = [0]
TESTROOM_BREAK_STATE = {"done": False}
TESTROOM_MOVE_KEYS = (DIK_W, DIK_A, DIK_S, DIK_D)
TESTROOM_COMMANDS = ("key_down", "key_up", "mouse_move", "mouse_left_down",
                "mouse_left_up", "focus_lost")
TESTROOM_SEQUENCE_META = {}


def testroom_int_arg(command, index, low, high):
    value = command[index]
    if isinstance(value, bool) or not isinstance(value, int):
        raise RuntimeError("3C: replay command %r argument %d is not an int"
                           % (command, index))
    if value < low or value > high:
        raise RuntimeError("3C: replay command %r argument %d = %r out of range %d..%d"
                           % (command, index, value, low, high))
    return int(value)


def testroom_check_command(command):
    """Validate one replay command, return its normalised form."""
    if not isinstance(command, list) or not command:
        raise RuntimeError("3C: malformed replay command %r" % (command,))
    name = command[0]
    if not isinstance(name, basestring) or str(name) not in TESTROOM_COMMANDS:
        raise RuntimeError("3C: unknown replay command %r" % (name,))
    name = str(name)
    if name in ("key_down", "key_up"):
        if len(command) != 2:
            raise RuntimeError("3C: %s expects 1 argument: %r" % (name, command))
        return [name, testroom_int_arg(command, 1, 0, 255)]
    if name in ("mouse_move", "mouse_left_down", "mouse_left_up"):
        if len(command) != 3:
            raise RuntimeError("3C: %s expects 2 arguments: %r" % (name, command))
        return [name, testroom_int_arg(command, 1, 0, TESTROOM_SCREEN_W - 1),
                testroom_int_arg(command, 2, 0, TESTROOM_SCREEN_H - 1)]
    if len(command) != 1:
        raise RuntimeError("3C: focus_lost takes no arguments: %r" % (command,))
    return [name]


def testroom_check_order(ticks):
    """Fail closed on a repeated edge or an ambiguous same-tick order.

    Walks the whole sequence with the held-key set and the drag flag: a
    key_down for a key that is already held, a key_up for a key that is not
    held, two edges for the same key in one tick, a second button down while
    dragging and a button up that was never pressed are all refused before the
    client starts.  focus_lost clears the held set and the drag, so a later
    key_up for a key it released is refused too.
    """
    held = {}
    drag = False
    for index in range(len(ticks)):
        seen = {}
        for command in ticks[index].get("commands", []):
            name = command[0]
            if name in ("key_down", "key_up"):
                key = command[1]
                if key in seen:
                    raise RuntimeError("3C: sequence tick %d has two edges for key %d"
                                       % (index, key))
                seen[key] = True
                if name == "key_down":
                    if key in held:
                        raise RuntimeError("3C: sequence tick %d repeats key_down %d"
                                           % (index, key))
                    held[key] = True
                else:
                    if key not in held:
                        raise RuntimeError("3C: sequence tick %d key_up %d without key_down"
                                           % (index, key))
                    held.pop(key)
            elif name == "mouse_left_down":
                if drag:
                    raise RuntimeError("3C: sequence tick %d mouse_left_down while dragging"
                                       % index)
                drag = True
            elif name == "mouse_left_up":
                if not drag:
                    raise RuntimeError("3C: sequence tick %d mouse_left_up without button down"
                                       % index)
                drag = False
            elif name == "focus_lost":
                held = {}
                drag = False


def testroom_dispatch(commands):
    """Dispatch one replay tick: wndMgr.Run* only, the platform input path.

    Returns (dispatched, dropped): the commands actually handed to the window
    manager and the ones the OPENMT2_TESTROOM_BREAK negative control removed.
    """
    dispatched = []
    dropped = []
    for command in commands:
        if (TESTROOM_BREAK and not TESTROOM_BREAK_STATE["done"]
                and command[0] == "key_down" and command[1] in TESTROOM_MOVE_KEYS):
            # negative control: drop one movement event before dispatch.  The
            # trace records the dropped command, the observed edge count differs
            # from the dispatched one and the state assertions fail.
            TESTROOM_BREAK_STATE["done"] = True
            dropped.append(command)
            continue
        name = command[0]
        if name == "key_down":
            wndMgr.RunKeyDown(command[1])
        elif name == "key_up":
            wndMgr.RunKeyUp(command[1])
        elif name == "mouse_move":
            wndMgr.RunMouseMove(command[1], command[2])
        elif name == "mouse_left_down":
            wndMgr.RunMouseLeftButtonDown(command[1], command[2])
        elif name == "mouse_left_up":
            wndMgr.RunMouseLeftButtonUp(command[1], command[2])
        elif name == "focus_lost":
            wndMgr.RunFocusLost()
        else:
            raise RuntimeError("3C: unknown replay command %r" % (name,))
        TESTROOM_DISPATCH[0] += 1
        dispatched.append(command)
    return dispatched, dropped


def testroom_read_sequence(name):
    """Read the committed sequence from RUN_DIR/pack/testroom/sequences.

    No __file__ inference and no writable fallback: the path is the read-only
    pack mounted under the run dir handed over by the driver, and a missing,
    malformed or unsupported sequence fails closed.  The whole command list is
    validated here, before the window exists: unknown/malformed commands, out
    of range keys and an ambiguous same-tick order are refused up front.
    """
    if not name:
        raise RuntimeError("3C: replay mode needs OPENMT2_TESTROOM_SEQUENCE")
    if not TESTROOM_RUN_DIR:
        raise RuntimeError("3C: replay mode needs OPENMT2_TESTROOM_RUN_DIR")
    if "/" in name or ".." in name or not name.endswith(".json"):
        raise RuntimeError("3C: bad sequence name %r" % (name,))
    path = os.path.join(TESTROOM_RUN_DIR, "pack", "testroom", "sequences", name)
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
    if not isinstance(parsed, dict) or parsed.get("schema") not in (
            TESTROOM_SEQUENCE_SCHEMA, LEGACY_SEQUENCE_SCHEMA):
        raise RuntimeError("3C: sequence schema %r is not %r or legacy %r"
                           % (parsed.get("schema") if isinstance(parsed, dict) else None,
                              TESTROOM_SEQUENCE_SCHEMA, LEGACY_SEQUENCE_SCHEMA))
    scenario = parsed.get("sequence")
    if (not isinstance(scenario, basestring) or scenario != name[:-len(".json")]
            or "/" in scenario or ".." in scenario):
        raise RuntimeError("3C: sequence id %r does not match the file %r"
                           % (scenario, name))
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
        normalized = []
        for command in commands:
            normalized.append(testroom_check_command(command))
        entry["commands"] = normalized
    testroom_check_order(ticks)
    dt = float(parsed.get("dt", TESTROOM_TICK_DT))
    if abs(dt - TESTROOM_TICK_DT) > 0.000001:
        raise RuntimeError("3C: sequence dt %r is not the 1/30 s tick" % (dt,))
    captures = parsed.get("captures", [])
    if not isinstance(captures, list):
        raise RuntimeError("3C: sequence captures is not a list")
    seen_names = {}
    last_tick = -1
    for entry in captures:
        if not isinstance(entry, dict):
            raise RuntimeError("3C: malformed capture entry %r" % (entry,))
        tick = entry.get("tick")
        shot = entry.get("name")
        cap_id = entry.get("id")
        if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
            raise RuntimeError("3C: capture tick %r is not a tick index" % (tick,))
        if tick > len(ticks):
            raise RuntimeError("3C: capture tick %d is past the terminal tick %d"
                               % (tick, len(ticks)))
        if tick < last_tick:
            raise RuntimeError("3C: capture ticks are not in order (tick %d)" % tick)
        last_tick = tick
        # json gives unicode strings on Python 2.7: basestring, not str
        if (not isinstance(shot, basestring) or "/" in shot or ".." in shot
                or not shot.endswith(".tga")):
            raise RuntimeError("3C: capture name %r must be a relative .tga basename"
                               % (shot,))
        if shot in seen_names:
            raise RuntimeError("3C: capture name %r is used twice" % (shot,))
        if not isinstance(cap_id, basestring) or not cap_id:
            raise RuntimeError("3C: capture %r has no id" % (shot,))
        seen_names[shot] = True
        entry["name"] = str(shot)
        entry["id"] = str(cap_id)
    TESTROOM_SEQUENCE_META["id"] = "pack/testroom/sequences/" + name
    TESTROOM_SEQUENCE_META["sha256"] = digest
    TESTROOM_SEQUENCE_META["bytes"] = len(data)
    print("3C sequence name=%s schema=%s path=%s realpath=%s bytes=%d sha256=%s "
          "ticks=%d captures=%d dt=%.6f"
          % (name, parsed.get("schema"), path, os.path.realpath(path), len(data),
             digest, len(ticks), len(captures), dt))
    return parsed


TESTROOM_HUD = {}


def testroom_hud_init():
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
    TESTROOM_HUD["legend"] = legend
    TESTROOM_HUD["state"] = state
    TESTROOM_HUD["text"] = ""


def testroom_hud_update(window, tick):
    text = ("pos=(%.0f,%.0f) yaw=%.0f clip=%s t=%.2f cam=(%.0f,%.0f,%.0f) drag=%d held=%d tick=%d"
            % (window.x, window.y, window.yaw,
               "move" if window.motion_key == ACTOR_MOVE_KEY else "idle",
               window.anim_time, window.cam_distance, window.cam_pitch,
               window.cam_rotation, 1 if window.drag else 0, len(window.held), tick))
    if text != TESTROOM_HUD.get("text"):
        grpText.SetText(TESTROOM_HUD["state"], text)
        grpText.Update(TESTROOM_HUD["state"])
        TESTROOM_HUD["text"] = text
    grpText.Render(TESTROOM_HUD["legend"])
    grpText.Render(TESTROOM_HUD["state"])


def testroom_render(window, tick):
    """Draw one frame: opaque background, 3D pass, interface HUD (manual)."""
    eye = grp.GetCameraPosition()
    target = grp.GetTargetPosition()
    cam = app.GetCamera()
    testroom_check_camera(tick, window.expected_now, cam, eye, target)
    # 1. opaque background, drawn by the scene (E06 FrameClear is untouched)
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(BG_COLOR[0], BG_COLOR[1], BG_COLOR[2], 1.0)
    grp.RenderBar(-1, -1, TESTROOM_SCREEN_W + 2, TESTROOM_SCREEN_H + 2)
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
    grp.SetPerspective(45.0, float(TESTROOM_SCREEN_W) / float(TESTROOM_SCREEN_H), 100.0, 6000.0)
    grp.PushState()
    grp.PopState()
    for prop in TESTROOM_PROPS:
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
    # negative control OPENMT2_TESTROOM_MUTATE=draw: the actor is not drawn; the
    # state and the trace stay valid, the rendered frame is missing the actor
    if TESTROOM_MUTATE != "draw":
        grpThing.Render(window.thing)
    grp.PopState()
    grp.SetInterfaceRenderState()
    if window.mode == "interactive":
        testroom_hud_update(window, tick)
    return eye, target, cam


class E07Window(object):
    """The 3C window: the only input seam, and the scene tick."""

    def __init__(self, thing, mode, sequence):
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "E07Scene3C")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, TESTROOM_SCREEN_W, TESTROOM_SCREEN_H)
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
                self.captures_by_tick.setdefault(entry["tick"], []).append(entry)
        # --- Stage B observation: the deterministic trace (D6) ---
        self.obs_edges = []          # edges seen since the last tick snapshot
        self.trace_ticks = []
        self.capture_log = []
        self.dispatched_tick = []
        self.dropped_tick = []
        self.dispatched_total = 0
        self.dropped_total = 0
        self.scenario = sequence.get("sequence") if sequence else ""
        self.sequence_meta = dict(TESTROOM_SEQUENCE_META)
        self.framebuffer = (TESTROOM_SCREEN_W, TESTROOM_SCREEN_H)
        self.exit_error = None
        self.finalized = False
        # pointer of record: in replay only a sequence mouse command moves the
        # pointer (the host SDL pointer is written into the window manager
        # every frame, so the scripted position is sampled right after the
        # dispatch that set it; interactive mode polls every tick as before)
        self.pointer = (0, 0)

    # --- window callbacks: the ONLY route into the input state -------------
    def OnKeyDown(self, key):
        self.held[int(key)] = True
        self.key_events += 1
        self.obs_edges.append(["key_down", int(key)])
        if int(key) == DIK_ESCAPE:
            self.quit = True
        return True

    def OnKeyUp(self, key):
        self.held.pop(int(key), None)
        self.obs_edges.append(["key_up", int(key)])
        return True

    def OnMouseLeftButtonDown(self):
        # drag is captured here and anchored at the pointer position of this
        # moment, so pointer motion before the button down cannot orbit
        mx, my = wndMgr.GetMousePosition()
        self.drag = True
        self.drag_x = mx
        self.drag_y = my
        self.drag_events += 1
        self.obs_edges.append(["mouse_left_down", 0])
        return True

    def OnMouseLeftButtonUp(self):
        self.drag = False
        self.obs_edges.append(["mouse_left_up", 0])
        return True

    def OnFocusLost(self):
        # focus loss clears the held keys and releases the drag
        self.held.clear()
        self.drag = False
        self.focus_lost += 1
        self.obs_edges.append(["focus_lost", 0])
        return True

    # --- simulation --------------------------------------------------------
    def step_dt(self):
        if self.mode == "replay":
            return TESTROOM_TICK_DT
        now = time.time()
        if self.last_time is None:
            dt = TESTROOM_TICK_DT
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
            delta = testroom_angle_delta(want_yaw - self.yaw)
            step = TURN_RATE * dt
            if delta > step:
                delta = step
            elif delta < -step:
                delta = -step
            self.yaw = testroom_wrap_angle(self.yaw + delta)
        attempted = (dx, dy)
        new_x, new_y, applied_x, applied_y, contacts = testroom_move_actor(
            self.x, self.y, dx, dy)
        self.x = new_x
        self.y = new_y
        self.contacts = contacts
        self.applied_speed = math.hypot(applied_x, applied_y) / dt if dt > 0.0 else 0.0
        # animation: fixed tick, clip switch only at a strictly increasing
        # local time, zero blend.  The 600 s clock wrap keeps the clip that is
        # playing for that tick and re-arms the switch on the next one, whose
        # local time is strictly greater again (E07-R2-07).
        self.anim_time, wrapped = testroom_advance_clip_time(self.anim_time, dt)
        want_key = ACTOR_MOVE_KEY if self.moving else ACTOR_IDLE_KEY
        switch_to = testroom_clip_switch(wrapped, want_key, self.motion_key)
        if switch_to is not None:
            # negative control OPENMT2_TESTROOM_MUTATE=pose: never bind a motion so
            # the rendered pose stays at rest while the state stays valid
            if TESTROOM_MUTATE != "pose":
                grpThing.SetMotion(self.thing, switch_to, 0.0, 0, 1.0)
            self.motion_key = switch_to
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
        if self.mode == "replay":
            mx, my = self.pointer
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
        self.cam_rotation = testroom_wrap_angle(self.cam_rotation)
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

    def record_tick(self, tick, dt, attempt, applied, eye, target, cam):
        """One deterministic tick record of the D6 trace (rounded, no clock)."""
        observed = self.obs_edges
        self.obs_edges = []
        if self.mode == "replay":
            mx, my = self.pointer
        else:
            mx, my = wndMgr.GetMousePosition()
        # the engine advances its clip clock by its own frame step (16-17 ms at
        # 60 Hz); the observed local time is recorded at 10 ms resolution so
        # the deterministic trace does not carry the frame-time jitter
        sampled = grpThing.GetLocalTime(self.thing)
        sampled_offset = sampled - self.anim_time
        rec = {
            "index": tick,
            "dispatched": [list(c) for c in self.dispatched_tick],
            "dropped": [list(c) for c in self.dropped_tick],
            "observed": [list(e) for e in observed],
            "pointer": [int(mx), int(my)],
            "held": sorted(int(k) for k in self.held.keys()),
            "drag": 1 if self.drag else 0,
            "actor": {"x": testroom_r6(self.x), "y": testroom_r6(self.y), "z": 0.0,
                      "yaw": testroom_r6(self.yaw), "speed": testroom_r6(self.applied_speed)},
            "transform": testroom_read_transform(self.thing),
            "motion": {"attempted": [testroom_r6(attempt[0]), testroom_r6(attempt[1])],
                       "applied": [testroom_r6(applied[0]), testroom_r6(applied[1])]},
            "collision": {"contacts": list(self.contacts)},
            "clip": {"key": -1 if self.motion_key is None else int(self.motion_key),
                     "requested_time": testroom_r6(self.anim_time),
                     "observed_time": round(float(sampled), 2),
                     "observed_offset": round(float(sampled_offset), 2)},
            "camera": {
                "requested": {"target": [testroom_r6(self.submitted[0]), testroom_r6(self.submitted[1])],
                              "distance": testroom_r6(self.submitted[2]),
                              "pitch": testroom_r6(self.submitted[3]),
                              "rotation": testroom_r6(self.submitted[4])},
                "lagged_target": [testroom_r6(self.expected_now[0]), testroom_r6(self.expected_now[1])],
                "observed": {"eye": [testroom_r6(eye[0]), testroom_r6(eye[1]), testroom_r6(eye[2])],
                             "target": [testroom_r6(target[0]), testroom_r6(target[1]),
                                        testroom_r6(target[2])],
                             "distance": testroom_r6(cam[0]), "pitch": testroom_r6(cam[1]),
                             "rotation": testroom_r6(cam[2]), "height": testroom_r6(cam[3])},
            },
            "captures": [],
        }
        self.trace_ticks.append(rec)
        return rec

    def finish_replay(self):
        """Evaluate the run assertions and write the trace from OnRender.

        Called on the exit frame so a failed assertion is reported as a script
        callback failure (client exit code 3) and the trace is already on disk
        when the exception leaves the scene.
        """
        if self.mode != "replay" or self.finalized:
            return
        self.finalized = True
        failed = testroom_finalize(self, self.sequence, None)
        if failed:
            raise RuntimeError("3C: scenario assertions failed: %s" % ", ".join(failed))

    def OnRender(self):
        self.renders += 1
        if self.exit_requested:
            self.finish_replay()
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
                self.finish_replay()
                app.Exit()
                return
            self.dispatched_tick = []
            self.dropped_tick = []
            if tick < self.seq_count:
                dispatched, dropped = testroom_dispatch(
                    self.sequence["ticks"][tick].get("commands", []))
                self.dispatched_tick = dispatched
                self.dropped_tick = dropped
                self.dispatched_total += len(dispatched)
                self.dropped_total += len(dropped)
                for command in dispatched:
                    if command[0] in ("mouse_move", "mouse_left_down", "mouse_left_up"):
                        mx, my = wndMgr.GetMousePosition()
                        self.pointer = (int(mx), int(my))
        elif TESTROOM_TICKS > 0 and tick >= TESTROOM_TICKS:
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
        eye, target, cam = testroom_render(self, tick)
        self.updates += 1
        self.log_tick(tick, dt, attempted, applied, eye, target, cam)
        rec = None
        if self.mode == "replay":
            rec = self.record_tick(tick, dt, attempted, applied, eye, target, cam)
            for entry in self.captures_by_tick.get(tick, ()):
                # json gives unicode strings; the capture API takes a str
                app.Screenshot(str(entry["name"]))
                self.captures += 1
                rec["captures"].append({"id": str(entry["id"]), "name": str(entry["name"])})
                self.capture_log.append({"tick": tick, "id": str(entry["id"]),
                                         "name": str(entry["name"])})
        elif TESTROOM_SHOT and TESTROOM_TICKS > 0 and tick == TESTROOM_TICKS - 1:
            # interactive smoke capture: manual path only, HUD included
            app.Screenshot(str(TESTROOM_SHOT))
            self.captures += 1


# --- Stage B: named assertions and the deterministic trace ----------------

TESTROOM_TOL_POS = 0.01           # units, float32 world matrix vs submitted
TESTROOM_TOL_YAW = 0.05           # degrees, matrix-derived yaw vs submitted
TESTROOM_TOL_CAM = CAM_TOLERANCE  # units
TESTROOM_TOL_TIME = 0.002         # seconds, GetLocalTime offset
TESTROOM_ENGINE_TIME_OFFSET = 1.0 / 60.0


def testroom_edge_list(commands):
    """Dispatcher side of the observation: the edges a tick must deliver."""
    edges = []
    for command in commands:
        name = command[0]
        if name == "key_down":
            edges.append(["key_down", int(command[1])])
        elif name == "key_up":
            edges.append(["key_up", int(command[1])])
        elif name == "mouse_left_down":
            edges.append(["mouse_left_down", 0])
        elif name == "mouse_left_up":
            edges.append(["mouse_left_up", 0])
        elif name == "focus_lost":
            edges.append(["focus_lost", 0])
    return edges


def testroom_finalize(window, sequence, error):
    """Evaluate the run invariants and write $RUN_DIR/state/<scenario>.json.

    Every expected value below is a rule of the documented contract (pinned
    framebuffer, the camera submission tuple and its one-frame target lag, the
    collision footprint and arena, the animation clock, the capture schedule),
    never a copy of what the scene just computed.  The driver validates the
    same trace independently against its own kinematic model.
    """
    ticks = window.trace_ticks
    assertions = []

    def add(name, expected, actual, tolerance, passed):
        assertions.append({"name": name, "expected": expected, "actual": actual,
                           "tolerance": tolerance, "pass": bool(passed)})

    add("framebuffer_dims", [TESTROOM_SCREEN_W, TESTROOM_SCREEN_H],
        [int(window.framebuffer[0]), int(window.framebuffer[1])], 0,
        list(window.framebuffer) == [TESTROOM_SCREEN_W, TESTROOM_SCREEN_H])

    # camera: the visible target lags the actor by one frame (D5), the eye and
    # the distance/pitch/rotation/height are the tuple submitted this tick
    lag_bad = []
    cam_bad = []
    for index in range(len(ticks)):
        rec = ticks[index]
        if index == 0:
            want_lag = (0.0, 0.0)
        else:
            prev = ticks[index - 1]["actor"]
            want_lag = (prev["x"], prev["y"])
        lag = rec["camera"]["lagged_target"]
        if (abs(lag[0] - want_lag[0]) > TESTROOM_TOL_POS
                or abs(lag[1] - want_lag[1]) > TESTROOM_TOL_POS):
            lag_bad.append(rec["index"])
        obs = rec["camera"]["observed"]
        sub = rec["camera"]["requested"]
        want_tgt = (lag[0], lag[1], CAM_LOOK_HEIGHT)
        want_eye = testroom_camera_expected(want_tgt, sub["distance"], sub["pitch"],
                                       sub["rotation"])
        problems = []
        for axis, label in ((0, "x"), (1, "y"), (2, "z")):
            if abs(obs["target"][axis] - want_tgt[axis]) > TESTROOM_TOL_CAM:
                problems.append("target." + label)
            if abs(obs["eye"][axis] - want_eye[axis]) > TESTROOM_TOL_CAM:
                problems.append("eye." + label)
        if abs(obs["distance"] - sub["distance"]) > TESTROOM_TOL_CAM:
            problems.append("distance")
        if abs(obs["pitch"] - sub["pitch"]) > TESTROOM_TOL_CAM:
            problems.append("pitch")
        if abs(testroom_angle_delta(obs["rotation"] - sub["rotation"])) > TESTROOM_TOL_CAM:
            problems.append("rotation")
        if abs(obs["height"] - CAM_LOOK_HEIGHT) > TESTROOM_TOL_CAM:
            problems.append("height")
        if problems:
            cam_bad.append({"tick": rec["index"], "problems": problems})
    add("camera_lag_target",
        {"target": "actor position of the previous tick (one frame lag)"},
        {"bad_ticks": lag_bad}, TESTROOM_TOL_POS, not lag_bad)
    add("camera_readback",
        {"eye": "from the lagged target and the submitted distance/pitch/rotation",
         "height": CAM_LOOK_HEIGHT},
        {"checked": len(ticks), "mismatched": cam_bad}, TESTROOM_TOL_CAM, not cam_bad)

    # actor transform: the engine world matrix must hold what the scene submitted
    tr_bad = []
    supported = 0
    for rec in ticks:
        tr = rec["transform"]
        if not tr.get("supported"):
            continue
        supported += 1
        act = rec["actor"]
        problems = []
        for axis in ("x", "y", "z"):
            if abs(tr[axis] - act[axis]) > TESTROOM_TOL_POS:
                problems.append(axis)
        if abs(testroom_angle_delta(tr["yaw"] - act["yaw"])) > TESTROOM_TOL_YAW:
            problems.append("yaw")
        if problems:
            tr_bad.append({"tick": rec["index"], "problems": problems})
    add("actor_transform_getter",
        {"supported_ticks": len(ticks), "position": "submitted x/y/z",
         "yaw": "submitted yaw"},
        {"supported_ticks": supported, "mismatched": tr_bad},
        {"position": TESTROOM_TOL_POS, "yaw": TESTROOM_TOL_YAW},
        supported == len(ticks) and not tr_bad)

    # input seam: every dispatched edge must be observed exactly once, in order
    edge_bad = []
    for rec in ticks:
        want = testroom_edge_list(rec["dispatched"])
        if rec["observed"] != want:
            edge_bad.append({"tick": rec["index"], "dispatched": want,
                             "observed": rec["observed"]})
    add("dispatch_observed_edges",
        {"edges": "each dispatched edge observed once, in order", "dropped": 0},
        {"mismatched": edge_bad, "dropped": window.dropped_total},
        0, not edge_bad and window.dropped_total == 0)

    # animation clock: requested = (tick+1)*dt, strictly increasing, observed
    # local time = requested + one engine step (16-17 ms at 60 Hz, recorded at
    # 10 ms resolution in the trace); the observed step must be one frame
    time_bad = []
    offset_bad = []
    offsets = {}
    prev_time = -1.0
    for rec in ticks:
        want_time = (rec["index"] + 1) * TESTROOM_TICK_DT
        if (abs(rec["clip"]["requested_time"] - want_time) > 1e-5
                or rec["clip"]["requested_time"] <= prev_time):
            time_bad.append(rec["index"])
        prev_time = rec["clip"]["requested_time"]
        offset = rec["clip"]["observed_offset"]
        offsets[testroom_r6(offset)] = offsets.get(testroom_r6(offset), 0) + 1
        if offset < TESTROOM_ENGINE_TIME_OFFSET - 0.006 or offset > TESTROOM_ENGINE_TIME_OFFSET + 0.025:
            offset_bad.append({"tick": rec["index"], "offset": offset})
    add("local_time_progression",
        "requested_time == (tick+1)/30, strictly increasing across clip switches",
        {"bad_ticks": time_bad}, 1e-5, not time_bad)
    add("local_time_offset",
        {"engine_step": round(TESTROOM_ENGINE_TIME_OFFSET, 2),
         "rule": "observed - requested is one engine frame (10 ms resolution)"},
        {"offsets": offsets, "bad_ticks": offset_bad}, 0.02, not offset_bad)

    # movement: no attempt without a movement key held, clip follows the key set
    move_keys = TESTROOM_MOVE_KEYS
    idle_bad = []
    clip_bad = []
    for rec in ticks:
        moving = False
        for key in move_keys:
            if key in rec["held"]:
                moving = True
        if not moving:
            if (rec["motion"]["attempted"] != [0.0, 0.0]
                    or rec["motion"]["applied"] != [0.0, 0.0]
                    or rec["actor"]["speed"] != 0.0):
                idle_bad.append(rec["index"])
        want_clip = ACTOR_MOVE_KEY if moving else ACTOR_IDLE_KEY
        if rec["clip"]["key"] != want_clip:
            clip_bad.append(rec["index"])
    add("zero_motion_when_idle",
        {"attempted": [0.0, 0.0], "applied": [0.0, 0.0], "speed": 0.0},
        {"bad_ticks": idle_bad}, 0, not idle_bad)
    add("clip_follows_motion", {"clip": "move key iff a movement key is held"},
        {"bad_ticks": clip_bad}, 0, not clip_bad)

    # collision: the footprint never enters a solid box or leaves the arena
    pen_bad = []
    contact_bad = []
    h = ACTOR_HALF
    ax0, ay0, ax1, ay1 = ARENA_LIMIT
    for rec in ticks:
        x = rec["actor"]["x"]
        y = rec["actor"]["y"]
        if (x < ax0 + h - 1e-6 or x > ax1 - h + 1e-6
                or y < ay0 + h - 1e-6 or y > ay1 - h + 1e-6):
            pen_bad.append({"tick": rec["index"], "where": "arena"})
        for pid, bx0, by0, bx1, by1 in TESTROOM_SOLIDS:
            if (x + h > bx0 + 1e-6 and x - h < bx1 - 1e-6
                    and y + h > by0 + 1e-6 and y - h < by1 - 1e-6):
                pen_bad.append({"tick": rec["index"], "solid": pid})
        att = rec["motion"]["attempted"]
        app = rec["motion"]["applied"]
        clamped = math.hypot(app[0], app[1]) < math.hypot(att[0], att[1]) - 1e-9
        if bool(rec["collision"]["contacts"]) != clamped:
            contact_bad.append(rec["index"])
    add("no_penetration",
        {"footprint_half": h, "arena": [ax0, ay0, ax1, ay1],
         "solids": [s[0] for s in TESTROOM_SOLIDS]},
        {"violations": pen_bad}, 1e-6, not pen_bad)
    add("contacts_match_clamping",
        {"contacts": "non-empty exactly when applied < attempted"},
        {"bad_ticks": contact_bad}, 1e-9, not contact_bad)

    # camera limits and the pinned tick/frame counts of the replay loop
    lim_bad = []
    for rec in ticks:
        cam = rec["camera"]["observed"]
        if (cam["pitch"] < CAM_PITCH_MIN - 1e-6 or cam["pitch"] > CAM_PITCH_MAX + 1e-6
                or cam["distance"] < CAM_DISTANCE_MIN - 1e-3
                or cam["distance"] > CAM_DISTANCE_MAX + 1e-3):
            lim_bad.append(rec["index"])
    add("camera_limits",
        {"pitch": [CAM_PITCH_MIN, CAM_PITCH_MAX],
         "distance": [CAM_DISTANCE_MIN, CAM_DISTANCE_MAX]},
        {"violations": lim_bad}, 1e-3, not lim_bad)

    seq_ticks = len(sequence["ticks"])
    add("replay_counts",
        {"updates": seq_ticks + 1, "renders": seq_ticks + 2,
         "ticks": seq_ticks + 1, "captures": len(sequence.get("captures", []))},
        {"updates": window.updates, "renders": window.renders,
         "ticks": len(ticks), "captures": window.captures}, 0,
        window.updates == seq_ticks + 1 and window.renders == seq_ticks + 2
        and len(ticks) == seq_ticks + 1
        and window.captures == len(sequence.get("captures", [])))

    want_caps = [{"tick": entry["tick"], "id": entry["id"], "name": entry["name"]}
                 for entry in sequence.get("captures", [])]
    add("capture_schedule", want_caps, window.capture_log, 0,
        window.capture_log == want_caps)

    failed = [a["name"] for a in assertions if not a["pass"]]
    if error is not None:
        reason = "error"
    elif failed:
        reason = "assertions_failed"
    elif window.exit_reason == "sequence":
        reason = "sequence"
    else:
        reason = window.exit_reason or "unknown"

    doc = {
        "schema": TESTROOM_TRACE_SCHEMA,
        "scenario": window.scenario,
        "sequence": {"id": window.sequence_meta.get("id", ""),
                     "sha256": window.sequence_meta.get("sha256", ""),
                     "bytes": window.sequence_meta.get("bytes", 0)},
        "dt": round(TESTROOM_TICK_DT, 9),
        "framebuffer": [int(window.framebuffer[0]), int(window.framebuffer[1])],
        "mode": window.mode,
        "negative_control": {"break": TESTROOM_BREAK, "mutate": TESTROOM_MUTATE},
        "counts": {"ticks": len(ticks), "sequence_ticks": seq_ticks,
                   "updates": window.updates, "renders": window.renders,
                   "captures": window.captures,
                   "dispatched": window.dispatched_total,
                   "dropped": window.dropped_total},
        "captures": window.capture_log,
        "ticks": ticks,
        "assertions": assertions,
        "exit": {"reason": reason, "failed": failed, "error": error},
    }
    state_dir = os.path.join(TESTROOM_RUN_DIR, TESTROOM_STATE_DIR)
    if not os.path.isdir(state_dir):
        os.makedirs(state_dir)
    path = os.path.join(state_dir, window.scenario + ".json")
    handle = open(path, "wb")
    try:
        handle.write(json.dumps(doc, sort_keys=True, indent=1))
        # chr(10), not a backslash escape: the client embeds this file in a
        # triple-quoted string literal when it loads the pack entry, so any
        # backslash escape in the source is expanded before compilation
        handle.write(chr(10))
    finally:
        handle.close()
    print("3C trace scenario=%s path=%s ticks=%d assertions=%d failed=%s reason=%s"
          % (window.scenario, path, len(ticks), len(assertions),
             ",".join(failed) or "-", reason))
    return failed


def testroom_run(mode):
    if mode not in ("interactive", "replay"):
        raise RuntimeError("3C: unknown OPENMT2_TESTROOM_MODE %r" % (mode,))
    sequence = None
    if mode == "replay":
        sequence = testroom_read_sequence(TESTROOM_SEQUENCE)
    app.Create("OpenMT2 Testroom 3C", TESTROOM_SCREEN_W, TESTROOM_SCREEN_H, 1)
    wndMgr.SetScreenSize(TESTROOM_SCREEN_W, TESTROOM_SCREEN_H)
    thing = grpThing.Generate(ACTOR_MODEL)
    if thing is None:
        raise RuntimeError("3C: the actor model %s did not load" % ACTOR_MODEL)
    for key, filename in ACTOR_MOTION:
        grpThing.RegisterMotion(thing, key, filename)
    window = E07Window(thing, mode, sequence)
    screen = (wndMgr.GetScreenWidth(), wndMgr.GetScreenHeight())
    win = (wndMgr.GetWindowWidth(window.hWnd), wndMgr.GetWindowHeight(window.hWnd))
    window.framebuffer = (screen[0], screen[1])
    print("3C init mode=%s actor=%s motions=%s props=%d solids=%d bounds=%s "
          "framebuffer=%dx%d screen=%s window=%s"
          % (mode, ACTOR_MODEL, ",".join(str(k) for k, _f in ACTOR_MOTION),
             len(TESTROOM_PROPS), len(TESTROOM_SOLIDS), str(ARENA_LIMIT),
             TESTROOM_SCREEN_W, TESTROOM_SCREEN_H, str(screen), str(win)))
    if screen != (TESTROOM_SCREEN_W, TESTROOM_SCREEN_H):
        raise RuntimeError("3C: wndMgr screen size %s is not %dx%d"
                           % (str(screen), TESTROOM_SCREEN_W, TESTROOM_SCREEN_H))
    if win != (TESTROOM_SCREEN_W, TESTROOM_SCREEN_H):
        raise RuntimeError("3C: window size %s is not %dx%d"
                           % (str(win), TESTROOM_SCREEN_W, TESTROOM_SCREEN_H))
    if mode == "interactive":
        testroom_hud_init()
    # first camera submission before the loop so tick 0 already renders with it
    app.SetCenterPosition(0.0, 0.0, 0.0)
    app.SetCamera(window.cam_distance, window.cam_pitch, window.cam_rotation,
                  CAM_LOOK_HEIGHT)
    try:
        app.Loop()
    except Exception as exc:
        if mode == "replay" and not window.finalized:
            # the failure is part of the trace: write the partial run with the
            # error and the assertions evaluated so far, then let it propagate
            try:
                testroom_finalize(window, sequence,
                             "%s: %s" % (exc.__class__.__name__, exc))
            except Exception:
                traceback.print_exc(file=sys.stdout)
                sys.stdout.flush()
        raise
    print("3C done mode=%s ticks=%d renders=%d updates=%d captures=%d dispatches=%d "
          "key_events=%d drag_events=%d focus_lost=%d reason=%s pos=(%.3f,%.3f) "
          "yaw=%.3f clip=%d t=%.4f cam=(%.3f,%.3f,%.3f)"
          % (mode, window.tick, window.renders, window.updates, window.captures,
             TESTROOM_DISPATCH[0], window.key_events, window.drag_events,
             window.focus_lost, window.exit_reason, window.x, window.y, window.yaw,
             window.motion_key if window.motion_key is not None else -1,
             window.anim_time, window.cam_distance, window.cam_pitch,
             window.cam_rotation))


# ===========================================================================
# P3-1/R10 step 1: native 3C witness (OPENMT2_TESTROOM_MODE=native).
#
# The same synthetic actor GR2 files, but the actor is a real client race
# instance (chrmgr/chr/player) on the client's own movement path:
#   boot    chrmgr.CreateRace(0) -> SelectRace(0) -> LoadLocalRaceData(msm)
#           -> RegisterMotionMode(chr.MOTION_MODE_GENERAL) -> RegisterMotionData
#           for WAIT/WALK/RUN -> chr.CreateInstance(vid, {}) -> SelectInstance
#           -> SetPixelPosition(spawn) -> SetDirection(DIR_NORTH)
#           -> player.SetMainCharacterIndex(vid)
#   tick    arrow DIKs through player.SetSingleDIKKeyState, app.UpdateGame()
#           once per rendered frame (background, character manager, player,
#           camera center = main actor position)
#   render  chr.Deform() -> chr.Render() inside the 3D pass; no grpThing
#   camera  app.SetCamera for the orbit yaw; the target is the engine's own
#           follow (CPythonApplication::UpdateGame -> SetCenterPosition)
# The script never writes the actor position, yaw or clip.
# ===========================================================================
import chrmgr
import net
import player

charmod = __import__("chr")

NATIVE_SCREEN_W = 1024
NATIVE_SCREEN_H = 768
NATIVE_SEQUENCE_SCHEMA = "testroom-native-replay-1"
LEGACY_NATIVE_SEQUENCE_SCHEMA = "e07-native-replay-1"
# trace schema 4: schema 3 plus per-tick RENDER OWNERSHIP (B-03).  Every trace
# row carries `renders`: the number of drawn frames owned by that row's update
# (the update performed in OnUpdate); a fixed-step trace must have exactly 1.
# `counts.renders_unowned` counts drawn frames that no update owned (they must
# be 0).  Schema 1/2/3 traces stay valid read-only input for the archived
# evidence (schema 4 is required for a fresh run/accept).
NATIVE_TRACE_SCHEMA = "testroom-native-trace-4"
NATIVE_VID = 1
NATIVE_BONE = "Bip01_body"
NATIVE_SPAWN = (20000, 20000, 0)
NATIVE_MSM = "pack/testroom/actor.msm"
NATIVE_ENV = (("wait", "pack/testroom/actor_wait.msa"),
              ("walk", "pack/testroom/actor_move.msa"),
              ("run", "pack/testroom/actor_move.msa"))
# Logical native keys shared by the live (window callbacks) and replay
# (sequence plan) paths.  One logical action owns the DIK pair the client
# understands: W and the up arrow are the same "up" move (likewise S/Down,
# A/Left, D/Right).  There is NO run modifier: the engine DIK route
# (CPythonPlayerInput::NEW_SetSingleDIKKeyState) consumes only the four
# arrows, so Shift has no native semantics and is not advertised (deferred).
NATIVE_KEY_NAMES = ("up", "down", "left", "right")
NATIVE_DIK_GROUPS = {
    "up": ("DIK_W", "DIK_UP"),
    "down": ("DIK_S", "DIK_DOWN"),
    "left": ("DIK_A", "DIK_LEFT"),
    "right": ("DIK_D", "DIK_RIGHT"),
}


def native_r6(value):
    return round(float(value), 6)


def native_wrap_angle(angle):
    while angle <= -180.0:
        angle += 360.0
    while angle > 180.0:
        angle -= 360.0
    return angle


def native_dik_groups():
    """logical key -> DIK tuple, resolved against the client app module."""
    groups = {}
    for name in NATIVE_KEY_NAMES:
        groups[name] = tuple(getattr(app, dik) for dik in NATIVE_DIK_GROUPS[name])
    return groups


class NativeInputAdapter(object):
    """The single input seam of the native 3C path (live and replay).

    Held PHYSICAL DIKs are tracked; each logical action is derived from them
    (B-02 aliasing): an action stays held while ANY of its DIKs is physically
    down, so with W and Up both down a W keyup does NOT release the "up"
    action.  The live window callbacks call `press_dik`/`release_dik` with the
    physical DIK; the replay plan calls `set_held` with the logical set.
    `sync()` diffs the derived actions against what the engine was last told
    and emits every press or release edge exactly once (releases before
    presses, canonical order) through `sink.SetSingleDIKKeyState` (the player
    module; a testroom probe may pass a recording stub).  `clear()` releases
    every held DIK (focus loss, exit, error teardown).
    """

    def __init__(self, sink=None):
        self.groups = native_dik_groups()
        self.sink = player if sink is None else sink
        self.by_dik = {}
        for name in NATIVE_KEY_NAMES:
            for dik in self.groups[name]:
                self.by_dik[int(dik)] = name
        self.physical = set()
        self.applied = []

    def logical_for_dik(self, dik):
        return self.by_dik.get(int(dik))

    def press_dik(self, dik):
        key = int(dik)
        if key in self.by_dik:
            self.physical.add(key)

    def release_dik(self, dik):
        self.physical.discard(int(dik))

    def held_actions(self):
        held = []
        for name in NATIVE_KEY_NAMES:
            if any(int(dik) in self.physical for dik in self.groups[name]):
                held.append(name)
        return held

    def set_held(self, names):
        physical = set()
        for name in NATIVE_KEY_NAMES:
            if name in names:
                for dik in self.groups[name]:
                    physical.add(int(dik))
        self.physical = physical

    def press(self, name):
        if name in NATIVE_KEY_NAMES:
            for dik in self.groups[name]:
                self.physical.add(int(dik))

    def release(self, name):
        if name in NATIVE_KEY_NAMES:
            for dik in self.groups[name]:
                self.physical.discard(int(dik))

    def clear(self):
        self.physical = set()

    def sync(self):
        """Apply the held-action diff to the engine; return the edges emitted."""
        held = self.held_actions()
        edges = []
        for name in self.applied:
            if name not in held:
                for dik in self.groups[name]:
                    self.sink.SetSingleDIKKeyState(dik, 0)
                edges.append([name, 0])
        for name in held:
            if name not in self.applied:
                for dik in self.groups[name]:
                    self.sink.SetSingleDIKKeyState(dik, 1)
                edges.append([name, 1])
        self.applied = list(held)
        return edges


def native_read_sequence(name):
    if not name:
        raise RuntimeError("native: OPENMT2_TESTROOM_SEQUENCE is empty")
    if not TESTROOM_RUN_DIR:
        raise RuntimeError("native: OPENMT2_TESTROOM_RUN_DIR is empty")
    if "/" in name or ".." in name or not name.endswith(".json"):
        raise RuntimeError("native: bad sequence name %r" % (name,))
    path = os.path.join(TESTROOM_RUN_DIR, "pack", "testroom", "sequences", name)
    if not os.path.isfile(path):
        raise RuntimeError("native: sequence not found: %s" % path)
    handle = open(path, "rb")
    try:
        data = handle.read()
    finally:
        handle.close()
    digest = ""
    if hashlib is not None:
        digest = hashlib.sha256(data).hexdigest()
    parsed = json.loads(data)
    if not isinstance(parsed, dict) or parsed.get("schema") not in (
            NATIVE_SEQUENCE_SCHEMA, LEGACY_NATIVE_SEQUENCE_SCHEMA):
        raise RuntimeError("native: sequence schema %r is not %r or legacy %r"
                           % (parsed.get("schema") if isinstance(parsed, dict) else None,
                              NATIVE_SEQUENCE_SCHEMA, LEGACY_NATIVE_SEQUENCE_SCHEMA))
    seq_id = parsed.get("sequence")
    if not isinstance(seq_id, basestring) or seq_id != name[:-len(".json")]:
        raise RuntimeError("native: sequence id %r does not match the file" % (seq_id,))
    phases = parsed.get("phases")
    if not isinstance(phases, list) or not phases:
        raise RuntimeError("native: sequence has no phases")
    seen = {}
    total = 0
    for index in range(len(phases)):
        entry = phases[index]
        if not isinstance(entry, dict):
            raise RuntimeError("native: phase %d is not an object" % index)
        phase_id = entry.get("id")
        if not isinstance(phase_id, basestring) or not phase_id or phase_id in seen:
            raise RuntimeError("native: phase %d has a bad or duplicate id" % index)
        seen[phase_id] = True
        ticks = entry.get("ticks")
        if isinstance(ticks, bool) or not isinstance(ticks, int) or ticks < 1 or ticks > 400:
            raise RuntimeError("native: phase %s ticks %r out of range" % (phase_id, ticks))
        keys = entry.get("keys", [])
        if not isinstance(keys, list):
            raise RuntimeError("native: phase %s keys is not a list" % phase_id)
        for key in keys:
            if not isinstance(key, basestring) or str(key) not in NATIVE_KEY_NAMES:
                raise RuntimeError("native: phase %s unknown key %r" % (phase_id, key))
        if len(set(str(k) for k in keys)) != len(keys):
            raise RuntimeError("native: phase %s repeats a key" % phase_id)
        rotation = entry.get("camera_rotation", 0.0)
        if isinstance(rotation, bool) or not isinstance(rotation, (int, float)):
            raise RuntimeError("native: phase %s camera_rotation %r is not numeric"
                               % (phase_id, rotation))
        goto = entry.get("goto")
        if goto is not None:
            if (not isinstance(goto, list) or len(goto) != 2
                    or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                               for v in goto)):
                raise RuntimeError("native: phase %s goto %r is not [x, y]"
                                   % (phase_id, goto))
        total += ticks
    captures = parsed.get("captures", [])
    if not isinstance(captures, list):
        raise RuntimeError("native: captures is not a list")
    last_tick = -1
    shot_names = {}
    shot_ids = {}
    for entry in captures:
        if not isinstance(entry, dict):
            raise RuntimeError("native: malformed capture entry %r" % (entry,))
        tick = entry.get("tick")
        shot = entry.get("name")
        cap_id = entry.get("id")
        if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0 or tick >= total:
            raise RuntimeError("native: capture tick %r out of range" % (tick,))
        if tick <= last_tick:
            raise RuntimeError("native: capture ticks must be strictly increasing; "
                               "tick %d repeats or goes back (N-05)" % tick)
        last_tick = tick
        if (not isinstance(shot, basestring) or "/" in shot or ".." in shot
                or not shot.endswith(".tga")):
            raise RuntimeError("native: capture name %r must be a relative .tga basename"
                               % (shot,))
        if shot in shot_names:
            raise RuntimeError("native: capture name %r is used twice" % (shot,))
        if not isinstance(cap_id, basestring) or not cap_id:
            raise RuntimeError("native: capture %r has no id" % (shot,))
        if cap_id in shot_ids:
            raise RuntimeError("native: capture id %r is used twice" % (cap_id,))
        shot_ids[cap_id] = True
        shot_names[shot] = True
        entry["name"] = str(shot)
        entry["id"] = str(cap_id)
    meta = {"id": "pack/testroom/sequences/" + name, "sha256": digest,
            "bytes": len(data)}
    print("NATIVE sequence name=%s schema=%s path=%s bytes=%d sha256=%s ticks=%d phases=%d captures=%d"
          % (name, parsed.get("schema"), path, len(data), digest, total,
             len(phases), len(captures)))
    return parsed, meta


def native_render_fault():
    """Negative control for the B-03 render-ownership gate.

    OPENMT2_TESTROOM_RENDER_FAULT is empty/unset in every normal run.  The
    selftest sets "omit:<tick>" (that update's frame is not drawn: 0 renders)
    or "dup:<tick>" (the update's state is drawn twice: 2 renders) on the
    native child only, to prove the fresh validator rejects both.
    """
    raw = os.environ.get("OPENMT2_TESTROOM_RENDER_FAULT", "")
    if not raw:
        return None
    kind, _, tick = raw.partition(":")
    if kind not in ("omit", "dup") or not tick.isdigit():
        raise RuntimeError("native: bad OPENMT2_TESTROOM_RENDER_FAULT %r" % (raw,))
    return (kind, int(tick))


class NativeScene(object):
    def __init__(self, sequence, meta, distance, pitch, look_height,
                 spawn=None, map_cfg=None, map_probe=None):
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "R10Native3C")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, NATIVE_SCREEN_W, NATIVE_SCREEN_H)
        wndMgr.Show(self.hWnd)
        self.sequence = sequence
        self.sequence_meta = dict(meta)
        self.scenario = sequence.get("sequence")
        self.vid = NATIVE_VID
        self.cam_distance = distance
        self.cam_pitch = pitch
        self.cam_look_height = look_height
        self.spawn = tuple(spawn) if spawn is not None else tuple(NATIVE_SPAWN)
        self.map_cfg = map_cfg
        self.map_probe = map_probe
        self.goto_calls = []
        self.last_phase_index = -1
        self.plan = []
        for phase_index in range(len(sequence["phases"])):
            phase = sequence["phases"][phase_index]
            goto = phase.get("goto")
            if goto is not None:
                goto = (int(goto[0]), int(goto[1]))
            for _ in range(phase["ticks"]):
                self.plan.append((str(phase["id"]), phase_index,
                                  [str(k) for k in phase.get("keys", [])],
                                  float(phase.get("camera_rotation", 0.0)),
                                  goto))
        self.captures_by_tick = {}
        for entry in sequence.get("captures", []):
            self.captures_by_tick.setdefault(entry["tick"], []).append(entry)
        self.captures_requested = len(sequence.get("captures", []))
        self.capture_misses = []
        self.pending_captures = []
        for entry in sequence.get("captures", []):
            self.pending_captures.append({"tick": int(entry["tick"]),
                                          "id": str(entry["id"]),
                                          "name": str(entry["name"])})
        self.capture_log = []
        self.trace_ticks = []
        self.rec_by_tick = {}
        self.input = NativeInputAdapter()
        self.applied_rotation = None
        self.last_update_tick = -1
        # B-03 render ownership: the tick of the update that owns the next
        # drawn frame (set by OnUpdate, consumed by the next OnRender), the
        # count of drawn frames no update owned, and the number of exit-only
        # frames drawn after trace finalization.
        self.render_owner = None
        self.unowned_renders = 0
        self.exit_renders = 0
        self.render_fault = native_render_fault()
        self.tick = 0
        self.renders = 0
        self.updates = 0
        self.captures = 0
        self.exit_requested = False
        self.exit_reason = "phases"
        self.finalized = False
        self.framebuffer = (NATIVE_SCREEN_W, NATIVE_SCREEN_H)

    def render_scene(self):
        native_render_scene()

    # --- update phase: simulation only -------------------------------------
    def OnUpdate(self):
        """Update phase: one plan tick per call, never a frame without an update.

        B-03: the fixed-step clock advances inside app.UpdateGame() once per
        update, so there is no clock parity to compensate and no hold frame:
        every OnUpdate either performs the next plan tick or finishes the
        scenario.  A tick whose render was not drawn simply keeps renders 0 and
        fails the render-ownership gate (fail closed, no compensating frame).
        """
        if self.exit_requested:
            return
        tick = self.tick
        if tick >= len(self.plan):
            while self.pending_captures:
                # a capture whose render never happened is a miss, recorded
                # before the scenario finishes (never a silent drop)
                missed = self.pending_captures.pop(0)
                self.capture_misses.append({"tick": missed["tick"], "id": missed["id"]})
                print("NATIVE capture missed id=%s tick=%d"
                      % (missed["id"], missed["tick"]))
            self.v_finish()
            return
        phase_id, phase_index, keys, camera_rotation, goto = self.plan[tick]
        goto_dispatch = None
        if goto is not None and phase_index != self.last_phase_index:
            charmod.MoveToDestPosition(self.vid, goto[0], goto[1])
            self.goto_calls.append({"tick": tick, "phase": phase_id,
                                    "dest": [goto[0], goto[1]]})
            goto_dispatch = [goto[0], goto[1]]
            print("NATIVE goto tick=%d phase=%s dest=%d,%d"
                  % (tick, phase_id, goto[0], goto[1]))
        self.last_phase_index = phase_index
        # input edges are consumed here, exactly once per update
        self.input.set_held(keys)
        key_edges = self.input.sync()
        if self.applied_rotation != camera_rotation:
            app.SetCamera(self.cam_distance, self.cam_pitch, camera_rotation,
                          self.cam_look_height)
            self.applied_rotation = camera_rotation
        app.UpdateGame()
        self.updates += 1
        pos = charmod.GetPixelPosition(self.vid)
        yaw = charmod.GetRotation()
        has = int(charmod.HasInstance(self.vid))
        motion = charmod.GetMotionState(self.vid)
        clip_time = charmod.GetMotionTime(self.vid)
        pose = charmod.GetBonePosition(self.vid, 0, NATIVE_BONE)
        if motion is not None:
            motion = {"index": int(motion[0]), "key": int(motion[1]),
                      "type": int(motion[2])}
        if clip_time is not None:
            clip_time = native_r6(clip_time)
        if pose is not None:
            pose = [native_r6(pose[0]), native_r6(pose[1]), native_r6(pose[2])]
        cam = app.GetCamera()
        eye = grp.GetCameraPosition()
        target = grp.GetTargetPosition()
        etime = float(app.GetTime())
        try:
            connected = int(net.IsConnect())
        except Exception:
            connected = -1
        rec = {
            "index": tick,
            "phase": phase_id,
            "key_state": list(keys),
            "key_edges": key_edges,
            "goto_dispatch": goto_dispatch,
            "engine_time": native_r6(etime),
            "actor": {"vid": self.vid, "has": has,
                      "x": native_r6(pos[0]), "y": native_r6(pos[1]),
                      "z": native_r6(pos[2]), "yaw": native_r6(yaw)},
            "motion": motion,
            "clip_time": clip_time,
            "pose": pose,
            "camera": {"params": [native_r6(cam[0]), native_r6(cam[1]),
                                  native_r6(cam[2]), native_r6(cam[3])],
                       "eye": [native_r6(eye[0]), native_r6(eye[1]),
                               native_r6(eye[2])],
                       "target": [native_r6(target[0]), native_r6(target[1]),
                                  native_r6(target[2])]},
            "offline": {"connected": connected},
            "captures": [],
            "renders": 0,
        }
        self.trace_ticks.append(rec)
        self.rec_by_tick[tick] = rec
        self.tick += 1
        self.last_update_tick = tick
        # this update owns the next drawn frame (B-03 render ownership)
        self.render_owner = tick

    def v_finish(self):
        self.exit_requested = True
        self.exit_reason = "phases"
        self.render_owner = None
        # exit path: release every held DIK before leaving the loop
        self.input.clear()
        self.input.sync()
        self.finish()

    def flush_captures(self):
        """Render phase: take the ONE capture due at the last update tick.

        N-05: the client keeps a single deferred capture slot, so only one
        screenshot may be requested per render; capture ticks are unique in
        the plan (rejected in preflight and in native_read_sequence) and a
        capture whose tick was already passed without a render is recorded as
        a miss instead of being queued behind a later update."""
        while (self.pending_captures
               and self.pending_captures[0]["tick"] < self.last_update_tick):
            missed = self.pending_captures.pop(0)
            self.capture_misses.append({"tick": missed["tick"], "id": missed["id"]})
            print("NATIVE capture missed id=%s tick=%d" % (missed["id"], missed["tick"]))
        if not self.pending_captures:
            return
        entry = self.pending_captures[0]
        if entry["tick"] > self.last_update_tick:
            return
        app.Screenshot(entry["name"])
        self.captures += 1
        rec = self.rec_by_tick.get(entry["tick"])
        if rec is not None:
            rec["captures"].append({"id": entry["id"], "name": entry["name"]})
        self.capture_log.append({"tick": entry["tick"], "id": entry["id"],
                                 "name": entry["name"]})
        self.pending_captures = self.pending_captures[1:]

    # --- render phase: drawing and captures only ---------------------------
    def OnRender(self):
        """Render phase: draw the state of the last update (B-03 ownership).

        The update that just ran (OnUpdate) is the ONLY owner of this frame:
        the drawn frame increments that row's `renders` and consumes the
        capture due at that update tick.  A frame drawn with no owning update
        is counted in `unowned_renders` (the gate requires 0), and a frame
        drawn after trace finalization is the single exit-only render the log
        records as `renders = trace.renders + 1`.  Nothing is drawn or
        compensated on behalf of an update that did not happen.
        """
        owner = self.render_owner
        self.render_owner = None
        if self.exit_requested:
            self.renders += 1
            self.exit_renders += 1
            self.render_scene()
            app.Exit()
            return
        if owner is None or owner < 0:
            # a drawn frame that no update owns: recorded, never hidden
            self.renders += 1
            self.unowned_renders += 1
            self.render_scene()
            self.flush_captures()
            return
        rec = self.rec_by_tick.get(owner)
        fault = self.render_fault
        if fault is not None and fault[0] == "omit" and fault[1] == owner:
            # negative control: this update's frame is not drawn at all
            return
        self.renders += 1
        self.render_scene()
        if rec is not None:
            rec["renders"] = int(rec.get("renders", 0)) + 1
        if fault is not None and fault[0] == "dup" and fault[1] == owner:
            # negative control: a duplicate render of the same update state
            self.renders += 1
            self.render_scene()
            if rec is not None:
                rec["renders"] = int(rec.get("renders", 0)) + 1
        self.flush_captures()

    def finish(self):
        if self.finalized:
            return
        self.finalized = True
        failed = native_finalize(self)
        if failed:
            raise RuntimeError("NATIVE: scenario assertions failed: %s" % ", ".join(failed))


NATIVE_WAIT_INDEX = 1   # CRaceMotionData::NAME_WAIT
NATIVE_RUN_INDEX = 3    # CRaceMotionData::NAME_RUN
NATIVE_CLIP_STEP = (0.010, 0.020)


def native_motion_expected(ticks, sequence):
    """Expected loop motion index per tick: WAIT on idle, RUN while a move
    key is held, and in a goto phase RUN while the actor still moves (WAIT
    once arrived).  Derived from the plan and the trace positions."""
    expected = []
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
                    moved = math.hypot(b["x"] - a["x"], b["y"] - a["y"]) > 0.5
                expected.append(NATIVE_RUN_INDEX if moved else NATIVE_WAIT_INDEX)
            else:
                expected.append(NATIVE_RUN_INDEX if keys else NATIVE_WAIT_INDEX)
        index += phase["ticks"]
    return expected


def native_anim_assertions(ticks, sequence, add):
    """B-01 native animation witness from the engine readback: WAIT/RUN
    motion identity, advancing clip local time, advancing bone pose, and
    locomotion advancing together with the clip."""
    expected = native_motion_expected(ticks, sequence)
    bad_motion = []
    keys_by_index = {}
    types_by_index = {}
    for i, rec in enumerate(ticks):
        motion = rec.get("motion")
        if not isinstance(motion, dict):
            bad_motion.append({"tick": i, "motion": motion})
            continue
        idx = motion.get("index")
        if idx != expected[i]:
            bad_motion.append({"tick": i, "index": idx, "expected": expected[i]})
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
        {"bad_ticks": bad_motion[:4],
         "keys": {str(k): sorted(v) for k, v in keys_by_index.items()},
         "types": {str(k): sorted(v) for k, v in types_by_index.items()}},
        0, not bad_motion and stable)

    phases = []
    pos = 0
    for phase in sequence["phases"]:
        rows = ticks[pos:pos + phase["ticks"]]
        pos += phase["ticks"]
        if not rows:
            continue
        c0 = rows[0].get("clip_time")
        c1 = rows[-1].get("clip_time")
        advance = None
        if c0 is not None and c1 is not None:
            advance = c1 - c0
        steps_ok = True
        prev = None
        for row in rows:
            v = row.get("clip_time")
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                steps_ok = False
                break
            if prev is not None and not (NATIVE_CLIP_STEP[0] <= (v - prev)
                                         <= NATIVE_CLIP_STEP[1]):
                steps_ok = False
            prev = v
        ranges = [0.0, 0.0, 0.0]
        if all(isinstance(r.get("pose"), list) and len(r["pose"]) == 3 for r in rows):
            for axis in range(3):
                vals = [r["pose"][axis] for r in rows]
                ranges[axis] = max(vals) - min(vals)
        phases.append({"phase": str(phase["id"]), "ticks": len(rows),
                       "keys": [str(k) for k in phase.get("keys", [])],
                       "goto": phase.get("goto") is not None,
                       "clip_advance": native_r6(advance) if advance is not None else None,
                       "steps_ok": steps_ok,
                       "pose_range": native_r6(max(ranges))})
    clip = [rec.get("clip_time") for rec in ticks]
    monotonic = (len(clip) > 1 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in clip)
        and all(clip[i] > clip[i - 1] for i in range(1, len(clip))))
    moving = [p for p in phases if p["keys"] or p["goto"]]
    moving_ok = bool(moving) and all(
        p["steps_ok"] and p["clip_advance"] is not None
        and p["clip_advance"] >= 0.15 for p in moving)
    add("clip_time_advances",
        {"monotonic": True, "step_seconds": list(NATIVE_CLIP_STEP),
         "min_hold_advance": 0.15},
        {"monotonic": monotonic, "clip_first": clip[0] if clip else None,
         "clip_last": clip[-1] if clip else None, "phases": phases},
        0.0,
        monotonic and all(p["steps_ok"] for p in phases) and moving_ok)

    pose_ok = bool(phases) and all(
        p["pose_range"] >= 0.5 for p in phases if p["ticks"] >= 4)
    add("pose_advances",
        {"bone": NATIVE_BONE, "min_range_units": 0.5},
        {"phases": [{"phase": p["phase"], "pose_range": p["pose_range"]}
                    for p in phases]},
        0.5, pose_ok)

    def phase_disp(rows):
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
        c0 = rows[0].get("clip_time")
        c1 = rows[-1].get("clip_time")
        adv = (c1 - c0) if (c0 is not None and c1 is not None) else 0.0
        d = phase_disp(rows)
        together.append({"phase": str(phase["id"]), "distance": native_r6(d),
                         "clip_advance": native_r6(adv),
                         "advances": bool(d >= 5.0 and adv >= 0.15)})
    add("locomotion_with_clip",
        {"min_distance": 5.0, "min_clip_advance": 0.15},
        {"phases": together}, 0.0,
        any(p["advances"] for p in together))


def native_render_assertion(window, add):
    """B-03: every plan tick's update owns exactly one drawn frame and no
    frame was drawn without an owning update (scene-side assertion; the fresh
    validator re-checks the same contract from the trace alone)."""
    ticks = window.trace_ticks
    bad = []
    for rec in ticks:
        if rec.get("renders") != 1:
            bad.append({"tick": rec.get("index"), "renders": rec.get("renders")})
    add("render_ownership",
        {"renders_per_tick": 1, "renders_unowned": 0, "ticks": len(ticks)},
        {"bad_ticks": bad[:6], "renders_unowned": window.unowned_renders,
         "renders_total": sum(int(r.get("renders", 0)) for r in ticks)},
        0, bool(ticks) and not bad and window.unowned_renders == 0)


def native_finalize(window):
    if window.map_cfg is not None:
        return native_map_finalize(window)
    ticks = window.trace_ticks
    assertions = []

    def add(name, expected, actual, tolerance, passed):
        assertions.append({"name": name, "expected": expected, "actual": actual,
                           "tolerance": tolerance, "pass": bool(passed)})

    by_phase = {}
    for rec in ticks:
        by_phase.setdefault(rec["phase"], []).append(rec)

    def phase_disp(phase_id):
        rows = by_phase.get(phase_id, [])
        if len(rows) < 2:
            return None
        a = rows[0]["actor"]
        b = rows[-1]["actor"]
        return (b["x"] - a["x"], b["y"] - a["y"])

    def phase_duration(phase_id):
        rows = by_phase.get(phase_id, [])
        if len(rows) < 2:
            return 0.0
        return rows[-1]["engine_time"] - rows[0]["engine_time"]

    look_height = window.cam_look_height
    min_move = 5.0
    min_speed = 20.0
    add("framebuffer_dims", [NATIVE_SCREEN_W, NATIVE_SCREEN_H],
        list(window.framebuffer), 0,
        list(window.framebuffer) == [NATIVE_SCREEN_W, NATIVE_SCREEN_H])

    bad_vid = [rec["index"] for rec in ticks
               if rec["actor"]["has"] != 1 or rec["actor"]["vid"] != NATIVE_VID]
    add("actor_vid_present", {"vid": NATIVE_VID, "has": 1},
        {"missing_ticks": bad_vid}, 0, bool(ticks) and not bad_vid)

    spawn = ticks[0]["actor"] if ticks else None
    spawn_ok = (spawn is not None
                and abs(spawn["x"] - NATIVE_SPAWN[0]) <= 0.01
                and abs(spawn["y"] - NATIVE_SPAWN[1]) <= 0.01
                and abs(spawn["z"] - NATIVE_SPAWN[2]) <= 0.01)
    add("spawn_position", list(NATIVE_SPAWN),
        [spawn["x"], spawn["y"], spawn["z"]] if spawn else None, 0.01, spawn_ok)

    idle = by_phase.get("idle_start", [])
    idle_ok = bool(idle)
    idle_range = [0.0, 0.0, 0.0]
    if idle:
        for axis, key in ((0, "x"), (1, "y"), (2, "z")):
            values = [row["actor"][key] for row in idle]
            idle_range[axis] = max(values) - min(values)
        idle_ok = max(idle_range) <= 0.01
    add("idle_stationary", {"range": 0.01}, {"range": idle_range}, 0.01, idle_ok)

    hold_a = phase_disp("hold_a")
    hold_a_dur = phase_duration("hold_a")
    if hold_a is not None:
        a_dist = math.hypot(hold_a[0], hold_a[1])
        a_speed = a_dist / hold_a_dur if hold_a_dur > 0.0 else 0.0
    else:
        a_dist = 0.0
        a_speed = 0.0
    add("hold_a_advances", {"min_distance": min_move, "min_speed": min_speed},
        {"distance": native_r6(a_dist), "engine_seconds": native_r6(hold_a_dur),
         "speed": native_r6(a_speed)}, 0.0,
        a_dist >= min_move and a_speed >= min_speed)

    settle_a = phase_disp("settle_a")
    settle_a_dist = math.hypot(settle_a[0], settle_a[1]) if settle_a else 0.0
    stop_tol_a = max(0.5, 0.02 * a_dist)
    add("release_a_stops", {"max_settle_distance": native_r6(stop_tol_a)},
        {"distance": native_r6(settle_a_dist)}, 0.01,
        settle_a is not None and settle_a_dist <= stop_tol_a)

    rotate = by_phase.get("rotate_cam", [])
    rot_ok = bool(rotate) and abs(rotate[-1]["camera"]["params"][2] - 90.0) <= 0.5
    init_rot = ticks[0]["camera"]["params"][2] if ticks else None
    add("camera_orbit_applied", {"start": 0.0, "orbit": 90.0},
        {"start": init_rot,
         "orbit": rotate[-1]["camera"]["params"][2] if rotate else None},
        0.5, rot_ok and init_rot is not None and abs(init_rot) <= 0.5)

    hold_b = phase_disp("hold_b")
    hold_b_dur = phase_duration("hold_b")
    if hold_b is not None:
        b_dist = math.hypot(hold_b[0], hold_b[1])
        b_speed = b_dist / hold_b_dur if hold_b_dur > 0.0 else 0.0
    else:
        b_dist = 0.0
        b_speed = 0.0

    yaw_a = by_phase.get("hold_a", [{}])[-1].get("actor", {}).get("yaw")
    yaw_b = by_phase.get("hold_b", [{}])[-1].get("actor", {}).get("yaw")
    yaw_delta = None
    if yaw_a is not None and yaw_b is not None:
        yaw_delta = native_wrap_angle(yaw_b - yaw_a)
    add("yaw_responds_90", {"abs_delta_deg": [60.0, 120.0]},
        {"yaw_a": yaw_a, "yaw_b": yaw_b, "delta": native_r6(yaw_delta) if yaw_delta is not None else None},
        30.0, yaw_delta is not None and 60.0 <= abs(yaw_delta) <= 120.0)

    dir_dot = None
    if hold_a is not None and hold_b is not None and a_dist > 0.0 and b_dist > 0.0:
        dir_dot = (hold_a[0] * hold_b[0] + hold_a[1] * hold_b[1]) / (a_dist * b_dist)
    add("hold_b_turns", {"min_distance": min_move, "min_speed": min_speed,
                         "max_direction_dot": 0.5},
        {"distance": native_r6(b_dist), "engine_seconds": native_r6(hold_b_dur),
         "speed": native_r6(b_speed), "direction_dot": native_r6(dir_dot) if dir_dot is not None else None},
        0.0, b_dist >= min_move and b_speed >= min_speed
        and dir_dot is not None and dir_dot <= 0.5)

    settle_b = phase_disp("settle_b")
    settle_b_dist = math.hypot(settle_b[0], settle_b[1]) if settle_b else 0.0
    stop_tol_b = max(0.5, 0.02 * b_dist)
    add("release_b_stops", {"max_settle_distance": native_r6(stop_tol_b)},
        {"distance": native_r6(settle_b_dist)}, 0.01,
        settle_b is not None and settle_b_dist <= stop_tol_b)

    transitions = [
        {"phase": "idle_start", "distance": 0.0},
        {"phase": "hold_a", "distance": native_r6(a_dist)},
        {"phase": "settle_a", "distance": native_r6(settle_a_dist)},
        {"phase": "hold_b", "distance": native_r6(b_dist)},
        {"phase": "settle_b", "distance": native_r6(settle_b_dist)},
    ]
    add("idle_move_idle_transitions",
        {"idle": 0.0, "move_min": min_move, "settle_max": 0.5},
        transitions, 0.0,
        a_dist >= min_move and b_dist >= min_move
        and settle_a_dist <= stop_tol_a and settle_b_dist <= stop_tol_b)

    follow_bad = []
    for index in range(1, len(ticks)):
        prev = ticks[index - 1]["actor"]
        target = ticks[index]["camera"]["target"]
        want_x = prev["x"]
        want_y = -prev["y"]
        if (abs(target[0] - want_x) > 2.0 or abs(target[1] - want_y) > 2.0
                or abs(target[2] - look_height) > 2.0):
            follow_bad.append({"tick": ticks[index]["index"],
                               "target": target,
                               "want": [native_r6(want_x), native_r6(want_y),
                                        native_r6(look_height)]})
    add("camera_target_follows_actor",
        {"target": "previous engine tick actor pixel position negated on y, z = look height",
         "tolerance": 2.0},
        {"checked": max(0, len(ticks) - 1), "bad_ticks": follow_bad}, 2.0,
        len(ticks) > 1 and not follow_bad)

    offline_bad = [rec["index"] for rec in ticks
                   if rec["offline"]["connected"] != 0]
    add("offline_not_connected", {"connected": 0},
        {"bad_ticks": offline_bad}, 0, bool(ticks) and not offline_bad)

    add("tick_counts",
        {"ticks": len(window.plan), "updates": len(window.plan),
         "captures": len(window.sequence.get("captures", []))},
        {"ticks": len(ticks), "updates": window.updates,
         "captures": window.captures}, 0,
        len(ticks) == len(window.plan) and window.updates == len(window.plan)
        and window.captures == len(window.sequence.get("captures", [])))

    checkpoints = {}
    for phase_id in [str(p["id"]) for p in window.sequence["phases"]]:
        rows = by_phase.get(phase_id, [])
        if not rows:
            continue
        rec = rows[-1]
        disp = phase_disp(phase_id)
        checkpoints[phase_id] = {
            "tick": rec["index"],
            "actor": dict(rec["actor"]),
            "camera": dict(rec["camera"]),
            "engine_time": rec["engine_time"],
            "displacement": [native_r6(disp[0]), native_r6(disp[1])] if disp else None,
        }

    native_anim_assertions(ticks, window.sequence, add)
    native_render_assertion(window, add)

    failed = [a["name"] for a in assertions if not a["pass"]]
    doc = {
        "schema": NATIVE_TRACE_SCHEMA,
        "scenario": window.scenario,
        "sequence": {"id": window.sequence_meta.get("id", ""),
                     "sha256": window.sequence_meta.get("sha256", ""),
                     "bytes": window.sequence_meta.get("bytes", 0)},
        "actor": {"vid": window.vid, "spawn": list(NATIVE_SPAWN),
                  "race": 0, "path": "chrmgr.CreateRace/SelectRace/LoadLocalRaceData + chr.CreateInstance"},
        "camera": {"distance": native_r6(window.cam_distance),
                   "pitch": native_r6(window.cam_pitch),
                   "height": native_r6(window.cam_look_height)},
        "goto": window.goto_calls,
        "framebuffer": [int(window.framebuffer[0]), int(window.framebuffer[1])],
        "counts": {"ticks": len(ticks), "plan": len(window.plan),
                   "updates": window.updates, "renders": window.renders,
                   "renders_unowned": window.unowned_renders,
                   "captures": window.captures,
                   "captures_requested": window.captures_requested,
                   "captures_completed": window.captures,
                   "captures_missed": len(window.capture_misses)},
        "checkpoints": checkpoints,
        "captures": window.capture_log,
        "ticks": ticks,
        "assertions": assertions,
        "exit": {"reason": window.exit_reason, "failed": failed},
    }
    state_dir = os.path.join(TESTROOM_RUN_DIR, TESTROOM_STATE_DIR)
    if not os.path.isdir(state_dir):
        os.makedirs(state_dir)
    path = os.path.join(state_dir, window.scenario + ".json")
    handle = open(path, "wb")
    try:
        handle.write(json.dumps(doc, sort_keys=True, indent=1))
        handle.write(chr(10))
    finally:
        handle.close()
    print("NATIVE trace scenario=%s path=%s ticks=%d assertions=%d failed=%s reason=%s"
          % (window.scenario, path, len(ticks), len(assertions),
             ",".join(failed) or "-", window.exit_reason))
    return failed


def native_map_finalize(window):
    ticks = window.trace_ticks
    mcfg = window.map_cfg
    plateau = mcfg["plateau"]
    wall = mcfg["wall"]
    block_line = float(wall["block_line_y"])
    block = bool(mcfg.get("block"))
    assertions = []

    def add(name, expected, actual, tolerance, passed):
        assertions.append({"name": name, "expected": expected, "actual": actual,
                           "tolerance": tolerance, "pass": bool(passed)})

    def rows(phase_id):
        return [r for r in ticks if r["phase"] == phase_id]

    def disp(rows_list):
        if len(rows_list) < 2:
            return None
        a = rows_list[0]["actor"]
        b = rows_list[-1]["actor"]
        return (b["x"] - a["x"], b["y"] - a["y"])

    add("framebuffer_dims", [NATIVE_SCREEN_W, NATIVE_SCREEN_H],
        list(window.framebuffer), 0,
        list(window.framebuffer) == [NATIVE_SCREEN_W, NATIVE_SCREEN_H])

    bad_vid = [r["index"] for r in ticks
               if r["actor"]["has"] != 1 or r["actor"]["vid"] != NATIVE_VID]
    add("actor_vid_present", {"vid": NATIVE_VID, "has": 1},
        {"missing_ticks": bad_vid}, 0, bool(ticks) and not bad_vid)

    spawn = window.spawn
    first = ticks[0]["actor"] if ticks else None
    spawn_ok = (first is not None
                and abs(first["x"] - spawn[0]) <= 0.01
                and abs(first["y"] - spawn[1]) <= 0.01
                and abs(first["z"] - spawn[2]) <= 0.01)
    add("spawn_position", [spawn[0], spawn[1], spawn[2]],
        [first["x"], first["y"], first["z"]] if first else None, 0.01, spawn_ok)

    probes = window.map_probe or {}
    pz = probes.get("plateau")
    fz = probes.get("floor")
    add("map_height_probes",
        {"plateau": plateau["z"], "floor": 0.0},
        {"plateau": pz[2] if pz else None, "floor": fz[2] if fz else None},
        1.0,
        pz is not None and fz is not None
        and abs(pz[2] - plateau["z"]) <= 1.0 and abs(fz[2]) <= 1.0)

    idle = rows("idle_start")
    idle_range = [0.0, 0.0, 0.0]
    for axis, key in ((0, "x"), (1, "y"), (2, "z")):
        values = [r["actor"][key] for r in idle]
        if values:
            idle_range[axis] = max(values) - min(values)
    add("idle_stationary", {"max_range": 0.05}, {"range": idle_range}, 0.05,
        bool(idle) and max(idle_range) <= 0.05)

    hp = rows("hold_plateau")
    hp_disp = disp(hp)
    hp_dist = math.hypot(hp_disp[0], hp_disp[1]) if hp_disp else 0.0
    hp_z = [r["actor"]["z"] for r in hp]
    add("plateau_height_on_actor",
        {"z": plateau["z"], "min_y": plateau["y0"], "min_distance": 40.0},
        {"z_min": min(hp_z) if hp_z else None,
         "z_max": max(hp_z) if hp_z else None,
         "distance": native_r6(hp_dist),
         "end_y": hp[-1]["actor"]["y"] if hp else None},
        1.5,
        bool(hp) and hp_dist >= 40.0
        and min(hp_z) >= plateau["z"] - 1.5 and max(hp_z) <= plateau["z"] + 1.5
        and hp[-1]["actor"]["y"] >= plateau["y0"])

    sp = rows("settle_plateau")
    sp_disp = disp(sp)
    sp_dist = math.hypot(sp_disp[0], sp_disp[1]) if sp_disp else 0.0
    sp_tol = max(0.5, 0.03 * hp_dist)
    add("release_plateau_stops", {"max_distance": native_r6(sp_tol)},
        {"distance": native_r6(sp_dist)}, 0.01,
        sp_disp is not None and sp_dist <= sp_tol)

    hf = rows("hold_to_floor")
    hf_disp = disp(hf)
    hf_dist = math.hypot(hf_disp[0], hf_disp[1]) if hf_disp else 0.0
    hf_end = hf[-1]["actor"] if hf else None
    add("height_crosses_to_floor",
        {"end_z": 0.0, "end_y_at_most": plateau["y0"] - 100.0, "min_distance": 120.0},
        {"z": hf_end["z"] if hf_end else None,
         "y": hf_end["y"] if hf_end else None,
         "distance": native_r6(hf_dist)},
        1.0,
        hf_end is not None and abs(hf_end["z"]) <= 1.0
        and hf_end["y"] <= plateau["y0"] - 100.0 and hf_dist >= 120.0)

    sf = rows("settle_floor")
    sf_disp = disp(sf)
    sf_dist = math.hypot(sf_disp[0], sf_disp[1]) if sf_disp else 0.0
    sf_tol = max(0.5, 0.03 * hf_dist)
    add("release_floor_stops", {"max_distance": native_r6(sf_tol)},
        {"distance": native_r6(sf_dist)}, 0.01,
        sf_disp is not None and sf_dist <= sf_tol)

    fl = rows("hold_floor")
    fl_disp = disp(fl)
    fl_dist = math.hypot(fl_disp[0], fl_disp[1]) if fl_disp else 0.0
    fl_z = [abs(r["actor"]["z"]) for r in fl]
    add("free_floor_hold_advances",
        {"min_distance": 60.0, "max_abs_z": 1.0,
         "end_y_at_least": block_line + 30.0},
        {"distance": native_r6(fl_dist),
         "max_abs_z": max(fl_z) if fl_z else None,
         "end_y": fl[-1]["actor"]["y"] if fl else None},
        1.0,
        bool(fl) and fl_dist >= 60.0 and max(fl_z) <= 1.0
        and fl[-1]["actor"]["y"] >= block_line + 30.0)

    sf2 = rows("settle_floor_2")
    sf2_disp = disp(sf2)
    sf2_dist = math.hypot(sf2_disp[0], sf2_disp[1]) if sf2_disp else 0.0
    sf2_tol = max(0.5, 0.03 * fl_dist)
    add("release_floor_2_stops", {"max_distance": native_r6(sf2_tol)},
        {"distance": native_r6(sf2_dist)}, 0.01,
        sf2_disp is not None and sf2_dist <= sf2_tol)

    hw = rows("hold_wall")
    hw_disp = disp(hw)
    hw_dist = math.hypot(hw_disp[0], hw_disp[1]) if hw_disp else 0.0
    hw_y = [r["actor"]["y"] for r in hw]
    tail = hw[-10:] if len(hw) >= 10 else hw
    tail_range = 0.0
    if tail:
        ys = [r["actor"]["y"] for r in tail]
        tail_range = max(ys) - min(ys)
    if block:
        add("wall_blocks_advance",
            {"min_y_at_least": block_line - 0.5,
             "min_y_at_most": block_line + 30.0,
             "stop_tail_range": 0.5, "min_distance": 80.0},
            {"min_y": min(hw_y) if hw_y else None,
             "end_y": hw[-1]["actor"]["y"] if hw else None,
             "tail_range": native_r6(tail_range),
             "distance": native_r6(hw_dist)},
            0.5,
            bool(hw) and min(hw_y) >= block_line - 0.5
            and min(hw_y) <= block_line + 30.0 and tail_range <= 0.5
            and hw_dist >= 80.0)
    else:
        add("wall_open_crosses",
            {"min_y_at_most": block_line - 40.0, "min_distance": 250.0},
            {"min_y": min(hw_y) if hw_y else None,
             "end_y": hw[-1]["actor"]["y"] if hw else None,
             "distance": native_r6(hw_dist)},
            0.5,
            bool(hw) and min(hw_y) <= block_line - 40.0 and hw_dist >= 250.0)

    rc = rows("rotate_cam")
    rc_disp = disp(rc)
    rc_dist = math.hypot(rc_disp[0], rc_disp[1]) if rc_disp else 0.0
    add("camera_orbit_applied", {"start": 0.0, "orbit": 180.0},
        {"start": ticks[0]["camera"]["params"][2] if ticks else None,
         "orbit": rc[-1]["camera"]["params"][2] if rc else None,
         "actor_move": native_r6(rc_dist)},
        0.5,
        bool(rc) and abs(rc[-1]["camera"]["params"][2] - 180.0) <= 0.5
        and rc_dist <= 0.5 and bool(ticks)
        and abs(ticks[0]["camera"]["params"][2]) <= 0.5)

    aw = rows("hold_away")
    aw_disp = disp(aw)
    aw_dist = math.hypot(aw_disp[0], aw_disp[1]) if aw_disp else 0.0
    wall_end_y = hw[-1]["actor"]["y"] if hw else None
    add("turn_away_moves",
        {"min_distance": 60.0, "min_dy": 50.0},
        {"distance": native_r6(aw_dist),
         "dy": native_r6(aw_disp[1]) if aw_disp else None,
         "wall_end_y": wall_end_y,
         "end_y": aw[-1]["actor"]["y"] if aw else None},
        0.5,
        bool(aw) and aw_dist >= 60.0 and aw_disp is not None
        and aw_disp[1] >= 50.0 and wall_end_y is not None
        and aw[-1]["actor"]["y"] >= wall_end_y + 50.0)

    sa = rows("settle_away")
    sa_disp = disp(sa)
    sa_dist = math.hypot(sa_disp[0], sa_disp[1]) if sa_disp else 0.0
    sa_tol = max(0.5, 0.03 * aw_dist)
    add("release_away_stops", {"max_distance": native_r6(sa_tol)},
        {"distance": native_r6(sa_dist)}, 0.01,
        sa_disp is not None and sa_dist <= sa_tol)

    goto_phase = None
    for phase in window.sequence["phases"]:
        if phase["id"] == "goto":
            goto_phase = phase
            break
    if goto_phase is not None:
        gt = rows("goto")
        dest = goto_phase["goto"]
        gt_start = None
        for idx in range(len(ticks)):
            if ticks[idx]["phase"] == "goto":
                gt_start = idx
                break
        # N-01: the goto is dispatched at the update that opens the phase, so
        # the last sample before that update is the pre-command position and
        # the first step budget is measured from it, not inside the phase.
        pre = (ticks[gt_start - 1]["actor"]
               if gt_start is not None and gt_start > 0 else None)
        start = gt[0]["actor"] if gt else None
        end = gt[-1]["actor"] if gt else None
        start_d = (math.hypot(pre["x"] - dest[0], pre["y"] - dest[1])
                   if pre else 0.0)
        end_d = math.hypot(end["x"] - dest[0], end["y"] - dest[1]) if end else None
        first_step = (math.hypot(start["x"] - pre["x"], start["y"] - pre["y"])
                      if (start is not None and pre is not None) else None)
        steps = []
        for idx in range(1, len(gt)):
            a = gt[idx - 1]["actor"]
            b = gt[idx]["actor"]
            steps.append(math.hypot(b["x"] - a["x"], b["y"] - a["y"]))
        max_step = max(steps) if steps else 0.0
        calls = window.goto_calls
        dispatch_ok = (len(calls) == 1
                       and calls[0].get("tick") == gt_start
                       and calls[0].get("phase") == "goto"
                       and list(calls[0].get("dest") or []) == [int(dest[0]),
                                                                int(dest[1])])
        add("goto_arrives_without_snap",
            {"dest": [int(dest[0]), int(dest[1])], "max_end_distance": 12.0,
             "min_pre_distance": 100.0, "max_subsequent_step": 15.0,
             "max_first_step": 20.0, "goto_calls": 1,
             "dispatch": {"tick": gt_start, "dest": [int(dest[0]), int(dest[1])]}},
            {"pre_distance": native_r6(start_d),
             "end_distance": native_r6(end_d) if end_d is not None else None,
             "max_subsequent_step": native_r6(max_step),
             "first_step": native_r6(first_step) if first_step is not None else None,
             "goto_calls": len(calls),
             "dispatch_ok": dispatch_ok},
            0.0,
            pre is not None and start is not None and end is not None
            and start_d >= 100.0 and end_d is not None and end_d <= 12.0
            and first_step is not None and first_step <= 20.0
            and max_step <= 15.0 and dispatch_ok)

    # B-02: on the map the engine camera target must track the actor's engine
    # Z as well (plateau, descent, floor); a frozen target fails on the Z
    # delta.  Rows around an explicit camera re-submit (rotation change) are
    # excluded: the engine re-seeds the camera height for a tick or two.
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
            follow_bad.append({"tick": ticks[index]["index"], "target": target,
                               "want_xy": [native_r6(prev["x"]), native_r6(-prev["y"])]})
        settling = (index in rot_changes or (index - 1) in rot_changes
                    or (index - 2) in rot_changes)
        if index >= 2 and not settling:
            dz = target[2] - prev["z"]
            if base_dz is None:
                base_dz = dz
            elif abs(dz - base_dz) > 2.0:
                follow_bad.append({"tick": ticks[index]["index"],
                                   "target_z": target[2], "actor_z": prev["z"],
                                   "dz": native_r6(dz),
                                   "base_dz": native_r6(base_dz)})
    plateau_ok = (max_target_z is not None
                  and max_target_z >= plateau["z"] + window.cam_look_height - 2.0)
    add("camera_target_follows_actor",
        {"target": "previous update actor (x, -y, z) + constant height",
         "tolerance": 2.0, "min_base_dz": native_r6(window.cam_look_height - 2.0),
         "max_target_z_at_least": native_r6(plateau["z"] + window.cam_look_height - 2.0)},
        {"checked": max(0, len(ticks) - 2),
         "base_dz": native_r6(base_dz) if base_dz is not None else None,
         "max_target_z": max_target_z,
         "bad_ticks": follow_bad[:4]}, 2.0,
        len(ticks) > 2 and base_dz is not None
        and base_dz >= window.cam_look_height - 2.0 and plateau_ok
        and not follow_bad)

    # B-02: the same key ("up") drives the actor along the camera yaw: with the
    # camera at 0 it moves one way, after the 180 degree orbit it moves the
    # opposite way on the map.
    pa = disp(rows("hold_plateau"))
    aw = disp(rows("hold_away"))
    steer_dot = None
    if pa is not None and aw is not None:
        da = math.hypot(pa[0], pa[1])
        db = math.hypot(aw[0], aw[1])
        if da > 0.0 and db > 0.0:
            steer_dot = (pa[0] * aw[0] + pa[1] * aw[1]) / (da * db)
    rc_rows = rows("rotate_cam")
    steer_rot_ok = (bool(rc_rows)
                    and abs(rc_rows[-1]["camera"]["params"][2] - 180.0) <= 0.5)
    add("camera_relative_steer",
        {"key": "up", "camera_rotation": [0.0, 180.0], "max_direction_dot": -0.5},
        {"direction_dot": native_r6(steer_dot) if steer_dot is not None else None,
         "orbit_end": rc_rows[-1]["camera"]["params"][2] if rc_rows else None},
        0.0, steer_dot is not None and steer_dot <= -0.5 and steer_rot_ok)

    offline_bad = [r["index"] for r in ticks if r["offline"]["connected"] != 0]
    add("offline_not_connected", {"connected": 0},
        {"bad_ticks": offline_bad}, 0, bool(ticks) and not offline_bad)

    add("tick_counts",
        {"ticks": len(window.plan), "updates": len(window.plan),
         "captures": len(window.sequence.get("captures", []))},
        {"ticks": len(ticks), "updates": window.updates,
         "captures": window.captures}, 0,
        len(ticks) == len(window.plan) and window.updates == len(window.plan)
        and window.captures == len(window.sequence.get("captures", [])))

    checkpoints = {}
    for phase_id in [str(p["id"]) for p in window.sequence["phases"]]:
        rows_p = rows(phase_id)
        if not rows_p:
            continue
        rec = rows_p[-1]
        d = disp(rows_p)
        checkpoints[phase_id] = {
            "tick": rec["index"],
            "actor": dict(rec["actor"]),
            "camera": dict(rec["camera"]),
            "engine_time": rec["engine_time"],
            "displacement": [native_r6(d[0]), native_r6(d[1])] if d else None,
        }

    native_anim_assertions(ticks, window.sequence, add)
    native_render_assertion(window, add)

    failed = [a["name"] for a in assertions if not a["pass"]]
    doc = {
        "schema": NATIVE_TRACE_SCHEMA,
        "scenario": window.scenario,
        "sequence": {"id": window.sequence_meta.get("id", ""),
                     "sha256": window.sequence_meta.get("sha256", ""),
                     "bytes": window.sequence_meta.get("bytes", 0)},
        "actor": {"vid": window.vid, "spawn": [native_r6(spawn[0]), native_r6(spawn[1]),
                                               native_r6(spawn[2])],
                  "race": 0,
                  "path": "background.Initialize/LoadMap + chrmgr.CreateRace/SelectRace/"
                          "LoadLocalRaceData + chr.CreateInstance"},
        "camera": {"distance": native_r6(window.cam_distance),
                   "pitch": native_r6(window.cam_pitch),
                   "height": native_r6(window.cam_look_height)},
        "map": {"name": mcfg["name"], "block": block,
                "tile": list(mcfg.get("tile", [0, 0])),
                "plateau": mcfg["plateau"], "wall": mcfg["wall"],
                "probes": window.map_probe or {}},
        "goto": window.goto_calls,
        "framebuffer": [int(window.framebuffer[0]), int(window.framebuffer[1])],
        "counts": {"ticks": len(ticks), "plan": len(window.plan),
                   "updates": window.updates, "renders": window.renders,
                   "renders_unowned": window.unowned_renders,
                   "captures": window.captures,
                   "captures_requested": window.captures_requested,
                   "captures_completed": window.captures,
                   "captures_missed": len(window.capture_misses)},
        "checkpoints": checkpoints,
        "captures": window.capture_log,
        "ticks": ticks,
        "assertions": assertions,
        "exit": {"reason": window.exit_reason, "failed": failed},
    }
    state_dir = os.path.join(TESTROOM_RUN_DIR, TESTROOM_STATE_DIR)
    if not os.path.isdir(state_dir):
        os.makedirs(state_dir)
    path = os.path.join(state_dir, window.scenario + ".json")
    handle = open(path, "wb")
    try:
        handle.write(json.dumps(doc, sort_keys=True, indent=1))
        handle.write(chr(10))
    finally:
        handle.close()
    print("NATIVE trace scenario=%s path=%s ticks=%d assertions=%d failed=%s reason=%s"
          % (window.scenario, path, len(ticks), len(assertions),
             ",".join(failed) or "-", window.exit_reason))
    return failed


def native_render_scene():
    """Render phase of the native scene: the 3D pass and nothing else."""
    grp.SetInterfaceRenderState()
    grp.SetDiffuseColor(BG_COLOR[0], BG_COLOR[1], BG_COLOR[2], 1.0)
    grp.RenderBar(-1, -1, NATIVE_SCREEN_W + 2, NATIVE_SCREEN_H + 2)
    grp.ClearDepthBuffer()
    grp.PushState()
    grp.SetGameRenderState()
    grp.SetPerspective(45.0, float(NATIVE_SCREEN_W) / float(NATIVE_SCREEN_H),
                       100.0, 6000.0)
    grp.PushState()
    grp.PopState()
    grp.SetOmniLight()
    charmod.Deform()
    charmod.Render()
    grp.PopState()
    grp.SetInterfaceRenderState()


class NativeActorGuard(object):
    """B-02: teardown ownership covering CreateInstance.

    `created_now` is called by native_boot_actor immediately after the engine
    CreateInstance call returns and BEFORE any other bootstrap step, so the
    actor is owned from the moment it exists.  `release` is idempotent: it
    releases held input first (while the character/text-tail systems are still
    alive) and then deletes the instance exactly once, printing the teardown
    record ("NATIVE teardown created=.. deleted=.. has_after=..") for the
    negative-control assertions.
    """

    def __init__(self):
        self.created = False
        self.deleted = 0

    def created_now(self):
        self.created = True

    def release(self, scene=None):
        if scene is not None:
            try:
                scene.input.clear()
                scene.input.sync()
            except Exception:
                pass
        if self.created and self.deleted == 0:
            charmod.DeleteInstance(NATIVE_VID)
            self.deleted = 1
        print("NATIVE teardown created=%d deleted=%d has_after=%d"
              % (1 if self.created else 0, self.deleted,
                 int(charmod.HasInstance(NATIVE_VID))))


def native_boot_actor(spawn, on_created=None):
    """Race/model/motion registration and the single actor instance.

    `on_created` is invoked right after charmod.CreateInstance returns, before
    SelectInstance and the position/facing setup, so the caller's teardown
    guard covers the whole partial-bootstrap window (B-02).
    OPENMT2_TESTROOM_FAIL_AFTER_CREATE="after_create"|"after_select" is the
    negative-control failure injection: the actor must still be deleted.
    """
    chrmgr.CreateRace(0)
    chrmgr.SelectRace(0)
    chrmgr.LoadLocalRaceData(NATIVE_MSM)
    chrmgr.RegisterMotionMode(charmod.MOTION_MODE_GENERAL)
    chrmgr.RegisterMotionData(charmod.MOTION_MODE_GENERAL, charmod.MOTION_WAIT,
                              NATIVE_ENV[0][1], 100)
    chrmgr.RegisterMotionData(charmod.MOTION_MODE_GENERAL, charmod.MOTION_WALK,
                              NATIVE_ENV[1][1], 100)
    chrmgr.RegisterMotionData(charmod.MOTION_MODE_GENERAL, charmod.MOTION_RUN,
                              NATIVE_ENV[2][1], 100)
    charmod.CreateInstance(NATIVE_VID, {})
    if on_created is not None:
        on_created()
    fault = testroom_env("FAIL_AFTER_CREATE", "")
    if fault == "after_create":
        raise RuntimeError("native: injected failure right after CreateInstance")
    if not charmod.HasInstance(NATIVE_VID):
        raise RuntimeError("native: actor %d was not created" % NATIVE_VID)
    charmod.SelectInstance(NATIVE_VID)
    if fault == "after_select":
        raise RuntimeError("native: injected failure right after SelectInstance")
    charmod.SetPixelPosition(spawn[0], spawn[1], spawn[2])
    charmod.SetDirection(charmod.DIR_NORTH)
    player.SetMainCharacterIndex(NATIVE_VID)


def native_run():
    seq_name = TESTROOM_SEQUENCE
    sequence, meta = native_read_sequence(seq_name)
    spawn_cfg = sequence.get("actor", {}).get("spawn", list(NATIVE_SPAWN))
    spawn = (float(spawn_cfg[0]), float(spawn_cfg[1]),
             float(spawn_cfg[2]) if len(spawn_cfg) > 2 else 0.0)
    app.Create("OpenMT2 Testroom Native", NATIVE_SCREEN_W, NATIVE_SCREEN_H, 1)
    wndMgr.SetScreenSize(NATIVE_SCREEN_W, NATIVE_SCREEN_H)
    map_cfg = sequence.get("map")
    map_probe = None
    if map_cfg is not None:
        if not isinstance(map_cfg, dict) or not isinstance(map_cfg.get("name"), basestring):
            raise RuntimeError("native: map section needs a relative name")
        # P3-1/R10 C: background.Initialize + LoadMap after app creation and
        # BEFORE the actor exists.  LoadMap hides failures, so the scenario
        # only relies on observable map behaviour (height, block, probes).
        import background
        background.Initialize()
        background.LoadMap(str(map_cfg["name"]), spawn[0], spawn[1], 0.0)
        probes = map_cfg.get("probes", {})
        map_probe = {}
        for label in sorted(probes.keys()):
            probe = probes[label]
            map_probe[label] = [int(probe[0]), int(probe[1]),
                                native_r6(background.GetHeight(float(probe[0]),
                                                               float(probe[1])))]
        print("NATIVE map name=%s probes=%s" % (map_cfg["name"], str(map_probe)))
    guard = NativeActorGuard()
    scene = None
    try:
        # B-02 cleanup ownership: the guard records the actor immediately
        # after CreateInstance (created_now) and every path after that,
        # including a failure in SelectInstance or the camera/window setup
        # before app.Loop, runs through this finally.
        native_boot_actor(spawn, on_created=guard.created_now)
        cam_cfg = sequence.get("camera", {})
        distance = float(cam_cfg.get("distance", 700.0))
        pitch = float(cam_cfg.get("pitch", 24.0))
        look_height = float(cam_cfg.get("height", 95.0))
        app.SetCamera(distance, pitch, 0.0, look_height)
        scene = NativeScene(sequence, meta, distance, pitch, look_height,
                            spawn=spawn, map_cfg=map_cfg, map_probe=map_probe)
        screen = (wndMgr.GetScreenWidth(), wndMgr.GetScreenHeight())
        win = (wndMgr.GetWindowWidth(scene.hWnd), wndMgr.GetWindowHeight(scene.hWnd))
        scene.framebuffer = (screen[0], screen[1])
        print("NATIVE init actor=%d spawn=%s model=%s motions=%s screen=%s window=%s"
              % (NATIVE_VID, str(spawn), NATIVE_MSM,
                 ",".join(NATIVE_ENV[i][1] for i in range(len(NATIVE_ENV))),
                 str(screen), str(win)))
        if screen != (NATIVE_SCREEN_W, NATIVE_SCREEN_H):
            raise RuntimeError("native: wndMgr screen size %s is not %dx%d"
                               % (str(screen), NATIVE_SCREEN_W, NATIVE_SCREEN_H))
        if win != (NATIVE_SCREEN_W, NATIVE_SCREEN_H):
            raise RuntimeError("native: window size %s is not %dx%d"
                               % (str(win), NATIVE_SCREEN_W, NATIVE_SCREEN_H))
        app.Loop()
    finally:
        guard.release(scene)
    if guard.created and guard.deleted != 1:
        raise RuntimeError("native: actor teardown did not delete exactly once (deleted=%d)"
                           % guard.deleted)
    print("NATIVE done ticks=%d renders=%d updates=%d captures=%d requested=%d "
          "completed=%d missed=%d reason=%s"
          % (scene.tick, scene.renders, scene.updates, scene.captures,
             scene.captures_requested, scene.captures, len(scene.capture_misses),
             scene.exit_reason))


# --- live (interactive) native 3C mode: same actor, camera and DIK adapter --
NATIVE_LIVE_MAP = "pack/testroom/map"
NATIVE_LIVE_SPAWN = (4000, 18250, 0)
NATIVE_LIVE_DISTANCE = 700.0
NATIVE_LIVE_PITCH = 24.0
NATIVE_LIVE_HEIGHT = 95.0


class NativeLiveScene(object):
    """Native 3C live scene: window callbacks feed the shared input adapter,
    OnUpdate runs the gameplay step once per update, OnRender only draws
    (plus the bounded-smoke capture when OPENMT2_TESTROOM_TICKS/SHOT are set)."""

    def __init__(self, distance, pitch, look_height):
        self.hWnd = wndMgr.Register(self, "GAME")
        wndMgr.SetName(self.hWnd, "R10Native3CLive")
        wndMgr.SetWindowPosition(self.hWnd, 0, 0)
        wndMgr.SetWindowSize(self.hWnd, NATIVE_SCREEN_W, NATIVE_SCREEN_H)
        wndMgr.Show(self.hWnd)
        self.vid = NATIVE_VID
        self.cam_distance = distance
        self.cam_pitch = pitch
        self.cam_rotation = 0.0
        self.cam_look_height = look_height
        self.input = NativeInputAdapter()
        self.drag = False
        self.drag_x = 0
        self.drag_y = 0
        self.tick = 0
        self.updates = 0
        self.renders = 0
        self.captures = 0
        self.key_events = 0
        self.focus_lost = 0
        self.quit = False
        self.exit_requested = False
        self.exit_reason = "window"
        self.shot_tick = TESTROOM_TICKS - 1 if (TESTROOM_SHOT and TESTROOM_TICKS > 0) else None
        self.shot_taken = False
        self.captures_requested = 1 if self.shot_tick is not None else 0
        self.framebuffer = (NATIVE_SCREEN_W, NATIVE_SCREEN_H)

    def _edge(self, key, down):
        # physical DIK in, logical action derived by the adapter (an action
        # stays held while ANY of its DIKs is down)
        if self.input.logical_for_dik(key) is None:
            return False
        if down:
            self.input.press_dik(key)
        else:
            self.input.release_dik(key)
        self.key_events += 1
        return True

    def OnKeyDown(self, key):
        if int(key) == app.DIK_ESCAPE:
            self.quit = True
            return True
        self._edge(int(key), True)
        return True

    def OnKeyUp(self, key):
        self._edge(int(key), False)
        return True

    def OnMouseLeftButtonDown(self):
        mx, my = wndMgr.GetMousePosition()
        self.drag = True
        self.drag_x = mx
        self.drag_y = my
        return True

    def OnMouseLeftButtonUp(self):
        self.drag = False
        return True

    def OnFocusLost(self):
        self.focus_lost += 1
        self.drag = False
        self.input.clear()
        self.input.sync()
        return True

    def OnUpdate(self):
        if self.exit_requested:
            return
        if self.quit:
            self.exit_requested = True
            self.exit_reason = "escape"
            self.input.clear()
            self.input.sync()
            return
        if TESTROOM_TICKS > 0 and self.tick >= TESTROOM_TICKS:
            self.exit_requested = True
            self.exit_reason = "ticks"
            self.input.clear()
            self.input.sync()
            return
        self.input.sync()
        if self.drag:
            mx, my = wndMgr.GetMousePosition()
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
            self.cam_rotation = testroom_wrap_angle(self.cam_rotation)
            app.SetCamera(self.cam_distance, self.cam_pitch, self.cam_rotation,
                          self.cam_look_height)
        app.UpdateGame()
        self.updates += 1
        self.tick += 1

    def OnRender(self):
        self.renders += 1
        native_render_scene()
        if (self.shot_tick is not None and not self.shot_taken
                and self.shot_tick <= self.tick - 1):
            app.Screenshot(str(TESTROOM_SHOT))
            self.shot_taken = True
            self.captures += 1
        if self.exit_requested:
            app.Exit()


def native_interactive_run():
    """OPENMT2_TESTROOM_MODE=native-interactive: live native 3C scene on the
    synthetic map with native movement/camera (WASD/arrows, mouse drag orbit,
    Esc quit; no run modifier: Shift is not on the native DIK route)."""
    map_name = testroom_env("MAP", NATIVE_LIVE_MAP)
    spawn = NATIVE_LIVE_SPAWN
    app.Create("OpenMT2 Testroom Native 3C", NATIVE_SCREEN_W, NATIVE_SCREEN_H, 1)
    wndMgr.SetScreenSize(NATIVE_SCREEN_W, NATIVE_SCREEN_H)
    import background
    background.Initialize()
    background.LoadMap(str(map_name), spawn[0], spawn[1], 0.0)
    guard = NativeActorGuard()
    scene = None
    try:
        # B-02: teardown ownership starts at CreateInstance (guard.created_now)
        native_boot_actor(spawn, on_created=guard.created_now)
        app.SetCamera(NATIVE_LIVE_DISTANCE, NATIVE_LIVE_PITCH, 0.0,
                      NATIVE_LIVE_HEIGHT)
        scene = NativeLiveScene(NATIVE_LIVE_DISTANCE, NATIVE_LIVE_PITCH,
                                NATIVE_LIVE_HEIGHT)
        screen = (wndMgr.GetScreenWidth(), wndMgr.GetScreenHeight())
        win = (wndMgr.GetWindowWidth(scene.hWnd), wndMgr.GetWindowHeight(scene.hWnd))
        if screen != (NATIVE_SCREEN_W, NATIVE_SCREEN_H):
            raise RuntimeError("native live: wndMgr screen size %s is not %dx%d"
                               % (str(screen), NATIVE_SCREEN_W, NATIVE_SCREEN_H))
        if win != (NATIVE_SCREEN_W, NATIVE_SCREEN_H):
            raise RuntimeError("native live: window size %s is not %dx%d"
                               % (str(win), NATIVE_SCREEN_W, NATIVE_SCREEN_H))
        print("NATIVE live actor=%d map=%s spawn=%s ticks=%d shot=%s"
              % (NATIVE_VID, map_name, str(spawn), TESTROOM_TICKS, TESTROOM_SHOT or "-"))
        app.Loop()
    finally:
        guard.release(scene)
    if guard.created and guard.deleted != 1:
        raise RuntimeError("native live: actor teardown did not delete exactly once (deleted=%d)"
                           % guard.deleted)
    print("NATIVE live done ticks=%d renders=%d updates=%d captures=%d "
          "requested=%d completed=%d reason=%s key_events=%d focus_lost=%d"
          % (scene.tick, scene.renders, scene.updates, scene.captures,
             scene.captures_requested, scene.captures,
             scene.exit_reason, scene.key_events, scene.focus_lost))



def native_probe():
    """P3-1/R10 S3c probe (N-06 getter bounds + B-02 adapter alias stub).

    Boots the native actor without a sequence.  N-06 getter contract probe:
    before any UpdateGame/Deform chr.GetBonePosition returns the engine's
    initialized zero pose (0, 0, 0), not None; 99, -1, unknown bone, 2**31,
    2**32, -2**32 and a missing bone name return None (2**32 must not alias
    model 0 after Deform); float/None/string/bool arguments and missing
    arguments raise TypeError and leave no pending exception (a valid call
    still works right after); after one UpdateGame + Deform the valid call
    returns a 3-float pose.  It then drives NativeInputAdapter against a
    recording stub: W down, Up down, W up must keep the logical "up" action
    held (no engine write) and only the Up release stops it.  The actor is
    torn down by the guard; prints "NATIVE probe ..." and exits nonzero
    (script exception) on any mismatch.
    """
    spawn = NATIVE_SPAWN
    app.Create("OpenMT2 Testroom Native Probe", NATIVE_SCREEN_W, NATIVE_SCREEN_H, 1)
    wndMgr.SetScreenSize(NATIVE_SCREEN_W, NATIVE_SCREEN_H)
    result = {}

    def call_type(args):
        # ("value", v) or ("typeerror", None); a pending exception would show
        # up as SystemError on the next call and fail the probe
        try:
            return ("value", charmod.GetBonePosition(*args))
        except TypeError:
            return ("typeerror", None)

    guard = NativeActorGuard()
    try:
        native_boot_actor(spawn, on_created=guard.created_now)
        result["before_deform"] = charmod.GetBonePosition(NATIVE_VID, 0, NATIVE_BONE)
        result["large_model"] = charmod.GetBonePosition(NATIVE_VID, 99, NATIVE_BONE)
        result["negative_model"] = charmod.GetBonePosition(NATIVE_VID, -1, NATIVE_BONE)
        result["missing_bone"] = charmod.GetBonePosition(NATIVE_VID, 0, "NoSuchBone")
        result["alias_pre"] = charmod.GetBonePosition(NATIVE_VID, 2 ** 32, NATIVE_BONE)
        result["alias_neg_pre"] = charmod.GetBonePosition(NATIVE_VID, -(2 ** 32), NATIVE_BONE)
        app.UpdateGame()
        charmod.Deform()
        posed = charmod.GetBonePosition(NATIVE_VID, 0, NATIVE_BONE)
        result["posed"] = posed
        # N-06: after Deform model 0 returns a pose, so an aliased 2**32 would
        # be visible as a tuple instead of None; 2**31 and -2**32 likewise.
        result["alias_post"] = charmod.GetBonePosition(NATIVE_VID, 2 ** 32, NATIVE_BONE)
        result["alias_neg_post"] = charmod.GetBonePosition(NATIVE_VID, -(2 ** 32), NATIVE_BONE)
        result["int_max_plus"] = charmod.GetBonePosition(NATIVE_VID, 2 ** 31, NATIVE_BONE)
        # wrong types raise TypeError and leave no pending exception
        bad_types = [("float_model", (NATIVE_VID, 0.5, NATIVE_BONE)),
                     ("float_vid", (0.5, 0, NATIVE_BONE)),
                     ("none_model", (NATIVE_VID, None, NATIVE_BONE)),
                     ("string_model", (NATIVE_VID, "0", NATIVE_BONE)),
                     ("bool_model", (NATIVE_VID, True, NATIVE_BONE)),
                     ("int_bone", (NATIVE_VID, 0, 7)),
                     ("missing_args", (NATIVE_VID, 0))]
        result["bad_types"] = []
        for label, args in bad_types:
            kind, _value = call_type(args)
            result["bad_types"].append([label, kind])
        result["after_type_errors"] = charmod.GetBonePosition(NATIVE_VID, 0, NATIVE_BONE)

        class _Recorder(object):
            def __init__(self):
                self.log = []

            def SetSingleDIKKeyState(self, dik, state):
                self.log.append([int(dik), int(state)])

        rec = _Recorder()
        adapter = NativeInputAdapter(sink=rec)
        edges = []
        adapter.press_dik(app.DIK_W)
        edges.append(adapter.sync())
        adapter.press_dik(app.DIK_UP)
        edges.append(adapter.sync())
        adapter.release_dik(app.DIK_W)
        edges.append(adapter.sync())
        after_w_up = adapter.held_actions()
        adapter.release_dik(app.DIK_UP)
        edges.append(adapter.sync())
        adapter.clear()
        edges.append(adapter.sync())
        result["edges"] = edges
        result["held_after_w_up"] = after_w_up
        result["stub_log"] = rec.log
    finally:
        guard.release(None)
    posed_ok = (isinstance(posed, (list, tuple)) and len(posed) == 3
                and all(isinstance(v, (int, float)) for v in posed))
    alias_ok = (edges == [[["up", 1]], [], [], [["up", 0]], []]
                and after_w_up == ["up"]
                and rec.log == [[int(app.DIK_W), 1], [int(app.DIK_UP), 1],
                                [int(app.DIK_W), 0], [int(app.DIK_UP), 0]])
    # N-06 contract: before any UpdateGame/Deform the engine's initialized
    # (0, 0, 0) pose is returned (not None), never an assert or OOB read.
    before = result["before_deform"]
    before_ok = (isinstance(before, (list, tuple)) and len(before) == 3
                 and all(isinstance(v, (int, float)) and abs(float(v)) < 1e-6
                         for v in before))
    rejected = ("large_model", "negative_model", "missing_bone",
                "alias_pre", "alias_neg_pre", "alias_post", "alias_neg_post",
                "int_max_plus")
    rejected_ok = all(result[k] is None for k in rejected)
    types_ok = all(kind == "typeerror" for _label, kind in result["bad_types"])
    after_ok = (isinstance(result["after_type_errors"], (list, tuple))
                and len(result["after_type_errors"]) == 3)
    teardown_ok = bool(guard.created) and guard.deleted == 1
    ok = (before_ok and rejected_ok and types_ok and after_ok and posed_ok
          and alias_ok and teardown_ok)
    print("NATIVE probe before_deform=%s large_model=%s negative_model=%s "
          "missing_bone=%s alias_2p32_pre=%s alias_2p32_post=%s alias_neg_post=%s "
          "int_max_plus=%s bad_types=%s after_type_errors=%s posed=%s edges=%s "
          "held_after_w_up=%s alias_ok=%d types_ok=%d teardown_ok=%d ok=%d"
          % (str(result["before_deform"]), str(result["large_model"]),
             str(result["negative_model"]), str(result["missing_bone"]),
             str(result["alias_pre"]), str(result["alias_post"]),
             str(result["alias_neg_post"]), str(result["int_max_plus"]),
             str(result["bad_types"]), str(result["after_type_errors"]),
             str(result["posed"]), str(result["edges"]),
             str(result["held_after_w_up"]), 1 if alias_ok else 0,
             1 if types_ok else 0, 1 if teardown_ok else 0, 1 if ok else 0))
    if not ok:
        raise RuntimeError("NATIVE probe failed")
    app.Exit()


def testroom_mode():
    """Entry mode of the pack script.

    OPENMT2_TESTROOM_MODE is the current name; OPENMT2_TESTROOM_MODE is the
    deprecated alias (accepted with a one-line warning on stderr).  An empty
    string means the legacy single-scenario E06 mode.
    """
    return testroom_env("MODE", "")


TESTROOM_MODE = testroom_mode()

if TESTROOM_MODE:
    try:
        if TESTROOM_MODE == "native":
            native_run()
        elif TESTROOM_MODE == "native-interactive":
            native_interactive_run()
        elif TESTROOM_MODE == "native-probe":
            native_probe()
        else:
            testroom_run(TESTROOM_MODE)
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
