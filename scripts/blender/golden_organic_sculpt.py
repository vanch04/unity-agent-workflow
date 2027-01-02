#!/usr/bin/env python3
"""
Unity Agent Workflow v4.8 -- Golden Reference Script for `ORGANIC_SCULPT` Hero Statues (`golden_organic_sculpt.py`).

Demonstrates the URP-proven Mobile AAA Organic Sculpt workflow (`L-MESH-14`, `L-MESH-19`) in < 220 lines:
  1. Builds a continuous High-Poly anatomical sculpt using `organic_primitives.add_anatomical_loft` + Subsurf detail.
  2. Retopologizes High-Poly -> clean Low-Poly `LOD0` (`~1,400–1,800` tris) via `lod_export.retopo_highpoly_to_lowpoly`.
  3. Unwraps non-overlapping UVs and bakes 1K `_D/_N/_M/_AO` maps via `uv_bake.bake_selected_to_active_pbr` (respects `U3D_BLENDER_THREADS`).
  4. Paints `CollapsePriority` vertex weights (`0.0` head/silhouette, `1.0` mid-torso) and generates crisp
     `LOD1` (`~650` tris) and `LOD2` (`~280` tris) via `lod_export.make_priority_lods`.
  5. Exports verified multi-LOD FBX (`fbxVerified: true`) + full-res studio sheets.

Usage:
    blender --background --python scripts/blender/golden_organic_sculpt.py -- \
      --name PF_GoldenSerpentSculpt --out-dir /tmp/sculpt_out --tier C --demo [--bake-pbr] [--render-studio]
    python -B scripts/blender/golden_organic_sculpt.py --self-test
"""
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, List

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from u3d_blender_lib import lod_export, mesh_ops, organic_primitives, studio_render, uv_bake  # noqa: E402


def build_highpoly_sculpt(asset_name: str) -> Any:
    """Build a High-Poly rearing coiled serpent sculpture via smooth anatomical loft + Subdivision detail."""
    import bmesh
    import bpy

    mat_hp = mesh_ops.ensure_principled_material(f"M_{asset_name}_HP", (0.34, 0.56, 0.48, 1.0), roughness=0.72)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Continuous S-curved rearing body from coiled tail base (Z=0.18) up to proud hooded head (Z=2.65)
    stations = []
    steps = 22
    for i in range(steps):
        t = i / (steps - 1)
        if t < 0.45:
            u = t / 0.45
            ang = u * math.pi * 1.65
            rad = 0.85 * (1.0 - 0.32 * u)
            x, y, z = rad * math.cos(ang), rad * math.sin(ang), 0.16 + 0.42 * u
            rx = 0.18 + 0.14 * math.sin(u * math.pi)
            ry = rx * 0.85
        elif t < 0.86:
            u = (t - 0.45) / 0.41
            x = 0.36 * math.sin(u * math.pi * 1.15)
            y = -0.35 * u
            z = 0.58 + 1.85 * u
            rx = 0.30 * (1.0 - 0.25 * u) + (0.14 if u > 0.65 else 0.0)
            ry = 0.24 * (1.0 - 0.22 * u)
        else:
            u = (t - 0.86) / 0.14
            x = 0.0
            y = -0.35 - 0.62 * u
            z = 2.43 + 0.14 * math.sin(u * math.pi) - 0.12 * u
            rx = 0.34 * (1.0 - 0.62 * u)
            ry = 0.24 * (1.0 - 0.58 * u)
        stations.append(((x, y, z), rx, ry))

    organic_primitives.add_anatomical_loft(bm, uv_layer, stations, segs=16, dorsal_ridge=0.06)

    # Pair of swept horns emerging cleanly from upper brow
    for side in (-1.0, 1.0):
        horn_st = [
            ((side * 0.16, -0.48, 2.52), 0.055, 0.055),
            ((side * 0.28, -0.22, 2.74), 0.042, 0.042),
            ((side * 0.36, 0.10, 2.98), 0.014, 0.014),
        ]
        organic_primitives.add_anatomical_loft(bm, uv_layer, horn_st, segs=10)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{asset_name}_HP_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    hp = bpy.data.objects.new(f"{asset_name}_HP", mesh)
    bpy.context.collection.objects.link(hp)
    hp.data.materials.append(mat_hp)
    mesh_ops.safe_shade_smooth(hp)

    sub = hp.modifiers.new("SculptSubsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    bpy.ops.object.select_all(action="DESELECT")
    hp.select_set(True)
    bpy.context.view_layer.objects.active = hp
    bpy.ops.object.modifier_apply(modifier=sub.name)
    return hp


def _self_test_no_blender() -> None:
    assert hasattr(lod_export, "retopo_highpoly_to_lowpoly")
    assert hasattr(lod_export, "make_priority_lods")
    assert hasattr(uv_bake, "bake_selected_to_active_pbr")
    assert hasattr(organic_primitives, "paint_collapse_priority_vg")
    print("PASS golden_organic_sculpt self-test")


def _run_inside_blender(args: argparse.Namespace) -> None:
    import bpy

    mesh_ops.reset_metric_scene()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    hp = build_highpoly_sculpt(args.name)
    lp_lod0, _ = lod_export.retopo_highpoly_to_lowpoly(
        hp, f"{args.name}_Sculpt_LOD0", target_tris=args.target_tris, voxel_size=args.voxel_size, smooth_iters=2
    )
    mesh_ops.safe_shade_smooth(lp_lod0)
    uv_bake.unwrap_non_overlapping(lp_lod0, island_margin=0.025)

    baked_maps: List[str] = []
    if args.bake_pbr:
        baked_maps = uv_bake.bake_selected_to_active_pbr(
            hp, lp_lod0, out_dir, args.name, size=args.bake_size, samples=12
        )
    # Remove HP sculpt before LOD generation & FBX export
    bpy.data.objects.remove(hp, do_unlink=True)

    # Protect head/horns (Z > 2.1 m) with weight 0.0; mid-body collapses first in LOD1/LOD2
    organic_primitives.paint_collapse_priority_vg(
        lp_lod0, priority_fn=lambda x, y, z: 0.0 if z > 2.05 else (0.35 if z < 0.35 else 1.0)
    )
    lods_sculpt = lod_export.make_priority_lods(
        lp_lod0, f"{args.name}_Sculpt", lod1_target_tris=args.lod1_tris, lod2_target_tris=args.lod2_tris
    )

    # Grounded stone base plinth (-0.45 m skirt) kept as separate semantic sub-mesh (`subMeshCount == 2`)
    mat_base = mesh_ops.ensure_principled_material(f"M_{args.name}_Plinth", (0.42, 0.44, 0.42, 1.0), roughness=0.84)
    plinth_l0 = mesh_ops.add_subterranean_skirt(2.2, 2.2, top_z=0.22, skirt_depth=0.45, material=mat_base, bevel_width=0.04)
    plinth_l0.name = f"{args.name}_Plinth_LOD0"
    uv_bake.unwrap_non_overlapping(plinth_l0)
    plinth_l1, _ = lod_export.duplicate_decimated_lod(plinth_l0, f"{args.name}_Plinth_LOD1", 0.55)
    plinth_l2, _ = lod_export.duplicate_decimated_lod(plinth_l0, f"{args.name}_Plinth_LOD2", 0.30)

    lod0_parts = [lods_sculpt[0], plinth_l0]
    lod1_parts = [lods_sculpt[1], plinth_l1]
    lod2_parts = [lods_sculpt[2], plinth_l2]
    meta0 = mesh_ops.finalize_submeshes_and_audit(lod0_parts)

    exported_groups, stats = lod_export.build_and_export_lods(
        lod0=lod0_parts,
        meta0=meta0,
        asset_name=args.name,
        tier=args.tier,
        out_dir=out_dir,
        baked_maps=baked_maps,
        lod1_parts=lod1_parts,
        lod2_parts=lod2_parts,
    )

    if args.render_studio:
        stats["studioRenders"] = studio_render.render_turnaround_and_lods(
            exported_groups, out_dir, args.name, res_x=args.render_width, res_y=args.render_height
        )
        (out_dir / "lod-stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(stats, indent=2))
    if not stats.get("passed"):
        raise SystemExit(1)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="PF_GoldenSerpentSculpt")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--tier", choices=["A", "B", "C", "D"], default="C")
    ap.add_argument("--target-tris", type=int, default=1600)
    ap.add_argument("--lod1-tris", type=int, default=660)
    ap.add_argument("--lod2-tris", type=int, default=280)
    ap.add_argument("--voxel-size", type=float, default=0.045)
    ap.add_argument("--bake-pbr", action="store_true")
    ap.add_argument("--bake-size", type=int, default=512)
    ap.add_argument("--render-studio", action="store_true")
    ap.add_argument("--render-width", type=int, default=640)
    ap.add_argument("--render-height", type=int, default=480)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        _self_test_no_blender()
        return
    try:
        import bpy  # noqa: F401
    except ImportError:
        print("ERROR: Run inside Blender headless: blender --background --python scripts/blender/golden_organic_sculpt.py -- --demo --out-dir <dir>")
        raise SystemExit(2)
    _run_inside_blender(args)


if __name__ == "__main__":
    main()
