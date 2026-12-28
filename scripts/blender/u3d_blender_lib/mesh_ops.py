"""Shared Blender 5.2+ geometry, compat helpers, metric setup, skirt, bevel, normals, and UV/topology audit."""
from typing import Any, Dict, List, Tuple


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
    """Join multiple Blender mesh parts into one named LOD0 object with origin anchored at (0,0,0)."""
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


def audit_uv_coverage(obj: Any, min_uv_area: float = 1e-8) -> Dict[str, Any]:
    """
    Closed-surface UV & material slot coverage audit (catches extruded cross-sections or trims with
    missing/collapsed barcode UVs before Unity import or Blind QA).
    """
    mesh = obj.data
    uv_layers = [uv.name for uv in mesh.uv_layers]
    zero_area_uv_faces = 0
    used_slots = set()

    if not uv_layers:
        zero_area_uv_faces = len(mesh.polygons)
        for p in mesh.polygons:
            used_slots.add(p.material_index)
    else:
        uv_data = mesh.uv_layers.active.data
        for poly in mesh.polygons:
            used_slots.add(poly.material_index)
            lis = poly.loop_indices
            if len(lis) < 3:
                zero_area_uv_faces += 1
                continue
            p0 = uv_data[lis[0]].uv
            area = 0.0
            for i in range(1, len(lis) - 1):
                p1 = uv_data[lis[i]].uv
                p2 = uv_data[lis[i + 1]].uv
                area += abs((p1.x - p0.x) * (p2.y - p0.y) - (p2.x - p0.x) * (p1.y - p0.y)) * 0.5
            if area < min_uv_area:
                zero_area_uv_faces += 1

    null_mat_slots = [
        slot for slot in sorted(used_slots)
        if slot >= len(mesh.materials) or mesh.materials[slot] is None
    ]

    return {
        "uvLayerCount": len(uv_layers),
        "uvLayers": uv_layers,
        "zeroAreaUvFaces": zero_area_uv_faces,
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
