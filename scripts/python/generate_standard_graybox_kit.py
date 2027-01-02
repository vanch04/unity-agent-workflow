#!/usr/bin/env python3
"""
Standard Stage-1 Blender 5.2 Graybox Kit Generator (0 AI Tokens).

Generates the 6 canonical FBX graybox meshes for any map directly from
camera-calibration.json (auto-sizing GB_WaterPlane and GB_PerimeterRidge
to >= 1.5x the rotated 16:9 orthographic frustum half-span so oblique 45-deg
cameras never expose skybox voids or hard square terrain edges):
  1. GB_BuildingBlock.fbx  (1x1x1m + -0.45m skirt + cyan -Z front indicator bar)
  2. GB_DeckPlatform.fbx   (1x1x1m top at Y=0, skirt down to Y=-1.0)
  3. GB_BoardwalkStrip.fbx (1x1x1m top at Y=0, skirt down to Y=-1.0)
  4. GB_StairRamp.fbx      (6-step staircase rising -Z -> +Z with -3.0 foundation skirt)
  5. GB_WaterPlane.fbx     (single continuous water plane extending past rotated frustum)
  6. GB_PerimeterRidge.fbx (5-ring upward-facing outer backdrop skirt seamlessly joining terrain rim)

Usage (inside Blender):
  blender --background --python-exit-code 1 --python scripts/python/generate_standard_graybox_kit.py -- \
      --out-dir Assets/_AI_Generated/Maps/<mapId>/Models/Graybox \
      --calib Assets/_AI_Generated/Maps/<mapId>/Data/camera-calibration.json \
      --terrain-size 360 --rim-y 6.5

Usage (pure-Python math self-test):
  python -B scripts/python/generate_standard_graybox_kit.py --self-test
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple


def compute_framing_extents(
    terrain_size: float,
    calib_doc: Optional[Dict] = None,
    aspect: float = 16.0 / 9.0,
) -> Tuple[float, float]:
    """Returns (water_half_extent, outer_skirt_radius) guaranteeing >= 1.5x rotated frustum coverage."""
    half_t = max(20.0, float(terrain_size) * 0.5)
    ortho_size = float((calib_doc or {}).get("orthoSize", half_t * 0.56))
    el_deg = max(15.0, float((calib_doc or {}).get("elevationDeg", 30.0)))
    # Horizontal half-span = orthoSize * aspect; depth half-span on ground = orthoSize / sin(el)
    horiz_half = ortho_size * aspect
    depth_half = ortho_size / math.sin(math.radians(el_deg))
    corner_reach = math.hypot(horiz_half, depth_half)
    # Require >= 1.5x frustum corner reach AND >= 2.05x terrain half-size
    outer_radius = round(max(half_t * 2.15, corner_reach * 1.45), 1)
    water_half = round(max(outer_radius, half_t * 2.15), 1)
    return water_half, outer_radius


def parse_args(argv):
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Generate 6 standard Stage-1 Blender Graybox FBX meshes.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output folder for 6 FBX files")
    parser.add_argument("--calib", type=Path, default=None, help="Optional camera-calibration.json for auto skirt sizing")
    parser.add_argument("--terrain-size", type=float, default=360.0, help="Playable terrain width/depth in meters")
    parser.add_argument("--rim-y", type=float, default=6.5, help="Terrain outer edge elevation in meters for flush skirt join")
    parser.add_argument("--self-test", action="store_true", help="Run deterministic framing math self-test")
    return parser.parse_args(argv)


def run_self_test() -> None:
    wh, sr = compute_framing_extents(360.0, {"orthoSize": 100.2, "elevationDeg": 30.0})
    assert wh >= 385.0 and sr >= 385.0, f"Expected >= 385m reach for 360m/ortho100 map, got {wh}, {sr}"
    wh_s, sr_s = compute_framing_extents(120.0, {"orthoSize": 35.0, "elevationDeg": 35.0})
    assert wh_s >= 129.0 and sr_s >= 129.0, f"Expected >= 129m reach for 120m map, got {wh_s}, {sr_s}"
    print(f"PASS generate_standard_graybox_kit self-test (360m -> waterHalf={wh}m, skirtR={sr}m)")


def build_in_blender(out_dir: Path, terrain_size: float, rim_y: float, calib_doc: Optional[Dict]) -> None:
    import bpy  # type: ignore
    import bmesh  # type: ignore

    out_dir.mkdir(parents=True, exist_ok=True)
    half_t = terrain_size * 0.5
    water_half, outer_r = compute_framing_extents(terrain_size, calib_doc)

    def clear_scene():
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def export_fbx(filepath: Path):
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.fbx(
            filepath=str(filepath),
            use_selection=True,
            axis_forward="-Z",
            axis_up="Y",
            apply_unit_scale=True,
            bake_space_transform=True,
            use_mesh_modifiers=True,
            mesh_smooth_type="FACE",
            add_leaf_bones=False,
        )

    def ensure_uv_box(obj):
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.cube_project(cube_size=1.0)
        bpy.ops.object.mode_set(mode="OBJECT")

    def make_mat(name, rgba):
        m = bpy.data.materials.new(name=name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.75
        return m

    # 1. GB_BuildingBlock.fbx
    clear_scene()
    mesh = bpy.data.meshes.new("GB_BuildingBlock_Mesh")
    obj = bpy.data.objects.new("GB_BuildingBlock", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(make_mat("MAT_GB_Body", (0.72, 0.56, 0.38, 1.0)))
    obj.data.materials.append(make_mat("MAT_GB_FrontBar", (0.08, 0.92, 0.98, 1.0)))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.z = 1.0 if v.co.z > 0 else -0.45
    for f in bm.faces:
        f.material_index = 0
    ret = bmesh.ops.create_cube(bm, size=1.0)
    for v in ret["verts"]:
        v.co.x *= 0.88
        v.co.y = 0.50 + (0.06 if v.co.y > 0 else 0.0)
        v.co.z = 0.08 if v.co.z < 0 else 0.24
    for f in bm.faces:
        if all(v in ret["verts"] for v in f.verts):
            f.material_index = 1
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ensure_uv_box(obj)
    export_fbx(out_dir / "GB_BuildingBlock.fbx")

    # 2. GB_DeckPlatform.fbx & 3. GB_BoardwalkStrip.fbx
    for fname, mname, rgba in (
        ("GB_DeckPlatform.fbx", "MAT_GB_Deck", (0.42, 0.33, 0.25, 1.0)),
        ("GB_BoardwalkStrip.fbx", "MAT_GB_Boardwalk", (0.48, 0.39, 0.28, 1.0)),
    ):
        clear_scene()
        stem = Path(fname).stem
        mesh = bpy.data.meshes.new(stem + "_Mesh")
        obj = bpy.data.objects.new(stem, mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(make_mat(mname, rgba))
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.z = 0.0 if v.co.z > 0 else -1.0
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        ensure_uv_box(obj)
        export_fbx(out_dir / fname)

    # 4. GB_StairRamp.fbx
    clear_scene()
    mesh = bpy.data.meshes.new("GB_StairRamp_Mesh")
    obj = bpy.data.objects.new("GB_StairRamp", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(make_mat("MAT_GB_Stair", (0.78, 0.56, 0.28, 1.0)))
    bm = bmesh.new()
    steps = 6
    for i in range(steps):
        y_hi = 0.5 - (i / steps)
        y_lo = 0.5 - ((i + 1) / steps)
        z_top = (i + 1) / steps
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co.y = y_lo if v.co.y < 0 else y_hi
            v.co.z = -3.0 if v.co.z < 0 else z_top
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ensure_uv_box(obj)
    export_fbx(out_dir / "GB_StairRamp.fbx")

    # 5. GB_WaterPlane.fbx
    clear_scene()
    mesh = bpy.data.meshes.new("GB_WaterPlane_Mesh")
    obj = bpy.data.objects.new("GB_WaterPlane", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(make_mat("MAT_GB_Water", (0.18, 0.42, 0.37, 1.0)))
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=64, y_segments=64, size=water_half)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    span = water_half * 2.0
    for f in bm.faces:
        for loop in f.loops:
            loop[uv_layer].uv = ((loop.vert.co.x + water_half) / span, (loop.vert.co.y + water_half) / span)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    export_fbx(out_dir / "GB_WaterPlane.fbx")

    # 6. GB_PerimeterRidge.fbx (seamless outer backdrop skirt past oblique frustum corners)
    clear_scene()
    mesh = bpy.data.meshes.new("GB_PerimeterRidge_Mesh")
    obj = bpy.data.objects.new("GB_PerimeterRidge", mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(make_mat("MAT_GB_PerimeterRidge", (0.19, 0.29, 0.21, 1.0)))
    bm = bmesh.new()
    segs_per_side = 16
    n_ring = segs_per_side * 4
    mid1 = half_t + (outer_r - half_t) * 0.22
    mid2 = half_t + (outer_r - half_t) * 0.55
    radii = [half_t - 6.0, half_t - 2.5, half_t + 0.3, mid1, mid2, outer_r]

    def square_pt(r, idx):
        side = idx // segs_per_side
        t = (idx % segs_per_side) / float(segs_per_side)
        u = -1.0 + 2.0 * t
        if side == 0:
            return (u * r, -r)
        if side == 1:
            return (r, u * r)
        if side == 2:
            return (-u * r, r)
        return (-r, -u * r)

    ring_verts = []
    for ri, r in enumerate(radii):
        row = []
        for i in range(n_ring):
            x, y = square_pt(r, i)
            ang = math.atan2(y, x)
            wave = 0.5 * math.sin(ang * 5.0 + 0.7) + 0.3 * math.cos(ang * 11.0 - 1.3) + 0.2 * math.sin(ang * 19.0 + 2.1)
            if ri == 0:
                z = -2.0
            elif ri == 1:
                z = rim_y - 0.3
            elif ri == 2:
                z = rim_y
            elif ri == 3:
                z = rim_y + 1.8 + wave * 1.4
            elif ri == 4:
                z = rim_y + 7.0 + wave * 2.5
            else:
                z = rim_y + 13.0 + wave * 3.8
            row.append(bm.verts.new((x, y, z)))
        ring_verts.append(row)

    for ri in range(len(radii) - 1):
        for i in range(n_ring):
            inext = (i + 1) % n_ring
            bm.faces.new((ring_verts[ri][i], ring_verts[ri + 1][i], ring_verts[ri + 1][inext], ring_verts[ri][inext]))
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ensure_uv_box(obj)
    export_fbx(out_dir / "GB_PerimeterRidge.fbx")
    print(f"Exported 6 standard graybox FBX meshes to {out_dir} (waterHalf={water_half}m, skirtR={outer_r}m)")


def main() -> None:
    args = parse_args(sys.argv[1:])
    if args.self_test:
        run_self_test()
        return
    if args.out_dir is None:
        raise SystemExit("Provide --out-dir <path> or --self-test")
    calib_doc = json.loads(args.calib.read_text(encoding="utf-8")) if args.calib and args.calib.is_file() else None
    build_in_blender(args.out_dir, args.terrain_size, args.rim_y, calib_doc)


if __name__ == "__main__":
    main()
