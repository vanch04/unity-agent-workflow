"""Shared Blender 5.2+ geometry, metric setup, skirt, bevel, normals, and topology audit helpers."""
from typing import Any, Dict, List, Tuple


def reset_metric_scene() -> None:
    """Reset to an empty metric Blender scene (1 Blender unit = 1 Unity meter)."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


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
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = metallic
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
    return hero


def recenter_pivot_y0(obj: Any, expected_skirt_depth: float = 0.40) -> None:
    """Center X/Y footprint at world origin while placing ground datum at Z=0 (skirt extending to -expected_skirt_depth)."""
    import bpy
    from mathutils import Vector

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
