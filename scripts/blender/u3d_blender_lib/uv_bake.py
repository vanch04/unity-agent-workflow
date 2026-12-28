"""Shared Blender 5.2+ non-overlapping UV unwrap and Cycles CPU PBR texture baking (_D/_N/_M/_AO)."""
import math
from pathlib import Path
from typing import Any, List, Tuple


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
