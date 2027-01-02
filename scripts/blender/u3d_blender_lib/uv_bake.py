"""
Shared Blender 5.2+ Universal UV Unwrap & Cycles CPU PBR Baking (`u3d_blender_lib.uv_bake`).

Domain-agnostic PBR baker with Unity-compliant RGBA Mask packing (`R=Metallic, G=AO, B=0, A=Smoothness`):
  - `unwrap_non_overlapping` : Smart UV Project with safe non-overlapping island margins.
  - `bake_multires_normal`   : Multires Level-0 cage normal baking (Blender 4.x & 5.x safe).
  - `bake_cycles_pbr`        : Self-bake `_D/_N/_M/_AO` for a single mesh with true Unity RGBA `_M`.
  - `bake_high_to_low_pbr`   : Scale-adaptive HP -> LP anti-bleed baker with metallic-safe Diffuse,
                               true Unity RGBA `_M`, UV-island-only `blackMissPct` audit, and preview wiring.
"""
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import mesh_ops


def unwrap_non_overlapping(obj: Any, angle_limit_deg: float = 66.0, island_margin: float = 0.025) -> None:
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


def unwrap_organic_seams(
    obj: Any,
    island_margin: float = 0.008,
    smooth_iters: int = 6,
    min_chart_faces: int = 16,
) -> Dict[str, int]:
    """
    Seam-guided LSCM/Angle-Based UV unwrapper for organic triangulated sculpts (Hunyuan3D / retopo).
    Groups each connected component into smooth 6-axis normal charts, merges tiny fragments, cuts
    clean seams only along chart boundaries (plus a midline seam on any closed single-chart shell),
    and runs Angle-Based LSCM unwrap + average scale + island packing.
    Eliminates Smart UV Project 'confetti shattering' and boosts texel coverage from ~25% to ~70%+.
    """
    import bpy
    import bmesh
    from collections import deque

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="OBJECT")

    me = obj.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    for e in bm.edges:
        e.seam = False

    n_faces = len(bm.faces)
    if n_faces == 0:
        bm.free()
        return {"charts": 0, "seamEdges": 0}

    # Precompute face adjacency
    face_adj: List[List[Tuple[int, float]]] = [[] for _ in range(n_faces)]
    for e in bm.edges:
        if len(e.link_faces) == 2:
            f0, f1 = e.link_faces[0].index, e.link_faces[1].index
            elen = max(1e-6, e.calc_length())
            face_adj[f0].append((f1, elen))
            face_adj[f1].append((f0, elen))

    # Find connected components of faces
    visited = [False] * n_faces
    components: List[List[int]] = []
    for i in range(n_faces):
        if visited[i]:
            continue
        comp: List[int] = []
        q = deque([i])
        visited[i] = True
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nb, _ in face_adj[cur]:
                if not visited[nb]:
                    visited[nb] = True
                    q.append(nb)
        components.append(comp)

    chart_id = [-1] * n_faces
    next_chart_offset = 0

    for comp in components:
        if len(comp) <= max(24, min_chart_faces * 2):
            # Small component (e.g. eye sphere, tooth, claw tip): split cleanly into 2 hemispheres along X
            cx = sum(bm.faces[fi].calc_center_median().x for fi in comp) / len(comp)
            for fi in comp:
                side = 0 if bm.faces[fi].calc_center_median().x >= cx else 1
                chart_id[fi] = next_chart_offset + side
            next_chart_offset += 2
            continue

        # Initial 6-axis dominant normal chart assignment
        local_label: Dict[int, int] = {}
        for fi in comp:
            n = bm.faces[fi].normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            if ax >= ay and ax >= az:
                lbl = 0 if n.x >= 0.0 else 1
            elif ay >= ax and ay >= az:
                lbl = 2 if n.y >= 0.0 else 3
            else:
                lbl = 4 if n.z >= 0.0 else 5
            local_label[fi] = lbl

        # Edge-length-weighted majority smoothing to eliminate jagged boundaries & tiny speckles
        for _ in range(max(1, int(smooth_iters))):
            updates: Dict[int, int] = {}
            for fi in comp:
                votes: Dict[int, float] = {}
                for nb, elen in face_adj[fi]:
                    nl = local_label.get(nb)
                    if nl is not None:
                        votes[nl] = votes.get(nl, 0.0) + elen
                if votes:
                    best_lbl = max(votes.items(), key=lambda kv: kv[1])[0]
                    if best_lbl != local_label[fi]:
                        updates[fi] = best_lbl
            local_label.update(updates)
            if not updates:
                break

        # Merge tiny disconnected sub-patches (< min_chart_faces) into their largest neighboring patch
        for _ in range(4):
            sub_vis: Dict[int, bool] = {}
            merged_any = False
            for fi in comp:
                if sub_vis.get(fi):
                    continue
                lbl = local_label[fi]
                patch: List[int] = []
                q = deque([fi])
                sub_vis[fi] = True
                while q:
                    cur = q.popleft()
                    patch.append(cur)
                    for nb, _ in face_adj[cur]:
                        if (not sub_vis.get(nb)) and local_label.get(nb) == lbl:
                            sub_vis[nb] = True
                            q.append(nb)
                if len(patch) < min_chart_faces:
                    border_votes: Dict[int, float] = {}
                    for pf in patch:
                        for nb, elen in face_adj[pf]:
                            nl = local_label.get(nb)
                            if nl is not None and nl != lbl:
                                border_votes[nl] = border_votes.get(nl, 0.0) + elen
                    if border_votes:
                        target_lbl = max(border_votes.items(), key=lambda kv: kv[1])[0]
                        for pf in patch:
                            local_label[pf] = target_lbl
                        merged_any = True
            if not merged_any:
                break

        # Remap local labels to unique global chart IDs; if everything collapsed to 1 closed chart, bisect along X
        unique_lbls = sorted(set(local_label.values()))
        if len(unique_lbls) <= 1:
            cx = sum(bm.faces[fi].calc_center_median().x for fi in comp) / len(comp)
            for fi in comp:
                chart_id[fi] = next_chart_offset + (0 if bm.faces[fi].calc_center_median().x >= cx else 1)
            next_chart_offset += 2
        else:
            remap = {old: next_chart_offset + idx for idx, old in enumerate(unique_lbls)}
            for fi in comp:
                chart_id[fi] = remap[local_label[fi]]
            next_chart_offset += len(unique_lbls)

    seam_edges = 0
    for e in bm.edges:
        if len(e.link_faces) == 2:
            if chart_id[e.link_faces[0].index] != chart_id[e.link_faces[1].index]:
                e.seam = True
                seam_edges += 1

    bm.to_mesh(me)
    bm.free()
    me.update()

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=float(island_margin))
    try:
        bpy.ops.uv.average_islands_scale()
    except Exception:
        pass
    try:
        bpy.ops.uv.pack_islands(margin=float(island_margin), rotate=True)
    except Exception:
        pass
    bpy.ops.object.mode_set(mode="OBJECT")
    me.update()
    return {"charts": int(next_chart_offset), "seamEdges": int(seam_edges)}


def _bbox_diagonal(obj: Any) -> float:
    from mathutils import Vector

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    return max(
        1e-3,
        math.sqrt((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2),
    )


def _temp_zero_metallic(obj: Any) -> Tuple[List[Tuple[Any, float]], float]:
    """
    Temporarily zero unlinked Principled BSDF Metallic inputs on `obj` before a Cycles DIFFUSE pass
    (Cycles bakes Metallic=1.0 surfaces as pitch-black in DIFFUSE!). Returns `(saved_list, max_metallic)`.
    """
    saved: List[Tuple[Any, float]] = []
    max_metal = 0.0
    for mat in obj.data.materials:
        if not mat or not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            inp = node.inputs.get("Metallic")
            if inp is not None and not inp.is_linked:
                val = float(inp.default_value)
                max_metal = max(max_metal, val)
                if val > 0.0:
                    saved.append((inp, val))
                    inp.default_value = 0.0
    return saved, max_metal


def _restore_metallic(saved: Sequence[Tuple[Any, float]]) -> None:
    for inp, val in saved:
        inp.default_value = val


def _pack_albedo_and_unity_mask(
    img_d: Any,
    img_r: Any,
    img_ao: Any,
    size: int,
    *,
    ao_into_albedo: float = 0.20,
    ao_gamma: float = 1.05,
    img_e: Optional[Any] = None,
    max_smoothness: float = 0.55,
    metallic: float = 0.0,
) -> Tuple[Any, float, bool]:
    """
    Fast numpy-accelerated (with pure-Python fallback) post-bake packer:
      - Multiplies subtle floored AO cavity tint `(1 - ao_w) + ao_w * (max(0.38, ao) ** ao_gamma)` into
        non-emissive Albedo (`_D`) pixels while preserving emissive pixels (`max(E_rgb) > 0.12`) untouched.
      - Replaces empty UV-gutter pitch-black pixels in `_D` (with mean island RGB) AND in `_AO`/`_M.g`
        (with `1.0` white) so mipmaps never bleed black charcoal seams across UV island edges.
      - Packs Unity URP/Standard RGBA Mask (`_M`): R=Metallic, G=AO, B=0, A=Smoothness (`1 - Roughness`,
        clamped to `[0.06, max_smoothness]`).
      - Measures `blackMissPct` strictly on baked UV islands (`alpha > 0.5`), ignoring empty UV gutters.
    Returns `(img_m, black_miss_pct, has_emissive)`.
    """
    import bpy

    n_pix = int(size) * int(size)
    ao_w = max(0.0, min(0.85, float(ao_into_albedo)))
    gamma_v = max(0.25, min(3.0, float(ao_gamma)))
    max_sm = max(0.06, min(0.98, float(max_smoothness)))
    metal_v = max(0.0, min(1.0, float(metallic)))

    img_m = bpy.data.images.new(f"{img_d.name}_PackedM", width=int(size), height=int(size), alpha=True)
    img_m.colorspace_settings.name = "Non-Color"

    try:
        import numpy as np

        d_arr = np.empty(n_pix * 4, dtype=np.float32)
        r_arr = np.empty(n_pix * 4, dtype=np.float32)
        ao_arr = np.empty(n_pix * 4, dtype=np.float32)
        img_d.pixels.foreach_get(d_arr)
        img_r.pixels.foreach_get(r_arr)
        img_ao.pixels.foreach_get(ao_arr)

        d4 = d_arr.reshape((n_pix, 4))
        r4 = r_arr.reshape((n_pix, 4))
        ao4 = ao_arr.reshape((n_pix, 4))

        emit_mask = np.zeros(n_pix, dtype=bool)
        has_emissive = False
        if img_e is not None:
            e_arr = np.empty(n_pix * 4, dtype=np.float32)
            img_e.pixels.foreach_get(e_arr)
            e4 = e_arr.reshape((n_pix, 4))
            emit_luma = np.maximum(np.maximum(e4[:, 0], e4[:, 1]), e4[:, 2])
            emit_mask = emit_luma > 0.12
            has_emissive = bool(np.any(emit_mask))

        island_mask = d4[:, 3] > 0.5
        island_count = int(np.count_nonzero(island_mask))
        if island_count > 0:
            rgb_sum = d4[:, 0] + d4[:, 1] + d4[:, 2]
            black_misses = int(np.count_nonzero(island_mask & (~emit_mask) & (rgb_sum < 0.015)))
            black_miss_pct = round(100.0 * black_misses / island_count, 2)
        else:
            black_miss_pct = 0.0

        ao_v = np.clip(ao4[:, 0], 0.0, 1.0)
        # Replace unbaked pitch-black UV gutter pixels in AO with 1.0 (white) so Unity mipmaps never bleed black seams
        gutter_ao = (~island_mask) & (ao_v < 0.02)
        ao_v = np.where(gutter_ao, 1.0, ao_v)
        ao_clean = np.maximum(0.38, ao_v)
        rough_v = np.clip(r4[:, 0], 0.04, 0.96)
        ao_shaped = np.power(ao_clean, gamma_v)
        shade = (1.0 - ao_w) + ao_w * ao_shaped
        if has_emissive:
            shade = np.where(emit_mask, 1.0, shade)

        out_d = np.empty_like(d4)
        out_d[:, :3] = np.clip(d4[:, :3] * shade[:, None], 0.0, 1.0)
        # Replace unbaked empty-gutter pitch-black pixels with mean baked island RGB so mipmaps never bleed black seams
        if island_count > 0:
            mean_rgb = out_d[island_mask, :3].mean(axis=0)
            gutter_black = (~island_mask) & ((d4[:, 0] + d4[:, 1] + d4[:, 2]) < 1e-4)
            out_d[gutter_black, :3] = mean_rgb
        out_d[:, 3] = 1.0
        img_d.pixels.foreach_set(out_d.ravel())

        # Write cleaned gutter-free AO back into img_ao so standalone _AO.png also has zero black mipmap seams
        out_ao = np.empty_like(ao4)
        out_ao[:, 0] = ao_clean
        out_ao[:, 1] = ao_clean
        out_ao[:, 2] = ao_clean
        out_ao[:, 3] = 1.0
        img_ao.pixels.foreach_set(out_ao.ravel())

        smooth_v = np.clip(1.0 - rough_v, 0.06, max_sm)
        out_m = np.empty((n_pix, 4), dtype=np.float32)
        out_m[:, 0] = metal_v
        out_m[:, 1] = ao_clean
        out_m[:, 2] = 0.0
        out_m[:, 3] = smooth_v
        img_m.pixels.foreach_set(out_m.ravel())
        return img_m, black_miss_pct, has_emissive
    except ImportError:
        px_d = list(img_d.pixels[:])
        px_r = list(img_r.pixels[:])
        px_ao = list(img_ao.pixels[:])
        px_e = list(img_e.pixels[:]) if img_e is not None else None
        out_d = [0.0] * (n_pix * 4)
        out_m = [0.0] * (n_pix * 4)
        island_count = 0
        black_misses = 0
        has_emissive = False
        for i in range(n_pix):
            k = i * 4
            r0, g0, b0, a0 = px_d[k], px_d[k + 1], px_d[k + 2], px_d[k + 3]
            is_emit = False
            if px_e is not None and max(px_e[k], px_e[k + 1], px_e[k + 2]) > 0.12:
                is_emit = True
                has_emissive = True
            if a0 > 0.5:
                island_count += 1
                if (not is_emit) and (r0 + g0 + b0) < 0.015:
                    black_misses += 1
            ao_v = 1.0 if (a0 <= 0.5 and px_ao[k] < 0.02) else max(0.38, min(1.0, px_ao[k]))
            rough_v = max(0.04, min(0.96, px_r[k]))
            shade = 1.0 if is_emit else ((1.0 - ao_w) + ao_w * (ao_v ** gamma_v))
            out_d[k : k + 4] = (min(1.0, r0 * shade), min(1.0, g0 * shade), min(1.0, b0 * shade), 1.0)
            px_ao[k : k + 4] = (ao_v, ao_v, ao_v, 1.0)
            smooth_v = max(0.06, min(max_sm, 1.0 - rough_v))
            out_m[k : k + 4] = (metal_v, ao_v, 0.0, smooth_v)
        img_d.pixels[:] = out_d
        img_ao.pixels[:] = px_ao
        img_m.pixels[:] = out_m
        black_miss_pct = round(100.0 * black_misses / max(1, island_count), 2) if island_count > 0 else 0.0
        return img_m, black_miss_pct, has_emissive


def _boost_normal_map_pixels(img_n: Any, strength: float = 1.15) -> None:
    """Amplify tangent-space normal XY relief while clamping Z >= 0.38 so steep/thin sculpts never bake inverted black shadows."""
    s = float(strength)
    n_pix = int(img_n.size[0]) * int(img_n.size[1])
    if n_pix <= 0:
        return
    try:
        import numpy as np
        px = np.empty(n_pix * 4, dtype=np.float32)
        img_n.pixels.foreach_get(px)
        rgba = px.reshape((n_pix, 4))
        nx = (rgba[:, 0] * 2.0 - 1.0) * s
        ny = (rgba[:, 1] * 2.0 - 1.0) * s
        nz = np.maximum(0.38, rgba[:, 2] * 2.0 - 1.0)
        # Clamp extreme tangent tilt (< 68 deg) so thin backlit petals/leaves never invert N·L into charcoal blotches
        xy_len = np.sqrt(nx * nx + ny * ny)
        max_xy = nz * 1.45
        scale = np.where(xy_len > max_xy, max_xy / np.maximum(xy_len, 1e-6), 1.0)
        nx *= scale
        ny *= scale
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgba[:, 0] = np.clip(nx * inv_len * 0.5 + 0.5, 0.0, 1.0)
        rgba[:, 1] = np.clip(ny * inv_len * 0.5 + 0.5, 0.0, 1.0)
        rgba[:, 2] = np.clip(nz * inv_len * 0.5 + 0.5, 0.0, 1.0)
        img_n.pixels.foreach_set(rgba.ravel())
    except ImportError:
        px = list(img_n.pixels[:])
        for i in range(n_pix):
            k = i * 4
            nx = (px[k] * 2.0 - 1.0) * s
            ny = (px[k + 1] * 2.0 - 1.0) * s
            nz = max(0.38, px[k + 2] * 2.0 - 1.0)
            xy_len = math.hypot(nx, ny)
            max_xy = nz * 1.45
            if xy_len > max_xy and xy_len > 1e-6:
                sc = max_xy / xy_len
                nx *= sc
                ny *= sc
            inv_len = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            px[k] = max(0.0, min(1.0, nx * inv_len * 0.5 + 0.5))
            px[k + 1] = max(0.0, min(1.0, ny * inv_len * 0.5 + 0.5))
            px[k + 2] = max(0.0, min(1.0, nz * inv_len * 0.5 + 0.5))
        img_n.pixels[:] = px


def _wire_baked_preview_material(
    obj: Any,
    mat_name: str,
    albedo_png: Path,
    normal_png: Path,
    *,
    roughness: float = 0.72,
    metallic: float = 0.0,
) -> Any:
    """Bind baked `_D.png` and `_N.png` onto `obj` so studio renders immediately display real baked maps."""
    import bpy

    mat = mesh_ops.ensure_principled_material(mat_name, (0.6, 0.6, 0.6, 1.0), roughness=roughness, metallic=metallic)
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
    if bsdf is not None:
        if albedo_png.is_file():
            d_img = bpy.data.images.load(str(albedo_png), check_existing=True)
            d_tex = nt.nodes.new("ShaderNodeTexImage")
            d_tex.image = d_img
            nt.links.new(d_tex.outputs["Color"], bsdf.inputs["Base Color"])
        if normal_png.is_file():
            n_img = bpy.data.images.load(str(normal_png), check_existing=True)
            n_img.colorspace_settings.name = "Non-Color"
            n_tex = nt.nodes.new("ShaderNodeTexImage")
            n_tex.image = n_img
            n_map = nt.nodes.new("ShaderNodeNormalMap")
            n_map.inputs["Strength"].default_value = 0.90
            nt.links.new(n_tex.outputs["Color"], n_map.inputs["Color"])
            nt.links.new(n_map.outputs["Normal"], bsdf.inputs["Normal"])

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return mat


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

        multires.levels = 0
        multires.render_levels = multires.total_levels
        render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        mesh_ops.configure_cycles_threads(scene)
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
    max_smoothness: float = 0.85,
    default_metallic: float = 0.0,
) -> List[str]:
    """
    Self-bake Cycles CPU PBR maps for `obj` into Unity-ready PNGs:
      - `T_<assetName>_D.png`  : Albedo Color (sRGB, metallic-safe)
      - `T_<assetName>_N.png`  : Tangent-Space Normal (Non-Color)
      - `T_<assetName>_M.png`  : Unity RGBA Mask (R=Metallic, G=AO, B=0, A=Smoothness, optional)
      - `T_<assetName>_AO.png` : Ambient Occlusion (Non-Color)
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not obj.data.uv_layers:
        unwrap_non_overlapping(obj)

    scene = bpy.context.scene
    bake = scene.render.bake
    saved_state = (
        scene.render.engine,
        scene.view_settings.view_transform,
        scene.render.image_settings.file_format,
        scene.render.image_settings.color_mode,
        bake.margin,
        bake.use_clear,
    )
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = max(4, int(samples))
    mesh_ops.configure_cycles_threads(scene)
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    bake.margin = 12
    bake.use_clear = True
    if hasattr(bake, "margin_type"):
        bake.margin_type = "EXTEND"

    def _run_pass(tag: str, btype: str, cs: str, alpha: bool = False) -> Any:
        img = bpy.data.images.new(f"T_{asset_name}_{tag}", width=int(size), height=int(size), alpha=alpha)
        img.colorspace_settings.name = cs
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
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if btype == "DIFFUSE":
            bake.use_pass_direct = False
            bake.use_pass_indirect = False
            bake.use_pass_color = True
        bpy.ops.object.bake(type=btype)
        for nt, tex_node in temp_nodes:
            nt.nodes.remove(tex_node)
        return img

    created_imgs: List[Any] = []
    baked_paths: List[str] = []
    try:
        saved_metal, detected_metal = _temp_zero_metallic(obj)
        try:
            img_d = _run_pass("D", "DIFFUSE", "sRGB", alpha=True)
            created_imgs.append(img_d)
        finally:
            _restore_metallic(saved_metal)

        img_n = _run_pass("N", "NORMAL", "Non-Color", alpha=False)
        img_ao = _run_pass("AO", "AO", "Non-Color", alpha=False)
        created_imgs.extend([img_n, img_ao])

        if include_mask:
            img_r = _run_pass("R", "ROUGHNESS", "Non-Color", alpha=False)
            created_imgs.append(img_r)
            metal_out = detected_metal if detected_metal > 0.0 else float(default_metallic)
            img_m, _, _ = _pack_albedo_and_unity_mask(
                img_d, img_r, img_ao, size,
                ao_into_albedo=0.0,
                max_smoothness=max_smoothness,
                metallic=metal_out,
            )
            created_imgs.append(img_m)
            to_save = [(img_d, "D"), (img_n, "N"), (img_m, "M"), (img_ao, "AO")]
        else:
            to_save = [(img_d, "D"), (img_n, "N"), (img_ao, "AO")]

        for im, tag in to_save:
            p = out_dir / f"T_{asset_name}_{tag}.png"
            im.filepath_raw = str(p)
            im.file_format = "PNG"
            im.save()
            baked_paths.append(p.name)
    finally:
        for im in created_imgs:
            bpy.data.images.remove(im)
        (
            scene.render.engine,
            scene.view_settings.view_transform,
            scene.render.image_settings.file_format,
            scene.render.image_settings.color_mode,
            bake.margin,
            bake.use_clear,
        ) = saved_state

    return baked_paths


def bake_high_to_low_pbr(
    hp_obj: Any,
    lp_obj: Any,
    out_dir: Path,
    asset_name: str,
    *,
    size: int = 1024,
    samples: int = 16,
    cage_extrusion: Optional[float] = None,
    max_ray_distance: Optional[float] = None,
    ao_cavity_strength: float = 0.20,
    ao_gamma: float = 1.05,
    ao_into_albedo: Optional[float] = None,
    max_smoothness: float = 0.55,
    default_metallic: float = 0.0,
    normal_boost: float = 1.10,
    margin: int = 16,
    wire_preview: bool = True,
) -> Dict[str, Any]:
    """
    Universal scale-adaptive Cycles HP -> LP PBR baker (v5.1):
      - Automatically derives tight `cage_extrusion` (`0.45%` bbox diag, max `0.025m`) and `max_ray_distance`
        (`1.6%` bbox diag, max `0.09m`) from `lp_obj`'s dimensions when omitted — prevents rays shooting
        through thin petals/leaves/ears onto opposite backfaces.
      - Temporarily zeroes `hp_obj` Metallic during DIFFUSE bake so metallic trims never bake pitch-black.
      - Bakes dedicated AO (`Non-Color`), replaces pitch-black empty UV gutters with `1.0` (eliminating
        mipmap black seam bleed), and multiplies subtle floored AO cavity tint into `_D.png` without
        double-darkening thin organic creases into charcoal.
      - Sanitizes tangent-space normal relief (`nz >= 0.38`, tilt clamp) via `normal_boost` (default `1.10`).
      - Packs Unity URP/Standard RGBA Mask (`_M`: R=Metallic, G=AO, B=0, A=Smoothness `<= max_smoothness`).
      - Computes accurate UV-island-only `blackMissPct` (ignoring empty UV gutters) and wires `_D/_N`
        onto `lp_obj` immediately so studio renders display real baked textures.
    """
    import bpy

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not lp_obj.data.uv_layers:
        unwrap_non_overlapping(lp_obj, island_margin=0.025)

    diag = _bbox_diagonal(lp_obj)
    resolved_cage = float(cage_extrusion) if cage_extrusion is not None else max(0.003, min(0.025, diag * 0.0045))
    resolved_ray = float(max_ray_distance) if max_ray_distance is not None else max(0.012, min(0.090, diag * 0.016))

    scene = bpy.context.scene
    bake = scene.render.bake
    saved_state = (
        scene.render.engine,
        scene.view_settings.view_transform,
        scene.render.image_settings.file_format,
        scene.render.image_settings.color_mode,
        bake.margin,
        bake.use_clear,
        bake.use_selected_to_active,
        bake.cage_extrusion,
    )

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = max(8, int(samples))
    mesh_ops.configure_cycles_threads(scene)
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    bake.margin = int(margin)
    bake.use_clear = True
    if hasattr(bake, "margin_type"):
        bake.margin_type = "EXTEND"
    bake.use_selected_to_active = True
    bake.cage_extrusion = resolved_cage
    bake.normal_space = "TANGENT"
    if hasattr(bake, "max_ray_distance"):
        bake.max_ray_distance = resolved_ray

    bake_mat = mesh_ops.ensure_principled_material(f"M_{asset_name}_BakeTarget", (0.5, 0.5, 0.5, 1.0))
    lp_obj.data.materials.clear()
    lp_obj.data.materials.append(bake_mat)
    nt = bake_mat.node_tree

    def _pass(tag: str, btype: str, cs: str, alpha: bool = False) -> Any:
        img = bpy.data.images.new(f"T_{asset_name}_{tag}", width=int(size), height=int(size), alpha=alpha)
        img.colorspace_settings.name = cs
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.nodes.active = tex
        bpy.ops.object.select_all(action="DESELECT")
        hp_obj.hide_render = False
        lp_obj.hide_render = False
        hp_obj.select_set(True)
        lp_obj.select_set(True)
        bpy.context.view_layer.objects.active = lp_obj
        if btype == "DIFFUSE":
            bake.use_pass_direct = False
            bake.use_pass_indirect = False
            bake.use_pass_color = True
        bpy.ops.object.bake(type=btype)
        nt.nodes.remove(tex)
        return img

    created_imgs: List[Any] = []
    saved_files: List[str] = []
    try:
        saved_metal, detected_metal = _temp_zero_metallic(hp_obj)
        try:
            img_d = _pass("D", "DIFFUSE", "sRGB", alpha=True)
            created_imgs.append(img_d)
        finally:
            _restore_metallic(saved_metal)

        img_n = _pass("N", "NORMAL", "Non-Color", alpha=False)
        _boost_normal_map_pixels(img_n, strength=normal_boost)
        img_r = _pass("R", "ROUGHNESS", "Non-Color", alpha=False)
        img_ao = _pass("AO", "AO", "Non-Color", alpha=False)
        img_e = _pass("E", "EMIT", "sRGB", alpha=False)
        created_imgs.extend([img_n, img_r, img_ao, img_e])

        eff_ao_strength = float(ao_into_albedo) if ao_into_albedo is not None else float(ao_cavity_strength)
        metal_out = detected_metal if detected_metal > 0.0 else float(default_metallic)
        img_m, black_miss_pct, has_emissive = _pack_albedo_and_unity_mask(
            img_d, img_r, img_ao, size,
            ao_into_albedo=eff_ao_strength,
            ao_gamma=ao_gamma,
            img_e=img_e,
            max_smoothness=max_smoothness,
            metallic=metal_out,
        )
        created_imgs.append(img_m)

        save_list = [(img_d, "D"), (img_n, "N"), (img_m, "M"), (img_ao, "AO")]
        if has_emissive:
            save_list.append((img_e, "E"))
        for im, tag in save_list:
            p = out_dir / f"T_{asset_name}_{tag}.png"
            im.filepath_raw = str(p)
            im.file_format = "PNG"
            im.save()
            saved_files.append(p.name)
    finally:
        for im in created_imgs:
            bpy.data.images.remove(im)
        (
            scene.render.engine,
            scene.view_settings.view_transform,
            scene.render.image_settings.file_format,
            scene.render.image_settings.color_mode,
            bake.margin,
            bake.use_clear,
            bake.use_selected_to_active,
            bake.cage_extrusion,
        ) = saved_state

    if wire_preview:
        _wire_baked_preview_material(
            lp_obj,
            f"M_{asset_name}_Baked",
            out_dir / f"T_{asset_name}_D.png",
            out_dir / f"T_{asset_name}_N.png",
            roughness=max(0.15, 1.0 - float(max_smoothness) * 0.7),
            metallic=metal_out,
        )

    return {
        "bakedMaps": saved_files,
        "blackMissPct": black_miss_pct,
        "cageExtrusion": round(resolved_cage, 4),
        "maxRayDistance": round(resolved_ray, 4),
        "maxSmoothness": float(max_smoothness),
        "normalBoost": float(normal_boost),
        "aoCavityStrength": float(eff_ao_strength),
        "aoGamma": float(ao_gamma),
        "hasEmissive": has_emissive,
    }


# --- Thin backward-compatibility aliases (not advertised in api-index.json) ---

def _legacy_bake_selected_to_active_pbr(
    hp_obj: Any,
    lp_obj: Any,
    out_dir: Path,
    asset_name: str,
    size: int = 1024,
    samples: int = 16,
    cage_extrusion: Optional[float] = None,
    max_ray_distance: Optional[float] = None,
) -> List[str]:
    res = bake_high_to_low_pbr(
        hp_obj, lp_obj, out_dir, asset_name,
        size=size, samples=samples,
        cage_extrusion=cage_extrusion, max_ray_distance=max_ray_distance,
    )
    return list(res["bakedMaps"])


bake_selected_to_active_pbr = _legacy_bake_selected_to_active_pbr
bake_organic_statue_pbr = bake_high_to_low_pbr
