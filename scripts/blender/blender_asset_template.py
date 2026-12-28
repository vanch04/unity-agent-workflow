#!/usr/bin/env python3
"""
Unity Agent Workflow v4.0 — Reusable Blender 5.2+ Headless 3D Asset & 3-LOD FBX Template.

Enforces the v4.0 100% Blender-Only 3D mesh policy (`u3d-mesh-architecture` / `u3d-foliage-craft`):
  - Metric scale (1 unit = 1 m), pivot at base center (0, 0, 0), subterranean skirt (-0.35..-0.50 m)
  - Clean outward normals, applied transforms (scale = 1,1,1), non-overlapping UV unwrap
  - Optional Cycles CPU PBR bake (`_D.png` Diffuse Color + `_N.png` Tangent Normal + `_AO.png` AO)
  - True 3-LOD generation (`<Name>_LOD0`, `<Name>_LOD1` ~38%, `<Name>_LOD2` ~16%)
  - Single Unity-ready multi-LOD `.fbx` export (`axis_forward='-Z'`, `axis_up='Y'`, `FBX_SCALE_ALL`)
  - Emits raw `lod-stats.json` directly matching Blind QA (`scripts/dispatch/qa-skills/qa-blender-asset.md`)

Usage:
    # Copy to `<project>/AgentBuilders/Blender/build_<asset>.py`, override `build_lod0_parts()`, and run:
    blender --background --python scripts/blender/blender_asset_template.py -- \
      --name SM_DemoPedestal --out-dir /tmp/demo_out --tier B --demo

    # Pure Python logic self-test (runs without Blender):
    python -B scripts/blender/blender_asset_template.py --self-test
"""
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


def compute_lod_targets(lod0_tris: int, tier: str) -> Dict[str, Any]:
    """Compute target triangle ratios per Complexity Tier (A/B/C/D)."""
    t = (tier or "C").upper()
    if t == "A" or lod0_tris < 150:
        return {"tier": "A", "ratios": [1.0], "thresholds": [0.02]}
    if t == "B" or lod0_tris <= 1200:
        return {"tier": "B", "ratios": [1.0, 0.42, 0.18], "thresholds": [0.24, 0.08, 0.02]}
    return {"tier": t, "ratios": [1.0, 0.38, 0.16], "thresholds": [0.28, 0.10, 0.02]}


def validate_lod_stats(stats: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate exported LOD ratios, pivot grounding, and non-manifold counts."""
    errors: List[str] = []
    lods = stats.get("lods") or []
    if not lods:
        return False, ["No LOD meshes exported."]
    l0 = int(lods[0].get("triangles", 0))
    if l0 <= 0:
        errors.append("LOD0 has 0 triangles.")
    if stats.get("nonManifoldEdges", 0) > 0:
        errors.append(f"LOD0 has {stats['nonManifoldEdges']} non-manifold edges.")
    if stats.get("degenerateFaces", 0) > 0:
        errors.append(f"LOD0 has {stats['degenerateFaces']} degenerate zero-area faces.")
    if l0 >= 150 and len(lods) < 2:
        errors.append(f"Tier B/C mesh ({l0} tris) requires >= 2 LODs.")
    if l0 > 1200 and len(lods) < 3:
        errors.append(f"Tier C Hero mesh ({l0} tris) requires 3 LODs.")
    if len(lods) >= 2 and l0 >= 150:
        l1 = int(lods[1].get("triangles", 0))
        if l1 > math.ceil(l0 * 0.65):
            errors.append(f"LOD1 ({l1}t) exceeds 65% of LOD0 ({l0}t).")
    if len(lods) >= 3 and l0 > 1200:
        l2 = int(lods[2].get("triangles", 0))
        if l2 > math.ceil(l0 * 0.25):
            errors.append(f"LOD2 ({l2}t) exceeds 25% of LOD0 ({l0}t).")
    return len(errors) == 0, errors


def _self_test_no_blender() -> None:
    cfg = compute_lod_targets(2400, "C")
    assert cfg["ratios"] == [1.0, 0.38, 0.16]
    ok, errs = validate_lod_stats({
        "lods": [{"level": 0, "triangles": 2400}, {"level": 1, "triangles": 920}, {"level": 2, "triangles": 380}],
        "nonManifoldEdges": 0,
        "degenerateFaces": 0,
    })
    assert ok and not errs, errs
    bad_ok, bad_errs = validate_lod_stats({
        "lods": [{"level": 0, "triangles": 2400}, {"level": 1, "triangles": 2100}],
        "nonManifoldEdges": 3,
        "degenerateFaces": 0,
    })
    assert not bad_ok and len(bad_errs) >= 2, bad_errs
    print("PASS blender_asset_template self-test")


# ---------------------------------------------------------------------------
# Blender 5.2+ Headless Execution Pipeline (imported only inside Blender)
# ---------------------------------------------------------------------------
def _run_inside_blender(args: argparse.Namespace) -> None:
    import bmesh
    import bpy
    from mathutils import Vector

    def reset_scene() -> None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.scale_length = 1.0

    def ensure_material(name: str, rgba: Tuple[float, float, float, float], roughness: float = 0.78) -> Any:
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = roughness
        return mat

    def build_demo_pedestal(asset_name: str) -> Any:
        """Demo architectural stone shrine pedestal with -0.40 m subterranean skirt & sculpted crown."""
        mat_stone = ensure_material("M_StonePlinth", (0.46, 0.45, 0.42, 1.0), 0.82)
        mat_trim = ensure_material("M_CarvedTrim", (0.58, 0.48, 0.32, 1.0), 0.55)

        parts = []
        # 1. Grounded plinth with -0.40 m subterranean skirt (Z in Blender = Y in Unity)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.05))
        base = bpy.context.active_object
        base.scale = (2.6, 2.6, 0.90)  # Z from -0.40 to +0.50 m
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bev = base.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.05
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier=bev.name)
        base.data.materials.append(mat_stone)
        parts.append(base)

        # 2. Fluted central column shaft (Z = 0.48..2.65 m)
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.46, depth=2.18, location=(0.0, 0.0, 1.57))
        col = bpy.context.active_object
        bev2 = col.modifiers.new("Bevel", "BEVEL")
        bev2.width = 0.03
        bev2.segments = 2
        bpy.ops.object.modifier_apply(modifier=bev2.name)
        col.data.materials.append(mat_stone)
        parts.append(col)

        # 3. Sculpted lotus capital crown (Z = 2.60..3.10 m)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.68, location=(0.0, 0.0, 2.82))
        cap = bpy.context.active_object
        cap.scale = (1.0, 1.0, 0.42)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        cap.data.materials.append(mat_trim)
        parts.append(cap)

        bpy.ops.object.select_all(action="DESELECT")
        for obj in parts:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        hero = bpy.context.active_object
        hero.name = f"{asset_name}_LOD0"
        return hero

    def finalize_topology_and_uv(obj: Any) -> Dict[str, Any]:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
        degen = sum(1 for f in bm.faces if f.calc_area() < 1e-8)
        tris = len(bm.faces)
        bm.to_mesh(obj.data)
        bm.free()

        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")

        # World bounds in Unity coords (Blender X -> Unity X, Blender Z -> Unity Y, Blender Y -> Unity Z)
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        min_x = min(c.x for c in corners)
        max_x = max(c.x for c in corners)
        min_y_unity = min(c.z for c in corners)
        max_y_unity = max(c.z for c in corners)
        min_z_unity = min(c.y for c in corners)
        max_z_unity = max(c.y for c in corners)

        return {
            "triangles": tris,
            "vertices": len(obj.data.vertices),
            "nonManifoldEdges": non_manifold,
            "degenerateFaces": degen,
            "boundsUnityMeters": {
                "widthX": round(max_x - min_x, 3),
                "depthZ": round(max_z_unity - min_z_unity, 3),
                "heightY": round(max_y_unity - min_y_unity, 3),
                "minY": round(min_y_unity, 3),
                "maxY": round(max_y_unity, 3),
            },
        }

    def duplicate_decimated_lod(src_obj: Any, lod_name: str, ratio: float) -> Tuple[Any, int]:
        dup = src_obj.copy()
        dup.data = src_obj.data.copy()
        dup.name = lod_name
        bpy.context.collection.objects.link(dup)

        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup

        dec = dup.modifiers.new("DecimateLOD", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = max(0.05, min(1.0, ratio))
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

        bm = bmesh.new()
        bm.from_mesh(dup.data)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        tris = len(bm.faces)
        bm.to_mesh(dup.data)
        bm.free()
        return dup, tris

    def bake_cycles_pbr(obj: Any, out_dir: Path, asset_name: str, size: int) -> List[str]:
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 16
        scene.render.bake.margin = 8

        baked_paths: List[str] = []
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        for suffix, bake_type, colorspace in (("_D", "DIFFUSE", "sRGB"), ("_N", "NORMAL", "Non-Color"), ("_AO", "AO", "Non-Color")):
            img_name = f"T_{asset_name}{suffix}"
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=False)
            img.colorspace_settings.name = colorspace
            temp_nodes = []
            for mat in obj.data.materials:
                if not mat or not mat.node_tree:
                    continue
                nt = mat.node_tree
                tex_node = nt.nodes.new("ShaderNodeTexImage")
                tex_node.image = img
                nt.nodes.active = tex_node
                temp_nodes.append((nt, tex_node))

            if bake_type == "DIFFUSE":
                scene.render.bake.use_pass_direct = False
                scene.render.bake.use_pass_indirect = False
                scene.render.bake.use_pass_color = True
            bpy.ops.object.bake(type=bake_type)
            out_png = out_dir / f"{img_name}.png"
            img.filepath_raw = str(out_png)
            img.file_format = "PNG"
            img.save()
            baked_paths.append(out_png.name)

            for nt, tex_node in temp_nodes:
                nt.nodes.remove(tex_node)
            bpy.data.images.remove(img)
        return baked_paths

    reset_scene()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    lod0 = build_demo_pedestal(args.name)
    meta0 = finalize_topology_and_uv(lod0)
    plan = compute_lod_targets(meta0["triangles"], args.tier)

    baked_maps: List[str] = []
    if args.bake_pbr:
        baked_maps = bake_cycles_pbr(lod0, out_dir, args.name, args.bake_size)

    lod_entries = [{"level": 0, "name": lod0.name, "triangles": meta0["triangles"], "screenHeight": plan["thresholds"][0]}]
    exported_objs = [lod0]
    for idx in range(1, len(plan["ratios"])):
        lod_obj, lod_tris = duplicate_decimated_lod(lod0, f"{args.name}_LOD{idx}", plan["ratios"][idx])
        exported_objs.append(lod_obj)
        lod_entries.append({
            "level": idx,
            "name": lod_obj.name,
            "triangles": lod_tris,
            "ratioVsLod0": round(lod_tris / max(1, meta0["triangles"]), 3),
            "screenHeight": plan["thresholds"][idx],
        })

    bpy.ops.object.select_all(action="DESELECT")
    for obj in exported_objs:
        obj.select_set(True)

    fbx_path = out_dir / f"{args.name}.fbx"
    bpy.ops.export_scene.fbx(
        filepath=str(fbx_path),
        use_selection=True,
        apply_scale_options="FBX_SCALE_ALL",
        axis_forward="-Z",
        axis_up="Y",
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        add_leaf_bones=False,
    )

    stats = {
        "schemaVersion": 1,
        "blenderVersion": ".".join(str(x) for x in bpy.app.version),
        "assetName": args.name,
        "fbxFile": fbx_path.name,
        "tier": plan["tier"],
        "lods": lod_entries,
        "nonManifoldEdges": meta0["nonManifoldEdges"],
        "degenerateFaces": meta0["degenerateFaces"],
        "boundsUnityMeters": meta0["boundsUnityMeters"],
        "bakedMaps": baked_maps,
    }
    passed, val_errors = validate_lod_stats(stats)
    stats["passed"] = passed
    stats["errors"] = val_errors

    stats_path = out_dir / "lod-stats.json"
    stats_path.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2))
    if not passed:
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
