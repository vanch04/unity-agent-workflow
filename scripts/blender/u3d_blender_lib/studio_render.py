"""Headless Cycles CPU 5-view turnaround, 3-LOD wireframe renders (single-mesh or semantic sub-mesh groups), and contact-sheet builder for Blind QA."""
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple, Union

from . import mesh_ops


def _setup_studio_lighting_and_camera(scene: Any, center: Tuple[float, float, float], radius: float) -> Any:
    import bpy
    from mathutils import Vector

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    mesh_ops.configure_cycles_threads(scene)
    if hasattr(scene.cycles, "use_denoising"):
        scene.cycles.use_denoising = False
    scene.render.image_settings.file_format = "PNG"

    # Neutral mid-gray world background so silhouettes and albedo contrast read cleanly
    world = bpy.data.worlds.get("U3D_StudioWorld") or bpy.data.worlds.new("U3D_StudioWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") if world.node_tree else None
    if bg is not None:
        bg.inputs["Color"].default_value = (0.34, 0.35, 0.37, 1.0)
        bg.inputs["Strength"].default_value = 0.75

    # Key + Rim lights
    key_data = bpy.data.lights.new("U3D_KeySun", type="SUN")
    key_data.energy = 2.8
    key_obj = bpy.data.objects.new("U3D_KeySun", key_data)
    key_obj.rotation_euler = (math.radians(48.0), math.radians(12.0), math.radians(38.0))
    bpy.context.collection.objects.link(key_obj)

    rim_data = bpy.data.lights.new("U3D_RimSun", type="SUN")
    rim_data.energy = 1.1
    rim_obj = bpy.data.objects.new("U3D_RimSun", rim_data)
    rim_obj.rotation_euler = (math.radians(55.0), 0.0, math.radians(-145.0))
    bpy.context.collection.objects.link(rim_obj)

    cam_data = bpy.data.cameras.new("U3D_StudioCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(1.0, radius * 2.55)
    cam_obj = bpy.data.objects.new("U3D_StudioCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Aim helper target empty
    tgt = bpy.data.objects.new("U3D_CamTarget", None)
    tgt.location = Vector(center)
    bpy.context.collection.objects.link(tgt)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = tgt
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    return cam_obj


def _normalize_lod_groups(lod_objs: Sequence[Union[Any, Sequence[Any]]]) -> List[List[Any]]:
    groups: List[List[Any]] = []
    for item in lod_objs:
        if isinstance(item, (list, tuple)):
            grp = [o for o in item if o is not None]
        else:
            grp = [item] if item is not None else []
        if grp:
            groups.append(grp)
    return groups


def _compute_bounds(objs: Sequence[Any]) -> Tuple[Tuple[float, float, float], float]:
    from mathutils import Vector

    all_corners = [obj.matrix_world @ Vector(c) for obj in objs for c in obj.bound_box]
    min_v = Vector((min(c.x for c in all_corners), min(c.y for c in all_corners), min(c.z for c in all_corners)))
    max_v = Vector((max(c.x for c in all_corners), max(c.y for c in all_corners), max(c.z for c in all_corners)))
    center = (min_v + max_v) * 0.5
    radius = max(0.5, (max_v - min_v).length * 0.5)
    return (center.x, center.y, center.z), radius


def _stitch_contact_sheet(images: List[Path], out_sheet: Path, cols: int, tile_w: int, tile_h: int) -> bool:
    """Invoke shared scripts/python/build_contact_sheet.py if present to stitch consolidated QA panel."""
    kit_root = Path(__file__).resolve().parents[3]
    builder = kit_root / "scripts" / "python" / "build_contact_sheet.py"
    if not builder.is_file() or not images:
        return False
    cmd = [
        sys.executable,
        "-B",
        str(builder),
        "--cols",
        str(cols),
        "--tile",
        f"{int(tile_w)}x{int(tile_h)}",
        "--out",
        str(out_sheet),
    ] + [str(p) for p in images]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0 and out_sheet.is_file()


def _create_y0_skirt_mask(center: Tuple[float, float, float], radius: float) -> Any:
    """Create a temporary unlit background-matched slab masking subterranean Z < 0 terrain skirts from ortho silhouettes."""
    import bpy

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(center[0], center[1], -1.0))
    mask = bpy.context.active_object
    mask.name = "U3D_Studio_Y0_SkirtMask"
    span = max(20.0, radius * 4.5)
    mask.scale = (span, span, 2.0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    mat = bpy.data.materials.new("U3D_Studio_Y0_MaskMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    # Matches the mid-gray Cycles world studio backdrop so overlay_compare.py extracts strictly Z >= 0 geometry
    emit.inputs["Color"].default_value = (0.255, 0.263, 0.278, 1.0)
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    mask.data.materials.append(mat)
    if hasattr(mask, "visible_shadow"):
        mask.visible_shadow = False
    return mask


def render_turnaround_and_lods(
    lod_objs: Sequence[Union[Any, Sequence[Any]]],
    out_dir: Path,
    asset_name: str,
    res_x: int = 640,
    res_y: int = 480,
    mask_below_z0: bool = True,
) -> Dict[str, Any]:
    """
    Render 5-view turnaround (Front, Rear, Left, Right, Iso) on LOD0 + wireframe strip across all LODs.
    Accepts BOTH single-mesh `[LOD0, LOD1, LOD2]` AND semantic sub-mesh groups `[[LOD0_parts...], [LOD1_parts...], [LOD2_parts...]]`.
    Consolidates renders into `turnaround-sheet.png` (and `lods-wireframe.png`) for crisp Blind QA.
    When `mask_below_z0=True` (default), hides `-0.40 m` terrain skirts below Z=0 so ortho silhouette overlays match ground datum.
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    lod_groups = _normalize_lod_groups(lod_objs)
    if not lod_groups:
        return {"views": [], "lodWireframes": [], "turnaroundSheet": None, "lodSheet": None}

    lod0_group = lod_groups[0]
    scene = bpy.context.scene
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100

    center, radius = _compute_bounds(lod0_group)
    cam = _setup_studio_lighting_and_camera(scene, center, radius)
    dist = radius * 3.5
    skirt_mask = _create_y0_skirt_mask(center, radius) if mask_below_z0 else None

    # Hide LOD1/LOD2 groups during LOD0 5-view turnaround
    for idx, grp in enumerate(lod_groups):
        for obj in grp:
            obj.hide_render = idx != 0

    cx, cy, cz = center
    views = [
        ("front", (cx, cy - dist, cz)),
        ("rear", (cx, cy + dist, cz)),
        ("left", (cx - dist, cy, cz)),
        ("right", (cx + dist, cy, cz)),
        ("iso", (cx + dist * 0.72, cy - dist * 0.72, cz + dist * 0.58)),
    ]

    rendered_views: List[Path] = []
    for tag, loc in views:
        cam.location = loc
        out_png = out_dir / f"{asset_name}_{tag}.png"
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        rendered_views.append(out_png)

    # Render 3-LOD wireframe overlay comparison from Iso camera
    cam.location = (cx + dist * 0.72, cy - dist * 0.72, cz + dist * 0.58)
    wire_mat = bpy.data.materials.new("U3D_WireMat")
    if wire_mat.node_tree is None:
        wire_mat.use_nodes = True
    bsdf = wire_mat.node_tree.nodes.get("Principled BSDF") if wire_mat.node_tree else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.12, 0.85, 0.78, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.6

    lod_pngs: List[Path] = []
    for idx, grp in enumerate(lod_groups):
        for j, other_grp in enumerate(lod_groups):
            for other in other_grp:
                other.hide_render = j != idx
        added_wf: List[Tuple[Any, Any]] = []
        for obj in grp:
            wf = obj.modifiers.new("QA_WireOverlay", "WIREFRAME")
            wf.thickness = max(0.004, radius * 0.004)
            wf.use_replace = False
            wf.material_offset = len(obj.data.materials)
            obj.data.materials.append(wire_mat)
            added_wf.append((obj, wf))
        out_lod = out_dir / f"{asset_name}_LOD{idx}_wire.png"
        scene.render.filepath = str(out_lod)
        bpy.ops.render.render(write_still=True)
        lod_pngs.append(out_lod)
        for obj, wf in added_wf:
            obj.modifiers.remove(wf)
            obj.data.materials.pop()

    # Clean up temporary skirt mask & restore render visibility
    if skirt_mask is not None:
        bpy.data.objects.remove(skirt_mask, do_unlink=True)
    for grp in lod_groups:
        for obj in grp:
            obj.hide_render = False

    turnaround_sheet = out_dir / "turnaround-sheet.png"
    lod_sheet = out_dir / "lods-wireframe.png"
    has_turn_sheet = _stitch_contact_sheet(rendered_views, turnaround_sheet, cols=3, tile_w=res_x, tile_h=res_y)
    has_lod_sheet = _stitch_contact_sheet(lod_pngs, lod_sheet, cols=max(1, len(lod_pngs)), tile_w=res_x, tile_h=res_y)

    return {
        "views": [p.name for p in rendered_views],
        "lodWireframes": [p.name for p in lod_pngs],
        "turnaroundSheet": turnaround_sheet.name if has_turn_sheet else None,
        "lodSheet": lod_sheet.name if has_lod_sheet else None,
    }
