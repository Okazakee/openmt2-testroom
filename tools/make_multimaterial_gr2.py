#!/usr/bin/env python3
"""Deterministic synthetic multi-material GR2 for the rendering fixture.

Based on tools/make_synthetic_gr2.py (same single raw section, same
hand-rolled record sizes, same relocation table).  Every byte is written by
this file, stdlib only, deterministic: running twice gives byte-identical
output.

Provenance: 100 % original, procedurally generated.  No Granny SDK, no engine
or game asset; the two textures are the generator-produced fx_red.tga /
fx_cyan.tga (tools/make_fixture_textures.py).

One model, one skeleton (bone Bip01), ONE mesh carrying TWO material bindings
and TWO triangle groups (MaterialIndex 0 -> fxMatRed, MaterialIndex 1 ->
fxMatCyan).  This is the real engine path: CGrannyMesh::LoadMaterials binds
every material of the mesh (neoeter src/model/grn/Mesh.cpp:233) and
LoadTriGroupNodeList maps each triangle group to its MaterialIndex
(Mesh.cpp:160); the renderer draws each tri group with its own material and
texture (ModelInstanceRender.cpp RenderMeshNodeListWithOneTexture).

Geometry: two double-sided quads in the z = 0 plane (left x in [-230,-50],
right x in [50,230], y in [-120,120]); front and back copies with opposite
winding and normal (0, 0, 1), UV maps the full texture on each quad.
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

QUAD_HALF_W = 130.0
QUAD_HALF_H = 120.0
LEFT_CX = -190.0
RIGHT_CX = 190.0
TEX_LEFT = "fx_red.tga"
TEX_RIGHT = "fx_cyan.tga"

UVS = ((0.0, 1.0), (1.0, 1.0), (0.0, 0.0), (1.0, 0.0))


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


def quad_corners(cx):
    """Corner order: 0 bottom-left, 1 bottom-right, 2 top-left, 3 top-right."""
    return (
        (cx - QUAD_HALF_W, -QUAD_HALF_H),
        (cx + QUAD_HALF_W, -QUAD_HALF_H),
        (cx - QUAD_HALF_W, QUAD_HALF_H),
        (cx + QUAD_HALF_W, QUAD_HALF_H),
    )


def all_corners():
    return list(quad_corners(LEFT_CX)) + list(quad_corners(RIGHT_CX))


def build_payload():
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
    n_vertices = 16
    vertices = s.alloc(n_vertices * VERTEX_SIZE)
    topology = s.alloc(TOPOLOGY_SIZE)
    indices = s.alloc(2 * 24)
    tri_groups = s.alloc(2 * TRI_GROUP_SIZE)
    material_bindings = s.alloc(2 * MATERIAL_BINDING_SIZE)
    mat_a = s.alloc(MATERIAL_RECORD_SIZE)
    mat_a_maps = s.alloc(MATERIAL_MAP_SIZE)
    sub_a = s.alloc(MATERIAL_RECORD_SIZE + 4)
    tex_a = s.alloc(TEXTURE_RECORD_SIZE)
    mat_b = s.alloc(MATERIAL_RECORD_SIZE)
    mat_b_maps = s.alloc(MATERIAL_MAP_SIZE)
    sub_b = s.alloc(MATERIAL_RECORD_SIZE + 4)
    tex_b = s.alloc(TEXTURE_RECORD_SIZE)
    bone_binding = s.alloc(BONE_BINDING_SIZE)

    n_models = s.string("Models")
    n_model = s.string("fxMulti")
    n_skeleton = s.string("fxMulti_skel")
    n_bone = s.string("Bip01")
    n_mesh = s.string("fxMultiMesh")
    n_mat_a = s.string("fxMatRed")
    n_sub_a = s.string("fxMatRed.Diffuse")
    n_mat_b = s.string("fxMatCyan")
    n_sub_b = s.string("fxMatCyan.Diffuse")
    n_usage = s.string("Diffuse Color")
    n_tex_a = s.string(TEX_LEFT)
    n_tex_b = s.string(TEX_RIGHT)

    # type tree: { Models } + end member
    s.i32(type_off, 2)
    s.pointer(type_off + 4, n_models)

    # root node
    s.u32(node_off, 1)
    s.pointer(node_off + 4, model_array)
    s.pointer(model_array, model)

    # model
    s.pointer(model, n_model)
    s.pointer(model + 4, skeleton)
    s.put(model + 8, identity_transform())
    s.u32(model + 76, 1)
    s.pointer(model + 80, mesh_bindings)
    s.pointer(mesh_bindings, mesh)

    # skeleton (1 bone)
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

    # mesh: 2 material bindings, 1 bone binding
    s.pointer(mesh, n_mesh)
    s.pointer(mesh + 4, vertex_data)
    s.pointer(mesh + 16, topology)
    s.u32(mesh + 20, 2)
    s.pointer(mesh + 24, material_bindings)
    s.pointer(material_bindings, mat_a)
    s.pointer(material_bindings + 4, mat_b)
    s.u32(mesh + 28, 1)
    s.pointer(mesh + 32, bone_binding)
    s.pointer(bone_binding, n_bone)
    s.f32(bone_binding + 4, -(QUAD_HALF_W + 190.0), -QUAD_HALF_H, -1.0)
    s.f32(bone_binding + 16, QUAD_HALF_W + 190.0, QUAD_HALF_H, 1.0)

    # vertex data: VertexType 0 (written by the reader), count, vertices ptr
    s.u32(vertex_data, 0)
    s.u32(vertex_data + 4, n_vertices)
    s.pointer(vertex_data + 8, vertices)

    # vertices: two quads, each 4 front (normal +z) + 4 back (same normal)
    corners = all_corners()
    for quad in range(2):
        for i in range(8):
            cx, cy = corners[quad * 4 + (i % 4)]
            u, v = UVS[i % 4]
            s.f32(vertices + (quad * 8 + i) * VERTEX_SIZE,
                  cx, cy, 0.0,
                  0.0, 0.0, 1.0,
                  u, v)

    # topology: 2 tri groups
    s.u32(topology, 2)
    s.pointer(topology + 4, tri_groups)
    s.u32(topology + 8, 0)
    s.u32(topology + 16, 24)
    s.pointer(topology + 20, indices)
    left = (0, 1, 2, 1, 3, 2, 4, 6, 5, 5, 6, 7)
    right = tuple(i + 8 for i in left)
    s.put(indices, struct.pack("<24H", *(left + right)))
    # group 0: material 0, triFirst 0, triCount 4
    # group 1: material 1, triFirst 4, triCount 4
    s.u32(tri_groups, 0, 0, 4)
    s.u32(tri_groups + TRI_GROUP_SIZE, 1, 4, 4)

    # material A (fx_red.tga)
    s.pointer(mat_a, n_mat_a)
    s.u32(mat_a + 4, 1)
    s.pointer(mat_a + 8, mat_a_maps)
    s.pointer(mat_a_maps, n_usage)
    s.pointer(mat_a_maps + 4, sub_a)
    s.pointer(sub_a, n_sub_a)
    s.u32(sub_a + 4, 0)
    s.pointer(sub_a + 12, tex_a)
    s.pointer(tex_a, n_tex_a)
    s.u32(tex_a + 4, 1)
    s.u32(tex_a + 8, 64, 64)

    # material B (fx_cyan.tga)
    s.pointer(mat_b, n_mat_b)
    s.u32(mat_b + 4, 1)
    s.pointer(mat_b + 8, mat_b_maps)
    s.pointer(mat_b_maps, n_usage)
    s.pointer(mat_b_maps + 4, sub_b)
    s.pointer(sub_b, n_sub_b)
    s.u32(sub_b + 4, 0)
    s.pointer(sub_b + 12, tex_b)
    s.pointer(tex_b, n_tex_b)
    s.u32(tex_b + 4, 1)
    s.u32(tex_b + 8, 64, 64)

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


def describe(blob):
    return (
        "synthetic multi-material GR2: %d bytes, sha256 %s; 1 model, 1 skeleton "
        "(1 bone), 1 rigid PNT332 mesh (16 vertices, 8 triangles), 2 material "
        "bindings / 2 triangle groups (%s, %s); 1 section"
        % (len(blob), hashlib.sha256(blob).hexdigest(), TEX_LEFT, TEX_RIGHT)
    )


def default_output():
    return (Path(__file__).resolve().parent.parent / "pack" / "testroom"
            / "fx_multi.gr2")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", nargs="?", default=str(default_output()))
    parser.add_argument("--check", action="store_true")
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
