#!/usr/bin/env python3
"""Deterministic synthetic GR2 model generator for the E06 testroom.

The E06 ``model`` scenario needs a real Granny binary, but the test room must
not depend on Metin2 game data.  Every byte of the output is written by this
file using the standard library only: no Granny SDK, no randomness, no clock,
no locale, no hash-order dependence.  Running the script twice produces
byte-identical output.

The file has one raw (uncompressed) section:

* type tree: member type 2 ``Models`` (one model), then GrannyEndMember;
* root node: model count 1, pointer to a one-element model pointer array;
* model ``quad``: identity InitialPlacement, one mesh binding;
* skeleton ``quad_skel``: bone ``Bip01``, identity local transform and
  identity inverse world matrix (rigid mesh, one bone binding);
* mesh ``quadMesh``: rigid (BoneBindingCount 1 -> PNT332 vertices), four
  triangles, one material binding;
* geometry: a double-sided quad in the z = 0 plane, x/y in [-150, 150].
  Two copies of the same four corners are stored, with opposite winding and
  the same normal (0, 0, 1) facing the ui_3d camera, so the drawn quad does
  not depend on the engine's face-culling convention.  UV maps the whole
  ``tile.tga`` checker (u right, v down);
* material ``quadMat``: one map, usage "Diffuse Color", sub-material with
  texture ``tile.tga`` (resolved by the pack, like the texture scenario).

Record sizes match the hand-rolled reader in Gr2Reader.cpp:
  header 68 B (magic 16 B at 0; section-table offset at 44, stored relative to
  byte 32 like the Granny writer does; section count at 48; root type
  section/offset at 52/56; root node section/offset at 60/64); one 44 B
  section entry at 68; payload at 112 (section-relative offsets); relocation
  table (from_off u32, to_section u32, to_off u32) after payload.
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
SECTION_DATA_START = HEADER_SIZE + SECTION_ENTRY_SIZE       # 112

MODEL_RECORD_SIZE = 84
SKELETON_RECORD_SIZE = 12
BONE_RECORD_SIZE = 156
BONE_BINDING_SIZE = 36
MESH_RECORD_SIZE = 36
VERTEX_DATA_SIZE = 12
VERTEX_SIZE = 32                                            # PNT332: 8 floats
TOPOLOGY_SIZE = 24
TRI_GROUP_SIZE = 12
MATERIAL_BINDING_SIZE = 4
MATERIAL_RECORD_SIZE = 12
MATERIAL_MAP_SIZE = 8
TEXTURE_RECORD_SIZE = 32

QUAD_HALF = 150.0
TEXTURE = "tile.tga"

# Corner order: 0 bottom-left, 1 bottom-right, 2 top-left, 3 top-right.
CORNERS = (
    (-QUAD_HALF, -QUAD_HALF),
    (QUAD_HALF, -QUAD_HALF),
    (-QUAD_HALF, QUAD_HALF),
    (QUAD_HALF, QUAD_HALF),
)
UVS = ((0.0, 1.0), (1.0, 1.0), (0.0, 0.0), (1.0, 0.0))

# Front winding: (0,1,2) (1,3,2).  Back copy (vertices 4..7): reversed.
INDICES = (
    0, 1, 2, 1, 3, 2,
    4, 6, 5, 5, 6, 7,
)


def identity_transform():
    """granny_transform (68 B): flags 0x7 (pos + ori + scale/shear), identity."""
    return struct.pack(
        "<I3f4f9f", 7,
        0.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
    )


class Section:
    """One raw GR2 section: payload bytes plus pointer relocations."""

    def __init__(self):
        self.data = bytearray()
        self.relocs = []                                    # (from_off, to_off)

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
        """Pointer slot: section-relative target plus a relocation entry.

        The reader resolves pointers through the relocation table; writing the
        plain offset as well mirrors what the Granny writer emits and keeps
        the file meaningful to a plain structural dump.
        """
        self.u32(off, target)
        self.relocs.append((off, target))


def build_payload():
    s = Section()

    # --- fixed offsets, resolved through relocations ----------------------
    type_off = s.alloc(64)                                  # 2 type members
    node_off = s.alloc(16)                                  # Models member data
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
    sub_material = s.alloc(MATERIAL_RECORD_SIZE + 4)        # Texture ptr @ +12
    texture = s.alloc(TEXTURE_RECORD_SIZE)
    bone_binding = s.alloc(BONE_BINDING_SIZE)

    # --- strings -----------------------------------------------------------
    n_models = s.string("Models")
    n_model = s.string("quad")
    n_skeleton = s.string("quad_skel")
    n_bone = s.string("Bip01")
    n_mesh = s.string("quadMesh")
    n_material = s.string("quadMat")
    n_sub_material = s.string("quadMat.Diffuse")
    n_usage = s.string("Diffuse Color")
    n_texture = s.string(TEXTURE)

    # --- type tree: { Models } + end member --------------------------------
    s.i32(type_off, 2)                                      # GrannyReference
    s.pointer(type_off + 4, n_models)

    # --- root node ----------------------------------------------------------
    s.u32(node_off, 1)
    s.pointer(node_off + 4, model_array)
    s.pointer(model_array, model)

    # --- model: Name, Skeleton, InitialPlacement, MeshBindingCount/Bindings -
    s.pointer(model, n_model)
    s.pointer(model + 4, skeleton)
    s.put(model + 8, identity_transform())
    s.u32(model + 76, 1)
    s.pointer(model + 80, mesh_bindings)
    s.pointer(mesh_bindings, mesh)

    # --- skeleton: Name, BoneCount, Bones -----------------------------------
    s.pointer(skeleton, n_skeleton)
    s.u32(skeleton + 4, 1)
    s.pointer(skeleton + 8, bone_array)

    # --- bone: Name, ParentIndex, LocalTransform, InverseWorld4x4 -----------
    s.pointer(bone_array, n_bone)
    s.i32(bone_array + 4, -1)                               # GrannyNoParentBone
    s.put(bone_array + 8, identity_transform())
    s.f32(bone_array + 76,
          1.0, 0.0, 0.0, 0.0,
          0.0, 1.0, 0.0, 0.0,
          0.0, 0.0, 1.0, 0.0,
          0.0, 0.0, 0.0, 1.0)

    # --- mesh: Name, PrimaryVertexData, PrimaryTopology, material/bone binds -
    s.pointer(mesh, n_mesh)
    s.pointer(mesh + 4, vertex_data)
    s.pointer(mesh + 16, topology)
    s.u32(mesh + 20, 1)                                     # material bindings
    s.pointer(mesh + 24, material_bindings)
    s.pointer(material_bindings, material)
    s.u32(mesh + 28, 1)                                     # bone bindings
    s.pointer(mesh + 32, bone_binding)
    s.pointer(bone_binding, n_bone)
    s.f32(bone_binding + 4, -QUAD_HALF, -QUAD_HALF, -1.0)   # OBBMin
    s.f32(bone_binding + 16, QUAD_HALF, QUAD_HALF, 1.0)     # OBBMax

    # --- vertex data: VertexType (written by the reader), count, vertices ---
    s.u32(vertex_data, 0)
    s.u32(vertex_data + 4, 8)
    s.pointer(vertex_data + 8, vertices)
    for i in range(8):
        cx, cy = CORNERS[i % 4]
        u, v = UVS[i % 4]
        s.f32(vertices + i * VERTEX_SIZE,
              cx, cy, 0.0,                                      # position
              0.0, 0.0, 1.0,                                    # normal
              u, v)                                             # UV

    # --- topology: groups, 16-bit index count 12 + 16-bit index list --------
    # IndexCount (the 32-bit list) stays 0: the reader picks the 16-bit list
    # when IndexCount16 > 0, and 8 vertices fit in 16 bits.
    s.u32(topology, 1)
    s.pointer(topology + 4, tri_groups)
    s.u32(topology + 8, 0)                                  # 32-bit count
    s.u32(topology + 16, len(INDICES))                      # 16-bit count
    s.pointer(topology + 20, indices)
    s.put(indices, struct.pack("<%dH" % len(INDICES), *INDICES))
    # granny_tri_material_group: MaterialIndex @0, TriFirst @4, TriCount @8
    s.u32(tri_groups, 0, 0, 4)

    # --- material: Name, MapCount, Maps; map -> sub-material -> texture ------
    s.pointer(material, n_material)
    s.u32(material + 4, 1)
    s.pointer(material + 8, material_maps)
    s.pointer(material_maps, n_usage)
    s.pointer(material_maps + 4, sub_material)
    s.pointer(sub_material, n_sub_material)
    s.u32(sub_material + 4, 0)                              # no nested maps
    s.pointer(sub_material + 12, texture)
    s.pointer(texture, n_texture)
    s.u32(texture + 4, 1)                                   # TextureType bitmap
    s.u32(texture + 8, 64, 64)                              # Width, Height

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
    # The section-table offset is relative to byte 32 (the reader adds 32):
    # the table itself sits at file offset 68 = 32 + 36.
    struct.pack_into("<I", header, 44, HEADER_SIZE - 32)    # section table
    struct.pack_into("<i", header, 48, 1)                   # section count
    struct.pack_into("<I", header, 52, 0)                   # root type section
    struct.pack_into("<I", header, 56, type_off)            # root type offset
    struct.pack_into("<I", header, 60, 0)                   # root node section
    struct.pack_into("<I", header, 64, node_off)            # root node offset

    entry = bytearray(SECTION_ENTRY_SIZE)
    struct.pack_into("<I", entry, 0, 0)                     # fmt: raw
    struct.pack_into("<I", entry, 4, SECTION_DATA_START)
    struct.pack_into("<I", entry, 8, len(payload))          # compressed size
    struct.pack_into("<I", entry, 12, len(payload))         # uncompressed size
    struct.pack_into("<I", entry, 28, reloc_off)
    struct.pack_into("<I", entry, 32, len(s.relocs))

    return bytes(header) + bytes(entry) + payload + reloc_bytes


def describe(blob):
    relocs = struct.unpack_from("<I", blob, HEADER_SIZE + 32)[0]
    return (
        "synthetic GR2: %d bytes, sha256 %s; 1 model, 1 skeleton (1 bone), "
        "1 rigid PNT332 mesh (8 vertices, 4 triangles), 1 material -> %s; "
        "1 section, %d relocations"
        % (len(blob), hashlib.sha256(blob).hexdigest(), TEXTURE, relocs)
    )


def default_output():
    return Path(__file__).resolve().parent.parent / "pack" / "testroom" / "model.gr2"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", nargs="?", default=str(default_output()),
                        help="output .gr2 path (default: pack/testroom/model.gr2)")
    parser.add_argument("--check", action="store_true",
                        help="do not write; verify the existing file matches")
    args = parser.parse_args(argv)

    blob = build_gr2()
    out = Path(args.output)
    if args.check:
        if not out.exists():
            print("missing: %s" % out, file=sys.stderr)
            return 1
        current = out.read_bytes()
        if current != blob:
            print("differs: %s (sha256 %s, generator would write %s)"
                  % (out, hashlib.sha256(current).hexdigest(),
                     hashlib.sha256(blob).hexdigest()), file=sys.stderr)
            return 1
        print("up to date: %s" % out)
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    print("wrote %s" % out)
    print(describe(blob))
    return 0


if __name__ == "__main__":
    sys.exit(main())
