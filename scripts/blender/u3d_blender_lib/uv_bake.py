"""Shared Blender 5.2+ non-overlapping UV unwrap, Cycles CPU PBR baking (_D/_N/_M/_AO), and Multires cage normal baking."""
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple


def unwrap_non_overlapping(obj: Any, angle_limit_deg: float = 66.0, island_margin: float = 0.02) -> None:
    """Perform Smart UV Project with non-overlapping island margin for clean PBR baking."""
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(float(angle_limit_deg)),
        island_margin=float(island_margin),
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    if obj.data is not None:
        obj.data.update()


def _resolve_multires_bake_attrs(render: Any) -> Tuple[Any, str, Any, str]:
    """Resolve Blender 5.x (`render.bake.use_multires`) vs 4.x (`render.use_bake_multires`) property layouts."""
    if hasattr(render.bake, "use_multires"):
        return render.bake, "use_multires", render.bake, "type"
    if hasattr(render, "use_bake_multires") and hasattr(render, "bake_type"):
        return render, "use_bake_multires", render, "bake_type"
    raise RuntimeError("Installed Blender does not expose Multires baking properties.")


def bake_multires_normal(
    obj: Any,
    out_png: Path,
    size: int = 1024,
    margin: int = 16,
) -> Dict[str, Any]:
    """
    Bake high-poly Multires sculpt detail onto the Level-0 export cage normal map (`Non-Color` PNG),
    keeping Blender 4.x & 5.x compatibility and restoring all temporary scene/modifier settings safely.
    """
    import bpy

    if obj.type != "MESH" or not obj.data.uv_layers:
        raise ValueError("bake_multires_normal requires a mesh object with at least one UV layer.")
    multires_mods = [m for m in obj.modifiers if m.type == "MULTIRES"]
    if len(multires_mods) != 1 or obj.modifiers[-1] != multires_mods[0]:
        raise ValueError("Exactly one MULTIRES modifier must be last in the modifier stack.")
    multires = multires_mods[0]
    if multires.total_levels < 1:
        raise ValueError("MULTIRES modifier must have >= 1 sculpt subdivision level.")

    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    render = scene.render
    use_owner, use_attr, type_owner, type_attr = _resolve_multires_bake_attrs(render)
    saved = [
        (multires, "levels", multires.levels),
        (multires, "render_levels", multires.render_levels),
        (render, "engine", render.engine),
        (type_owner, type_attr, getattr(type_owner, type_attr)),
        (use_owner, use_attr, getattr(use_owner, use_attr)),
        (render.bake, "margin", render.bake.margin),
    ]

    img = bpy.data.images.new(f"T_{obj.name}_MultiresN", width=int(size), height=int(size), alpha=False)
    img.colorspace_settings.name = "Non-Color"
    temp_nodes: List[Tuple[Any, Any]] = []
    created_default_mat = False

    if len(obj.data.materials) == 0:
        default_mat = bpy.data.materials.new(f"M_{obj.name}_MultiresBake")
        if default_mat.node_tree is None:
            default_mat.use_nodes = True
        obj.data.materials.append(default_mat)
        created_default_mat = True

    try:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        for mat in obj.data.materials:
            if not mat:
                continue
            if mat.node_tree is None:
                mat.use_nodes = True
            nt = mat.node_tree
            tex_node = nt.nodes.new("ShaderNodeTexImage")
            tex_node.image = img
            nt.nodes.active = tex_node
            temp_nodes.append((nt, tex_node))

        # Level 0 cage must match the exported low-poly mesh identically
        multires.levels = 0
        multires.render_levels = multires.total_levels
        render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        setattr(use_owner, use_attr, True)
        enum_ids = [e.identifier for e in type_owner.bl_rna.properties[type_attr].enum_items]
        normal_id = "NORMALS" if "NORMALS" in enum_ids else "NORMAL"
        setattr(type_owner, type_attr, normal_id)
        render.bake.margin = int(margin)

        res = bpy.ops.object.bake_image()
        if "FINISHED" not in res:
            raise RuntimeError(f"Multires normal bake did not finish: {res}")

        img.filepath_raw = str(out_png)
        img.file_format = "PNG"
        img.save()
        if not out_png.is_file() or out_png.stat().st_size == 0:
            raise RuntimeError(f"Multires normal bake wrote empty file: {out_png}")

        return {
            "object": obj.name,
            "bakeLevel": 0,
            "sculptLevels": int(multires.total_levels),
            "size": int(size),
            "normalPath": str(out_png),
        }
    finally:
        # Restore use_multires before bake type (toggling use_multires changes valid enum values)
        for owner, attr, value in reversed(saved):
            setattr(owner, attr, value)
        for nt, tex_node in temp_nodes:
            nt.nodes.remove(tex_node)
        bpy.data.images.remove(img)
        if created_default_mat and len(obj.data.materials) > 0:
            obj.data.materials.pop()


def bake_cycles_pbr(
    obj: Any,
    out_dir: Path,
    asset_name: str,
    size: int = 512,
    samples: int = 16,
    include_mask: bool = True,
) -> List[str]:
    """
    Bake Cycles CPU PBR maps for `obj`:
      - `T_<assetName>_D.png`  : Diffuse Albedo Color (sRGB)
      - `T_<assetName>_N.png`  : Tangent-Space Normal (Non-Color)
      - `T_<assetName>_M.png`  : Roughness / Smoothness Mask (Non-Color, optional)
      - `T_<assetName>_AO.png` : Ambient Occlusion (Non-Color)
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = max(4, int(samples))
    scene.render.bake.margin = 8

    passes: List[Tuple[str, str, str]] = [
        ("_D", "DIFFUSE", "sRGB"),
        ("_N", "NORMAL", "Non-Color"),
    ]
    if include_mask:
        passes.append(("_M", "ROUGHNESS", "Non-Color"))
    passes.append(("_AO", "AO", "Non-Color"))

    baked_paths: List[str] = []
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    for suffix, bake_type, colorspace in passes:
        img_name = f"T_{asset_name}{suffix}"
        img = bpy.data.images.new(img_name, width=int(size), height=int(size), alpha=False)
        img.colorspace_settings.name = colorspace
        temp_nodes = []
        for mat in obj.data.materials:
            if not mat:
                continue
            if mat.node_tree is None:
                mat.use_nodes = True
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
