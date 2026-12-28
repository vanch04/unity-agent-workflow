"""Shared Complexity Tier A-D 3-LOD generation, Unity FBX export (-Z/+Y), and lod-stats.json emitter."""
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

TIER_MAX_TRIS = {
    "A": 250,
    "B": 1500,
    "C": 12000,
    "D": 25000,
}


def compute_lod_targets(lod0_tris: int, tier: str) -> Dict[str, Any]:
    """Compute target triangle ratios and Unity LODGroup screen-height thresholds per Tier (A/B/C/D)."""
    t = (tier or "C").upper()
    if t == "A" or lod0_tris < 150:
        return {"tier": "A", "ratios": [1.0], "thresholds": [0.02]}
    if t == "B" or lod0_tris <= 1200:
        return {"tier": "B", "ratios": [1.0, 0.42, 0.18], "thresholds": [0.24, 0.08, 0.02]}
    return {"tier": t, "ratios": [1.0, 0.38, 0.16], "thresholds": [0.28, 0.10, 0.02]}


def validate_lod_stats(stats: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate exported LOD ratios, tier triangle budget, and non-manifold/degenerate counts (pure Python)."""
    errors: List[str] = []
    lods = stats.get("lods") or []
    if not lods:
        return False, ["No LOD meshes exported."]
    l0 = int(lods[0].get("triangles", 0))
    if l0 <= 0:
        errors.append("LOD0 has 0 triangles.")
    tier = str(stats.get("tier") or "C").upper()
    max_tris = TIER_MAX_TRIS.get(tier, 12000)
    if l0 > max_tris:
        errors.append(f"LOD0 ({l0}t) exceeds Tier {tier} budget ({max_tris}t).")
    if stats.get("nonManifoldEdges", 0) > 0:
        errors.append(f"LOD0 has {stats['nonManifoldEdges']} non-manifold edges.")
    if stats.get("degenerateFaces", 0) > 0:
        errors.append(f"LOD0 has {stats['degenerateFaces']} degenerate zero-area faces.")
    if "uvLayerCount" in stats and int(stats["uvLayerCount"]) <= 0:
        errors.append("LOD0 has 0 UV layers.")
    if stats.get("zeroAreaUvFaces", 0) > 0:
        errors.append(f"LOD0 has {stats['zeroAreaUvFaces']} unmapped/zero-area UV faces (missing cross-section/trim UVs).")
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


def duplicate_decimated_lod(src_obj: Any, lod_name: str, ratio: float) -> Tuple[Any, int]:
    """Duplicate LOD0 and apply Collapse Decimate with triangulation inside Blender."""
    import bmesh
    import bpy

    dup = src_obj.copy()
    dup.data = src_obj.data.copy()
    dup.name = lod_name
    bpy.context.collection.objects.link(dup)

    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup

    dec = dup.modifiers.new("DecimateLOD", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = max(0.05, min(1.0, float(ratio)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tris = len(bm.faces)
    bm.to_mesh(dup.data)
    bm.free()
    return dup, tris


def build_and_export_lods(
    lod0: Any,
    meta0: Dict[str, Any],
    asset_name: str,
    tier: str,
    out_dir: Path,
    baked_maps: List[str] = None,
) -> Tuple[List[Any], Dict[str, Any]]:
    """Build LOD1/LOD2, export single Unity-ready multi-LOD FBX (-Z/+Y), and write lod-stats.json."""
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = compute_lod_targets(int(meta0["triangles"]), tier)

    lod_entries: List[Dict[str, Any]] = [
        {
            "level": 0,
            "name": lod0.name,
            "triangles": int(meta0["triangles"]),
            "screenHeight": plan["thresholds"][0],
        }
    ]
    exported_objs: List[Any] = [lod0]
    for idx in range(1, len(plan["ratios"])):
        lod_obj, lod_tris = duplicate_decimated_lod(lod0, f"{asset_name}_LOD{idx}", plan["ratios"][idx])
        exported_objs.append(lod_obj)
        lod_entries.append(
            {
                "level": idx,
                "name": lod_obj.name,
                "triangles": lod_tris,
                "ratioVsLod0": round(lod_tris / max(1, int(meta0["triangles"])), 3),
                "screenHeight": plan["thresholds"][idx],
            }
        )

    bpy.ops.object.select_all(action="DESELECT")
    for obj in exported_objs:
        obj.select_set(True)

    fbx_path = out_dir / f"{asset_name}.fbx"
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

    stats: Dict[str, Any] = {
        "schemaVersion": 1,
        "blenderVersion": ".".join(str(x) for x in bpy.app.version),
        "assetName": asset_name,
        "fbxFile": fbx_path.name,
        "tier": plan["tier"],
        "lods": lod_entries,
        "nonManifoldEdges": int(meta0["nonManifoldEdges"]),
        "degenerateFaces": int(meta0["degenerateFaces"]),
        "uvLayerCount": int(meta0.get("uvLayerCount", 1)),
        "zeroAreaUvFaces": int(meta0.get("zeroAreaUvFaces", 0)),
        "boundsUnityMeters": meta0["boundsUnityMeters"],
        "bakedMaps": list(baked_maps or []),
    }
    passed, val_errors = validate_lod_stats(stats)
    stats["passed"] = passed
    stats["errors"] = val_errors

    stats_path = out_dir / "lod-stats.json"
    stats_path.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return exported_objs, stats
