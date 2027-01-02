"""
Shared Blender 5.2+ Universal Organic Sculpting, Surface Shading & Shared Material Helpers
(`u3d_blender_lib.organic_primitives`, v5.0).

Domain-agnostic 3D geometry & shading kernel (zero creature/map-specific presets):
  - Shared PBR Library   : `load_material_library`, `resolve_material_entry`, `load_shared_material`.
  - Spline Evaluators    : `eval_catmull_rom`, `eval_catmull_rom_f`, `eval_bezier`.
  - Geometry Operators   : `sweep_profile`, `make_bishop_tube`, `make_bezier_tube`, `build_skin_network`,
                           `carve_boolean`, `remesh_and_polish`, `displace_surface_relief`.
  - 3D Surface Engine    : `make_object_space_surface` (Pointiness + AO + Normal.Z underside waves + 3D grain).
  - LOD & Import Helpers : `paint_collapse_priority_vg`, `import_external_sculpt_glb`.
"""
import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from . import arch_primitives, mesh_ops


def load_material_library(lib_path: Optional[Path]) -> Dict[str, Any]:
    """Load `<map>/Materials/SharedPlates/material-library.json` safely (pure Python)."""
    if lib_path is None:
        return {"materials": {}}
    p = Path(lib_path)
    if not p.is_file():
        return {"materials": {}}
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    return data if isinstance(data, dict) else {"materials": {}}


def resolve_material_entry(
    lib_doc: Dict[str, Any],
    material_id: str,
    base_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve one material entry + absolute texture paths from `material-library.json`."""
    mats = lib_doc.get("materials") if isinstance(lib_doc, dict) else None
    if not isinstance(mats, dict) or material_id not in mats:
        return None
    entry = dict(mats[material_id])
    root = Path(base_dir).resolve() if base_dir else Path.cwd().resolve()
    for key in ("albedo", "normal", "mask", "emission"):
        raw = entry.get(key)
        if isinstance(raw, str) and raw.strip():
            cand = Path(raw)
            entry[key + "Path"] = cand if cand.is_absolute() else (root / cand).resolve()
    return entry


def load_shared_material(
    mat_name: str,
    lib_path: Optional[Path] = None,
    material_id: Optional[str] = None,
    project_root: Optional[Path] = None,
    fallback_rgba: Tuple[float, float, float, float] = (0.55, 0.55, 0.55, 1.0),
    roughness: float = 0.78,
    metallic: float = 0.0,
) -> Any:
    """
    Create a Cycles preview material bound to verified `_D/_N/_M/_E` plates from `material-library.json`.
    Falls back cleanly to matte Principled BSDF when running `--demo` without external textures.
    """
    import bpy

    lib_doc = load_material_library(lib_path)
    base_dir = project_root or (Path(lib_path).resolve().parent if lib_path else Path.cwd())
    entry = resolve_material_entry(lib_doc, material_id or mat_name, base_dir=base_dir)

    if entry is None:
        return mesh_ops.ensure_principled_material(mat_name, fallback_rgba, roughness=roughness, metallic=metallic)

    r_val = float(entry.get("roughness", roughness))
    m_val = float(entry.get("metallic", metallic))
    em_raw = entry.get("emissionColor")
    em_rgba = tuple(em_raw) if isinstance(em_raw, (list, tuple)) and len(em_raw) == 4 else None
    em_str = float(entry.get("emissionStrength", 0.0))
    albedo_p = entry.get("albedoPath")
    mat = arch_primitives.make_textured_preview_material(
        mat_name,
        tex_path=albedo_p if isinstance(albedo_p, Path) and albedo_p.is_file() else None,
        rgba_fallback=tuple(entry.get("fallbackRgba", fallback_rgba)),
        roughness=r_val,
        metallic=m_val,
        emission_rgba=em_rgba,
        emission_strength=em_str,
        alpha_clip=bool(entry.get("alphaClip", False)),
    )

    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
    normal_p = entry.get("normalPath")
    if bsdf is not None and isinstance(normal_p, Path) and normal_p.is_file():
        n_img = bpy.data.images.load(str(normal_p), check_existing=True)
        n_img.colorspace_settings.name = "Non-Color"
        n_tex = nt.nodes.new("ShaderNodeTexImage")
        n_tex.image = n_img
        n_map = nt.nodes.new("ShaderNodeNormalMap")
        n_map.inputs["Strength"].default_value = float(entry.get("bumpScale", 0.85))
        nt.links.new(n_tex.outputs["Color"], n_map.inputs["Color"])
        nt.links.new(n_map.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _box_project_face(face: Any, uv_layer: Any, uv_scale: float = 0.40) -> None:
    """Triplanar box projection eliminating vertical UV smearing on caps and steep faces."""
    n = face.normal
    ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
    for loop in face.loops:
        co = loop.vert.co
        if az >= ax and az >= ay:
            u, v = co.x, co.y
        elif ay >= ax:
            u, v = co.x, co.z
        else:
            u, v = co.y, co.z
        loop[uv_layer].uv = (u * uv_scale, v * uv_scale)


def _to_vec3(pt: Any) -> Any:
    """Convert tuple/list/Vector into `mathutils.Vector` inside Blender (or 3-tuple fallback in pure Python)."""
    try:
        from mathutils import Vector
        return pt.copy() if isinstance(pt, Vector) else Vector((float(pt[0]), float(pt[1]), float(pt[2])))
    except ImportError:
        return (float(pt[0]), float(pt[1]), float(pt[2]))


def eval_catmull_rom(pts: Sequence[Any], t: float) -> Any:
    """
    Evaluate a uniform Catmull-Rom 3D spline over control points `pts` at parameter `t` in `[0.0, 1.0]`.
    Returns a `mathutils.Vector` inside Blender (or 3-tuple outside Blender).
    """
    n = len(pts)
    if n == 0:
        raise ValueError("eval_catmull_rom requires at least 1 control point")
    vpts = [_to_vec3(p) for p in pts]
    if n < 2:
        return vpts[0].copy() if hasattr(vpts[0], "copy") else tuple(vpts[0])
    u = max(0.0, min(1.0, float(t))) * (n - 1)
    i = min(n - 2, int(math.floor(u)))
    f = u - i
    p0 = vpts[max(0, i - 1)]
    p1 = vpts[i]
    p2 = vpts[min(n - 1, i + 1)]
    p3 = vpts[min(n - 1, i + 2)]
    f2 = f * f
    f3 = f2 * f
    if hasattr(p0, "copy"):
        return 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * f
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * f2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * f3
        )
    return tuple(
        0.5 * (
            (2.0 * p1[k])
            + (-p0[k] + p2[k]) * f
            + (2.0 * p0[k] - 5.0 * p1[k] + 4.0 * p2[k] - p3[k]) * f2
            + (-p0[k] + 3.0 * p1[k] - 3.0 * p2[k] + p3[k]) * f3
        )
        for k in range(3)
    )


def eval_catmull_rom_f(vals: Sequence[float], t: float) -> float:
    """Evaluate a uniform Catmull-Rom scalar spline over `vals` at parameter `t` in `[0.0, 1.0]`."""
    n = len(vals)
    if n == 0:
        raise ValueError("eval_catmull_rom_f requires at least 1 value")
    if n < 2:
        return float(vals[0])
    u = max(0.0, min(1.0, float(t))) * (n - 1)
    i = min(n - 2, int(math.floor(u)))
    f = u - i
    v0 = float(vals[max(0, i - 1)])
    v1 = float(vals[i])
    v2 = float(vals[min(n - 1, i + 1)])
    v3 = float(vals[min(n - 1, i + 2)])
    f2 = f * f
    f3 = f2 * f
    return 0.5 * (
        (2.0 * v1)
        + (-v0 + v2) * f
        + (2.0 * v0 - 5.0 * v1 + 4.0 * v2 - v3) * f2
        + (-v0 + 3.0 * v1 - 3.0 * v2 + v3) * f3
    )


def eval_bezier(p0: Any, p1: Any, p2: Any, p3: Any, t: float) -> Any:
    """Evaluate a 3D cubic Bezier curve `(p0, p1, p2, p3)` at parameter `t` in `[0.0, 1.0]`."""
    tt = max(0.0, min(1.0, float(t)))
    u = 1.0 - tt
    v0, v1, v2, v3 = _to_vec3(p0), _to_vec3(p1), _to_vec3(p2), _to_vec3(p3)
    w0, w1, w2, w3 = u ** 3, 3.0 * (u ** 2) * tt, 3.0 * u * (tt ** 2), tt ** 3
    if hasattr(v0, "copy"):
        return w0 * v0 + w1 * v1 + w2 * v2 + w3 * v3
    return tuple(w0 * v0[k] + w1 * v1[k] + w2 * v2[k] + w3 * v3[k] for k in range(3))


def make_bishop_tube(
    name: str,
    centers: Sequence[Any],
    radii_u: Sequence[float],
    radii_v: Sequence[float],
    segs: int = 20,
    cap_ends: bool = True,
    vertical_up: bool = False,
    ventral_flat: float = 0.90,
) -> Any:
    """
    Build a twist-free closed mesh object swept along `centers` using Parallel-Transport Bishop frames.
    Set `vertical_up=True` to keep the V axis aligned with `+Z` and optionally flatten the underside
    (`sin(angle) < 0`) by `ventral_flat` (e.g. `0.90`) for grounded or directional organic volumes.
    """
    import bmesh
    import bpy
    from mathutils import Vector

    n = len(centers)
    if n < 2:
        raise ValueError("make_bishop_tube requires at least 2 center points")
    if len(radii_u) != n or len(radii_v) != n:
        raise ValueError("radii_u and radii_v lengths must match centers length")

    pts = [c.copy() if isinstance(c, Vector) else Vector((float(c[0]), float(c[1]), float(c[2]))) for c in centers]
    mesh = bpy.data.meshes.new(name + "_Mesh")
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    tangents: List[Any] = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[n - 1] - pts[n - 2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized() if t.length > 1e-6 else Vector((0.0, 0.0, 1.0)))

    if vertical_up:
        u_try = Vector((1.0, 0.0, 0.0)) - tangents[0] * tangents[0].x
        if u_try.length > 0.15:
            u_vec = u_try.normalized()
        else:
            ref = Vector((0.0, 1.0, 0.0))
            u_vec = tangents[0].cross(ref).normalized()
        v_vec = tangents[0].cross(u_vec).normalized()
        if v_vec.z < 0.0:
            v_vec = -v_vec
            u_vec = -u_vec
    else:
        ref = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.88 else Vector((1.0, 0.0, 0.0))
        u_vec = tangents[0].cross(ref).normalized()
        v_vec = tangents[0].cross(u_vec).normalized()

    arc_v = [0.0]
    for i in range(1, n):
        arc_v.append(arc_v[-1] + (pts[i] - pts[i - 1]).length)

    v_flat = max(0.35, min(1.0, float(ventral_flat)))
    rings: List[List[Any]] = []
    for i in range(n):
        t = tangents[i]
        if vertical_up:
            u_try = Vector((1.0, 0.0, 0.0)) - t * t.x
            if u_try.length > 0.15:
                u_vec = u_try.normalized()
                v_vec = t.cross(u_vec).normalized()
                if v_vec.z < 0.0:
                    v_vec = -v_vec
                    u_vec = -u_vec
            elif i > 0:
                q = tangents[i - 1].rotation_difference(t)
                u_vec = q @ u_vec
                u_vec = (u_vec - t * u_vec.dot(t)).normalized()
                v_vec = t.cross(u_vec).normalized()
        elif i > 0:
            q = tangents[i - 1].rotation_difference(t)
            u_vec = q @ u_vec
            u_vec = (u_vec - t * u_vec.dot(t)).normalized()
            v_vec = t.cross(u_vec).normalized()

        c = pts[i]
        ru = max(1e-4, float(radii_u[i]))
        rv = max(1e-4, float(radii_v[i]))
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            rv_eff = rv * (v_flat if (vertical_up and sa < 0.0) else 1.0)
            p = c + u_vec * (ca * ru) + v_vec * (sa * rv_eff)
            ring.append(bm.verts.new(p))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0, v1 = arc_v[i], arc_v[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            try:
                f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
                u0, u1 = k / segs, (k + 1) / segs
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_layer].uv = uv
            except ValueError:
                pass

    if cap_ends:
        c0 = bm.verts.new(pts[0] - tangents[0] * (min(float(radii_u[0]), float(radii_v[0])) * 0.25))
        c1 = bm.verts.new(pts[-1] + tangents[-1] * (min(float(radii_u[-1]), float(radii_v[-1])) * 0.25))
        for k in range(segs):
            kn = (k + 1) % segs
            for tri in ((rings[0][kn], rings[0][k], c0), (rings[-1][k], rings[-1][kn], c1)):
                try:
                    f = bm.faces.new(tri)
                    f.normal_update()
                    _box_project_face(f, uv_layer, uv_scale=0.50)
                except ValueError:
                    pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh_ops.safe_shade_smooth(obj)
    return obj


def make_bezier_tube(
    name: str,
    p0: Any,
    p1: Any,
    p2: Any,
    p3: Any,
    r0: float,
    r1: float,
    samples: int = 14,
    segs: int = 12,
    oval: float = 1.0,
    cap_ends: bool = True,
) -> Any:
    """
    Build a smooth tapering mesh tube along a 3D cubic Bezier curve `(p0, p1, p2, p3)` from radius `r0`
    to `r1` (`oval` scales cross-section aspect ratio) via `make_bishop_tube`.
    """
    n_samp = max(2, int(samples))
    pts, ru, rv = [], [], []
    r0_f, r1_f, ov = float(r0), float(r1), float(oval)
    for i in range(n_samp):
        t = i / (n_samp - 1)
        pts.append(eval_bezier(p0, p1, p2, p3, t))
        r = max(1e-4, r0_f + (r1_f - r0_f) * (t ** 1.15))
        ru.append(r)
        rv.append(max(1e-4, r * ov))
    return make_bishop_tube(name, pts, ru, rv, segs=segs, cap_ends=cap_ends)


def _superellipse_xy(
    angle: float,
    superellipse_n: float = 2.0,
    flat_bottom: float = 0.0,
    top_ridge: float = 0.0,
) -> Tuple[float, float]:
    """
    Parametric cross-section unit coords `(x_side, y_up)`:
      - `superellipse_n = 2.0`: ellipse; `2.6..4.0`: chiseled/beveled planes; `< 1.5`: pinched/fluted.
      - `flat_bottom` (`0.0..0.6`): flattens the underside (`sin(a) < 0`) for seated/grounded forms.
      - `top_ridge` (`0.0..0.4`): sharpens the upper crest (`sin(a) > 0`).
    """
    ca, sa = math.cos(angle), math.sin(angle)
    exp = 2.0 / max(0.35, float(superellipse_n))
    x = math.copysign(abs(ca) ** exp, ca)
    y = math.copysign(abs(sa) ** exp, sa)
    if flat_bottom > 0.0 and y < 0.0:
        y *= max(0.35, 1.0 - float(flat_bottom))
    if top_ridge > 0.0 and y > 0.0:
        y += float(top_ridge) * (max(0.0, sa) ** 4)
    return x, y


def sweep_profile(
    bm: Any,
    uv_layer: Any,
    stations: Sequence[Tuple[Tuple[float, float, float], float, float]],
    *,
    superellipse_n: float = 2.0,
    flat_bottom: float = 0.0,
    top_ridge: float = 0.0,
    end_flare: Tuple[float, float] = (1.0, 1.0),
    segs: int = 12,
    u_tiles: float = 1.0,
    v_scale: float = 0.60,
    cap_start: bool = True,
    cap_end: bool = True,
    mat_index: int = 0,
) -> List[Any]:
    """
    Universal 3D curve sweeper using Parallel-Transport Bishop frames (zero Frenet pinch).
    Each station is `((x, y, z), rx, ry)`. Use `superellipse_n`, `flat_bottom`, `top_ridge`,
    and `end_flare=(start_mult, end_mult)` to sculpt branches, limbs, horns, bodies, rails, or trim.
    """
    from mathutils import Matrix, Vector

    if len(stations) < 2:
        return []

    pts = [Vector(st[0]) for st in stations]
    rxs = [max(1e-4, float(st[1])) for st in stations]
    rys = [max(1e-4, float(st[2])) for st in stations]
    if end_flare[0] != 1.0:
        rxs[0] *= float(end_flare[0])
        rys[0] *= float(end_flare[0])
    if end_flare[1] != 1.0:
        rxs[-1] *= float(end_flare[1])
        rys[-1] *= float(end_flare[1])

    tangents: List[Any] = []
    for i in range(len(pts)):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == len(pts) - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized() if t.length >= 1e-6 else Vector((0.0, 0.0, 1.0)))

    ref_up = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.92 else Vector((0.0, 1.0, 0.0))
    side = tangents[0].cross(ref_up).normalized()
    up = side.cross(tangents[0]).normalized()
    if up.z < 0.0 and abs(tangents[0].z) < 0.92:
        side = -side
        up = -up

    rings: List[List[Any]] = []
    arc_v = [0.0]
    for i in range(1, len(pts)):
        arc_v.append(arc_v[-1] + (pts[i] - pts[i - 1]).length * v_scale)

    for i, p in enumerate(pts):
        if i > 0:
            axis = tangents[i - 1].cross(tangents[i])
            if axis.length > 1e-6:
                rot = Matrix.Rotation(tangents[i - 1].angle(tangents[i]), 3, axis.normalized())
                side = (rot @ side).normalized()
                up = (rot @ up).normalized()
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            px, py = _superellipse_xy(
                ang,
                superellipse_n=superellipse_n,
                flat_bottom=flat_bottom,
                top_ridge=top_ridge,
            )
            ring.append(bm.verts.new(p + side * (rxs[i] * px) + up * (rys[i] * py)))
        rings.append(ring)

    created_faces: List[Any] = []
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0, v1 = arc_v[i], arc_v[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            try:
                f = bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
                f.material_index = mat_index
                f.normal_update()
                u0, u1 = (k / segs) * u_tiles, ((k + 1) / segs) * u_tiles
                for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_layer].uv = uv
                created_faces.append(f)
            except ValueError:
                pass

    if cap_start:
        try:
            fs = bm.faces.new(list(reversed(rings[0])))
            fs.material_index = mat_index
            fs.normal_update()
            _box_project_face(fs, uv_layer, uv_scale=v_scale)
            created_faces.append(fs)
        except ValueError:
            pass
    if cap_end:
        try:
            fe = bm.faces.new(rings[-1])
            fe.material_index = mat_index
            fe.normal_update()
            _box_project_face(fe, uv_layer, uv_scale=v_scale)
            created_faces.append(fe)
        except ValueError:
            pass
    return created_faces


def build_skin_network(
    name: str,
    nodes: Sequence[Tuple[float, float, float]],
    edges: Sequence[Tuple[int, int]],
    radii: Sequence[Union[float, Tuple[float, float]]],
    *,
    subsurf_levels: int = 2,
    material: Optional[Any] = None,
) -> Any:
    """
    Build a unified branching organic mesh from a skeleton graph (`nodes`, `edges`, per-node `radii`)
    using Blender's `SKIN` + `SUBSURF` modifiers. Eliminates disconnected spheres/cylinders for
    trees, roots, limbs, claws, coral, antlers, or creature torsos.
    """
    import bpy

    if len(nodes) < 2 or not edges:
        raise ValueError("build_skin_network requires at least 2 nodes and 1 edge")
    if len(radii) != len(nodes):
        raise ValueError(f"radii length ({len(radii)}) must match nodes length ({len(nodes)})")

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(n) for n in nodes], [(int(a), int(b)) for a, b in edges], [])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    skin = obj.modifiers.new("SkinSkeleton", "SKIN")
    skin.use_smooth_shade = True
    skin.branch_smoothing = 0.35

    skin_verts = obj.data.skin_vertices[0].data
    for idx, r in enumerate(radii):
        if isinstance(r, (tuple, list)) and len(r) >= 2:
            rx, ry = max(1e-3, float(r[0])), max(1e-3, float(r[1]))
        else:
            rx = ry = max(1e-3, float(r))
        skin_verts[idx].radius = (rx, ry)
    skin_verts[0].use_root = True

    if subsurf_levels > 0:
        sub = obj.modifiers.new("SkinSubsurf", "SUBSURF")
        sub.levels = int(subsurf_levels)
        sub.render_levels = int(subsurf_levels)

    bpy.ops.object.modifier_apply(modifier=skin.name)
    if subsurf_levels > 0:
        bpy.ops.object.modifier_apply(modifier="SkinSubsurf")

    mesh_ops.safe_shade_smooth(obj)
    return obj


def carve_boolean(
    target_obj: Any,
    cutter_objs: Sequence[Any],
    *,
    operation: str = "DIFFERENCE",
    solver: str = "EXACT",
    delete_cutters: bool = True,
) -> Any:
    """
    Constructive solid sculpting on `target_obj` using one or more `cutter_objs`
    (`DIFFERENCE` to carve sockets/hollows/crevices/alcoves, `UNION` to fuse volumes).
    """
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    for idx, cutter in enumerate(cutter_objs):
        if cutter is None or cutter == target_obj:
            continue
        mod = target_obj.modifiers.new(f"SculptBool_{idx}", "BOOLEAN")
        mod.operation = str(operation).upper()
        mod.object = cutter
        if hasattr(mod, "solver"):
            mod.solver = str(solver).upper()
        bpy.ops.object.modifier_apply(modifier=mod.name)
        if delete_cutters:
            bpy.data.objects.remove(cutter, do_unlink=True)

    mesh_ops.safe_shade_smooth(target_obj)
    return target_obj


def remesh_and_polish(
    obj: Any,
    *,
    voxel_ratio: float = 0.012,
    voxel_size: Optional[float] = None,
    smooth_iters: int = 3,
    smooth_factor: float = 0.38,
    displace_strength: float = 0.0,
    displace_scale: float = 0.35,
) -> Any:
    """
    Scale-adaptive Voxel Remesh + Corrective Smooth (+ optional procedural surface relief).
    When `voxel_size` is omitted, derives resolution from `obj`'s bounding-box diagonal (`voxel_ratio`)
    so the same call works cleanly across 0.3 m props, 3 m statues, and 15 m rock formations.
    """
    import bpy
    from mathutils import Vector

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    diag = math.sqrt(
        (max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2
    )
    resolved_voxel = float(voxel_size) if voxel_size is not None else max(0.004, diag * float(voxel_ratio))

    rem = obj.modifiers.new("UniversalVoxelRemesh", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = max(0.004, resolved_voxel)
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=rem.name)

    if smooth_iters > 0:
        sm = obj.modifiers.new("UniversalCorrectiveSmooth", "CORRECTIVE_SMOOTH")
        sm.iterations = int(smooth_iters)
        sm.factor = float(smooth_factor)
        sm.smooth_type = "LENGTH_WEIGHTED"
        bpy.ops.object.modifier_apply(modifier=sm.name)

    if displace_strength != 0.0:
        tex = bpy.data.textures.new(f"{obj.name}_ReliefTex", type="CLOUDS")
        tex.noise_scale = max(0.02, float(displace_scale))
        disp = obj.modifiers.new("UniversalSurfaceRelief", "DISPLACE")
        disp.texture = tex
        disp.texture_coords = "OBJECT"
        disp.strength = float(displace_strength)
        disp.mid_level = 0.5
        bpy.ops.object.modifier_apply(modifier=disp.name)

    mesh_ops.safe_shade_smooth(obj)
    return obj


def _call_vert_predicate(fn: Callable[..., Any], p: Any, n: Any) -> Any:
    try:
        return fn(p, n)
    except TypeError:
        return fn(p)


def displace_surface_relief(
    obj: Any,
    pattern: str = "DIAMOND",
    amplitude: float = 0.015,
    freq: float = 4.8,
    noise_amp: float = 0.008,
    noise_scale: float = 5.0,
    region_fn: Optional[Callable[..., Any]] = None,
    exclude_fn: Optional[Callable[..., Any]] = None,
) -> Any:
    """
    Universal 3D geometric high-poly vertex displacement along vertex normals (`v.co += n * disp`)
    prior to Cycles Normal/AO baking so relief reads physically in silhouettes and tangent normals.
    Supported `pattern` values:
      - `"DIAMOND"`: overlapping rhombic/tile relief.
      - `"RIBBED"` : transverse banded grooves/ribs.
      - `"FLUTED"` : longitudinal carved ridges/flutes.
      - `"CRAG"`   : multi-octave weathered stone/bark crags.
    Optional `region_fn(co, normal) -> bool | float` masks/weights target zones (`0..1`), and
    `exclude_fn(co, normal) -> bool` protects smooth cavities, sockets, or joints.
    """
    import bmesh
    from mathutils import Vector, noise

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()

    pat = str(pattern).upper().strip()
    amp = float(amplitude)
    fr = max(0.05, float(freq))
    n_amp = float(noise_amp)
    n_sc = max(0.05, float(noise_scale))

    # Compute local mesh center once so FLUTED azimuth is object-relative (zero hardcoded world heights)
    if bm.verts:
        min_v = Vector((min(v.co.x for v in bm.verts), min(v.co.y for v in bm.verts), min(v.co.z for v in bm.verts)))
        max_v = Vector((max(v.co.x for v in bm.verts), max(v.co.y for v in bm.verts), max(v.co.z for v in bm.verts)))
        center = 0.5 * (min_v + max_v)
    else:
        center = Vector((0.0, 0.0, 0.0))

    for v in bm.verts:
        p = v.co.copy()
        n = v.normal.normalized() if v.normal.length > 1e-6 else Vector((0.0, 0.0, 1.0))
        if exclude_fn is not None and _call_vert_predicate(exclude_fn, p, n):
            continue
        weight = 1.0
        if region_fn is not None:
            rval = _call_vert_predicate(region_fn, p, n)
            if isinstance(rval, bool):
                if not rval:
                    continue
                weight = 1.0
            else:
                weight = max(0.0, min(1.0, float(rval)))
                if weight <= 1e-5:
                    continue

        if pat == "RIBBED":
            base_val = math.sin((p.y * fr * 3.2 + p.z * fr * 2.0) - (p.x * p.x) * 3.0)
        elif pat == "FLUTED":
            dp = p - center
            ang = math.atan2(dp.z, dp.x)
            base_val = math.sin(ang * max(4.0, fr * 1.65) + dp.y * fr)
        elif pat == "CRAG":
            base_val = 0.65 * noise.noise(p * fr) + 0.35 * noise.noise(p * (fr * 2.35))
        else:
            # Default: DIAMOND overlapping rhombic relief
            u_s = p.y * fr + p.z * (fr * 0.875) + p.x * (fr * 0.52)
            v_s = p.y * fr - p.z * (fr * 0.875) - p.x * (fr * 0.52)
            sc = (abs(math.sin(u_s * math.pi)) * abs(math.sin(v_s * math.pi))) ** 0.68
            base_val = sc - 0.35

        disp = amp * base_val
        if n_amp != 0.0:
            disp += n_amp * noise.noise(p * n_sc)
        v.co += n * (disp * weight)

    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    mesh_ops.safe_shade_smooth(obj)
    return obj


def make_object_space_surface(
    name: str,
    base_rgba: Tuple[float, float, float, float] = (0.36, 0.36, 0.34, 1.0),
    *,
    crevice_rgba: Optional[Tuple[float, float, float, float]] = None,
    edge_rgba: Optional[Tuple[float, float, float, float]] = None,
    underside_rgba: Optional[Tuple[float, float, float, float]] = None,
    underside_wave_scale: float = 0.0,
    pointiness_weight: float = 0.35,
    roughness_range: Tuple[float, float] = (0.62, 0.88),
    metallic: float = 0.0,
    grain_type: str = "NOISE",
    grain_scale: float = 6.0,
    macro_scale: float = 2.6,
    macro_weight: float = 0.25,
    bump_strength: float = 0.25,
    ao_distance: float = 0.25,
) -> Any:
    """
    Universal 3D Object-space Cycles material engine:
      - `Geometry -> Pointiness` 3-stop crevice/midtone/ridge relief mixed via `pointiness_weight`.
      - Directional `Normal.Z` gradient + optional `underside_rgba` with diagonal `underside_wave_scale` bands.
      - Local `Ambient Occlusion` crevice darkening + dual-scale 3D relief (`NOISE`/`VORONOI`/`WAVE`).
    Computes all shading in 3D space before baking -> ZERO UV seams across any material archetype.
    """
    import bpy

    r, g, b = float(base_rgba[0]), float(base_rgba[1]), float(base_rgba[2])
    c_crev = (
        (float(crevice_rgba[0]), float(crevice_rgba[1]), float(crevice_rgba[2]))
        if crevice_rgba is not None
        else (r * 0.35, g * 0.35, b * 0.35)
    )
    c_edge = (
        (float(edge_rgba[0]), float(edge_rgba[1]), float(edge_rgba[2]))
        if edge_rgba is not None
        else (min(1.0, r * 1.32 + 0.04), min(1.0, g * 1.32 + 0.04), min(1.0, b * 1.32 + 0.04))
    )

    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 1. Dual-scale 3D Object-space grain (Macro weathering + Micro relief)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    macro = nt.nodes.new("ShaderNodeTexNoise")
    macro.inputs["Scale"].default_value = max(0.2, float(macro_scale))
    macro.inputs["Detail"].default_value = 5.0
    macro.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], macro.inputs["Vector"])

    g_kind = str(grain_type).upper()
    if g_kind == "VORONOI":
        grain = nt.nodes.new("ShaderNodeTexVoronoi")
        grain.feature = "F1"
        grain.inputs["Scale"].default_value = float(grain_scale)
        grain.inputs["Randomness"].default_value = 0.45
        grain_out = grain.outputs["Distance"]
    elif g_kind == "WAVE":
        grain = nt.nodes.new("ShaderNodeTexWave")
        grain.wave_type = "BANDS"
        grain.inputs["Scale"].default_value = float(grain_scale)
        grain.inputs["Distortion"].default_value = 4.5
        grain.inputs["Detail"].default_value = 5.0
        grain_out = grain.outputs["Fac"]
    else:
        grain = nt.nodes.new("ShaderNodeTexNoise")
        grain.inputs["Scale"].default_value = float(grain_scale)
        grain.inputs["Detail"].default_value = 6.0
        grain_out = grain.outputs["Fac"]
    nt.links.new(tc.outputs["Object"], grain.inputs["Vector"])

    mw = max(0.0, min(0.85, float(macro_weight)))
    mix_relief = nt.nodes.new("ShaderNodeMix")
    mix_relief.data_type = "FLOAT"
    mix_relief.inputs["Factor"].default_value = mw
    nt.links.new(grain_out, mix_relief.inputs["A"])
    nt.links.new(macro.outputs["Fac"], mix_relief.inputs["B"])
    relief_out = mix_relief.outputs["Result"]

    # 2. Directional Normal.Z lift + Macro tonal variation
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    nz_map = nt.nodes.new("ShaderNodeMapRange")
    nz_map.inputs["From Min"].default_value = -0.35
    nz_map.inputs["From Max"].default_value = 0.90
    nz_map.inputs["To Min"].default_value = 0.0
    nz_map.inputs["To Max"].default_value = 1.0
    nt.links.new(sep_n.outputs["Z"], nz_map.inputs["Value"])

    mix_tone = nt.nodes.new("ShaderNodeMix")
    mix_tone.data_type = "RGBA"
    mix_tone.inputs["A"].default_value = (r * 0.78, g * 0.78, b * 0.78, 1.0)
    mix_tone.inputs["B"].default_value = (min(1.0, r * 1.12), min(1.0, g * 1.12), min(1.0, b * 1.12), 1.0)
    nt.links.new(nz_map.outputs["Result"], mix_tone.inputs["Factor"])

    mix_mac = nt.nodes.new("ShaderNodeMix")
    mix_mac.data_type = "RGBA"
    mix_mac.inputs["Factor"].default_value = mw * 0.65
    nt.links.new(mix_tone.outputs["Result"], mix_mac.inputs["A"])
    mix_mac_col = nt.nodes.new("ShaderNodeMix")
    mix_mac_col.data_type = "RGBA"
    mix_mac_col.inputs["A"].default_value = (*c_crev, 1.0)
    mix_mac_col.inputs["B"].default_value = (*c_edge, 1.0)
    nt.links.new(relief_out, mix_mac_col.inputs["Factor"])
    nt.links.new(mix_mac_col.outputs["Result"], mix_mac.inputs["B"])

    # 3. 3-Stop Geometry -> Pointiness crevice-to-ridge contrast (mixed via `pointiness_weight`)
    pw = max(0.0, min(1.0, float(pointiness_weight)))
    col_pre_under = mix_mac.outputs["Result"]
    if pw > 1e-4:
        pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
        cr = pt_ramp.color_ramp
        cr.elements[0].position = 0.46
        cr.elements[0].color = (*c_crev, 1.0)
        mid_el = cr.elements.new(0.51)
        mid_el.color = (r, g, b, 1.0)
        cr.elements[1].position = 0.56
        cr.elements[1].color = (*c_edge, 1.0)
        nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

        mix_edge = nt.nodes.new("ShaderNodeMix")
        mix_edge.data_type = "RGBA"
        mix_edge.inputs["Factor"].default_value = pw
        nt.links.new(col_pre_under, mix_edge.inputs["A"])
        nt.links.new(pt_ramp.outputs["Color"], mix_edge.inputs["B"])
        col_pre_under = mix_edge.outputs["Result"]

    # 4. Optional directional underside / ventral contrast (Normal.Z < -0.25) + diagonal Wave bands
    col_pre_ao = col_pre_under
    if underside_rgba is not None:
        c_under = (float(underside_rgba[0]), float(underside_rgba[1]), float(underside_rgba[2]))
        u_map = nt.nodes.new("ShaderNodeMapRange")
        u_map.inputs["From Min"].default_value = -0.25
        u_map.inputs["From Max"].default_value = -0.78
        u_map.inputs["To Min"].default_value = 0.0
        u_map.inputs["To Max"].default_value = 0.72
        nt.links.new(sep_n.outputs["Z"], u_map.inputs["Value"])
        mix_under = nt.nodes.new("ShaderNodeMix")
        mix_under.data_type = "RGBA"
        nt.links.new(u_map.outputs["Result"], mix_under.inputs["Factor"])
        nt.links.new(col_pre_ao, mix_under.inputs["A"])
        uw_scale = float(underside_wave_scale)
        if uw_scale > 0.0:
            u_wave = nt.nodes.new("ShaderNodeTexWave")
            u_wave.wave_type = "BANDS"
            u_wave.bands_direction = "DIAGONAL"
            u_wave.inputs["Scale"].default_value = uw_scale
            u_wave.inputs["Distortion"].default_value = 0.5
            nt.links.new(tc.outputs["Object"], u_wave.inputs["Vector"])
            u_ramp = nt.nodes.new("ShaderNodeValToRGB")
            u_ramp.color_ramp.elements[0].position = 0.14
            u_ramp.color_ramp.elements[0].color = (c_under[0] * 0.45, c_under[1] * 0.45, c_under[2] * 0.45, 1.0)
            u_ramp.color_ramp.elements[1].position = 0.68
            u_ramp.color_ramp.elements[1].color = (*c_under, 1.0)
            nt.links.new(u_wave.outputs["Fac"], u_ramp.inputs["Fac"])
            nt.links.new(u_ramp.outputs["Color"], mix_under.inputs["B"])
        else:
            mix_under.inputs["B"].default_value = (*c_under, 1.0)
        col_pre_ao = mix_under.outputs["Result"]

    # 5. Cavity / crevice darkening via local Ambient Occlusion
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 12
    ao.only_local = True
    ao.inputs["Distance"].default_value = max(0.02, float(ao_distance))
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.18
    ao_ramp.color_ramp.elements[1].position = 0.82
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.inputs["A"].default_value = (*c_crev, 1.0)
    nt.links.new(ao_ramp.outputs["Color"], mix_ao.inputs["Factor"])
    nt.links.new(col_pre_ao, mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    mesh_ops.set_bsdf_input(bsdf, "Metallic", max(0.0, min(1.0, float(metallic))))

    # 6. Calibrated Roughness & Dual-Scale Bump
    r_lo = max(0.04, min(0.98, float(roughness_range[0])))
    r_hi = max(r_lo, min(0.98, float(roughness_range[1])))
    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.inputs["To Min"].default_value = r_lo
    rmap.inputs["To Max"].default_value = r_hi
    nt.links.new(relief_out, rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_strength > 0.0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = max(0.0, min(1.0, float(bump_strength)))
        bump.inputs["Distance"].default_value = 0.015
        nt.links.new(relief_out, bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def paint_collapse_priority_vg(
    obj: Any,
    priority_fn: Callable[[float, float, float], float],
    vg_name: str = "CollapsePriority",
) -> Any:
    """
    Create/update vertex group `CollapsePriority` on `obj` (`0.0` = protect hero silhouette/focal details,
    `1.0` = collapse flat/secondary areas first in `lod_export.make_priority_lods`).
    """
    vg = obj.vertex_groups.get(vg_name) or obj.vertex_groups.new(name=vg_name)
    for v in obj.data.vertices:
        w = max(0.0, min(1.0, float(priority_fn(v.co.x, v.co.y, v.co.z))))
        vg.add([v.index], w, "REPLACE")
    return vg


def import_external_sculpt_glb(
    glb_path: Path,
    target_height_m: float = 3.0,
    name: str = "ImportedSculpt",
) -> Any:
    """
    Import an external `.glb`/`.gltf` mesh, join into one mesh, normalize height to
    `target_height_m`, center X/Y with base grounded at `Z = 0.0`, and apply transforms cleanly.
    """
    import bpy
    from mathutils import Vector

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(Path(glb_path).resolve()))
    imported = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not imported:
        raise RuntimeError(f"No mesh objects found in {glb_path}")
    bpy.ops.object.select_all(action="DESELECT")
    for o in imported:
        o.select_set(True)
    bpy.context.view_layer.objects.active = imported[0]
    if len(imported) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    zs = [c.z for c in corners]
    cur_h = max(1e-4, max(zs) - min(zs))
    s = float(target_height_m) / cur_h
    obj.scale = (s, s, s)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    cx = 0.5 * (min(c.x for c in corners) + max(c.x for c in corners))
    cy = 0.5 * (min(c.y for c in corners) + max(c.y for c in corners))
    min_z = min(c.z for c in corners)
    obj.location = (-cx, -cy, -min_z)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    mesh_ops.safe_shade_smooth(obj)
    return obj


# --- Thin backward-compatibility aliases (not advertised in api-index.json) ---

def _legacy_add_anatomical_loft(
    bm: Any,
    uv_layer: Any,
    stations: Sequence[Tuple[Tuple[float, float, float], float, float]],
    segs: int = 12,
    u_tiles: float = 1.0,
    v_scale: float = 0.60,
    cap_start: bool = True,
    cap_end: bool = True,
    dorsal_ridge: float = 0.0,
) -> List[Any]:
    return sweep_profile(
        bm, uv_layer, stations,
        superellipse_n=2.0,
        top_ridge=dorsal_ridge,
        segs=segs,
        u_tiles=u_tiles,
        v_scale=v_scale,
        cap_start=cap_start,
        cap_end=cap_end,
    )


def _legacy_add_carved_balustrade_run(
    pb: arch_primitives.PartBuilder,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    height: float = 0.92,
    thickness: float = 0.22,
    bays: int = 2,
    add_end_newels: bool = True,
) -> None:
    return pb.add_railing_run(p0, p1, height=height, thickness=thickness, bays=bays, add_end_newels=add_end_newels)


add_anatomical_loft = _legacy_add_anatomical_loft
add_carved_balustrade_run = _legacy_add_carved_balustrade_run
