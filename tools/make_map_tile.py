#!/usr/bin/env python3
"""Synthetic one-tile outdoor map generator for the testroom pack (P3-1/R10).

Writes two minimal Metin2-layout outdoor maps plus the shared texture set:

    pack/testroom/map        one tile 000000 with an ATTRIBUTE_BLOCK wall strip
    pack/testroom/map_open   byte-identical except the block bit is removed
    pack/testroom/textureset/testroom_texset.txt

Everything is generated: no original game assets, no editor output.  The
geometry (plateau, wall band, spawn corridor) is fixed and shared with
pack/testroom/sequences/c3_native_map*.json and the driver checks.

    python3 tools/make_map_tile.py            # write the committed fixtures
    python3 tools/make_map_tile.py --check    # verify committed fixtures
"""
import argparse
import os
import struct
import sys

# Engine constants (client/src/map/AreaTerrain.cpp, neoeter Terrain.h):
# TERRAIN_SIZE 128 cells * CELLSCALE 200 units = 25600 units per tile edge;
# ATTRMAP 256x256 cells of HALF_CELLSCALE=100 units; heightmap raw grid 131x131
# (3 extra rows/cols, sampled at offset +1); tile splat raw 258x258.
TILE = 128 * 200
HM_X = HM_Y = 131
ATTR_X = ATTR_Y = 256
TILEMAP_X = TILEMAP_Y = 258
WATER_X = WATER_Y = 128
SHADOW_X = SHADOW_Y = 256
ATTR_MAGIC = 2634
WATER_MAGIC = 5426
ATTR_BLOCK = 1

# Layout in pixel units (same coordinate space as chr.GetPixelPosition; the
# testroom scenario spawns at (4000, 18250) and moves north = -y).
PLATEAU = {"x0": 2000, "x1": 6000, "y0": 18000, "y1": 22000, "height": 100}
# Heightmap vertices: world (sx*200, sy*200) = raw[(sy+1)*131 + sx+1].
# Rows 90..109 are y 18000..21800 (ramp 17800..18000 and 21800..22000);
# columns 10..29 are x 2000..5800 (ramp 1800..2000 and 5800..6000).
PLATEAU_VERTICES = {"sx": range(10, 30), "sy": range(90, 110), "height": 100}
# Attribute wall band: full-width strip at y in [16800, 17400) = attr rows
# 168..173.  The block line (south edge of the band) is y = 17400.
WALL = {"y0": 16800, "y1": 17400}
WALL_ATTR_ROWS = range(WALL["y0"] // 100, WALL["y1"] // 100)

TEXSET_REL = "pack/testroom/textureset/testroom_texset.txt"
TEXSET = (
    "TextureSet\tTestroomTileSet\n"
    "TextureCount\t1\n"
    'Texture001\t"pack/testroom/tile.tga"\t1.0\t1.0\t0.0\t0.0\t0\t0\t255\n'
)

MAP_PROPERTY = "ScriptType\tMapProperty\nMapType\tOutdoor\n"
SETTING = (
    "ScriptType\tMapSetting\n"
    "ViewRadius\t1\n"
    "CellScale\t1\n"
    "HeightScale\t1.0\n"
    "MapSize\t1\t1\n"
    'TextureSet\t"textureset/testroom_texset.txt"\n'
    'Environment\t"environment.msenv"\n'
)
ENV_MSENV = "ScriptType\tEnvironment\nReserved\t0\n"
AREA_PROPERTY = "ScriptType\tAreaProperty\nAreaName\tTestroomMapTile\n"
AREA_DATA = "AreaDataFile\tTestroom\nObjectCount\t0\n"
AREA_AMBIENCE = "AreaAmbienceDataFile\tTestroom\nObjectCount\t0\n"


def height_raw():
    values = [0] * (HM_X * HM_Y)
    for sy in PLATEAU_VERTICES["sy"]:
        for sx in PLATEAU_VERTICES["sx"]:
            values[(sy + 1) * HM_X + (sx + 1)] = PLATEAU_VERTICES["height"]
    return struct.pack("<%dH" % len(values), *values)


def attr_atr(block):
    data = bytearray(ATTR_X * ATTR_Y)
    if block:
        for ay in WALL_ATTR_ROWS:
            base = ay * ATTR_X
            for ax in range(ATTR_X):
                data[base + ax] = ATTR_BLOCK
    header = struct.pack("<HHH", ATTR_MAGIC, ATTR_X, ATTR_Y)
    return header + bytes(data)


def tile_raw():
    return bytes([1]) * (TILEMAP_X * TILEMAP_Y)


def water_wtr():
    # One water layer (no cells set). The client loader with layer count 0
    # takes the legacy 16-bit height branch and then re-reads the map (EOF);
    # a single layer exercises the int32 height branch and loads cleanly.
    header = struct.pack("<HHHB", WATER_MAGIC, WATER_X, WATER_Y, 1)
    return header + b"\xff" * (WATER_X * WATER_Y) + struct.pack("<i", 0)


def shadow_raw():
    return b"\xff" * (SHADOW_X * SHADOW_Y * 2)


def map_files(block):
    return {
        "MapProperty.txt": MAP_PROPERTY.encode(),
        "Setting.txt": SETTING.encode(),
        "000000/AreaProperty.txt": AREA_PROPERTY.encode(),
        "000000/AreaData.txt": AREA_DATA.encode(),
        "000000/AreaAmbienceData.txt": AREA_AMBIENCE.encode(),
        "000000/height.raw": height_raw(),
        "000000/attr.atr": attr_atr(block),
        "000000/tile.raw": tile_raw(),
        "000000/water.wtr": water_wtr(),
        "000000/shadowmap.raw": shadow_raw(),
        "regen.txt": b"",
        "environment.msenv": ENV_MSENV.encode(),
    }


def fixtures(root):
    files = {}
    for rel, data in map_files(True).items():
        files["pack/testroom/map/" + rel] = data
    for rel, data in map_files(False).items():
        files["pack/testroom/map_open/" + rel] = data
    files[TEXSET_REL] = TEXSET.encode()
    return {os.path.join(root, rel): data for rel, data in files.items()}


def _walk(root):
    out = []
    for base in ("pack/testroom/map", "pack/testroom/map_open", "pack/testroom/textureset"):
        top = os.path.join(root, base)
        for dirpath, _dirnames, filenames in os.walk(top):
            for name in filenames:
                # the P3-2b terrain fixture shares textureset/ (own generator)
                if name == "fx_terrain_texset.txt":
                    continue
                out.append(os.path.relpath(os.path.join(dirpath, name), root))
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
                print("make_map_tile: %s" % line, file=sys.stderr)
            return 1
        print("make_map_tile: %d files match" % len(want))
        return 0
    for path, data in sorted(want.items()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    print("make_map_tile: wrote %d files under %s" % (len(want), args.root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
