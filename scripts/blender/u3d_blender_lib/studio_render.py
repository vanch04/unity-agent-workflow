"""Headless Cycles CPU 5-view turnaround, 3-LOD wireframe renders, and contact-sheet builder for Blind QA."""
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _setup_studio_lighting_and_camera(scene: Any, center: Tuple[float, float, float], radius: float) -> Any:
    import bpy
    from mathutils import Vector

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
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


def _compute_bounds(obj: Any) -> Tuple[Tuple[float, float, float], float]:
    from mathutils import Vector

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    min_v = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    max_v = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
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


def render_turnaround_and_lods(
    lod_objs: List[Any],
    out_dir: Path,
    asset_name: str,
    res_x: int = 640,
    res_y: int = 480,
) -> Dict[str, Any]:
    """
    Render 5-view turnaround (Front, Rear, Left, Right, Iso) on LOD0 + wireframe strip across all LODs.
    Consolidates renders into `turnaround-sheet.png` (and `lods-wireframe.png`) for low-token Blind QA.
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not lod_objs:
        return {"views": [], "lodWireframes": [], "turnaroundSheet": None, "lodSheet": None}

    lod0 = lod_objs[0]
    scene = bpy.context.scene
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100

    center, radius = _compute_bounds(lod0)
    cam = _setup_studio_lighting_and_camera(scene, center, radius)
    dist = radius * 3.5

    # Hide LOD1/LOD2 during LOD0 5-view turnaround
    for idx, obj in enumerate(lod_objs):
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
    for idx, obj in enumerate(lod_objs):
        for j, other in enumerate(lod_objs):
            other.hide_render = j != idx
        wf = obj.modifiers.new("QA_WireOverlay", "WIREFRAME")
        wf.thickness = max(0.004, radius * 0.004)
        wf.use_replace = False
        wf.material_offset = len(obj.data.materials)
        obj.data.materials.append(wire_mat)
        out_lod = out_dir / f"{asset_name}_LOD{idx}_wire.png"
        scene.render.filepath = str(out_lod)
        bpy.ops.render.render(write_still=True)
        lod_pngs.append(out_lod)
        obj.modifiers.remove(wf)
        obj.data.materials.pop()

    # Restore render visibility
    for obj in lod_objs:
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
