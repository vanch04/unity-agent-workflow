#!/usr/bin/env python3
"""
Unity Agent Workflow v4.4 -- Thin Reusable Blender 5.2+ Headless 3D Asset & 3-LOD FBX Template.

Imports all shared mesh/UV/bake/LOD/studio-render helpers from `scripts/blender/u3d_blender_lib/`
so asset scripts stay compact and never duplicate pipeline boilerplate:
  - `u3d_blender_lib.mesh_ops`      : metric 1 unit = 1 m, pivot Y=0 + -0.40 m skirt, hero bevel, outward normals
  - `u3d_blender_lib.uv_bake`       : non-overlapping UV unwrap + Cycles CPU PBR bake (`_D/_N/_M/_AO`)
  - `u3d_blender_lib.lod_export`    : Tier A-D 3-LOD generation, Unity FBX (`-Z/+Y`), `lod-stats.json`
  - `u3d_blender_lib.studio_render` : 5-view turnaround + 3-LOD wireframe renders + contact sheet

Usage:
    # Copy to `<project>/AgentBuilders/Blender/build_<asset>.py`, override `build_lod0_parts()`, and run:
    blender --background --python scripts/blender/blender_asset_template.py -- \
      --name SM_DemoPedestal --out-dir /tmp/demo_out --tier B --demo [--bake-pbr] [--render-studio]

    # Pure Python logic self-test (runs without Blender):
    python -B scripts/blender/blender_asset_template.py --self-test
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, List

# Ensure sibling `u3d_blender_lib` package is always importable under Blender `--background --python`
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from u3d_blender_lib import lod_export, mesh_ops, studio_render, uv_bake  # noqa: E402


def _self_test_no_blender() -> None:
    cfg = lod_export.compute_lod_targets(2400, "C")
    assert cfg["ratios"] == [1.0, 0.38, 0.16]
    ok, errs = lod_export.validate_lod_stats({
        "tier": "C",
        "lods": [{"level": 0, "triangles": 2400}, {"level": 1, "triangles": 920}, {"level": 2, "triangles": 380}],
        "nonManifoldEdges": 0,
        "degenerateFaces": 0,
        "uvLayerCount": 1,
        "zeroAreaUvFaces": 0,
    })
    assert ok and not errs, errs
    bad_ok, bad_errs = lod_export.validate_lod_stats({
        "tier": "B",
        "lods": [{"level": 0, "triangles": 2400}, {"level": 1, "triangles": 2100}],
        "nonManifoldEdges": 3,
        "degenerateFaces": 0,
        "uvLayerCount": 1,
        "zeroAreaUvFaces": 12,
    })
    assert not bad_ok and len(bad_errs) >= 4, bad_errs
    print("PASS blender_asset_template self-test")


def build_lod0_parts(asset_name: str) -> Any:
    """Override this function in per-asset scripts. Demo builds a stone shrine pedestal with -0.40 m skirt."""
    import bpy

    mat_stone = mesh_ops.ensure_principled_material("M_StonePlinth", (0.46, 0.45, 0.42, 1.0), roughness=0.82)
    mat_trim = mesh_ops.ensure_principled_material("M_CarvedTrim", (0.58, 0.48, 0.32, 1.0), roughness=0.55)

    parts: List[Any] = []
    # 1. Grounded plinth with -0.40 m subterranean skirt
    parts.append(mesh_ops.add_subterranean_skirt(2.6, 2.6, top_z=0.50, skirt_depth=0.40, material=mat_stone, bevel_width=0.05))

    # 2. Fluted central column shaft (Z = 0.48..2.65 m)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.46, depth=2.18, location=(0.0, 0.0, 1.57))
    col = bpy.context.active_object
    mesh_ops.apply_hero_bevel(col, width=0.03, segments=2)
    col.data.materials.append(mat_stone)
    parts.append(col)

    # 3. Sculpted lotus capital crown (Z = 2.60..3.10 m)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.68, location=(0.0, 0.0, 2.82))
    cap = bpy.context.active_object
    cap.scale = (1.0, 1.0, 0.42)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    cap.data.materials.append(mat_trim)
    parts.append(cap)

    return mesh_ops.join_parts_to_hero(parts, f"{asset_name}_LOD0")


def _run_inside_blender(args: argparse.Namespace) -> None:
    mesh_ops.reset_metric_scene()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    lod0 = build_lod0_parts(args.name)
    meta0 = mesh_ops.finalize_topology_and_audit(lod0)
    uv_bake.unwrap_non_overlapping(lod0)
    meta0.update(mesh_ops.audit_uv_coverage(lod0))

    baked_maps: List[str] = []
    if args.bake_pbr:
        baked_maps = uv_bake.bake_cycles_pbr(lod0, out_dir, args.name, size=args.bake_size)

    exported_objs, stats = lod_export.build_and_export_lods(
        lod0=lod0,
        meta0=meta0,
        asset_name=args.name,
        tier=args.tier,
        out_dir=out_dir,
        baked_maps=baked_maps,
    )

    if args.render_studio:
        stats["studioRenders"] = studio_render.render_turnaround_and_lods(
            exported_objs, out_dir, args.name, res_x=args.render_width, res_y=args.render_height
        )
        (out_dir / "lod-stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(stats, indent=2))
    if not stats.get("passed"):
        raise SystemExit(1)


def main() -> None:
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", type=str, default="SM_DemoPedestal")
    parser.add_argument("--out-dir", type=str, default=".")
    parser.add_argument("--tier", choices=["A", "B", "C", "D"], default="B")
    parser.add_argument("--bake-pbr", action="store_true")
    parser.add_argument("--bake-size", type=int, default=512)
    parser.add_argument("--render-studio", action="store_true")
    parser.add_argument("--render-width", type=int, default=512)
    parser.add_argument("--render-height", type=int, default=384)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test_no_blender()
        return

    try:
        import bpy  # noqa: F401
    except ImportError:
        print("ERROR: Run inside Blender headless: blender --background --python scripts/blender/blender_asset_template.py -- --demo --out-dir <dir>")
        raise SystemExit(2)

    _run_inside_blender(args)


if __name__ == "__main__":
    main()
