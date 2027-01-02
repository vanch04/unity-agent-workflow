"""Shared Blender 5.2+ geometry, compat helpers, metric setup, skirt, bevel, normals, sub-mesh audit, and Cycles thread cap."""
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple


def get_cycles_thread_cap() -> Optional[int]:
    """Read optional `U3D_BLENDER_THREADS` env cap (set by parallel_cli_runner to prevent CPU thread thrashing)."""
    raw = os.environ.get("U3D_BLENDER_THREADS", "").strip()
    if not raw:
        return None
    try:
        val = int(raw)
        return max(1, val) if val > 0 else None
    except ValueError:
        return None


def configure_cycles_threads(scene: Any) -> Optional[int]:
    """Apply `U3D_BLENDER_THREADS` fixed thread cap to Blender scene render settings when set."""
    cap = get_cycles_thread_cap()
    if cap is not None and hasattr(scene, "render"):
        scene.render.threads_mode = "FIXED"
        scene.render.threads = cap
    return cap


def reset_metric_scene() -> None:
    """Reset to an empty metric Blender scene (1 Blender unit = 1 Unity meter). Headless CLI only (never call inside MCP GUI)."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def set_bsdf_input(bsdf: Any, name: str, value: Any) -> bool:
    """
    Blender 5.x-safe Principled BSDF socket setter.
    In Blender 5.x, certain inputs (e.g. Subsurface IOR / Weight) may have `enabled=False`
    which breaks direct string indexing; iterate inputs safely instead.
    """
    if bsdf is None:
        return False
    for inp in bsdf.inputs:
        if inp.name == name:
            inp.default_value = value
            return True
    return False


def safe_shade_smooth(obj: Any) -> None:
    """Apply smooth shading safely across Blender 4.x and 5.x (Mesh.use_auto_smooth was removed in 5.x)."""
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth()


def refresh_depsgraph(obj: Any = None) -> None:
    """Ensure bmesh/mesh edits propagate to evaluated depsgraph before measuring geometry or baking."""
    import bpy

    if obj is not None and getattr(obj, "data", None) is not None:
        obj.data.update()
    if bpy.context.view_layer is not None:
        bpy.context.view_layer.update()


def ensure_principled_material(
    name: str,
    rgba: Tuple[float, float, float, float],
    roughness: float = 0.78,
    metallic: float = 0.0,
) -> Any:
    """Create or update a Principled BSDF material safely without Blender 5.2+ deprecation warnings."""
    import bpy

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat.node_tree else None
    if bsdf is not None:
        set_bsdf_input(bsdf, "Base Color", rgba)
        set_bsdf_input(bsdf, "Roughness", roughness)
        set_bsdf_input(bsdf, "Metallic", metallic)
    return mat


def apply_hero_bevel(obj: Any, width: float = 0.04, segments: int = 2) -> None:
    """Apply clean chamfered bevel modifier to hero edges (prevents razor-sharp CG silhouettes)."""
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bev = obj.modifiers.new("HeroBevel", "BEVEL")
    bev.width = max(0.002, float(width))
    bev.segments = max(1, int(segments))
    bpy.ops.object.modifier_apply(modifier=bev.name)


def add_subterranean_skirt(
    width_x: float,
    depth_y: float,
    top_z: float = 0.50,
    skirt_depth: float = 0.40,
    material: Any = None,
    bevel_width: float = 0.04,
) -> Any:
    """Create a grounded plinth/foundation extending to Z = -skirt_depth (-0.40 m default) for Unity slope grounding."""
    import bpy

    total_h = float(top_z) + abs(float(skirt_depth))
    center_z = (float(top_z) - abs(float(skirt_depth))) * 0.5
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, center_z))
    base = bpy.context.active_object
    base.scale = (float(width_x), float(depth_y), total_h)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bevel_width > 0.0:
        apply_hero_bevel(base, width=bevel_width, segments=2)
    if material is not None:
        base.data.materials.append(material)
    return base


def join_parts_to_hero(parts: List[Any], hero_name: str) -> Any:
    """Join multiple Blender mesh parts into one named object anchored at (0,0,0).
    Use ONLY for Tier A/B simple single-material props or Stage 4 optimization welding;
    Stage 2 Hero Compounds MUST keep semantic sub-meshes separate via `lod_export.build_and_export_lods(parts, ...)` (`L-MESH-10`).
    """
    import bpy

    if not parts:
        raise ValueError("join_parts_to_hero requires at least one mesh object.")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1:
        bpy.ops.object.join()
    hero = bpy.context.active_object
    hero.name = hero_name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    refresh_depsgraph(hero)
    return hero


def recenter_pivot_y0(obj: Any, expected_skirt_depth: float = 0.40) -> None:
    """Center X/Y footprint at world origin while placing ground datum at Z=0 (skirt extending to -expected_skirt_depth)."""
    import bpy
    from mathutils import Vector

    refresh_depsgraph(obj)
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    cx = 0.5 * (min(c.x for c in corners) + max(c.x for c in corners))
    cy = 0.5 * (min(c.y for c in corners) + max(c.y for c in corners))
    min_z = min(c.z for c in corners)
    target_min_z = -abs(float(expected_skirt_depth))
    dz = target_min_z - min_z
    obj.location = (obj.location.x - cx, obj.location.y - cy, obj.location.z + dz)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    refresh_depsgraph(obj)


def _rasterize_uv_coverage(uv_tris: Sequence[Tuple[float, float, float, float, float, float]], grid_res: int = 128) -> float:
    """Fast pure-Python [0,1]^2 UV triangle occupancy rasterizer (returns 0..100% coverage)."""
    if not uv_tris or grid_res <= 0:
        return 0.0
    grid = bytearray(grid_res * grid_res)
    n = grid_res
    inv_n = 1.0 / n
    for x0, y0, x1, y1, x2, y2 in uv_tris:
        min_x = max(0, int(min(x0, x1, x2) * n))
        max_x = min(n - 1, int(max(x0, x1, x2) * n))
        min_y = max(0, int(min(y0, y1, y2) * n))
        max_y = min(n - 1, int(max(y0, y1, y2) * n))
        if min_x > max_x or min_y > max_y:
            continue
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-12:
            continue
        inv_d = 1.0 / denom
        # Single-pixel tiny triangle fast mark
        if min_x == max_x and min_y == max_y:
            grid[min_y * n + min_x] = 1
            continue
        for gy in range(min_y, max_y + 1):
            py = (gy + 0.5) * inv_n
            row_off = gy * n
            for gx in range(min_x, max_x + 1):
                if grid[row_off + gx]:
                    continue
                px = (gx + 0.5) * inv_n
                w0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) * inv_d
                if w0 < -1e-4:
                    continue
                w1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) * inv_d
                if w1 < -1e-4 or (w0 + w1) > 1.0001:
                    continue
                grid[row_off + gx] = 1
    covered = sum(grid)
    return round(100.0 * covered / float(n * n), 2)


def _count_uv_islands(poly_uv_loops: Sequence[List[Tuple[int, int]]]) -> Tuple[int, int]:
    """Count UV islands and tiny islands (<= 2 faces) via O(F) Union-Find over shared quantized UV edges."""
    n = len(poly_uv_loops)
    if n == 0:
        return 0, 0
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    edge_owner: Dict[Tuple[Tuple[int, int], Tuple[int, int]], int] = {}
    for fi, pts in enumerate(poly_uv_loops):
        m = len(pts)
        if m < 2:
            continue
        for i in range(m):
            a = pts[i]
            b = pts[(i + 1) % m]
            key = (a, b) if a <= b else (b, a)
            prev = edge_owner.get(key)
            if prev is None:
                edge_owner[key] = fi
            else:
                union(prev, fi)

    comp_sizes: Dict[int, int] = {}
    for fi in range(n):
        r = find(fi)
        comp_sizes[r] = comp_sizes.get(r, 0) + 1
    tiny = sum(1 for sz in comp_sizes.values() if sz <= 2)
    return len(comp_sizes), tiny


def audit_uv_coverage(
    obj: Any,
    min_uv_area: float = 1e-8,
    grid_res: int = 128,
    max_stretch_ratio: float = 3.5,
) -> Dict[str, Any]:
    """
    Closed-surface UV coverage, stretch, island fragmentation & material slot audit (`Pillar 3`).
    Computes:
      - `zeroAreaUvFaces` (at `min_uv_area = 1e-8`, catches collapsed barcode striping)
      - `uvSpaceMode` (`"packed_01"` vs `"tiled"` when >10% of UVs intentionally tile outside `[0,1]`)
      - `uvCoveragePct` (exact rasterized `[0,1]^2` occupancy; enforced `>= 55%` on packed/baked assets)
      - `uvIslandCount` & `tinyUvIslandCount` (catches `smart_project` 500-island confetti fragmentation)
      - `flippedUvFaces`, `flippedUvPct`, `severeStretchUvFaces`, `severeStretchUvPct`, `texelDensityRatio`, `nullMaterialSlots`.
    """
    mesh = obj.data
    uv_layers = [uv.name for uv in mesh.uv_layers]
    zero_area_uv_faces = 0
    flipped_uv_faces = 0
    severe_stretch_faces = 0
    used_slots = set()
    uv_tris: List[Tuple[float, float, float, float, float, float]] = []
    poly_uv_loops: List[List[Tuple[int, int]]] = []
    outside_01_loops = 0
    total_uv_loops = 0
    face_mean_scales: List[float] = []

    if not uv_layers:
        zero_area_uv_faces = len(mesh.polygons)
        for p in mesh.polygons:
            used_slots.add(p.material_index)
    else:
        uv_data = mesh.uv_layers.active.data
        verts = mesh.vertices
        for poly in mesh.polygons:
            used_slots.add(poly.material_index)
            lis = poly.loop_indices
            if len(lis) < 3:
                zero_area_uv_faces += 1
                continue
            q_pts: List[Tuple[int, int]] = []
            for li in lis:
                uv = uv_data[li].uv
                total_uv_loops += 1
                if uv.x < -0.05 or uv.x > 1.05 or uv.y < -0.05 or uv.y > 1.05:
                    outside_01_loops += 1
                q_pts.append((int(round(uv.x * 10000.0)), int(round(uv.y * 10000.0))))
            poly_uv_loops.append(q_pts)

            p0 = uv_data[lis[0]].uv
            signed_area = 0.0
            for i in range(1, len(lis) - 1):
                p1 = uv_data[lis[i]].uv
                p2 = uv_data[lis[i + 1]].uv
                signed_area += ((p1.x - p0.x) * (p2.y - p0.y) - (p2.x - p0.x) * (p1.y - p0.y)) * 0.5
                uv_tris.append((p0.x, p0.y, p1.x, p1.y, p2.x, p2.y))
            if abs(signed_area) < min_uv_area:
                zero_area_uv_faces += 1
            elif signed_area < 0.0:
                flipped_uv_faces += 1
            # Edge UV/3D anisotropy distortion check (skip <4mm micro-chamfer slivers)
            edge_scales = []
            min_edge_3d = float("inf")
            n_l = len(lis)
            for i in range(n_l):
                li0 = lis[i]
                li1 = lis[(i + 1) % n_l]
                l3 = (verts[mesh.loops[li1].vertex_index].co - verts[mesh.loops[li0].vertex_index].co).length
                if l3 > 1e-5:
                    min_edge_3d = min(min_edge_3d, l3)
                    l2 = (uv_data[li1].uv - uv_data[li0].uv).length
                    edge_scales.append(l2 / l3)
            if len(edge_scales) >= 2 and min_edge_3d >= 0.004 and min(edge_scales) > 1e-6:
                if (max(edge_scales) / min(edge_scales)) > float(max_stretch_ratio):
                    severe_stretch_faces += 1
                if min_edge_3d >= 0.02:
                    face_mean_scales.append(sum(edge_scales) / float(len(edge_scales)))

    null_mat_slots = [
        slot for slot in sorted(used_slots)
        if slot >= len(mesh.materials) or mesh.materials[slot] is None
    ]
    total_polys = max(1, len(mesh.polygons))
    is_tiled = (total_uv_loops > 0) and ((outside_01_loops / float(total_uv_loops)) > 0.10)
    uv_space_mode = "none" if not uv_layers else ("tiled" if is_tiled else "packed_01")
    uv_coverage_pct = _rasterize_uv_coverage(uv_tris, grid_res=grid_res) if uv_layers else 0.0
    uv_islands, tiny_islands = _count_uv_islands(poly_uv_loops) if uv_layers else (0, 0)
    texel_ratio = 1.0
    if len(face_mean_scales) >= 6:
        s_sorted = sorted(face_mean_scales)
        p05 = s_sorted[max(0, int(len(s_sorted) * 0.05))]
        p95 = s_sorted[min(len(s_sorted) - 1, int(len(s_sorted) * 0.95))]
        if p05 > 1e-6:
            texel_ratio = round(p95 / p05, 2)

    return {
        "uvLayerCount": len(uv_layers),
        "uvLayers": uv_layers,
        "uvSpaceMode": uv_space_mode,
        "uvCoveragePct": uv_coverage_pct,
        "uvIslandCount": uv_islands,
        "tinyUvIslandCount": tiny_islands,
        "zeroAreaUvFaces": zero_area_uv_faces,
        "flippedUvFaces": flipped_uv_faces,
        "flippedUvPct": round(100.0 * flipped_uv_faces / total_polys, 2),
        "severeStretchUvFaces": severe_stretch_faces,
        "severeStretchUvPct": round(100.0 * severe_stretch_faces / total_polys, 2),
        "texelDensityRatio": texel_ratio,
        "nullMaterialSlots": null_mat_slots,
    }


def finalize_topology_and_audit(obj: Any) -> Dict[str, Any]:
    """Recalculate outward normals, triangulate, count non-manifold/degenerate geometry, and measure Unity bounds."""
    import bmesh
    import bpy
    from mathutils import Vector

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    degen = sum(1 for f in bm.faces if f.calc_area() < 1e-8)
    tris = len(bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    refresh_depsgraph(obj)

    # World bounds in Unity coordinate space (Blender X -> Unity X, Blender Z -> Unity Y, Blender Y -> Unity Z)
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


def finalize_submeshes_and_audit(parts: Sequence[Any]) -> Dict[str, Any]:
    """Audit a list of semantic sub-meshes for one LOD without merging them (`L-MESH-10` Design-First)."""
    part_list = [p for p in parts if p is not None]
    if not part_list:
        raise ValueError("finalize_submeshes_and_audit requires at least one mesh object.")

    total_tris = 0
    total_verts = 0
    total_nm = 0
    total_degen = 0
    total_zero_uv = 0
    total_flipped_uv = 0
    total_stretch_uv = 0
    max_texel_ratio = 1.0
    total_uv_islands = 0
    total_tiny_islands = 0
    packed_cov_sum = 0.0
    packed_tris_sum = 0
    has_tiled_sub = False
    min_uv_layers = None
    sub_entries: List[Dict[str, Any]] = []

    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")

    for obj in part_list:
        t = finalize_topology_and_audit(obj)
        uv = audit_uv_coverage(obj)
        tri_i = int(t["triangles"])
        total_tris += tri_i
        total_verts += int(t["vertices"])
        total_nm += int(t["nonManifoldEdges"])
        total_degen += int(t["degenerateFaces"])
        total_zero_uv += int(uv["zeroAreaUvFaces"])
        total_flipped_uv += int(uv.get("flippedUvFaces", 0))
        total_stretch_uv += int(uv.get("severeStretchUvFaces", 0))
        max_texel_ratio = max(max_texel_ratio, float(uv.get("texelDensityRatio", 1.0)))
        total_uv_islands += int(uv.get("uvIslandCount", 0))
        total_tiny_islands += int(uv.get("tinyUvIslandCount", 0))
        if uv.get("uvSpaceMode") == "tiled":
            has_tiled_sub = True
        elif uv.get("uvSpaceMode") == "packed_01":
            packed_cov_sum += float(uv.get("uvCoveragePct", 0.0)) * max(1, tri_i)
            packed_tris_sum += max(1, tri_i)
        uv_cnt = int(uv["uvLayerCount"])
        min_uv_layers = uv_cnt if min_uv_layers is None else min(min_uv_layers, uv_cnt)

        from mathutils import Vector

        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        for c in corners:
            min_x = min(min_x, c.x)
            max_x = max(max_x, c.x)
            min_y = min(min_y, c.z)
            max_y = max(max_y, c.z)
            min_z = min(min_z, c.y)
            max_z = max(max_z, c.y)

        sub_entries.append({
            "name": obj.name,
            "triangles": tri_i,
            "materialCount": len(obj.data.materials),
            "uvSpaceMode": uv.get("uvSpaceMode", "packed_01"),
            "uvCoveragePct": float(uv.get("uvCoveragePct", 0.0)),
            "uvIslandCount": int(uv.get("uvIslandCount", 0)),
            "zeroAreaUvFaces": int(uv["zeroAreaUvFaces"]),
            "flippedUvFaces": int(uv.get("flippedUvFaces", 0)),
            "severeStretchUvFaces": int(uv.get("severeStretchUvFaces", 0)),
            "severeStretchUvPct": float(uv.get("severeStretchUvPct", 0.0)),
            "texelDensityRatio": float(uv.get("texelDensityRatio", 1.0)),
            "nonManifoldEdges": int(t["nonManifoldEdges"]),
        })

    agg_uv_mode = "tiled" if (has_tiled_sub and len(part_list) > 1) else (
        sub_entries[0]["uvSpaceMode"] if len(sub_entries) == 1 else ("packed_01" if packed_tris_sum > 0 else "tiled")
    )
    agg_uv_cov = (
        round(packed_cov_sum / float(packed_tris_sum), 2)
        if packed_tris_sum > 0
        else (sub_entries[0]["uvCoveragePct"] if len(sub_entries) == 1 else 0.0)
    )

    return {
        "triangles": total_tris,
        "vertices": total_verts,
        "nonManifoldEdges": total_nm,
        "degenerateFaces": total_degen,
        "uvLayerCount": int(min_uv_layers or 0),
        "uvSpaceMode": agg_uv_mode,
        "uvCoveragePct": agg_uv_cov,
        "uvIslandCount": total_uv_islands,
        "tinyUvIslandCount": total_tiny_islands,
        "zeroAreaUvFaces": total_zero_uv,
        "flippedUvFaces": total_flipped_uv,
        "flippedUvPct": round(100.0 * total_flipped_uv / max(1, total_tris), 2),
        "severeStretchUvFaces": total_stretch_uv,
        "severeStretchUvPct": round(100.0 * total_stretch_uv / max(1, total_tris), 2),
        "texelDensityRatio": round(max_texel_ratio, 2),
        "subMeshCount": len(sub_entries),
        "subMeshes": sub_entries,
        "boundsUnityMeters": {
            "widthX": round(max_x - min_x, 3),
            "depthZ": round(max_z - min_z, 3),
            "heightY": round(max_y - min_y, 3),
            "minY": round(min_y, 3),
            "maxY": round(max_y, 3),
        },
    }
