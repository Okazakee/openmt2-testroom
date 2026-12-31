#!/usr/bin/env python3
"""Deterministic synthetic alpha-test (cutout) actor fixture for P3-2a.

Derived from tools/make_actor_gr2.py (same single raw section, same record
sizes, same relocation table; stdlib only, deterministic).  Every byte is
written by this file: 100 % original procedurally generated content.

Outputs:
* ``fx_cutout.gr2`` - an actor-compatible model: the same 2-bone skeleton as
  the E07 actor (``actor_skel``: ``Bip01`` root, ``Bip01_body`` child), one
  rigid PNT332 mesh bound to ``Bip01_body``: one upright double-sided quad in
  the x/z plane, x in [-90, 90], z in [-90, 90].  ONE material named
  ``BlendCutout`` with TWO maps (map 0 "Diffuse Color" -> fx_cutout.tga,
  map 1 "Opacity" -> fx_cutout.tga).  The name prefix ``Blend`` + MapCount 2
  is the engine's own classification for the blend/cutout material type:
  CGrannyMaterial::CreateFromGrannyMaterialPointer (neoeter
  src/model/grn/Material.cpp:225-268) sets m_roImage[0] and m_roImage[1] and
  selects TYPE_BLEND_PNT.  CActorInstanceRender renders that type in its
  opacity pass with the real alpha-test state: ALPHATESTENABLE TRUE,
  ALPHAREF 0, ALPHAFUNC D3DCMP_GREATER (client
  src/game/ActorInstanceRender.cpp:155-164).
* ``fx_cutout.msm`` - the RaceData script pointing at fx_cutout.gr2
  (same 2-line format as pack/testroom/actor.msm).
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

HALF = 90.0
TEXTURE = "fx_cutout.tga"
MATERIAL_NAME = "BlendCutout"

CORNERS = (
    (-HALF, -HALF),
    (HALF, -HALF),
    (-HALF, HALF),
    (HALF, HALF),
)
UVS = ((0.0, 1.0), (1.0, 1.0), (0.0, 0.0), (1.0, 0.0))
INDICES = (0, 1, 2, 1, 3, 2, 4, 6, 5, 5, 6, 7)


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


def build_payload():
    s = Section()
    type_off = s.alloc(64)
    node_off = s.alloc(16)
    model_array = s.alloc(4)
    model = s.alloc(MODEL_RECORD_SIZE)
    skeleton = s.alloc(SKELETON_RECORD_SIZE)
    bone_array = s.alloc(2 * BONE_RECORD_SIZE)
    mesh_bindings = s.alloc(4)
    mesh = s.alloc(MESH_RECORD_SIZE)
    vertex_data = s.alloc(VERTEX_DATA_SIZE)
    vertices = s.alloc(8 * VERTEX_SIZE)
    topology = s.alloc(TOPOLOGY_SIZE)
    indices = s.alloc(2 * len(INDICES))
    tri_groups = s.alloc(TRI_GROUP_SIZE)
    material_bindings = s.alloc(MATERIAL_BINDING_SIZE)
    material = s.alloc(MATERIAL_RECORD_SIZE)
    material_maps = s.alloc(2 * MATERIAL_MAP_SIZE)
    sub_a = s.alloc(MATERIAL_RECORD_SIZE + 4)
    sub_b = s.alloc(MATERIAL_RECORD_SIZE + 4)
    texture = s.alloc(TEXTURE_RECORD_SIZE)
    bone_binding = s.alloc(BONE_BINDING_SIZE)

    n_models = s.string("Models")
    n_model = s.string("fxCutout")
    n_skeleton = s.string("actor_skel")
    n_bone = s.string("Bip01")
    n_bone_body = s.string("Bip01_body")
    n_mesh = s.string("fxCutoutMesh")
    n_material = s.string(MATERIAL_NAME)
    n_sub_a = s.string("BlendCutout.Diffuse")
    n_sub_b = s.string("BlendCutout.Opacity")
    n_usage_diffuse = s.string("Diffuse Color")
    n_usage_opacity = s.string("Opacity")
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
    s.u32(skeleton + 4, 2)
    s.pointer(skeleton + 8, bone_array)
    s.pointer(bone_array, n_bone)
    s.i32(bone_array + 4, -1)
    s.put(bone_array + 8, identity_transform())
    s.f32(bone_array + 76,
          1.0, 0.0, 0.0, 0.0,
          0.0, 1.0, 0.0, 0.0,
          0.0, 0.0, 1.0, 0.0,
          0.0, 0.0, 0.0, 1.0)
    b1 = bone_array + BONE_RECORD_SIZE
    s.pointer(b1, n_bone_body)
    s.i32(b1 + 4, 0)
    s.put(b1 + 8, identity_transform())
    s.f32(b1 + 76,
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
    s.pointer(bone_binding, n_bone_body)
    s.f32(bone_binding + 4, -HALF, -40.0, -HALF)
    s.f32(bone_binding + 16, HALF, 40.0, HALF)

    s.u32(vertex_data, 0)
    s.u32(vertex_data + 4, 8)
    s.pointer(vertex_data + 8, vertices)
    for i in range(8):
        cx, cz = CORNERS[i % 4]
        u, v = UVS[i % 4]
        cy = -0.5 if i < 4 else 0.5
        nz = -1.0 if i < 4 else 1.0
        s.f32(vertices + i * VERTEX_SIZE,
              cx, cy, cz,
              0.0, nz, 0.0,
              u, v)

    s.u32(topology, 1)
    s.pointer(topology + 4, tri_groups)
    s.u32(topology + 8, 0)
    s.u32(topology + 16, len(INDICES))
    s.pointer(topology + 20, indices)
    s.put(indices, struct.pack("<%dH" % len(INDICES), *INDICES))
    s.u32(tri_groups, 0, 0, 4)

    # material: MapCount 2 (diffuse + opacity) -> TYPE_BLEND_PNT
    s.pointer(material, n_material)
    s.u32(material + 4, 2)
    s.pointer(material + 8, material_maps)
    s.pointer(material_maps, n_usage_diffuse)
    s.pointer(material_maps + 4, sub_a)
    s.pointer(material_maps + MATERIAL_MAP_SIZE, n_usage_opacity)
    s.pointer(material_maps + MATERIAL_MAP_SIZE + 4, sub_b)
    for sub, name_off in ((sub_a, n_sub_a), (sub_b, n_sub_b)):
        s.pointer(sub, name_off)
        s.u32(sub + 4, 0)
        s.pointer(sub + 12, texture)
    s.pointer(texture, n_texture)
    s.u32(texture + 4, 1)
    s.u32(texture + 8, 64, 64)

    return s, type_off, node_off


def build_gr2():
    s, type_off, node_off = build_payload()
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


def build_msm():
    return (
        "ScriptType\tRaceData\n"
        "BaseModelFileName\t\"pack/testroom/fx_cutout.gr2\"\n"
    ).encode("ascii")


def default_dir():
    return Path(__file__).resolve().parent.parent / "pack" / "testroom"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out-dir", default=str(default_dir()))
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    outputs = (("fx_cutout.gr2", build_gr2()), ("fx_cutout.msm", build_msm()))
    rc = 0
    for name, blob in outputs:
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
