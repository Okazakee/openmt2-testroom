#!/usr/bin/env python3
"""Synthetic outdoor map fixture for the P3-2b terrain/water renderer checks.

Writes an original, generated one-tile outdoor map plus its two-texture set:

    pack/testroom/fx_terrain/                 one tile 000000, flat floor
    pack/testroom/textureset/fx_terrain_texset.txt
    pack/testroom/fx_terrain_ground.tga       flat (60, 150, 80) 64x64
    pack/testroom/fx_terrain_rock.tga         flat (170, 120, 60) 64x64

Nothing is extracted from any game pack: the tile is a flat floor with a
small plateau, the splat map selects texture 1 on the west two patch columns
and texture 2 on the rest (the split falls on a patch boundary so each
terrain patch is drawn with exactly one texture), and both textures are
single-colour images so the rendered ground colour is exact.

    python3 tools/make_terrain_fixture.py            # write the fixtures
    python3 tools/make_terrain_fixture.py --check    # verify committed files
"""
import argparse
import os
import struct
import sys

# Engine constants (client/src/map/AreaTerrain.cpp, neoeter Terrain.h):
# TERRAIN_SIZE 128 cells * CELLSCALE 200 units = 25600 units per tile edge;
# ATTRMAP 256x256 cells; heightmap raw grid 131x131 (offset +1); tile splat
# raw 258x258 (offset +1); water 128x128; shadowmap raw 256x256 uint16.
TILE = 128 * 200
HM_X = HM_Y = 131
ATTR_X = ATTR_Y = 256
TILEMAP_X = TILEMAP_Y = 258
WATER_X = WATER_Y = 128
SHADOW_X = SHADOW_Y = 256
ATTR_MAGIC = 2634
WATER_MAGIC = 5426

MAP_DIR = "pack/testroom/fx_terrain"
TEXSET_REL = "pack/testroom/textureset/fx_terrain_texset.txt"
GROUND_TGA = "pack/testroom/fx_terrain_ground.tga"
ROCK_TGA = "pack/testroom/fx_terrain_rock.tga"

GROUND_RGB = (60, 150, 80)
ROCK_RGB = (170, 120, 60)
TEX_SIZE = 64

# Splat: cell column x < SPLIT_CELLS is texture 1, the rest texture 2.
# PATCH cells are 8 wide (CTerrainImpl::PATCH_XSIZE), so SPLIT_CELLS must be a
# multiple of 8 for every terrain patch to carry a single texture.
SPLIT_CELLS = 16
# Plateau: cells x in [20, 28), y in [20, 28) raised by PLATEAU_HEIGHT.
PLATEAU = {"x0": 20, "x1": 28, "y0": 20, "y1": 28, "height": 60}

TEXSET = (
    "TextureSet\tTestroomTerrainSet\n"
    "TextureCount\t2\n"
    'Texture001\t"%s"\t1.0\t1.0\t0.0\t0.0\t0\t0\t255\n'
    'Texture002\t"%s"\t1.0\t1.0\t0.0\t0.0\t0\t0\t255\n'
) % (GROUND_TGA, ROCK_TGA)

MAP_PROPERTY = "ScriptType\tMapProperty\nMapType\tOutdoor\n"
SETTING = (
    "ScriptType\tMapSetting\n"
    "ViewRadius\t64\n"
    "CellScale\t1\n"
    "HeightScale\t1.0\n"
    "MapSize\t1\t1\n"
    'TextureSet\t"textureset/fx_terrain_texset.txt"\n'
    'Environment\t"environment.msenv"\n'
)
# Fog is declared but disabled (and pushed out of camera range): the terrain
# splat pass draws patches at/after the fog-near boundary with the fog state
# off, so a near distance beyond the camera range keeps the rendered ground at
# the exact texture colour on every backend.
ENV_MSENV = (
    "ScriptType\tEnvironment\n"
    "Reserved\t0\n"
    "group Fog\n"
    "{\n"
    "\tEnable\t0\n"
    "\tIsDensity\t0\n"
    "\tNearDistance\t20000.0\n"
    "\tFarDistance\t24000.0\n"
    "\tColor\t0.5 0.5 0.5\n"
    "}\n"
)
AREA_PROPERTY = "ScriptType\tAreaProperty\nAreaName\tTestroomTerrainTile\n"
AREA_DATA = "AreaDataFile\tTestroom\nObjectCount\t0\n"
AREA_AMBIENCE = "AreaAmbienceDataFile\tTestroom\nObjectCount\t0\n"


def tga(rgb, size=TEX_SIZE):
    """Uncompressed 24-bit TGA, bottom-left origin, single flat colour."""
    r, g, b = rgb
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0,
                         size, size, 24, 0)
    return header + bytes((b, g, r)) * (size * size)


def height_raw():
    values = [0] * (HM_X * HM_Y)
    for sy in range(PLATEAU["y0"], PLATEAU["y1"]):
        for sx in range(PLATEAU["x0"], PLATEAU["x1"]):
            values[(sy + 1) * HM_X + (sx + 1)] = PLATEAU["height"]
    return struct.pack("<%dH" % len(values), *values)


def attr_atr():
    data = bytearray(ATTR_X * ATTR_Y)
    return struct.pack("<HHH", ATTR_MAGIC, ATTR_X, ATTR_Y) + bytes(data)


def tile_raw():
    """258x258 splat map indexed at (cell + 1): 1 west, 2 east."""
    out = bytearray(TILEMAP_X * TILEMAP_Y)
    for y in range(TILEMAP_Y):
        base = y * TILEMAP_X
        for x in range(TILEMAP_X):
            cell = x - 1
            out[base + x] = 1 if cell < SPLIT_CELLS else 2
    return bytes(out)


def water_wtr():
    # One water layer, no cell set to a water height (0xFF everywhere).
    header = struct.pack("<HHHB", WATER_MAGIC, WATER_X, WATER_Y, 1)
    return header + b"\xff" * (WATER_X * WATER_Y) + struct.pack("<i", 0)


def shadow_raw():
    return b"\xff" * (SHADOW_X * SHADOW_Y * 2)


# Static shadow texture: the terrain shadow pass (client
# src/map/MapOutdoorRenderHTP.cpp, "if (m_rkOwner.m_bDrawShadow &&
# pTerrain->GetShadowTexture())") only runs when the tile carries a shadow
# texture loaded from shadowmap.dds (CTerrain::LoadShadowTexture, client
# src/map/AreaTerrain.cpp).  Without it the whole pass, including the
# character-shadow stage 1, is skipped.  A solid white 256x256 DXT1 tile is
# neutral under the pass's MODULATE static stage (no darkening) while the
# character shadow render target stays visible.
def shadow_dds():
    import struct as _s
    fourcc = b"DXT1"
    header = bytearray()
    header += b"DDS "
    header += _s.pack("<7I", 124, 0x1007 | 0x80000, SHADOW_Y, SHADOW_X,
                      SHADOW_X * SHADOW_Y // 2, 0, 1)
    header += b"\x00" * 44                      # dwReserved1[11]
    header += _s.pack("<2I", 32, 0x4) + fourcc + b"\x00" * 20
    header += _s.pack("<5I", 0x1000, 0, 0, 0, 0)  # caps..reserved2
    assert len(header) == 128, len(header)
    # all-white DXT1 block: colour0 = colour1 = 0xFFFF, 4-bit indices all 0
    block = _s.pack("<HH", 0xFFFF, 0xFFFF) + b"\x00\x00\x00\x00"
    blocks = (SHADOW_X // 4) * (SHADOW_Y // 4)
    return bytes(header) + block * blocks


def map_files(tile_id="000000"):
    return {
        "MapProperty.txt": MAP_PROPERTY.encode(),
        "Setting.txt": SETTING.encode(),
        "regen.txt": b"",
        "environment.msenv": ENV_MSENV.encode(),
        tile_id + "/AreaProperty.txt": AREA_PROPERTY.encode(),
        tile_id + "/AreaData.txt": AREA_DATA.encode(),
        tile_id + "/AreaAmbienceData.txt": AREA_AMBIENCE.encode(),
        tile_id + "/height.raw": height_raw(),
        tile_id + "/attr.atr": attr_atr(),
        tile_id + "/tile.raw": tile_raw(),
        tile_id + "/water.wtr": water_wtr(),
        tile_id + "/shadowmap.raw": shadow_raw(),
        tile_id + "/shadowmap.dds": shadow_dds(),
    }


def fixtures(root):
    files = {}
    for rel, data in map_files().items():
        files[MAP_DIR + "/" + rel] = data
    files[TEXSET_REL] = TEXSET.encode()
    files[GROUND_TGA] = tga(GROUND_RGB)
    files[ROCK_TGA] = tga(ROCK_RGB)
    return {os.path.join(root, rel): data for rel, data in files.items()}


def _walk(root):
    out = []
    for base in (MAP_DIR, TEXSET_REL):
        top = os.path.join(root, base)
        if os.path.isfile(top):
            out.append(base)
            continue
        for dirpath, _dirnames, filenames in os.walk(top):
            for name in filenames:
                out.append(os.path.relpath(os.path.join(dirpath, name), root))
    for extra in (GROUND_TGA, ROCK_TGA):
        if os.path.isfile(os.path.join(root, extra)):
            out.append(extra)
    return out


def main():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=repo, help="repo root (default: this checkout)")
    ap.add_argument("--check", action="store_true",
                    help="verify the committed fixtures instead of writing")
    args = ap.parse_args()
    want = fixtures(args.root)
    if args.check:
        bad = []
        want_rel = set(os.path.relpath(p, args.root) for p in want)
        for path, data in sorted(want.items()):
            rel = os.path.relpath(path, args.root)
            try:
                with open(path, "rb") as handle:
                    have = handle.read()
            except OSError:
                bad.append("%s: missing" % rel)
                continue
            if have != data:
                bad.append("%s: differs from generator output" % rel)
        for extra in sorted(set(_walk(args.root)) - want_rel):
            bad.append("%s: unexpected file" % extra)
        if bad:
            for line in bad:
                print("make_terrain_fixture: %s" % line, file=sys.stderr)
            return 1
        print("make_terrain_fixture: %d files match" % len(want))
        return 0
    for path, data in sorted(want.items()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    print("make_terrain_fixture: wrote %d files under %s" % (len(want), args.root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
