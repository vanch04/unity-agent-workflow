"""Shared Complexity Tier A-D 3-LOD generation (single-mesh or semantic sub-mesh groups), Unity FBX export (-Z/+Y), and lod-stats.json emitter."""
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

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
    stretch_faces = int(stats.get("severeStretchUvFaces", 0) or 0)
    stretch_pct = float(stats.get("severeStretchUvPct", (100.0 * stretch_faces / max(1, l0))) or 0.0)
    if stretch_faces > 12 and stretch_pct > 2.5:
        errors.append(
            f"LOD0 has {stretch_faces} severely stretched UV faces ({stretch_pct:.1f}% > 2.5% cap; fix trapezoid/fascia/box UVs)."
        )
    for sm in (stats.get("subMeshes") or []):
        if not isinstance(sm, dict):
            continue
        sm_tris = max(1, int(sm.get("triangles", 0) or 0))
        sm_stretch = int(sm.get("severeStretchUvFaces", 0) or 0)
        sm_pct = 100.0 * sm_stretch / sm_tris
        if sm_stretch > 12 and sm_pct > 3.0:
            errors.append(
                f"SubMesh '{sm.get('name', '?')}' has {sm_stretch}/{sm_tris} severely stretched UV faces ({sm_pct:.1f}% > 3.0% cap)."
            )
    uv_mode = str(stats.get("uvSpaceMode") or "").lower()
    if uv_mode == "packed_01":
        cov = stats.get("uvCoveragePct")
        if isinstance(cov, (int, float)) and float(cov) < 55.0:
            errors.append(f"Packed [0,1] UV coverage is {float(cov):.1f}% (< 55.0% floor; reduce island padding or unwrap via uv_bake.unwrap_organic_seams).")
        isl = stats.get("uvIslandCount")
        if isinstance(isl, (int, float)) and int(isl) > 150:
            errors.append(f"Packed [0,1] UV has {int(isl)} fragmented islands (> 150 cap; avoid raw smart_project confetti).")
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
    if "fbxVerified" in stats and stats.get("fbxVerified") is False:
        miss = stats.get("fbxMissingMeshes") or []
        errors.append(
            f"Exported FBX on disk is missing expected LOD mesh(es): {', '.join(str(m) for m in miss[:6]) or 'verification failed'}."
        )
    return len(errors) == 0, errors


def verify_fbx_lods_on_disk(fbx_path: Path, expected_mesh_names: Sequence[str]) -> Dict[str, Any]:
    """
    Deterministic 0-token post-export FBX integrity check (pure Python stdlib, < 5 ms).
    Scans the exported binary/ASCII `.fbx` bytes on disk to verify EVERY expected LOD0/LOD1/LOD2
    mesh name actually landed in the file (prevents selection-reset bugs that silently export LOD2-only).
    """
    fbx_path = Path(fbx_path)
    if not fbx_path.is_file():
        return {
            "fbxVerified": False,
            "fbxSizeBytes": 0,
            "fbxFoundMeshes": [],
            "fbxMissingMeshes": list(expected_mesh_names),
        }
    raw = fbx_path.read_bytes()
    found: List[str] = []
    missing: List[str] = []
    for name in expected_mesh_names:
        if not name:
            continue
        if name.encode("utf-8", errors="ignore") in raw:
            found.append(name)
        else:
            missing.append(name)
    return {
        "fbxVerified": len(raw) > 0 and len(missing) == 0,
        "fbxSizeBytes": len(raw),
        "fbxFoundMeshes": found,
        "fbxMissingMeshes": missing,
    }


def duplicate_decimated_lod(
    src_obj: Any,
    lod_name: str,
    ratio: float,
    vertex_group: Optional[str] = None,
    vg_factor: float = 0.0,
    invert_vg: bool = False,
) -> Tuple[Any, int]:
    """
    Duplicate LOD0 and apply Collapse Decimate with triangulation inside Blender.
    When `vertex_group` is provided (e.g. `CollapsePriority` where low-priority belly/back faces have weight 1.0
    and hero head/horns/silhouette have weight 0.0), preserves critical organic silhouettes cleanly at low LOD1/LOD2 budgets.
    """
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
    if vertex_group and vertex_group in dup.vertex_groups:
        dec.vertex_group = vertex_group
        dec.vertex_group_factor = max(0.0, float(vg_factor or 1.0))
        dec.invert_vertex_group = bool(invert_vg)
    bpy.ops.object.modifier_apply(modifier=dec.name)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tris = len(bm.faces)
    bm.to_mesh(dup.data)
    bm.free()
    return dup, tris


def retopo_highpoly_to_lowpoly(
    hp_obj: Any,
    lowpoly_name: str,
    target_tris: int = 1600,
    voxel_size: Optional[float] = 0.032,
    smooth_iters: int = 2,
    *,
    voxel_ratio: Optional[float] = None,
    priority_regions: Optional[Sequence[Tuple[Any, float]]] = None,
    vg_name: str = "CollapsePriority",
    vg_factor: float = 0.65,
    shrinkwrap_offset: float = 0.002,
) -> Tuple[Any, int]:
    """
    Universal Mobile Sculpt Retopo helper:
      1. Duplicates High-Poly sculpt -> Unified Voxel Remesh (`voxel_size` or scale-adaptive `voxel_ratio`) + Smooth.
      2. Optional focal-density protection: paints `priority_regions` (`[(predicate(co) -> bool, weight), ...]`,
         lower weight = higher detail preserved, e.g. `0.22` on head/focal landmarks, `1.0` on smooth spans)
         onto `vg_name` BEFORE Collapse-Decimation so triangle budget concentrates on key silhouettes.
      3. Shrinkwraps onto `hp_obj`, triangulates, and re-paints `vg_name` on the final LOD0 so `make_priority_lods()`
         preserves the same focal landmarks in LOD1/LOD2.
    """
    import bmesh
    import bpy

    def _paint_vg(mesh_obj: Any) -> None:
        if not priority_regions:
            return
        if vg_name in mesh_obj.vertex_groups:
            mesh_obj.vertex_groups.remove(mesh_obj.vertex_groups[vg_name])
        vg = mesh_obj.vertex_groups.new(name=vg_name)
        for v in mesh_obj.data.vertices:
            w = 1.0
            for pred, weight in priority_regions:
                try:
                    matched = pred(v.co)
                except TypeError:
                    matched = pred(v.co.x, v.co.y, v.co.z)
                if matched:
                    w = min(w, float(weight))
            vg.add([v.index], max(0.05, min(1.0, w)), "REPLACE")

    lp = hp_obj.copy()
    lp.data = hp_obj.data.copy()
    lp.name = lowpoly_name
    bpy.context.collection.objects.link(lp)

    bpy.ops.object.select_all(action="DESELECT")
    lp.select_set(True)
    bpy.context.view_layer.objects.active = lp

    if voxel_ratio is not None:
        dims = lp.dimensions
        diag = max(0.25, math.sqrt(dims.x * dims.x + dims.y * dims.y + dims.z * dims.z))
        resolved_voxel = max(0.005, min(0.08, diag * float(voxel_ratio)))
    else:
        resolved_voxel = max(0.005, float(voxel_size if voxel_size is not None else 0.032))

    rem = lp.modifiers.new("UnifiedRemesh", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = resolved_voxel
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=rem.name)

    if smooth_iters > 0:
        sm = lp.modifiers.new("RetopoSmooth", "SMOOTH")
        sm.factor = 0.25
        sm.iterations = int(smooth_iters)
        bpy.ops.object.modifier_apply(modifier=sm.name)

    bm = bmesh.new()
    bm.from_mesh(lp.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    cur_tris = len(bm.faces)
    bm.to_mesh(lp.data)
    bm.free()

    _paint_vg(lp)

    if cur_tris > int(target_tris):
        dec = lp.modifiers.new("DecimateLOD0", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = max(0.02, min(1.0, float(target_tris) / max(1, cur_tris)))
        dec.use_collapse_triangulate = True
        if priority_regions and vg_name in lp.vertex_groups:
            dec.vertex_group = vg_name
            dec.vertex_group_factor = float(vg_factor)
        bpy.ops.object.modifier_apply(modifier=dec.name)

    sw = lp.modifiers.new("HugHighPoly", "SHRINKWRAP")
    sw.target = hp_obj
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.offset = float(shrinkwrap_offset)
    bpy.ops.object.modifier_apply(modifier=sw.name)

    bm2 = bmesh.new()
    bm2.from_mesh(lp.data)
    bmesh.ops.triangulate(bm2, faces=bm2.faces)
    final_tris = len(bm2.faces)
    bm2.to_mesh(lp.data)
    bm2.free()

    _paint_vg(lp)
    return lp, final_tris


def make_priority_lods(
    lod0_obj: Any,
    base_name: str,
    lod1_target_tris: int = 660,
    lod2_target_tris: int = 280,
    vertex_group: str = "CollapsePriority",
    vg_factor: float = 1.6,
) -> List[Any]:
    """Generate silhouette-preserving LOD1/LOD2 from an organic sculpt LOD0 using optional `CollapsePriority` vertex weights."""
    cur_tris = max(1, _count_mesh_tris(lod0_obj))
    r1 = max(0.08, min(0.60, float(lod1_target_tris) / cur_tris))
    r2 = max(0.05, min(0.24, float(lod2_target_tris) / cur_tris))
    lod1, _ = duplicate_decimated_lod(lod0_obj, f"{base_name}_LOD1", r1, vertex_group=vertex_group, vg_factor=vg_factor)
    lod2, _ = duplicate_decimated_lod(lod0_obj, f"{base_name}_LOD2", r2, vertex_group=vertex_group, vg_factor=vg_factor)
    return [lod0_obj, lod1, lod2]


def _strip_lod_suffix(name: str) -> str:
    return re.sub(r"_LOD\d+$", "", str(name or "").strip())


def _normalize_lod_group(objs: Union[Any, Sequence[Any]]) -> List[Any]:
    if isinstance(objs, (list, tuple)):
        return [o for o in objs if o is not None]
    return [objs] if objs is not None else []


def _count_mesh_tris(obj: Any) -> int:
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tris = len(bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    return tris


def build_and_export_lods(
    lod0: Union[Any, Sequence[Any]],
    meta0: Dict[str, Any],
    asset_name: str,
    tier: str,
    out_dir: Path,
    baked_maps: Optional[List[str]] = None,
    lod1_parts: Optional[Sequence[Any]] = None,
    lod2_parts: Optional[Sequence[Any]] = None,
    strip_in_lod1: Optional[Sequence[str]] = None,
    strip_in_lod2: Optional[Sequence[str]] = None,
) -> Tuple[List[Any], Dict[str, Any]]:
    """
    Build LOD1/LOD2, export a single Unity-ready multi-LOD FBX (`-Z/+Y`), and write `lod-stats.json`.
    Supports BOTH:
      - Semantic sub-mesh lists (`lod0 = [Plinth_LOD0, Timber_LOD0, Roof_LOD0, ...]`, preferred for Stage 2 Heroes `L-MESH-10`),
        preserving every sub-mesh cleanly across LOD0/1/2 with optional `lod1_parts`/`lod2_parts` or `strip_in_lod1`/`strip_in_lod2`
        name filters (so fine trim/ornaments strip cleanly at LOD2 without collapsing structural columns/statues).
      - Single-mesh `lod0` object (backward-compatible for Tier A/B simple props).
    Returns `(exported_lod_groups_or_objs, stats)` where each element is an object (single-mesh mode) or `List[obj]` (sub-mesh mode).
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    is_multi = isinstance(lod0, (list, tuple))
    lod0_group = _normalize_lod_group(lod0)
    if not lod0_group:
        raise ValueError("build_and_export_lods requires at least one LOD0 object.")

    # Ensure every LOD0 sub-mesh carries `_LOD0` suffix for Unity automatic LODGroup discovery
    for obj in lod0_group:
        if not obj.name.endswith("_LOD0"):
            obj.name = f"{_strip_lod_suffix(obj.name)}_LOD0"

    lod0_tris = int(meta0["triangles"])
    plan = compute_lod_targets(lod0_tris, tier)
    strip_l1 = [s.lower() for s in (strip_in_lod1 or [])]
    strip_l2 = [s.lower() for s in (strip_in_lod2 or [])]

    lod_entries: List[Dict[str, Any]] = [
        {
            "level": 0,
            "name": f"{asset_name}_LOD0" if is_multi else lod0_group[0].name,
            "triangles": lod0_tris,
            "subMeshCount": len(lod0_group),
            "subMeshes": [obj.name for obj in lod0_group],
            "screenHeight": plan["thresholds"][0],
        }
    ]
    exported_groups: List[List[Any]] = [lod0_group]
    explicit_lods = {1: _normalize_lod_group(lod1_parts) if lod1_parts else None, 2: _normalize_lod_group(lod2_parts) if lod2_parts else None}

    for idx in range(1, len(plan["ratios"])):
        custom_group = explicit_lods.get(idx)
        cur_group: List[Any] = []
        cur_tris = 0
        if custom_group:
            for obj in custom_group:
                if not obj.name.endswith(f"_LOD{idx}"):
                    obj.name = f"{_strip_lod_suffix(obj.name)}_LOD{idx}"
                cur_tris += _count_mesh_tris(obj)
                cur_group.append(obj)
        else:
            strip_tokens = strip_l1 if idx == 1 else strip_l2
            for src in lod0_group:
                base = _strip_lod_suffix(src.name)
                if strip_tokens and any(tok in base.lower() for tok in strip_tokens):
                    continue
                target_name = f"{base}_LOD{idx}" if is_multi else f"{asset_name}_LOD{idx}"
                dup_obj, dup_tris = duplicate_decimated_lod(src, target_name, plan["ratios"][idx])
                cur_group.append(dup_obj)
                cur_tris += dup_tris
            # Safety guard: never strip all sub-meshes
            if not cur_group:
                src = lod0_group[0]
                target_name = f"{_strip_lod_suffix(src.name)}_LOD{idx}" if is_multi else f"{asset_name}_LOD{idx}"
                dup_obj, dup_tris = duplicate_decimated_lod(src, target_name, plan["ratios"][idx])
                cur_group.append(dup_obj)
                cur_tris += dup_tris

        exported_groups.append(cur_group)
        lod_entries.append(
            {
                "level": idx,
                "name": f"{asset_name}_LOD{idx}" if is_multi else cur_group[0].name,
                "triangles": cur_tris,
                "subMeshCount": len(cur_group),
                "subMeshes": [obj.name for obj in cur_group],
                "ratioVsLod0": round(cur_tris / max(1, lod0_tris), 3),
                "screenHeight": plan["thresholds"][idx],
            }
        )

    bpy.ops.object.select_all(action="DESELECT")
    for grp in exported_groups:
        for obj in grp:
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

    expected_fbx_names = [obj.name for grp in exported_groups for obj in grp]
    fbx_check = verify_fbx_lods_on_disk(fbx_path, expected_fbx_names)

    stats: Dict[str, Any] = {
        "schemaVersion": 1,
        "blenderVersion": ".".join(str(x) for x in bpy.app.version),
        "assetName": asset_name,
        "fbxFile": fbx_path.name,
        "fbxSizeBytes": fbx_check["fbxSizeBytes"],
        "fbxVerified": fbx_check["fbxVerified"],
        "fbxMissingMeshes": fbx_check["fbxMissingMeshes"],
        "tier": plan["tier"],
        "subMeshCount": len(lod0_group),
        "subMeshes": meta0.get("subMeshes") or [{"name": o.name, "materialCount": len(o.data.materials)} for o in lod0_group],
        "lods": lod_entries,
        "nonManifoldEdges": int(meta0["nonManifoldEdges"]),
        "degenerateFaces": int(meta0["degenerateFaces"]),
        "uvLayerCount": int(meta0.get("uvLayerCount", 1)),
        "uvSpaceMode": str(meta0.get("uvSpaceMode", "packed_01")),
        "uvCoveragePct": float(meta0.get("uvCoveragePct", 0.0)),
        "uvIslandCount": int(meta0.get("uvIslandCount", 0)),
        "tinyUvIslandCount": int(meta0.get("tinyUvIslandCount", 0)),
        "zeroAreaUvFaces": int(meta0.get("zeroAreaUvFaces", 0)),
        "flippedUvFaces": int(meta0.get("flippedUvFaces", 0)),
        "flippedUvPct": float(meta0.get("flippedUvPct", 0.0)),
        "severeStretchUvFaces": int(meta0.get("severeStretchUvFaces", 0)),
        "severeStretchUvPct": float(meta0.get("severeStretchUvPct", 0.0)),
        "texelDensityRatio": float(meta0.get("texelDensityRatio", 1.0)),
        "boundsUnityMeters": meta0["boundsUnityMeters"],
        "bakedMaps": list(baked_maps or []),
    }
    passed, val_errors = validate_lod_stats(stats)
    stats["passed"] = passed
    stats["errors"] = val_errors

    stats_path = out_dir / "lod-stats.json"
    stats_path.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    exported_return: List[Any] = exported_groups if is_multi else [grp[0] for grp in exported_groups]
    return exported_return, stats


def finalize_and_render_asset(
    lod0_parts: Sequence[Any],
    asset_name: str,
    tier: str,
    out_dir: Path,
    *,
    qa_dir: Optional[Path] = None,
    baked_maps: Optional[Sequence[str]] = None,
    lod1_parts: Optional[Sequence[Any]] = None,
    lod2_parts: Optional[Sequence[Any]] = None,
    strip_in_lod2: Optional[Sequence[str]] = None,
    render_studio: bool = True,
    res_x: int = 960,
    res_y: int = 720,
) -> Dict[str, Any]:
    """
    One-call tail pipeline eliminating repeated per-asset boilerplate (`L-MESH-22`):
      1. Runs `mesh_ops.finalize_submeshes_and_audit(lod0_parts)`.
      2. Exports 3-LOD `.fbx` (`-Z`/`+Y`), runs post-export disk verification, and writes `lod-stats.json`.
      3. Optionally renders multi-angle studio turnaround + 3-LOD wireframe sheet (`>= 640x480px`) to `qa_dir` (or `out_dir`).
    """
    from . import studio_render

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    render_dir = Path(qa_dir).resolve() if qa_dir else out_dir
    render_dir.mkdir(parents=True, exist_ok=True)

    meta0 = mesh_ops.finalize_submeshes_and_audit(list(lod0_parts))
    exported_groups, stats = build_and_export_lods(
        lod0=lod0_parts,
        meta0=meta0,
        asset_name=asset_name,
        tier=tier,
        out_dir=out_dir,
        baked_maps=baked_maps,
        lod1_parts=lod1_parts,
        lod2_parts=lod2_parts,
        strip_in_lod2=strip_in_lod2,
    )
    if render_studio:
        stats["studioRenders"] = studio_render.render_turnaround_and_lods(
            exported_groups, render_dir, asset_name, res_x=int(res_x), res_y=int(res_y)
        )
        (out_dir / "lod-stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats
