"""
Shared Blender 5.2+ Universal Architectural Primitives (`u3d_blender_lib.arch_primitives`).

Domain-agnostic building-block kernel for any architectural style (stone, timber, tile, slate, metal, thatch):
  - `PartBuilder` with bmesh lifecycle, smooth/flat angle shading, and `mesh_ops` topology/UV audits.
  - True parametric slope-UV roofs (`add_gable_roof`, `add_shed_roof`, `add_cupola_roof` with 4/6/8+ sides)
    so ALL slopes map eave -> ridge uniformly without world-axis cancellation.
  - `add_railing_run` for sloped/flat architectural railings, balustrades, and cheek walls.
  - `add_bishop_tube` using Parallel-Transport Bishop frames (`L-MESH-11`) with trim-sheet `v_band` UVs.
  - `add_framed_panel` for cutout panels, signs, or plaques with border rim UVs (`L-MESH-08`).
  - `make_textured_preview_material` so Blender studio renders immediately verify UV/texture alignment.
"""
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from . import mesh_ops


def make_textured_preview_material(
    name: str,
    tex_path: Optional[Path] = None,
    rgba_fallback: Tuple[float, float, float, float] = (0.65, 0.65, 0.65, 1.0),
    roughness: float = 0.78,
    metallic: float = 0.0,
    emission_rgba: Optional[Tuple[float, float, float, float]] = None,
    emission_strength: float = 0.0,
    alpha_clip: bool = False,
) -> Any:
    """Create a Cycles preview material bound to a real `_D.png` texture (catches UV/cutout errors before Unity)."""
    import bpy

    mat = mesh_ops.ensure_principled_material(name, rgba_fallback, roughness=roughness, metallic=metallic)
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
    if bsdf is None:
        return mat

    if tex_path is not None and Path(tex_path).is_file():
        img = bpy.data.images.load(str(Path(tex_path).resolve()), check_existing=True)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha_clip and "Alpha" in bsdf.inputs:
            nt.links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])

    if emission_rgba is not None and emission_strength > 0.0:
        mesh_ops.set_bsdf_input(bsdf, "Emission Color", emission_rgba)
        mesh_ops.set_bsdf_input(bsdf, "Emission Strength", float(emission_strength))
    return mat


class PartBuilder:
    """Semantic single-material bmesh builder with world-meter planar, parametric slope, trim-band, and framed UVs."""

    def __init__(
        self,
        name: str,
        material: Any,
        uv_scale: float = 0.35,
        smooth_angle_deg: float = 0.0,
        tile_col_row: Optional[Tuple[int, int]] = None,
    ) -> None:
        import bmesh

        self.name = name
        self.material = material
        self.uv_scale = float(uv_scale)
        self.smooth_angle_deg = float(smooth_angle_deg)
        self.tile_col_row = tile_col_row
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")

    def _assign_planar_uv(
        self,
        face: Any,
        scale: Optional[float] = None,
        rot_uv_90: bool = False,
        uv_rect: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        """World-meter planar projection (`L-MESH-05`) or bounded sub-rect projection when `uv_rect` is given."""
        sc = self.uv_scale if scale is None else float(scale)
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        coords: List[Tuple[float, float]] = []
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = (co.x, co.y) if n.z >= 0.0 else (-co.x, co.y)
            elif ay >= ax:
                u, v = (co.x, co.z) if n.y <= 0.0 else (-co.x, co.z)
            else:
                u, v = (co.y, co.z) if n.x >= 0.0 else (-co.y, co.z)
            if rot_uv_90:
                u, v = -v, u
            coords.append((u, v))

        if uv_rect is not None:
            u0, v0, u1, v1 = uv_rect
            us = [c[0] for c in coords]
            vs = [c[1] for c in coords]
            du = max(1e-6, max(us) - min(us))
            dv = max(1e-6, max(vs) - min(vs))
            umin, vmin = min(us), min(vs)
            for loop, (u, v) in zip(face.loops, coords):
                tu = (u - umin) / du
                tv = (v - vmin) / dv
                loop[self.uv_layer].uv = (u0 + tu * (u1 - u0), v0 + tv * (v1 - v0))
        else:
            for loop, (u, v) in zip(face.loops, coords):
                loop[self.uv_layer].uv = (u * sc, v * sc)

    def _set_quad_uv(self, face: Any, uvs: Sequence[Tuple[float, float]]) -> None:
        for loop, uv in zip(face.loops, uvs):
            loop[self.uv_layer].uv = uv

    def _safe_face(self, verts: Sequence[Any]) -> Optional[Any]:
        try:
            f = self.bm.faces.new(verts)
            f.normal_update()
            return f
        except ValueError:
            return None

    def add_box(
        self,
        cx: float,
        cy: float,
        cz: float,
        sx: float,
        sy: float,
        sz: float,
        rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        taper_top: float = 1.0,
        uv_scale: Optional[float] = None,
        rot_uv_90: bool = False,
        uv_rect: Optional[Tuple[float, float, float, float]] = None,
        local_uv: bool = True,
    ) -> None:
        """Add an oriented box/frustum with clean outward normals and local-axis (rotation-safe) or trim-rect UVs."""
        from mathutils import Euler, Matrix, Vector

        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        tx, ty = hx * taper_top, hy * taper_top
        local = [
            Vector((-hx, -hy, -hz)), Vector((hx, -hy, -hz)), Vector((hx, hy, -hz)), Vector((-hx, hy, -hz)),
            Vector((-tx, -ty, hz)),  Vector((tx, -ty, hz)),  Vector((tx, ty, hz)),  Vector((-tx, ty, hz)),
        ]
        mat = Matrix.Translation(Vector((cx, cy, cz))) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        vs = [self.bm.verts.new(mat @ p) for p in local]
        quads = [
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (1, 2, 6, 5), (3, 0, 4, 7),
        ]
        sc = self.uv_scale if uv_scale is None else float(uv_scale)
        for qi, q in enumerate(quads):
            f = self._safe_face([vs[i] for i in q])
            if f is None:
                continue
            if local_uv and uv_rect is None:
                uvs = []
                for idx in q:
                    p = local[idx]
                    if qi == 0:
                        u, v = -p.x, p.y
                    elif qi == 1:
                        u, v = p.x, p.y
                    elif qi == 2:
                        u, v = p.x, p.z
                    elif qi == 3:
                        u, v = -p.x, p.z
                    elif qi == 4:
                        u, v = p.y, p.z
                    else:
                        u, v = -p.y, p.z
                    if rot_uv_90:
                        u, v = -v, u
                    uvs.append((u * sc, v * sc))
                self._set_quad_uv(f, uvs)
            else:
                self._assign_planar_uv(f, scale=uv_scale, rot_uv_90=rot_uv_90, uv_rect=uv_rect)

    def add_framed_panel(
        self,
        cx: float,
        cy: float,
        cz: float,
        width: float,
        depth: float,
        height: float,
        facing: str = "-Y",
        uv_rect: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        rim_uv_rect: Tuple[float, float, float, float] = (0.02, 0.02, 0.10, 0.98),
        back_mirrors_front: bool = True,
    ) -> None:
        """
        Add a thin architectural relief plaque or hanging banner whose front/back faces map 1:1 to `uv_rect`
        and whose thin side rims map to `rim_uv_rect` (prevents `L-MESH-08` barcode striping and cutout clipping).
        `facing` in {'-Y', '+Y', '-X', '+X'}.
        """
        u0, v0, u1, v1 = uv_rect
        ru0, rv0, ru1, rv1 = rim_uv_rect
        hw, hd, hh = width * 0.5, depth * 0.5, height * 0.5

        if facing in ("-Y", "+Y"):
            pts = [
                (cx - hw, cy - hd, cz - hh), (cx + hw, cy - hd, cz - hh),
                (cx + hw, cy - hd, cz + hh), (cx - hw, cy - hd, cz + hh),
                (cx - hw, cy + hd, cz - hh), (cx + hw, cy + hd, cz - hh),
                (cx + hw, cy + hd, cz + hh), (cx - hw, cy + hd, cz + hh),
            ]
        else:
            pts = [
                (cx - hd, cy - hw, cz - hh), (cx - hd, cy + hw, cz - hh),
                (cx - hd, cy + hw, cz + hh), (cx - hd, cy - hw, cz + hh),
                (cx + hd, cy - hw, cz - hh), (cx + hd, cy + hw, cz - hh),
                (cx + hd, cy + hw, cz + hh), (cx + hd, cy - hw, cz + hh),
            ]
        vs = [self.bm.verts.new(p) for p in pts]

        # Front face (outward on -Y or -X side), Back face (outward on +Y or +X side)
        if facing in ("-Y", "+X"):
            f_front = self._safe_face([vs[0], vs[1], vs[2], vs[3]])
            f_back = self._safe_face([vs[5], vs[4], vs[7], vs[6]])
        else:
            f_front = self._safe_face([vs[5], vs[4], vs[7], vs[6]])
            f_back = self._safe_face([vs[0], vs[1], vs[2], vs[3]])

        if f_front is not None:
            self._set_quad_uv(f_front, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        if f_back is not None:
            if back_mirrors_front:
                self._set_quad_uv(f_back, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            else:
                self._set_quad_uv(f_back, [(ru0, rv0), (ru1, rv0), (ru1, rv1), (ru0, rv1)])

        # Side rims mapped proportionally inside border strip (`rim_uv_rect`) to avoid 30x-300x stretch
        rim_quads = [
            (0, 4, 5, 1), (3, 2, 6, 7),
            (0, 3, 7, 4), (1, 5, 6, 2),
        ]
        rmax_u = max(1e-4, ru1 - ru0)
        rmax_v = max(1e-4, rv1 - rv0)
        for qi_r, q in enumerate(rim_quads):
            fr = self._safe_face([vs[i] for i in q])
            if fr is not None:
                span_len = width if qi_r < 2 else height
                du_r = min(rmax_u, max(1e-3, depth / max(1e-3, span_len) * rmax_v))
                if qi_r < 2:
                    self._set_quad_uv(fr, [(ru0, rv0), (ru0 + du_r, rv0), (ru0 + du_r, rv1), (ru0, rv1)])
                else:
                    self._set_quad_uv(fr, [(ru0, rv0), (ru0, rv1), (ru0 + du_r, rv1), (ru0 + du_r, rv0)])

    def add_cylinder(
        self,
        cx: float,
        cy: float,
        z0: float,
        z1: float,
        r_bot: float,
        r_top: float,
        segs: int = 10,
        u_tiles: float = 1.0,
        v_scale: Optional[float] = None,
        v_band: Optional[Tuple[float, float]] = None,
        cap_bottom: bool = True,
        cap_top: bool = True,
    ) -> None:
        """Add an outward-wound vertical cylinder/frustum with cylindrical UVs or trim-sheet `v_band`."""
        height = abs(z1 - z0)
        vsc = self.uv_scale if v_scale is None else float(v_scale)
        vb0, vb1 = v_band if v_band is not None else (0.0, height * vsc)

        bot_v, top_v = [], []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            ca, sa = math.cos(a), math.sin(a)
            bot_v.append(self.bm.verts.new((cx + r_bot * ca, cy + r_bot * sa, z0)))
            top_v.append(self.bm.verts.new((cx + r_top * ca, cy + r_top * sa, z1)))

        for k in range(segs):
            kn = (k + 1) % segs
            f = self._safe_face([bot_v[k], bot_v[kn], top_v[kn], top_v[k]])
            if f is not None:
                u0 = (k / segs) * u_tiles
                u1 = ((k + 1) / segs) * u_tiles
                self._set_quad_uv(f, [(u0, vb0), (u1, vb0), (u1, vb1), (u0, vb1)])

        if cap_top and r_top > 1e-4:
            ft = self._safe_face(top_v)
            if ft is not None:
                self._assign_planar_uv(ft, uv_rect=(0.05, vb0, 0.95, vb1) if v_band else None)
        if cap_bottom and r_bot > 1e-4:
            fb = self._safe_face(list(reversed(bot_v)))
            if fb is not None:
                self._assign_planar_uv(fb, uv_rect=(0.05, vb0, 0.95, vb1) if v_band else None)

    def add_bishop_tube(
        self,
        points: Sequence[Tuple[float, float, float]],
        radii: Sequence[float],
        segs: int = 8,
        u_scale: float = 0.45,
        v_band: Optional[Tuple[float, float]] = None,
        uv_along_u: bool = False,
        cap_ends: bool = True,
    ) -> None:
        """
        Sweep a clean outward-wound tube using Parallel-Transport Bishop frames (`L-MESH-11`, zero Frenet pinch).
        When `v_band=(v0, v1)` is set, `uv_along_u=True` maps tube arc-length along `U` and circumference across `v_band`
        (ideal for horizontal carved bone/trim bands on a trim sheet!).
        """
        from mathutils import Vector

        pts = [Vector(p) for p in points]
        n_pts = len(pts)
        if n_pts < 2 or len(radii) != n_pts:
            return

        tangents: List[Vector] = []
        for i in range(n_pts):
            if i == 0:
                t = pts[1] - pts[0]
            elif i == n_pts - 1:
                t = pts[-1] - pts[-2]
            else:
                t = pts[i + 1] - pts[i - 1]
            tangents.append(t.normalized() if t.length > 1e-6 else Vector((0.0, 0.0, 1.0)))

        # Seed stable initial normal perpendicular to tangents[0]
        ref = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
        norm = (ref - tangents[0] * ref.dot(tangents[0])).normalized()
        normals = [norm]
        for i in range(1, n_pts):
            t_prev, t_cur = tangents[i - 1], tangents[i]
            axis = t_prev.cross(t_cur)
            if axis.length > 1e-6:
                axis.normalize()
                angle = math.acos(max(-1.0, min(1.0, t_prev.dot(t_cur))))
                from mathutils import Matrix
                norm = (Matrix.Rotation(angle, 3, axis) @ norm).normalized()
            norm = (norm - t_cur * norm.dot(t_cur)).normalized()
            normals.append(norm)

        arc = [0.0]
        for i in range(1, n_pts):
            arc.append(arc[-1] + (pts[i] - pts[i - 1]).length)

        rings: List[Optional[List[Any]]] = []
        tip_verts: Dict[int, Any] = {}
        for i, (p, r, t, n) in enumerate(zip(pts, radii, tangents, normals)):
            if r <= 1e-4:
                rings.append(None)
                tip_verts[i] = self.bm.verts.new(p)
                continue
            b = t.cross(n).normalized()
            ring = []
            for k in range(segs):
                a = 2.0 * math.pi * k / segs
                vpos = p + (n * math.cos(a) + b * math.sin(a)) * r
                ring.append(self.bm.verts.new(vpos))
            rings.append(ring)

        vb0, vb1 = v_band if v_band is not None else (0.0, 1.0)
        for i in range(n_pts - 1):
            r0, r1 = rings[i], rings[i + 1]
            s0, s1 = arc[i] * u_scale, arc[i + 1] * u_scale
            if r0 is not None and r1 is not None:
                for k in range(segs):
                    kn = (k + 1) % segs
                    f = self._safe_face([r0[k], r0[kn], r1[kn], r1[k]])
                    if f is None:
                        continue
                    c0 = k / segs
                    c1 = (k + 1) / segs
                    if uv_along_u:
                        vc0 = vb1 - c0 * (vb1 - vb0)
                        vc1 = vb1 - c1 * (vb1 - vb0)
                        self._set_quad_uv(f, [(s0, vc0), (s0, vc1), (s1, vc1), (s1, vc0)])
                    else:
                        if v_band is not None:
                            t0 = vb0 + (arc[i] / max(1e-5, arc[-1])) * (vb1 - vb0)
                            t1 = vb0 + (arc[i + 1] / max(1e-5, arc[-1])) * (vb1 - vb0)
                            self._set_quad_uv(f, [(c0, t0), (c1, t0), (c1, t1), (c0, t1)])
                        else:
                            self._set_quad_uv(f, [(c0, s0), (c1, s0), (c1, s1), (c0, s1)])
            elif r0 is not None and (i + 1) in tip_verts:
                tip = tip_verts[i + 1]
                for k in range(segs):
                    kn = (k + 1) % segs
                    f = self._safe_face([r0[k], r0[kn], tip])
                    if f is not None:
                        c0, c1 = k / segs, (k + 1) / segs
                        vc0 = vb1 - c0 * (vb1 - vb0)
                        vc1 = vb1 - c1 * (vb1 - vb0)
                        vm = 0.5 * (vb0 + vb1)
                        if uv_along_u:
                            self._set_quad_uv(f, [(s0, vc0), (s0, vc1), (s1, vm)])
                        else:
                            self._set_quad_uv(f, [(c0, vb0), (c1, vb0), (0.5 * (c0 + c1), vb1)])
            elif r1 is not None and i in tip_verts:
                tip = tip_verts[i]
                for k in range(segs):
                    kn = (k + 1) % segs
                    f = self._safe_face([tip, r1[kn], r1[k]])
                    if f is not None:
                        c0, c1 = k / segs, (k + 1) / segs
                        vc0 = vb1 - c0 * (vb1 - vb0)
                        vc1 = vb1 - c1 * (vb1 - vb0)
                        vm = 0.5 * (vb0 + vb1)
                        if uv_along_u:
                            self._set_quad_uv(f, [(s0, vm), (s1, vc1), (s1, vc0)])
                        else:
                            self._set_quad_uv(f, [(0.5 * (c0 + c1), vb0), (c1, vb1), (c0, vb1)])

        if cap_ends:
            if rings[0] is not None:
                f0 = self._safe_face(list(reversed(rings[0])))
                if f0 is not None:
                    self._assign_planar_uv(f0, uv_rect=(0.1, vb0, 0.9, vb1) if v_band else None)
            if rings[-1] is not None:
                f1 = self._safe_face(rings[-1])
                if f1 is not None:
                    self._assign_planar_uv(f1, uv_rect=(0.1, vb0, 0.9, vb1) if v_band else None)

    def add_gable_roof(
        self,
        cx: float,
        ridge_y: float,
        eave_z: float,
        ridge_z: float,
        half_len_x: float,
        half_span_y: float,
        thickness: float = 0.32,
        sag: float = 0.16,
        corner_flare_x: float = 0.18,
        corner_lift_z: float = 0.18,
        x_segs: int = 8,
        slope_segs: int = 3,
        u_scale: float = 0.28,
        v_scale: float = 0.30,
        v_eave: float = 0.03,
        v_max: Optional[float] = 0.98,
        add_eave_skirt: bool = False,
        eave_trim_v_band: Optional[Tuple[float, float]] = None,
    ) -> None:
        """
        Build a symmetric straight-or-curved gable roof (`L-MESH-02`, `L-MESH-03`) with TRUE parametric
        slope UVs (`u` along eave X, `v` from `v_eave` at eave UP to ridge) on BOTH front (-Y) and rear (+Y)
        slopes — works for tiles, shingles, slate, metal, or thatch (`sag=0, corner_lift_z=0` for straight roofs).
        """
        xs = [cx - half_len_x + (2.0 * half_len_x) * (ix / x_segs) for ix in range(x_segs + 1)]
        slope_len = math.hypot(half_span_y, ridge_z - eave_z)
        v_top = min(v_max, v_eave + slope_len * v_scale) if v_max is not None else (v_eave + slope_len * v_scale)

        def build_half(side_sign: float) -> None:
            # side_sign = -1 for Front (-Y eave -> ridge), +1 for Rear (+Y eave -> ridge)
            top_grid: List[List[Any]] = []
            bot_grid: List[List[Any]] = []
            u_vals: List[float] = []
            v_vals: List[float] = [v_eave + (it / slope_segs) * (v_top - v_eave) for it in range(slope_segs + 1)]

            for ix, x in enumerate(xs):
                end_t = abs(x - cx) / max(1e-5, half_len_x)
                end_flare = (end_t ** 2.6)
                u_vals.append((x - (cx - half_len_x)) * u_scale)
                t_row, b_row = [], []
                for it in range(slope_segs + 1):
                    t = it / slope_segs  # 0 = eave, 1 = ridge
                    y = ridge_y + side_sign * half_span_y * (1.0 - t)
                    # Gentle concave catenary sag + upturned eave corners
                    z_lin = eave_z + (ridge_z - eave_z) * t
                    z_sag = -sag * 4.0 * t * (1.0 - t)
                    z_corner = corner_lift_z * end_flare * ((1.0 - t) ** 1.6)
                    x_flared = x + (1.0 if x >= cx else -1.0) * corner_flare_x * end_flare * ((1.0 - t) ** 1.4)
                    zt = z_lin + z_sag + z_corner
                    # Thicker plush thatch near eave, tapering slightly toward ridge
                    loc_thick = thickness * (1.12 - 0.22 * t)
                    t_row.append(self.bm.verts.new((x_flared, y, zt)))
                    b_row.append(self.bm.verts.new((x_flared, y, zt - loc_thick)))
                top_grid.append(t_row)
                bot_grid.append(b_row)

            for ix in range(x_segs):
                u0, u1 = u_vals[ix], u_vals[ix + 1]
                for it in range(slope_segs):
                    v0, v1 = v_vals[it], v_vals[it + 1]
                    if side_sign < 0:
                        # Front slope faces (-Y, +Z)
                        ft = self._safe_face([top_grid[ix][it], top_grid[ix + 1][it], top_grid[ix + 1][it + 1], top_grid[ix][it + 1]])
                        fb = self._safe_face([bot_grid[ix][it], bot_grid[ix][it + 1], bot_grid[ix + 1][it + 1], bot_grid[ix + 1][it]])
                    else:
                        # Rear slope faces (+Y, +Z)
                        ft = self._safe_face([top_grid[ix + 1][it], top_grid[ix][it], top_grid[ix][it + 1], top_grid[ix + 1][it + 1]])
                        fb = self._safe_face([bot_grid[ix + 1][it], bot_grid[ix + 1][it + 1], bot_grid[ix][it + 1], bot_grid[ix][it]])
                    if ft is not None:
                        if side_sign < 0:
                            self._set_quad_uv(ft, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
                        else:
                            u_max_r = u_vals[-1]
                            self._set_quad_uv(ft, [(u_max_r - u1, v0), (u_max_r - u0, v0), (u_max_r - u0, v1), (u_max_r - u1, v1)])
                    if fb is not None:
                        self._set_quad_uv(fb, [(-u0, v0), (-u0, v1), (-u1, v1), (-u1, v0)])

                # Vertical eave fascia: proportional world-meter V on seamless square tiles (0% barcode stretch),
                # or explicit eave_trim_v_band=(v0, v1) when bound to a real Template 4B roof trim sheet.
                if side_sign < 0:
                    fe = self._safe_face([bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0]])
                else:
                    fe = self._safe_face([bot_grid[ix + 1][0], bot_grid[ix][0], top_grid[ix][0], top_grid[ix + 1][0]])
                if fe is not None:
                    if eave_trim_v_band is not None:
                        ev0, ev1 = float(eave_trim_v_band[0]), float(eave_trim_v_band[1])
                    else:
                        ev0 = v_eave
                        ev1 = v_eave + max(0.05, thickness * 1.12 * v_scale)
                    self._set_quad_uv(fe, [(u0, ev0), (u1, ev0), (u1, ev1), (u0, ev1)])

            # Gable end verges (X = min and X = max) with proportional thickness UVs (no 50x-90x stretch)
            du_verge = max(0.06, thickness * u_scale)
            for it in range(slope_segs):
                v0, v1 = v_vals[it], v_vals[it + 1]
                if side_sign < 0:
                    fw = self._safe_face([bot_grid[0][it + 1], bot_grid[0][it], top_grid[0][it], top_grid[0][it + 1]])
                    fe2 = self._safe_face([bot_grid[-1][it], bot_grid[-1][it + 1], top_grid[-1][it + 1], top_grid[-1][it]])
                else:
                    fw = self._safe_face([bot_grid[0][it], bot_grid[0][it + 1], top_grid[0][it + 1], top_grid[0][it]])
                    fe2 = self._safe_face([bot_grid[-1][it + 1], bot_grid[-1][it], top_grid[-1][it], top_grid[-1][it + 1]])
                for fg in (fw, fe2):
                    if fg is not None:
                        self._set_quad_uv(fg, [(0.05, v1), (0.05, v0), (0.05 + du_verge, v0), (0.05 + du_verge, v1)])

        build_half(-1.0)
        build_half(1.0)

        # Optional 2nd lower overhanging eave apron (offset cleanly below main eave soffit: zero coplanar Z-fight)
        if add_eave_skirt:
            for side_sign in (-1.0, 1.0):
                self.add_shed_roof(
                    cx=cx,
                    y_eave=ridge_y + side_sign * (half_span_y + 0.16),
                    y_top=ridge_y + side_sign * (half_span_y - 0.56),
                    z_eave=eave_z - 0.28,
                    z_top=eave_z + 0.02,
                    half_len_x=half_len_x + 0.06,
                    thickness=0.22,
                    corner_lift_z=corner_lift_z * 0.72,
                    x_segs=max(4, x_segs // 2),
                    u_scale=u_scale,
                    v_scale=v_scale * 1.15,
                    v_eave=0.01,
                )

    def add_shed_roof(
        self,
        cx: float,
        y_eave: float,
        y_top: float,
        z_eave: float,
        z_top: float,
        half_len_x: float,
        thickness: float = 0.26,
        corner_lift_z: float = 0.08,
        x_segs: int = 4,
        u_scale: float = 0.32,
        v_scale: float = 0.34,
        v_eave: float = 0.02,
        axis: str = "Y",
        eave_trim_v_band: Optional[Tuple[float, float]] = None,
    ) -> None:
        """
        Universal single-slope roof apron (porticos, dormers, lean-tos, lower eave tiers) with true parametric
        eave -> top slope UVs (`axis='Y'` slopes along Y; `axis='X'` slopes along X).
        """
        span = abs(y_top - y_eave)
        slope_len = math.hypot(span, z_top - z_eave)
        v1 = min(0.98, v_eave + max(0.28, slope_len * v_scale))
        # Ensure consistent outward winding regardless of slope direction
        dir_sign = 1.0 if y_top > y_eave else -1.0

        t_eave, t_top, b_eave, b_top, us = [], [], [], [], []
        for ix in range(x_segs + 1):
            frac = ix / x_segs
            along = -half_len_x + 2.0 * half_len_x * frac
            end_t = (abs(along) / max(1e-5, half_len_x)) ** 2.4
            ze = z_eave + corner_lift_z * end_t
            us.append((along + half_len_x) * u_scale)
            if axis == "Y":
                t_eave.append(self.bm.verts.new((cx + along, y_eave, ze)))
                t_top.append(self.bm.verts.new((cx + along, y_top, z_top)))
                b_eave.append(self.bm.verts.new((cx + along, y_eave, ze - thickness)))
                b_top.append(self.bm.verts.new((cx + along, y_top, z_top - thickness * 0.85)))
            else:
                # cx is center Y here, y_eave/y_top are X coords
                t_eave.append(self.bm.verts.new((y_eave, cx + along, ze)))
                t_top.append(self.bm.verts.new((y_top, cx + along, z_top)))
                b_eave.append(self.bm.verts.new((y_eave, cx + along, ze - thickness)))
                b_top.append(self.bm.verts.new((y_top, cx + along, z_top - thickness * 0.85)))

        flip = (dir_sign < 0) if axis == "Y" else (dir_sign > 0)
        for ix in range(x_segs):
            u0, u1 = us[ix], us[ix + 1]
            if not flip:
                ft = self._safe_face([t_eave[ix], t_eave[ix + 1], t_top[ix + 1], t_top[ix]])
                fb = self._safe_face([b_eave[ix], b_top[ix], b_top[ix + 1], b_eave[ix + 1]])
                fe = self._safe_face([b_eave[ix], b_eave[ix + 1], t_eave[ix + 1], t_eave[ix]])
                fr = self._safe_face([b_top[ix + 1], b_top[ix], t_top[ix], t_top[ix + 1]])
            else:
                ft = self._safe_face([t_eave[ix + 1], t_eave[ix], t_top[ix], t_top[ix + 1]])
                fb = self._safe_face([b_eave[ix + 1], b_top[ix + 1], b_top[ix], b_eave[ix]])
                fe = self._safe_face([b_eave[ix + 1], b_eave[ix], t_eave[ix], t_eave[ix + 1]])
                fr = self._safe_face([b_top[ix], b_top[ix + 1], t_top[ix + 1], t_top[ix]])

            if ft is not None:
                self._set_quad_uv(ft, [(u0, v_eave), (u1, v_eave), (u1, v1), (u0, v1)])
            if fb is not None:
                self._set_quad_uv(fb, [(-u0, v_eave), (-u0, v1), (-u1, v1), (-u1, v_eave)])
            if fe is not None:
                if eave_trim_v_band is not None:
                    ev0, ev1 = float(eave_trim_v_band[0]), float(eave_trim_v_band[1])
                else:
                    ev0 = v_eave
                    ev1 = v_eave + max(0.05, thickness * v_scale)
                self._set_quad_uv(fe, [(u0, ev0), (u1, ev0), (u1, ev1), (u0, ev1)])
            if fr is not None:
                rv1 = 0.45 + max(0.05, thickness * 0.85 * v_scale)
                self._set_quad_uv(fr, [(u0, 0.45), (u1, 0.45), (u1, rv1), (u0, rv1)])

        # Side caps with proportional thickness UVs
        du_side = max(0.06, thickness * u_scale)
        if not flip:
            fs0 = self._safe_face([b_top[0], b_eave[0], t_eave[0], t_top[0]])
            fs1 = self._safe_face([b_eave[-1], b_top[-1], t_top[-1], t_eave[-1]])
        else:
            fs0 = self._safe_face([b_eave[0], b_top[0], t_top[0], t_eave[0]])
            fs1 = self._safe_face([b_top[-1], b_eave[-1], t_eave[-1], t_top[-1]])
        for fs in (fs0, fs1):
            if fs is not None:
                self._set_quad_uv(fs, [(0.04, v1), (0.04, v_eave), (0.04 + du_side, v_eave), (0.04 + du_side, v1)])

    def add_cupola_roof(
        self,
        cx: float,
        cy: float,
        z_eave: float,
        z_apex: float,
        half_w: float,
        thickness: float = 0.24,
        corner_lift: float = 0.12,
        sides: int = 4,
        u_scale: float = 0.36,
        v_scale: Optional[float] = None,
        v_eave: float = 0.02,
        eave_trim_v_band: Optional[Tuple[float, float]] = None,
    ) -> None:
        """N-sided (4/6/8+) pyramidal or concave pavilion/turret/cupola roof with proportional eave-to-apex UVs and closed soffit."""
        n_sides = max(3, int(sides))
        eff_v_scale = u_scale if v_scale is None else float(v_scale)
        if n_sides == 4:
            c_eave = [
                (cx - half_w, cy - half_w), (cx + half_w, cy - half_w),
                (cx + half_w, cy + half_w), (cx - half_w, cy + half_w),
            ]
            mid_hw = half_w * 0.50
            c_mid = [
                (cx - mid_hw, cy - mid_hw), (cx + mid_hw, cy - mid_hw),
                (cx + mid_hw, cy + mid_hw), (cx - mid_hw, cy + mid_hw),
            ]
            edge_w = 2.0 * half_w
            apothem = half_w
        else:
            r_eave = half_w
            r_mid = half_w * 0.50
            phase = math.pi / n_sides
            c_eave = [(cx + r_eave * math.cos(2.0 * math.pi * k / n_sides + phase), cy + r_eave * math.sin(2.0 * math.pi * k / n_sides + phase)) for k in range(n_sides)]
            c_mid = [(cx + r_mid * math.cos(2.0 * math.pi * k / n_sides + phase), cy + r_mid * math.sin(2.0 * math.pi * k / n_sides + phase)) for k in range(n_sides)]
            edge_w = 2.0 * r_eave * math.sin(math.pi / n_sides)
            apothem = r_eave * math.cos(math.pi / n_sides)

        z_mid = z_eave + (z_apex - z_eave) * 0.46
        ve_top = [self.bm.verts.new((x, y, z_eave + corner_lift)) for (x, y) in c_eave]
        ve_bot = [self.bm.verts.new((x, y, z_eave + corner_lift - thickness)) for (x, y) in c_eave]
        vm_top = [self.bm.verts.new((x, y, z_mid)) for (x, y) in c_mid]
        v_apex = self.bm.verts.new((cx, cy, z_apex))

        eave_u = max(0.25, edge_w * u_scale)
        mid_u0, mid_u1 = eave_u * 0.25, eave_u * 0.75
        slope_low = math.hypot(apothem * 0.50, z_mid - (z_eave + corner_lift))
        slope_hi = math.hypot(apothem * 0.50, z_apex - z_mid)
        v_mid = v_eave + max(0.15, slope_low * eff_v_scale)
        v_top_uv = v_mid + max(0.15, slope_hi * eff_v_scale)
        if eave_trim_v_band is not None:
            ev0, ev1 = float(eave_trim_v_band[0]), float(eave_trim_v_band[1])
        else:
            ev0 = v_eave
            ev1 = v_eave + max(0.05, thickness * eff_v_scale)

        for k in range(n_sides):
            kn = (k + 1) % n_sides
            f1 = self._safe_face([ve_top[k], ve_top[kn], vm_top[kn], vm_top[k]])
            if f1 is not None:
                self._set_quad_uv(f1, [(0.0, v_eave), (eave_u, v_eave), (mid_u1, v_mid), (mid_u0, v_mid)])
            f2 = self._safe_face([vm_top[k], vm_top[kn], v_apex])
            if f2 is not None:
                self._set_quad_uv(f2, [(mid_u0, v_mid), (mid_u1, v_mid), (eave_u * 0.5, v_top_uv)])
            fe = self._safe_face([ve_bot[k], ve_bot[kn], ve_top[kn], ve_top[k]])
            if fe is not None:
                self._set_quad_uv(fe, [(0.0, ev0), (eave_u, ev0), (eave_u, ev1), (0.0, ev1)])

        fb = self._safe_face(list(reversed(ve_bot)))
        if fb is not None:
            self._assign_planar_uv(fb, scale=u_scale)

    def add_trapezoid_roof_slope(
        self,
        eave_p0: Tuple[float, float, float],
        eave_p1: Tuple[float, float, float],
        ridge_p0: Tuple[float, float, float],
        ridge_p1: Tuple[float, float, float],
        thickness: float = 0.28,
        sag: float = 0.14,
        corner_lift_z: float = 0.14,
        corner_flare_xy: float = 0.0,
        # Symmetric corner flare direction: radial outward in XY from flare_center_xy (guarantees adjacent hip slopes share exact vertices -> 0 non-manifold edges!)
        flare_center_xy: Optional[Tuple[float, float]] = None,
        u_segs: int = 8,
        slope_segs: int = 3,
        u_scale: float = 0.30,
        v_scale: float = 0.30,
        v_eave: float = 0.02,
        eave_trim_v_band: Optional[Tuple[float, float]] = None,
        cap_sides: bool = False,
        cap_ridge: bool = False,
    ) -> None:
        """
        Single trapezoidal or triangular roof slope (hip, Xieshan, pavilion, courtyard wing) with TRUE
        world-tangent U projection (`dot(p - eave_mid, eave_dir) * u_scale`) so tile columns run
        100% straight eave -> ridge with ZERO trapezoid UV shearing and positive CCW UVs on top & soffit.
        Order `eave_p0 -> eave_p1` counter-clockwise around the roof perimeter viewed from above.
        """
        ex, ey, ez = eave_p1[0] - eave_p0[0], eave_p1[1] - eave_p0[1], eave_p1[2] - eave_p0[2]
        eave_len = max(1e-4, math.sqrt(ex * ex + ey * ey + ez * ez))
        tx, ty, tz = ex / eave_len, ey / eave_len, ez / eave_len
        eave_mid = (
            0.5 * (eave_p0[0] + eave_p1[0]),
            0.5 * (eave_p0[1] + eave_p1[1]),
            0.5 * (eave_p0[2] + eave_p1[2]),
        )
        ridge_len = math.sqrt(
            (ridge_p1[0] - ridge_p0[0]) ** 2
            + (ridge_p1[1] - ridge_p0[1]) ** 2
            + (ridge_p1[2] - ridge_p0[2]) ** 2
        )
        is_triangle_top = ridge_len < 1e-4
        ridge_mid = (
            0.5 * (ridge_p0[0] + ridge_p1[0]),
            0.5 * (ridge_p0[1] + ridge_p1[1]),
            0.5 * (ridge_p0[2] + ridge_p1[2]),
        )
        # Ensure outward-upward orientation: (T x B).z >= 0; if reversed, swap left/right ends cleanly
        bx, by, bz = ridge_mid[0] - eave_mid[0], ridge_mid[1] - eave_mid[1], ridge_mid[2] - eave_mid[2]
        cross_z = tx * by - ty * bx
        if cross_z < -1e-6:
            eave_p0, eave_p1 = eave_p1, eave_p0
            ridge_p0, ridge_p1 = ridge_p1, ridge_p0
            tx, ty, tz = -tx, -ty, -tz

        # Outward horizontal eave normal in XY for optional corner flare
        out_len = max(1e-5, math.hypot(tx, ty))
        out_nx, out_ny = ty / out_len, -tx / out_len

        u_cnt = max(1, int(u_segs))
        s_cnt = max(1, int(slope_segs))
        top_grid: List[List[Any]] = []
        bot_grid: List[List[Any]] = []
        uv_grid: List[List[Tuple[float, float]]] = []
        v_apex_top: Optional[Any] = None
        v_apex_bot: Optional[Any] = None

        if is_triangle_top:
            v_apex_top = self.bm.verts.new(ridge_mid)
            v_apex_bot = self.bm.verts.new((ridge_mid[0], ridge_mid[1], ridge_mid[2] - thickness * 0.88))

        for iu in range(u_cnt + 1):
            fu = iu / float(u_cnt)
            end_t = abs(2.0 * fu - 1.0)
            end_flare = end_t ** 2.4
            end_sign = 1.0 if fu >= 0.5 else -1.0

            ep = (
                eave_p0[0] + (eave_p1[0] - eave_p0[0]) * fu,
                eave_p0[1] + (eave_p1[1] - eave_p0[1]) * fu,
                eave_p0[2] + (eave_p1[2] - eave_p0[2]) * fu,
            )
            rp = (
                ridge_p0[0] + (ridge_p1[0] - ridge_p0[0]) * fu,
                ridge_p0[1] + (ridge_p1[1] - ridge_p0[1]) * fu,
                ridge_p0[2] + (ridge_p1[2] - ridge_p0[2]) * fu,
            )

            pts_col: List[Tuple[float, float, float]] = []
            for it in range(s_cnt + 1):
                t = it / float(s_cnt)
                px = ep[0] + (rp[0] - ep[0]) * t
                py = ep[1] + (rp[1] - ep[1]) * t
                pz = ep[2] + (rp[2] - ep[2]) * t
                pz += -sag * 4.0 * t * (1.0 - t) + corner_lift_z * end_flare * ((1.0 - t) ** 1.6)
                if corner_flare_xy != 0.0:
                    fl = corner_flare_xy * end_flare * ((1.0 - t) ** 1.4)
                    if flare_center_xy is not None:
                        rx_c, ry_c = px - flare_center_xy[0], py - flare_center_xy[1]
                        r_len = max(1e-5, math.hypot(rx_c, ry_c))
                        px += (rx_c / r_len) * fl
                        py += (ry_c / r_len) * fl
                    else:
                        px += (end_sign * tx + out_nx * 0.5) * fl
                        py += (end_sign * ty + out_ny * 0.5) * fl
                pts_col.append((px, py, pz))

            t_row: List[Any] = []
            b_row: List[Any] = []
            uv_row: List[Tuple[float, float]] = []
            arc_s = 0.0
            for it in range(s_cnt + 1):
                p = pts_col[it]
                if it > 0:
                    p_prev = pts_col[it - 1]
                    arc_s += math.sqrt(
                        (p[0] - p_prev[0]) ** 2 + (p[1] - p_prev[1]) ** 2 + (p[2] - p_prev[2]) ** 2
                    )
                t = it / float(s_cnt)
                loc_thick = thickness * (1.08 - 0.20 * t)
                if is_triangle_top and it == s_cnt:
                    t_row.append(v_apex_top)
                    b_row.append(v_apex_bot)
                else:
                    t_row.append(self.bm.verts.new(p))
                    b_row.append(self.bm.verts.new((p[0], p[1], p[2] - loc_thick)))
                # TRUE world-tangent U projection -> zero trapezoid shearing!
                u_world = ((p[0] - eave_mid[0]) * tx + (p[1] - eave_mid[1]) * ty + (p[2] - eave_mid[2]) * tz + 0.5 * eave_len) * u_scale
                v_world = v_eave + arc_s * v_scale
                uv_row.append((u_world, v_world))

            top_grid.append(t_row)
            bot_grid.append(b_row)
            uv_grid.append(uv_row)

        if eave_trim_v_band is not None:
            ev0, ev1 = float(eave_trim_v_band[0]), float(eave_trim_v_band[1])
        else:
            ev0 = v_eave
            ev1 = v_eave + max(0.05, thickness * 1.08 * v_scale)

        for iu in range(u_cnt):
            for it in range(s_cnt):
                uv00 = uv_grid[iu][it]
                uv10 = uv_grid[iu + 1][it]
                uv11 = uv_grid[iu + 1][it + 1]
                uv01 = uv_grid[iu][it + 1]
                if is_triangle_top and it == s_cnt - 1:
                    uv_top_mid = (0.5 * (uv01[0] + uv11[0]), 0.5 * (uv01[1] + uv11[1]))
                    ft = self._safe_face([top_grid[iu][it], top_grid[iu + 1][it], top_grid[iu][it + 1]])
                    fb = self._safe_face([bot_grid[iu][it], bot_grid[iu][it + 1], bot_grid[iu + 1][it]])
                    if ft is not None:
                        self._set_quad_uv(ft, [uv00, uv10, uv_top_mid])
                    if fb is not None:
                        self._set_quad_uv(fb, [(-uv00[0], uv00[1]), (-uv_top_mid[0], uv_top_mid[1]), (-uv10[0], uv10[1])])
                else:
                    ft = self._safe_face([top_grid[iu][it], top_grid[iu + 1][it], top_grid[iu + 1][it + 1], top_grid[iu][it + 1]])
                    fb = self._safe_face([bot_grid[iu][it], bot_grid[iu][it + 1], bot_grid[iu + 1][it + 1], bot_grid[iu + 1][it]])
                    if ft is not None:
                        self._set_quad_uv(ft, [uv00, uv10, uv11, uv01])
                    if fb is not None:
                        self._set_quad_uv(fb, [(-uv00[0], uv00[1]), (-uv01[0], uv01[1]), (-uv11[0], uv11[1]), (-uv10[0], uv10[1])])

            # Eave fascia quad with proportional world-meter V (or explicit 4B trim band)
            u0_e, u1_e = uv_grid[iu][0][0], uv_grid[iu + 1][0][0]
            fe = self._safe_face([bot_grid[iu][0], bot_grid[iu + 1][0], top_grid[iu + 1][0], top_grid[iu][0]])
            if fe is not None:
                self._set_quad_uv(fe, [(u0_e, ev0), (u1_e, ev0), (u1_e, ev1), (u0_e, ev1)])

            if cap_ridge and not is_triangle_top:
                u0_r, u1_r = uv_grid[iu][-1][0], uv_grid[iu + 1][-1][0]
                rv1 = 0.45 + max(0.05, thickness * 0.88 * v_scale)
                fr_cap = self._safe_face([bot_grid[iu + 1][-1], bot_grid[iu][-1], top_grid[iu][-1], top_grid[iu + 1][-1]])
                if fr_cap is not None:
                    self._set_quad_uv(fr_cap, [(u0_r, 0.45), (u1_r, 0.45), (u1_r, rv1), (u0_r, rv1)])

        if cap_sides:
            du_side = max(0.05, thickness * u_scale)
            for it in range(s_cnt):
                v0_l, v1_l = uv_grid[0][it][1], uv_grid[0][it + 1][1]
                v0_r, v1_r = uv_grid[-1][it][1], uv_grid[-1][it + 1][1]
                if not (is_triangle_top and it == s_cnt - 1):
                    fl = self._safe_face([bot_grid[0][it + 1], bot_grid[0][it], top_grid[0][it], top_grid[0][it + 1]])
                    fr = self._safe_face([bot_grid[-1][it], bot_grid[-1][it + 1], top_grid[-1][it + 1], top_grid[-1][it]])
                    if fl is not None:
                        self._set_quad_uv(fl, [(0.04, v1_l), (0.04, v0_l), (0.04 + du_side, v0_l), (0.04 + du_side, v1_l)])
                    if fr is not None:
                        self._set_quad_uv(fr, [(0.04, v0_r), (0.04, v1_r), (0.04 + du_side, v1_r), (0.04 + du_side, v0_r)])

    def add_hip_roof(
        self,
        cx: float,
        cy: float,
        eave_z: float,
        ridge_z: float,
        half_w_x: float,
        half_d_y: float,
        ridge_half_x: Optional[float] = None,
        ridge_half_y: float = 0.0,
        thickness: float = 0.28,
        sag: float = 0.14,
        corner_lift_z: float = 0.16,
        corner_flare_xy: float = 0.12,
        u_segs: int = 8,
        slope_segs: int = 3,
        u_scale: float = 0.30,
        v_scale: float = 0.30,
        v_eave: float = 0.02,
        eave_trim_v_band: Optional[Tuple[float, float]] = None,
        close_soffit: bool = True,
    ) -> None:
        """
        Universal 4-slope hip, pyramidal, or flat-top courtyard roof (`L-MESH-23`) with zero trapezoid UV
        shearing (world-tangent U projection on all 4 slopes), shared flared hip corners, and closed soffit.
        """
        rx = max(0.0, (half_w_x - half_d_y) if ridge_half_x is None else float(ridge_half_x))
        ry = max(0.0, float(ridge_half_y))
        sw = (cx - half_w_x, cy - half_d_y, eave_z)
        se = (cx + half_w_x, cy - half_d_y, eave_z)
        ne = (cx + half_w_x, cy + half_d_y, eave_z)
        nw = (cx - half_w_x, cy + half_d_y, eave_z)

        r_sw = (cx - rx, cy - ry, ridge_z)
        r_se = (cx + rx, cy - ry, ridge_z)
        r_ne = (cx + rx, cy + ry, ridge_z)
        r_nw = (cx - rx, cy + ry, ridge_z)

        side_segs = max(2, int(round(u_segs * (half_d_y / max(1e-4, half_w_x)))))
        slopes = [
            (sw, se, r_sw, r_se, u_segs),
            (se, ne, r_se, r_ne, side_segs),
            (ne, nw, r_ne, r_nw, u_segs),
            (nw, sw, r_nw, r_sw, side_segs),
        ]
        for ep0, ep1, rp0, rp1, segs in slopes:
            self.add_trapezoid_roof_slope(
                eave_p0=ep0,
                eave_p1=ep1,
                ridge_p0=rp0,
                ridge_p1=rp1,
                thickness=thickness,
                sag=sag,
                corner_lift_z=corner_lift_z,
                corner_flare_xy=corner_flare_xy,
                flare_center_xy=(cx, cy),
                u_segs=segs,
                slope_segs=slope_segs,
                u_scale=u_scale,
                v_scale=v_scale,
                v_eave=v_eave,
                eave_trim_v_band=eave_trim_v_band,
                cap_sides=False,
                cap_ridge=False,
            )

        if rx > 1e-4 and ry > 1e-4:
            # Cap flat upper deck + matching lower deck so thick roof shell stays 100% watertight (0 non-manifold)
            deck_top = [
                self.bm.verts.new(r_sw),
                self.bm.verts.new(r_se),
                self.bm.verts.new(r_ne),
                self.bm.verts.new(r_nw),
            ]
            fd = self._safe_face(deck_top)
            if fd is not None:
                self._assign_planar_uv(fd, scale=u_scale)
            z_bot_r = ridge_z - thickness * 0.88
            deck_bot = [
                self.bm.verts.new((cx - rx, cy + ry, z_bot_r)),
                self.bm.verts.new((cx + rx, cy + ry, z_bot_r)),
                self.bm.verts.new((cx + rx, cy - ry, z_bot_r)),
                self.bm.verts.new((cx - rx, cy - ry, z_bot_r)),
            ]
            fdb = self._safe_face(deck_bot)
            if fdb is not None:
                self._assign_planar_uv(fdb, scale=u_scale)
        elif close_soffit:
            # Note: all 4 slopes already include bottom soffit grids welded seamlessly along hip & ridge seams!
            pass

    def add_contour_extrusion(
        self,
        contour_source: Union[Path, str, Dict[str, Any]],
        cx: float,
        cy: float,
        cz: float,
        width: Optional[float] = None,
        height: Optional[float] = None,
        depth: float = 0.14,
        facing: str = "-Y",
        rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        anchor_bottom: bool = True,
        double_sided_uv: bool = True,
    ) -> None:
        """
        Extrude a carved 2.5D architectural ornament (`Template 4C` finial, bracket, plaque, crest, medallion)
        directly from `image_to_pbr.py --contour-out` JSON with exact 1:1 front/back image UVs and
        stretch-free inward-sampled rim UVs (zero `#808080` studio backdrop bleed, concave-safe ear-clipping).
        """
        import bmesh
        from mathutils import Euler, Vector

        if isinstance(contour_source, dict):
            data = contour_source
        else:
            data = json.loads(Path(contour_source).read_text(encoding="utf-8-sig"))

        raw_pts = data.get("points") or []
        if len(raw_pts) < 3:
            raise ValueError("Contour JSON requires at least 3 points.")

        aspect = float((data.get("bbox") or {}).get("aspectWOverH") or 1.0)
        if width is None and height is None:
            height = 1.0
            width = max(0.05, aspect)
        elif width is None:
            height = float(height)
            width = max(0.05, height * aspect)
        elif height is None:
            width = float(width)
            height = max(0.05, width / max(1e-4, aspect))
        else:
            width = float(width)
            height = float(height)

        # Deduplicate near-coincident consecutive points & enforce positive 2D CCW winding
        pts: List[Tuple[float, float, float, float]] = []
        for p in raw_pts:
            x, y = float(p["x"]), float(p["y"])
            u, v = float(p["u"]), float(p["v"])
            if pts and math.hypot(x - pts[-1][0], y - pts[-1][1]) < 1e-4:
                continue
            pts.append((x, y, u, v))
        if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4:
            pts.pop()
        if len(pts) < 3:
            raise ValueError("Contour polygon collapsed below 3 distinct vertices.")

        area2 = 0.0
        for i in range(len(pts)):
            x0, y0 = pts[i][0], pts[i][1]
            x1, y1 = pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]
            area2 += (x0 * y1 - x1 * y0)
        if area2 < 0.0:
            pts.reverse()

        # Local frame: u_local along ornament width (+right), v_local along height (+up), n_local outward (+front)
        f_key = facing.upper()
        if f_key == "-Y":
            right_v, up_v, fwd_v = Vector((1.0, 0.0, 0.0)), Vector((0.0, 0.0, 1.0)), Vector((0.0, -1.0, 0.0))
        elif f_key == "+Y":
            right_v, up_v, fwd_v = Vector((-1.0, 0.0, 0.0)), Vector((0.0, 0.0, 1.0)), Vector((0.0, 1.0, 0.0))
        elif f_key == "+X":
            right_v, up_v, fwd_v = Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)), Vector((1.0, 0.0, 0.0))
        elif f_key == "-X":
            right_v, up_v, fwd_v = Vector((0.0, -1.0, 0.0)), Vector((0.0, 0.0, 1.0)), Vector((-1.0, 0.0, 0.0))
        else:  # "+Z" flat ornament
            right_v, up_v, fwd_v = Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0))

        rot_m = Euler(rot_euler, "XYZ").to_matrix()
        right_v = rot_m @ right_v
        up_v = rot_m @ up_v
        fwd_v = rot_m @ fwd_v
        origin = Vector((cx, cy, cz))
        half_d = max(0.005, float(depth) * 0.5)
        y_off = 0.0 if anchor_bottom else -0.5

        front_verts: List[Any] = []
        back_verts: List[Any] = []
        uvs_2d: List[Tuple[float, float]] = []
        for x, y, u, v in pts:
            base_pos = origin + right_v * (x * width) + up_v * ((y + y_off) * height)
            front_verts.append(self.bm.verts.new(base_pos + fwd_v * half_d))
            back_verts.append(self.bm.verts.new(base_pos - fwd_v * half_d))
            uvs_2d.append((u, v))

        u_avg = sum(u for u, _ in uvs_2d) / len(uvs_2d)
        v_avg = sum(v for _, v in uvs_2d) / len(uvs_2d)
        # Pull boundary UVs 1.5% inward toward centroid on rim to avoid #808080 border halo
        rim_uvs = [(u + (u_avg - u) * 0.015, v + (v_avg - v) * 0.015) for (u, v) in uvs_2d]

        cap_faces: List[Any] = []
        f_front = self._safe_face(front_verts)
        if f_front is not None:
            self._set_quad_uv(f_front, uvs_2d)
            cap_faces.append(f_front)

        back_rev_verts = list(reversed(back_verts))
        back_rev_uvs = list(reversed(uvs_2d))
        f_back = self._safe_face(back_rev_verts)
        if f_back is not None:
            if double_sided_uv:
                # Mirror U around centroid so back face preserves positive CCW UV winding (0% flipped UVs)
                mir_uvs = [(2.0 * u_avg - u, v) for (u, v) in back_rev_uvs]
                self._set_quad_uv(f_back, mir_uvs)
            else:
                self._set_quad_uv(f_back, [(u_avg, v_avg) for _ in back_rev_uvs])
            cap_faces.append(f_back)

        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            # Outward-facing rim quad: front[j], front[i], back[i], back[j]
            fr = self._safe_face([front_verts[j], front_verts[i], back_verts[i], back_verts[j]])
            if fr is not None:
                seg_3d = max(1e-4, (front_verts[j].co - front_verts[i].co).length)
                u0, v0 = rim_uvs[i]
                u1, v1 = rim_uvs[j]
                du, dv = u1 - u0, v1 - v0
                seg_uv = max(1e-4, math.hypot(du, dv))
                # Inward UV normal perpendicular to boundary edge -> 1:1 UV/3D scale on thickness!
                nx_uv, ny_uv = -dv / seg_uv, du / seg_uv
                # Flip normal if pointing away from polygon interior
                if nx_uv * (u_avg - 0.5 * (u0 + u1)) + ny_uv * (v_avg - 0.5 * (v0 + v1)) < 0.0:
                    nx_uv, ny_uv = -nx_uv, -ny_uv
                step_uv = min(0.06, seg_uv * (2.0 * half_d / seg_3d))
                b_u0 = max(0.005, min(0.995, u0 + nx_uv * step_uv))
                b_v0 = max(0.005, min(0.995, v0 + ny_uv * step_uv))
                b_u1 = max(0.005, min(0.995, u1 + nx_uv * step_uv))
                b_v1 = max(0.005, min(0.995, v1 + ny_uv * step_uv))
                # Ensure positive CCW UV area on rim quad
                ruvs = [(u1, v1), (u0, v0), (b_u0, b_v0), (b_u1, b_v1)]
                sa = (ruvs[1][0] - ruvs[0][0]) * (ruvs[2][1] - ruvs[0][1]) - (ruvs[2][0] - ruvs[0][0]) * (ruvs[1][1] - ruvs[0][1])
                if sa < 0.0:
                    ruvs = [(u0, v0), (u1, v1), (b_u1, b_v1), (b_u0, b_v0)]
                self._set_quad_uv(fr, ruvs)

        if cap_faces:
            bmesh.ops.triangulate(self.bm, faces=cap_faces, quad_method="BEAUTY", ngon_method="EAR_CLIP")

    def add_railing_run(
        self,
        p0: Tuple[float, float, float],
        p1: Tuple[float, float, float],
        height: float = 0.92,
        thickness: float = 0.22,
        bays: int = 2,
        add_end_newels: bool = True,
    ) -> None:
        """Universal flat or sloped architectural railing/balustrade run (curb rail, recessed panel, beveled coping, posts)."""
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        horiz_len = max(0.25, math.hypot(dx, dy))
        yaw = math.atan2(dy, dx)
        pitch = -math.atan2(dz, horiz_len)
        mid_x, mid_y, mid_z = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]), 0.5 * (p0[2] + p1[2])
        slope_len = math.hypot(horiz_len, dz)

        self.add_box(mid_x, mid_y, mid_z + 0.11, slope_len, thickness * 1.08, 0.22, rot_euler=(0.0, pitch, yaw), local_uv=True)
        self.add_box(mid_x, mid_y, mid_z + height * 0.52, slope_len * 0.96, thickness * 0.62, height * 0.58, rot_euler=(0.0, pitch, yaw), local_uv=True)
        self.add_box(mid_x, mid_y, mid_z + height - 0.08, slope_len * 1.02, thickness * 1.22, 0.16, rot_euler=(0.0, pitch, yaw), taper_top=0.88, local_uv=True)

        post_count = max(1, int(bays))
        for k in range(post_count + 1):
            if not add_end_newels and (k == 0 or k == post_count):
                continue
            t = k / post_count
            px, py, pz = p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t
            is_end = (k == 0 or k == post_count)
            pw = thickness * (1.35 if is_end else 0.95)
            ph = height + (0.24 if is_end else 0.04)
            self.add_box(px, py, pz + ph * 0.5, pw, pw, ph, rot_euler=(0.0, 0.0, yaw), local_uv=True)
            if is_end:
                self.add_box(px, py, pz + ph + 0.08, pw * 0.85, pw * 0.85, 0.16, rot_euler=(0.0, 0.0, yaw), taper_top=0.45, local_uv=True)

    # Backward-compatible aliases (not advertised in api-index.json)
    def _legacy_gable_thatch(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("add_eave_skirt", True)
        return self.add_gable_roof(*args, **kwargs)

    add_gable_thatch_roof = _legacy_gable_thatch
    add_shed_thatch_roof = add_shed_roof
    add_cupola_thatch_roof = add_cupola_roof

    def add_gable_triangle_wall(
        self,
        x_plane: float,
        y_center: float,
        half_span_y: float,
        z_base: float,
        z_peak: float,
        thickness_x: float = 0.22,
    ) -> None:
        """Thick gable pediment wall closing the roof triangle (`L-MESH-07`) with world-meter planar UVs."""
        hx = thickness_x * 0.5
        v0 = [
            self.bm.verts.new((x_plane - hx, y_center - half_span_y, z_base)),
            self.bm.verts.new((x_plane - hx, y_center + half_span_y, z_base)),
            self.bm.verts.new((x_plane - hx, y_center, z_peak)),
        ]
        v1 = [
            self.bm.verts.new((x_plane + hx, y_center - half_span_y, z_base)),
            self.bm.verts.new((x_plane + hx, y_center + half_span_y, z_base)),
            self.bm.verts.new((x_plane + hx, y_center, z_peak)),
        ]
        faces = [
            self._safe_face([v0[1], v0[0], v0[2]]),
            self._safe_face([v1[0], v1[1], v1[2]]),
            self._safe_face([v0[0], v1[0], v1[2], v0[2]]),
            self._safe_face([v1[1], v0[1], v0[2], v1[2]]),
            self._safe_face([v0[0], v0[1], v1[1], v1[0]]),
        ]
        for f in faces:
            if f is not None:
                self._assign_planar_uv(f)

    def finalize(self) -> Tuple[Any, Dict[str, Any]]:
        """Convert bmesh to Blender object, apply normals/shading, optional UVTile layer, and run `mesh_ops` audit."""
        import bmesh
        import bpy

        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces)

        if self.tile_col_row is not None:
            uv_lm = self.bm.loops.layers.uv.get("UVLightmap") or self.bm.loops.layers.uv.new("UVLightmap")
            uv_tile = self.bm.loops.layers.uv.get("UVTile") or self.bm.loops.layers.uv.new("UVTile")
            tc, tr = float(self.tile_col_row[0]), float(self.tile_col_row[1])
            for f in self.bm.faces:
                for loop in f.loops:
                    loop[uv_lm].uv = loop[self.uv_layer].uv
                    loop[uv_tile].uv = (tc, tr)

        mesh = bpy.data.meshes.new(self.name + "_Mesh")
        self.bm.to_mesh(mesh)
        self.bm.free()

        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(obj)
        if self.material is not None:
            obj.data.materials.append(self.material)

        if self.smooth_angle_deg > 0.0:
            mesh_ops.safe_shade_smooth(obj)

        topo = mesh_ops.finalize_topology_and_audit(obj)
        uv = mesh_ops.audit_uv_coverage(obj)
        topo["uvAudit"] = uv
        return obj, topo
