"""
Turnkey High-Poly Sculpt (.glb from Hunyuan3D) -> Unity 6 Mobile 3-LOD FBX + Baked PBR Pipeline.

Composes `u3d_blender_lib`'s existing `organic_primitives`, `lod_export`, `uv_bake`, and `mesh_ops`
into a single 1-call API (`bake_hunyuan_glb_to_asset`) and standalone Blender 5.2 CLI:
  1. Import external untextured high-poly `.glb`, normalize height, ground at `Z = 0`, apply optional Z-yaw.
  2. Apply 3D object-space procedural shader preset (stone, bronze, jade, bone, ice) to HP sculpt.
  3. Retopo HP -> clean manifold `LOD0` (`retopo_highpoly_to_lowpoly`), unwrap non-overlapping `[0..1]` UV.
  4. Scale-adaptive Cycles HP -> LP PBR bake (`_D.png`, `_N.png`, `_M.png`) with cavity AO + normal boost.
  5. Generate `LOD1` (~50%) & `LOD2` (~25%), export Unity `-Z/+Y` 3-LOD `.fbx`, verify on disk.

Strictly intended for organic/sculptural assets (statues, creatures, masks, cauldrons, rocks) —
NEVER for large architectural buildings (which require tileable `SharedPlates` + modular precision).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

if __package__:
    from . import lod_export, mesh_ops, organic_primitives, uv_bake
else:
    _pkg_parent = str(Path(__file__).resolve().parents[1])
    if _pkg_parent not in sys.path:
        sys.path.insert(0, _pkg_parent)
    from u3d_blender_lib import lod_export, mesh_ops, organic_primitives, uv_bake

MATERIAL_PRESETS: Dict[str, Dict[str, Any]] = {
    "carved_stone": {
        "base_rgb": (0.34, 0.35, 0.33),
        "crevice_rgb": (0.14, 0.16, 0.14),
        "edge_rgb": (0.50, 0.51, 0.48),
        "roughness": 0.78,
        "metallic": 0.0,
    },
    "carved_jade": {
        "base_rgb": (0.20, 0.34, 0.28),
        "crevice_rgb": (0.08, 0.15, 0.13),
        "edge_rgb": (0.36, 0.52, 0.44),
        "roughness": 0.62,
        "metallic": 0.0,
    },
    "aged_bronze": {
        "base_rgb": (0.30, 0.25, 0.17),
        "crevice_rgb": (0.12, 0.20, 0.16),
        "edge_rgb": (0.56, 0.45, 0.28),
        "roughness": 0.48,
        "metallic": 0.82,
    },
    "obsidian_chitin": {
        "base_rgb": (0.18, 0.15, 0.20),
        "crevice_rgb": (0.07, 0.06, 0.09),
        "edge_rgb": (0.36, 0.30, 0.40),
        "roughness": 0.44,
        "metallic": 0.20,
    },
    "ice_crystal": {
        "base_rgb": (0.48, 0.68, 0.78),
        "crevice_rgb": (0.18, 0.32, 0.44),
        "edge_rgb": (0.78, 0.90, 0.96),
        "roughness": 0.35,
        "metallic": 0.0,
    },
    "bone_ivory": {
        "base_rgb": (0.64, 0.58, 0.46),
        "crevice_rgb": (0.28, 0.23, 0.18),
        "edge_rgb": (0.80, 0.75, 0.64),
        "roughness": 0.66,
        "metallic": 0.0,
    },
}


def _make_sculpt_bake_material(name: str, preset_name: str) -> Any:
    """Build a Cycles 3D object-space shader with AO crevices + Pointiness edge wear for HP->LP baking."""
    import bpy

    spec = MATERIAL_PRESETS.get(preset_name, MATERIAL_PRESETS["carved_stone"])
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ramp_edge = nt.nodes.new("ShaderNodeValToRGB")
    ramp_edge.color_ramp.elements[0].position = 0.44
    ramp_edge.color_ramp.elements[0].color = (*spec["crevice_rgb"], 1.0)
    mid_el = ramp_edge.color_ramp.elements.new(0.51)
    mid_el.color = (*spec["base_rgb"], 1.0)
    ramp_edge.color_ramp.elements[1].position = 0.59
    ramp_edge.color_ramp.elements[1].color = (*spec["edge_rgb"], 1.0)
    nt.links.new(geom.outputs["Pointiness"], ramp_edge.inputs["Fac"])

    mix_grain = nt.nodes.new("ShaderNodeMix")
    mix_grain.data_type = "RGBA"
    mix_grain.blend_type = "OVERLAY"
    mix_grain.inputs["Factor"].default_value = 0.22
    nt.links.new(ramp_edge.outputs["Color"], mix_grain.inputs[6])
    nt.links.new(noise.outputs["Fac"], mix_grain.inputs[7])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.65
    nt.links.new(mix_grain.outputs[2], ao.inputs["Color"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.45
    nt.links.new(mix_grain.outputs[2], mix_ao.inputs[6])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs[7])

    nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])
    mesh_ops.set_bsdf_input(bsdf, "Roughness", float(spec["roughness"]))
    mesh_ops.set_bsdf_input(bsdf, "Metallic", float(spec["metallic"]))
    return mat


def retopo_curvature_weighted(
    hp_obj: Any,
    lowpoly_name: str,
    target_tris: int,
    *,
    pre_decimate_tris: int = 50000,
    curvature_factor: float = 3.5,
    shrinkwrap: bool = True,
) -> Tuple[Any, int]:
    """
    Curvature-Weighted Retopo + Shrinkwrap (Method C, verified on 324k Hunyuan3D sculpts).

    Preserves sharp silhouettes (horns, fangs, claws, dorsal spines, facial reliefs) at mobile
    tri budgets (< 3,500 tris) by relaxing flat/smooth torso areas and concentrating triangle
    density on high-curvature features, then Shrinkwrapping back onto the full high-poly mesh.
    """
    import bmesh
    import bpy

    lp = hp_obj.copy()
    lp.data = hp_obj.data.copy()
    lp.name = lowpoly_name
    bpy.context.scene.collection.objects.link(lp)

    bpy.ops.object.select_all(action="DESELECT")
    lp.select_set(True)
    bpy.context.view_layer.objects.active = lp

    cur_tris = sum(max(1, len(p.vertices) - 2) for p in lp.data.polygons)
    if cur_tris > pre_decimate_tris and pre_decimate_tris > target_tris * 3:
        pre = lp.modifiers.new("PreDec", "DECIMATE")
        pre.decimate_type = "COLLAPSE"
        pre.ratio = float(pre_decimate_tris) / float(max(1, cur_tris))
        bpy.ops.object.modifier_apply(modifier=pre.name)
        cur_tris = sum(max(1, len(p.vertices) - 2) for p in lp.data.polygons)

    if cur_tris > target_tris:
        bm = bmesh.new()
        bm.from_mesh(lp.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        curv = [0.0] * len(bm.verts)
        for v in bm.verts:
            if not v.link_edges:
                continue
            ang_sum = 0.0
            cnt = 0
            for e in v.link_edges:
                if len(e.link_faces) == 2:
                    ang_sum += e.calc_face_angle(0.0)
                    cnt += 1
            mean_ang = ang_sum / max(1, cnt)
            curv[v.index] = min(1.0, (mean_ang / 0.55) ** 1.35)

        # 1-ring smooth so high-curvature protection zones stay coherent
        curv_sm = [0.0] * len(bm.verts)
        for v in bm.verts:
            nbrs = [e.other_vert(v).index for e in v.link_edges]
            if nbrs:
                curv_sm[v.index] = 0.5 * curv[v.index] + 0.5 * (sum(curv[i] for i in nbrs) / len(nbrs))
            else:
                curv_sm[v.index] = curv[v.index]
        bm.free()

        vg = lp.vertex_groups.new(name="CurvProtect")
        for idx, val in enumerate(curv_sm):
            vg.add([idx], max(0.05, min(1.0, val)), "REPLACE")

        dec = lp.modifiers.new("CurvDec", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = float(target_tris) / float(max(1, cur_tris))
        dec.vertex_group = vg.name
        dec.invert_vertex_group = True
        dec.vertex_group_factor = float(curvature_factor)
        bpy.ops.object.modifier_apply(modifier=dec.name)

    if shrinkwrap:
        sw = lp.modifiers.new("ShrinkwrapHP", "SHRINKWRAP")
        sw.target = hp_obj
        sw.wrap_method = "NEAREST_SURFACEPOINT"
        sw.wrap_mode = "ON_SURFACE"
        bpy.ops.object.modifier_apply(modifier=sw.name)

    # Ensure clean normals & smooth shading
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()

    actual_tris = sum(max(1, len(p.vertices) - 2) for p in lp.data.polygons)
    return lp, int(actual_tris)


def _render_direct_study_sheet(lp_obj: Any, study_sheet_path: Path, samples: int = 20) -> Optional[str]:
    """Render a clean 2x2 studio study sheet (Front 3/4, Rear 3/4, Side, Wireframe) for 0-token directBake QA."""
    import bpy
    from mathutils import Vector

    study_sheet_path = Path(study_sheet_path).resolve()
    study_sheet_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = study_sheet_path.parent / "_direct_study_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    bb = [lp_obj.matrix_world @ Vector(c) for c in lp_obj.bound_box]
    mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    center = (mn + mx) * 0.5
    rad = max((mx - mn).length * 0.5, 0.5)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    if scene.world is None:
        scene.world = bpy.data.worlds.new("DirectStudyWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.17, 0.19, 0.21, 1.0)
        bg.inputs["Strength"].default_value = 0.8

    temp_objs = []
    for lname, offset, energy in [
        ("DS_Key", Vector((-1.9, -2.0, 2.0)) * rad, 360 * rad * rad),
        ("DS_Rim", Vector((2.0, 1.8, 1.6)) * rad, 240 * rad * rad),
        ("DS_Fill", Vector((1.5, -1.8, 1.1)) * rad, 110 * rad * rad),
    ]:
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = rad * 1.4
        lo = bpy.data.objects.new(lname, ld)
        lo.location = center + offset
        lo.rotation_euler = (center - lo.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lo)
        temp_objs.append(lo)

    cam_d = bpy.data.cameras.new("DS_Cam")
    cam_d.lens = 50
    cam = bpy.data.objects.new("DS_Cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    temp_objs.append(cam)

    # Hide everything except lp_obj
    hidden_prev = []
    for o in scene.objects:
        if o.type == "MESH" and o != lp_obj:
            hidden_prev.append((o, o.hide_render))
            o.hide_render = True
    lp_obj.hide_render = False

    views = [
        ("front34", center + Vector((-1.55, -1.65, 0.72)) * rad),
        ("rear34", center + Vector((1.55, 1.65, 0.72)) * rad),
        ("side", center + Vector((2.25, 0.0, 0.25)) * rad),
    ]
    tile_paths = []
    for tag, pos in views:
        cam.location = pos
        cam.rotation_euler = (center - pos).to_track_quat("-Z", "Y").to_euler()
        out_p = tmp_dir / f"{tag}.png"
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True)
        tile_paths.append(out_p)

    # Wireframe tile
    orig_mats = list(lp_obj.data.materials)
    wmat = bpy.data.materials.new("DS_WireMat")
    wmat.use_nodes = True
    nt = wmat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    wf = nt.nodes.new("ShaderNodeWireframe")
    wf.use_pixel_size = True
    wf.inputs["Size"].default_value = 1.2
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (0.34, 0.40, 0.38, 1.0)
    mix.inputs[7].default_value = (0.04, 0.95, 0.75, 1.0)
    nt.links.new(wf.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    lp_obj.data.materials.clear()
    lp_obj.data.materials.append(wmat)
    cam.location = views[0][1]
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    wire_p = tmp_dir / "wire.png"
    scene.render.filepath = str(wire_p)
    bpy.ops.render.render(write_still=True)
    tile_paths.append(wire_p)

    # Restore materials & visibility, remove temp studio objects
    lp_obj.data.materials.clear()
    for m in orig_mats:
        lp_obj.data.materials.append(m)
    for o, prev_h in hidden_prev:
        o.hide_render = prev_h
    for o in temp_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    # Composite 2x2 grid natively inside Blender (zero external PIL dependency)
    W, H = 512, 512
    grid = bpy.data.images.new("DirectStudySheet", width=W * 2, height=H * 2, alpha=False)
    buf = [0.0] * (W * 2 * H * 2 * 4)
    offsets = [(0, H), (W, H), (0, 0), (W, 0)]
    for tp, (ox, oy) in zip(tile_paths, offsets):
        im = bpy.data.images.load(str(tp))
        px = list(im.pixels[:])
        for row in range(H):
            src_start = row * W * 4
            dst_start = ((oy + row) * (W * 2) + ox) * 4
            buf[dst_start : dst_start + W * 4] = px[src_start : src_start + W * 4]
        bpy.data.images.remove(im)
    grid.pixels.foreach_set(buf)
    grid.filepath_raw = str(study_sheet_path)
    grid.file_format = "PNG"
    grid.save()
    bpy.data.images.remove(grid)
    return str(study_sheet_path)


def bake_hunyuan_glb_to_asset(
    glb_path: Path,
    out_fbx_path: Path,
    tex_dir: Path,
    asset_name: str,
    *,
    target_height_m: float = 3.0,
    rot_z_deg: float = 0.0,
    lod0_tris: int = 3200,
    lod1_ratio: float = 0.50,
    lod2_ratio: float = 0.24,
    voxel_ratio: float = 0.014,
    retopo_mode: str = "curvature",
    curvature_factor: float = 3.5,
    tex_size: int = 1024,
    bake_samples: int = 16,
    material_preset: str = "carved_stone",
    tier: str = "B",
    study_sheet_path: Optional[Path] = None,
    clear_scene: bool = False,
) -> Dict[str, Any]:
    """
    Convert an untextured Hunyuan3D high-poly `.glb` into a verified Unity 3-LOD `.fbx` + baked PBR set.
    Defaults to `retopo_mode='curvature'` (Curvature-Weighted + Shrinkwrap) to preserve sharp silhouettes
    at mobile tri budgets. Returns a summary dict with tri counts, UV audit, bake metrics, and `fbxVerified`.
    """
    import bpy

    if clear_scene:
        mesh_ops.reset_metric_scene()

    hp = organic_primitives.import_external_sculpt_glb(
        Path(glb_path), target_height_m=target_height_m, name=f"{asset_name}_HP_SRC"
    )
    if abs(rot_z_deg) > 1e-3:
        hp.rotation_euler[2] += math.radians(rot_z_deg)
        bpy.ops.object.select_all(action="DESELECT")
        hp.select_set(True)
        bpy.context.view_layer.objects.active = hp
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    hp_tris = sum(len(p.vertices) - 2 for p in hp.data.polygons)
    hp_mat = _make_sculpt_bake_material(f"MAT_{asset_name}_HP", material_preset)
    hp.data.materials.clear()
    hp.data.materials.append(hp_mat)

    if retopo_mode == "curvature":
        lp0, lod0_actual = retopo_curvature_weighted(
            hp,
            lowpoly_name=f"{asset_name}_LOD0",
            target_tris=int(lod0_tris),
            curvature_factor=float(curvature_factor),
            shrinkwrap=True,
        )
    else:
        lp0, lod0_actual = lod_export.retopo_highpoly_to_lowpoly(
            hp,
            lowpoly_name=f"{asset_name}_LOD0",
            target_tris=int(lod0_tris),
            voxel_size=None,
            voxel_ratio=float(voxel_ratio),
            smooth_iters=2,
        )
    uv_bake.unwrap_organic_seams(lp0, island_margin=0.008)

    preset_spec = MATERIAL_PRESETS.get(material_preset, MATERIAL_PRESETS["carved_stone"])
    bake_report = uv_bake.bake_high_to_low_pbr(
        hp,
        lp0,
        Path(tex_dir),
        asset_name,
        size=int(tex_size),
        samples=int(bake_samples),
        default_metallic=float(preset_spec["metallic"]),
        wire_preview=True,
    )

    has_curv = "CurvProtect" in lp0.vertex_groups
    lp1, lod1_actual = lod_export.duplicate_decimated_lod(
        lp0,
        f"{asset_name}_LOD1",
        float(lod1_ratio),
        vertex_group="CurvProtect" if has_curv else None,
        vg_factor=2.5,
        invert_vg=True,
    )
    lp2, lod2_actual = lod_export.duplicate_decimated_lod(
        lp0,
        f"{asset_name}_LOD2",
        float(lod2_ratio),
        vertex_group="CurvProtect" if has_curv else None,
        vg_factor=2.5,
        invert_vg=True,
    )

    # Remove temporary HP source before exporting clean 3-LOD FBX
    bpy.data.objects.remove(hp, do_unlink=True)

    study_out = None
    if study_sheet_path is not None:
        study_out = _render_direct_study_sheet(lp0, Path(study_sheet_path))

    topo_audit = mesh_ops.finalize_topology_and_audit(lp0)
    uv_audit = mesh_ops.audit_uv_coverage(lp0)
    meta0 = {**topo_audit, **uv_audit}
    out_fbx = Path(out_fbx_path).resolve()
    out_fbx.parent.mkdir(parents=True, exist_ok=True)
    baked_map_paths = [str(v) for v in bake_report.get("maps", {}).values()] if isinstance(bake_report.get("maps"), dict) else []
    _, export_stats = lod_export.build_and_export_lods(
        lod0=[lp0],
        meta0=meta0,
        asset_name=asset_name,
        tier=tier,
        out_dir=out_fbx.parent,
        baked_maps=baked_map_paths,
        lod1_parts=[lp1],
        lod2_parts=[lp2],
    )

    return {
        "assetName": asset_name,
        "sourceGlb": str(Path(glb_path).resolve()),
        "fbxPath": str(out_fbx.parent / f"{asset_name}.fbx"),
        "texDir": str(Path(tex_dir).resolve()),
        "materialPreset": material_preset,
        "retopoMode": retopo_mode,
        "studySheet": study_out,
        "hpTris": int(hp_tris),
        "lodTris": {"LOD0": int(lod0_actual), "LOD1": int(lod1_actual), "LOD2": int(lod2_actual)},
        "uvAudit": uv_audit,
        "bake": bake_report,
        "export": export_stats,
    }


def _cli_main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Bake Hunyuan3D high-poly GLB to Unity 3-LOD FBX + PBR")
    p.add_argument("--glb", required=True, help="Input high-poly .glb path")
    p.add_argument("--out-fbx", required=True, help="Output 3-LOD .fbx path")
    p.add_argument("--tex-dir", required=True, help="Output PBR texture directory")
    p.add_argument("--asset-name", required=True, help="Asset prefix (e.g. PF_ND2_TestStatue)")
    p.add_argument("--height", type=float, default=3.0, help="Target height in meters")
    p.add_argument("--rot-z", type=float, default=0.0, help="Optional Z rotation degrees")
    p.add_argument("--lod0-tris", type=int, default=3200, help="Target LOD0 triangle count")
    p.add_argument("--retopo-mode", default="curvature", choices=["curvature", "voxel"], help="Retopo engine")
    p.add_argument("--curvature-factor", type=float, default=3.5, help="Curvature preservation strength")
    p.add_argument("--tex-size", type=int, default=1024, help="Baked texture size (512/1024/2048)")
    p.add_argument("--samples", type=int, default=16, help="Cycles bake samples")
    p.add_argument("--preset", default="carved_stone", choices=sorted(MATERIAL_PRESETS.keys()))
    p.add_argument("--tier", default="B", choices=["A", "B", "C", "D"])
    p.add_argument("--study-sheet", default="", help="Optional output path for 2x2 study-sheet.png")
    args = p.parse_args(argv)

    rep = bake_hunyuan_glb_to_asset(
        glb_path=Path(args.glb),
        out_fbx_path=Path(args.out_fbx),
        tex_dir=Path(args.tex_dir),
        asset_name=args.asset_name,
        target_height_m=args.height,
        rot_z_deg=args.rot_z,
        lod0_tris=args.lod0_tris,
        retopo_mode=args.retopo_mode,
        curvature_factor=args.curvature_factor,
        tex_size=args.tex_size,
        bake_samples=args.samples,
        material_preset=args.preset,
        tier=args.tier,
        study_sheet_path=Path(args.study_sheet) if args.study_sheet else None,
        clear_scene=True,
    )
    print("HIGHPOLY_BAKE_JSON=" + json.dumps(rep, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
