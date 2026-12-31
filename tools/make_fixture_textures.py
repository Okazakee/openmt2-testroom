#!/usr/bin/env python3
"""Deterministic synthetic TGA textures for the rendering fixtures.

Every byte is written by this file (stdlib only, no randomness, no clock).
Running it twice produces byte-identical output.  All four textures are
64x64 uncompressed 32-bit BGRA TGA (top-left origin, 8 alpha bits); they are
original, procedurally generated content: no game or third-party asset.

* fx_red.tga      solid (200, 40, 40, 255)  - multi-material fixture, material A
* fx_cyan.tga     solid (40, 180, 220, 255) - multi-material fixture, material B
* fx_cutout.tga   RGB (255, 80, 80) everywhere; binary alpha: 255 inside the
                  central 32x32 texel square (16..47), 0 outside.  The colour
                  is identical on both sides of the mask so a renderer that
                  ignores alpha test shows a full red quad (diagnostic).
* fx_blend.tga    solid (240, 180, 60, 128) - alpha-blend fixture (50.2 % alpha)

Regenerate:  python3 tools/make_fixture_textures.py [--check]
"""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

SIZE = 64


def tga_bytes(pixel_fn):
    header = struct.pack(
        "<BBBHHBHHHHBB",
        0, 0, 2,        # no id, no colour map, uncompressed true-colour
        0, 0, 0,
        0, 0,
        SIZE, SIZE,
        32, 0x28,       # 32 bpp, top-left origin, 8 alpha bits
    )
    body = bytearray()
    for y in range(SIZE):
        for x in range(SIZE):
            r, g, b, a = pixel_fn(x, y)
            body += bytes((b, g, r, a))
    return header + bytes(body)


def solid(colour):
    return lambda x, y: colour


def cutout(x, y):
    inside = 16 <= x < 48 and 16 <= y < 48
    return (255, 80, 80, 255 if inside else 0)


TEXTURES = (
    ("fx_red.tga", solid((200, 40, 40, 255))),
    ("fx_cyan.tga", solid((40, 180, 220, 255))),
    ("fx_cutout.tga", cutout),
    ("fx_blend.tga", solid((240, 180, 60, 128))),
)


def default_dir():
    return Path(__file__).resolve().parent.parent / "pack" / "testroom"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="do not write; verify the existing files match")
    parser.add_argument("--out-dir", default=str(default_dir()))
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    rc = 0
    for name, fn in TEXTURES:
        blob = tga_bytes(fn)
        path = out_dir / name
        if args.check:
            current = path.read_bytes() if path.exists() else None
            if current != blob:
                print("differs: %s (sha256 %s, generator would write %s)"
                      % (path, hashlib.sha256(current).hexdigest() if current is not None else "-",
                         hashlib.sha256(blob).hexdigest()), file=sys.stderr)
                rc = 1
            else:
                print("up to date: %s" % path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        print("wrote %s (%d bytes, sha256 %s)"
              % (path, len(blob), hashlib.sha256(blob).hexdigest()))
    return rc


if __name__ == "__main__":
    sys.exit(main())
