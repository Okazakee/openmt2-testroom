#!/usr/bin/env python3
"""Deterministic synthetic lighting fixture GR2 pair for the rendering fixtures.

Exact same single-mesh structure as tools/make_synthetic_gr2.py (one model,
one bone Bip01, one rigid PNT332 double-sided quad, material "fxLitMat" with
diffuse texture tile.tga), with one difference: the quad is translated in x
by -210 (``fx_lit.gr2``) or +210 (``fx_unlit.gr2``) so the lighting scenario
can draw the two copies side by side in one frame, one with the engine's
lights enabled (grp.SetOmniLight after grp.SetGameRenderState) and one with
lighting off (interface render state, LIGHTING FALSE).  Every byte is written
by this file, stdlib only, deterministic; original procedural content.
"""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

GR2_MAGIC = bytes((
    0xB8, 0x67, 0xB0, 0xCA, 0xF8, 0x6D, 0xB1, 0x0F,
    0x84, 0x72, 0x8C, 0x7E, 0x5E, 0x19, 0x00, 0x1E,
))
HEADER_SIZE = 68
SECTION_ENTRY_SIZE = 44
SECTION_DATA_START = 112

MODEL_RECORD_SIZE = 84
SKELETON_RECORD_SIZE = 12
BONE_RECORD_SIZE = 156
BONE_BINDING_SIZE = 36
MESH_RECORD_SIZE = 36
VERTEX_DATA_SIZE = 12
VERTEX_SIZE = 32
TOPOLOGY_SIZE = 24
TRI_GROUP_SIZE = 12
MATERIAL_BINDING_SIZE = 4
MATERIAL_RECORD_SIZE = 12
MATERIAL_MAP_SIZE = 8
TEXTURE_RECORD_SIZE = 32

QUAD_HALF = 150.0
TEXTURE = "tile.tga"
UVS = ((0.0, 1.0), (1.0, 1.0), (0.0, 0.0), (1.0, 0.0))
INDICES = (0, 1, 2, 1, 3, 2, 4, 6, 5, 5, 6, 7)
OFFSETS = {
    "fx_lit.gr2": -210.0,
    "fx_unlit.gr2": 210.0,
}


def identity_transform():
    return struct.pack(
        "<I3f4f9f", 7,
        0.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
    )


class Section:
    def __init__(self):
        self.data = bytearray()
        self.relocs = []

    def alloc(self, size, align=4):
        while len(self.data) % align:
            self.data.append(0)
        off = len(self.data)
        self.data += b"\x00" * size
        return off

    def put(self, off, raw):
        self.data[off:off + len(raw)] = raw

    def u32(self, off, *values):
        self.put(off, struct.pack("<%dI" % len(values), *values))

    def i32(self, off, *values):
        self.put(off, struct.pack("<%di" % len(values), *values))

    def f32(self, off, *values):
        self.put(off, struct.pack("<%df" % len(values), *values))

    def string(self, text):
        raw = text.encode("ascii") + b"\x00"
        off = self.alloc(len(raw), 1)
        self.put(off, raw)
        return off

    def pointer(self, off, target):
        self.u32(off, target)
        self.relocs.append((off, target))


def build_payload(cx):
    s = Section()
    type_off = s.alloc(64)
    node_off = s.alloc(16)
    model_array = s.alloc(4)
    model = s.alloc(MODEL_RECORD_SIZE)
    skeleton = s.alloc(SKELETON_RECORD_SIZE)
    bone_array = s.alloc(BONE_RECORD_SIZE)
    mesh_bindings = s.alloc(4)
    mesh = s.alloc(MESH_RECORD_SIZE)
    vertex_data = s.alloc(VERTEX_DATA_SIZE)
    vertices = s.alloc(8 * VERTEX_SIZE)
    topology = s.alloc(TOPOLOGY_SIZE)
    indices = s.alloc(2 * len(INDICES))
    tri_groups = s.alloc(TRI_GROUP_SIZE)
    material_bindings = s.alloc(MATERIAL_BINDING_SIZE)
    material = s.alloc(MATERIAL_RECORD_SIZE)
    material_maps = s.alloc(MATERIAL_MAP_SIZE)
    sub_material = s.alloc(MATERIAL_RECORD_SIZE + 4)
    texture = s.alloc(TEXTURE_RECORD_SIZE)
    bone_binding = s.alloc(BONE_BINDING_SIZE)

    n_models = s.string("Models")
    n_model = s.string("fxLight")
    n_skeleton = s.string("fxLight_skel")
    n_bone = s.string("Bip01")
    n_mesh = s.string("fxLightMesh")
    n_material = s.string("fxLitMat")
    n_sub_material = s.string("fxLitMat.Diffuse")
    n_usage = s.string("Diffuse Color")
    n_texture = s.string(TEXTURE)

    s.i32(type_off, 2)
    s.pointer(type_off + 4, n_models)

    s.u32(node_off, 1)
    s.pointer(node_off + 4, model_array)
    s.pointer(model_array, model)

    s.pointer(model, n_model)
    s.pointer(model + 4, skeleton)
    s.put(model + 8, identity_transform())
    s.u32(model + 76, 1)
    s.pointer(model + 80, mesh_bindings)
    s.pointer(mesh_bindings, mesh)

    s.pointer(skeleton, n_skeleton)
    s.u32(skeleton + 4, 1)
    s.pointer(skeleton + 8, bone_array)
    s.pointer(bone_array, n_bone)
    s.i32(bone_array + 4, -1)
    s.put(bone_array + 8, identity_transform())
    s.f32(bone_array + 76,
          1.0, 0.0, 0.0, 0.0,
          0.0, 1.0, 0.0, 0.0,
          0.0, 0.0, 1.0, 0.0,
          0.0, 0.0, 0.0, 1.0)

    s.pointer(mesh, n_mesh)
    s.pointer(mesh + 4, vertex_data)
    s.pointer(mesh + 16, topology)
    s.u32(mesh + 20, 1)
    s.pointer(mesh + 24, material_bindings)
    s.pointer(material_bindings, material)
    s.u32(mesh + 28, 1)
    s.pointer(mesh + 32, bone_binding)
    s.pointer(bone_binding, n_bone)
    s.f32(bone_binding + 4, cx - QUAD_HALF, -QUAD_HALF, -1.0)
    s.f32(bone_binding + 16, cx + QUAD_HALF, QUAD_HALF, 1.0)

    s.u32(vertex_data, 0)
    s.u32(vertex_data + 4, 8)
    s.pointer(vertex_data + 8, vertices)
    corners = (
        (cx - QUAD_HALF, -QUAD_HALF),
        (cx + QUAD_HALF, -QUAD_HALF),
        (cx - QUAD_HALF, QUAD_HALF),
        (cx + QUAD_HALF, QUAD_HALF),
    )
    for i in range(8):
        vx, vy = corners[i % 4]
        u, v = UVS[i % 4]
        s.f32(vertices + i * VERTEX_SIZE,
              vx, vy, 0.0,
              0.0, 0.0, 1.0,
              u, v)

    s.u32(topology, 1)
    s.pointer(topology + 4, tri_groups)
    s.u32(topology + 8, 0)
    s.u32(topology + 16, len(INDICES))
    s.pointer(topology + 20, indices)
    s.put(indices, struct.pack("<%dH" % len(INDICES), *INDICES))
    s.u32(tri_groups, 0, 0, 4)

    s.pointer(material, n_material)
    s.u32(material + 4, 1)
    s.pointer(material + 8, material_maps)
    s.pointer(material_maps, n_usage)
    s.pointer(material_maps + 4, sub_material)
    s.pointer(sub_material, n_sub_material)
    s.u32(sub_material + 4, 0)
    s.pointer(sub_material + 12, texture)
    s.pointer(texture, n_texture)
    s.u32(texture + 4, 1)
    s.u32(texture + 8, 64, 64)

    return s, type_off, node_off


def build_gr2(cx):
    s, type_off, node_off = build_payload(cx)
    payload = bytes(s.data)
    reloc_off = SECTION_DATA_START + len(payload)
    reloc_bytes = b"".join(
        struct.pack("<III", from_off, 0, to_off) for from_off, to_off in s.relocs
    )
    header = bytearray(HEADER_SIZE)
    header[0:16] = GR2_MAGIC
    struct.pack_into("<I", header, 44, HEADER_SIZE - 32)
    struct.pack_into("<i", header, 48, 1)
    struct.pack_into("<I", header, 52, 0)
    struct.pack_into("<I", header, 56, type_off)
    struct.pack_into("<I", header, 60, 0)
    struct.pack_into("<I", header, 64, node_off)
    entry = bytearray(SECTION_ENTRY_SIZE)
    struct.pack_into("<I", entry, 0, 0)
    struct.pack_into("<I", entry, 4, SECTION_DATA_START)
    struct.pack_into("<I", entry, 8, len(payload))
    struct.pack_into("<I", entry, 12, len(payload))
    struct.pack_into("<I", entry, 28, reloc_off)
    struct.pack_into("<I", entry, 32, len(s.relocs))
    return bytes(header) + bytes(entry) + payload + reloc_bytes


def default_dir():
    return Path(__file__).resolve().parent.parent / "pack" / "testroom"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out-dir", default=str(default_dir()))
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    rc = 0
    for name, cx in sorted(OFFSETS.items()):
        blob = build_gr2(cx)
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
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        print("wrote %s (%d bytes, sha256 %s)"
              % (path, len(blob), hashlib.sha256(blob).hexdigest()))
    return rc


if __name__ == "__main__":
    sys.exit(main())
