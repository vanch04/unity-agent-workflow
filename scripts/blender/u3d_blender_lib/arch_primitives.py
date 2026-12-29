"""
Shared Blender 5.2+ Reusable Architectural & Sculptural Primitives (`u3d_blender_lib.arch_primitives`).

Designed to keep per-asset Blender builder scripts compact (< 350 lines) and prevent recurring UV/geometry bugs:
  - `PartBuilder` with bmesh lifecycle, smooth/flat angle shading, and `mesh_ops` topology/UV audits.
  - True parametric slope-UV roofs (`add_gable_thatch_roof`, `add_shed_thatch_roof`, `add_cupola_thatch_roof`)
    so BOTH front and rear slopes map eave -> ridge uniformly without world-axis cancellation.
  - `add_bishop_tube` using Parallel-Transport Bishop frames (`L-MESH-11`) with trim-sheet `v_band` UVs.
  - `add_framed_panel` for cutout banners / portrait plaques with border rim UVs (`L-MESH-08`).
  - `make_textured_preview_material` so Blender studio renders immediately verify UV/texture alignment.
"""
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
                u, v = co.x, co.y
            elif ay >= ax:
                u, v = co.x, co.z
            else:
                u, v = co.y, co.z
            if rot_uv_90:
                u, v = v, u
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
                    if qi in (0, 1):
                        u, v = p.x, p.y
                    elif qi in (2, 3):
                        u, v = p.x, p.z
                    else:
                        u, v = p.y, p.z
                    if rot_uv_90:
                        u, v = v, u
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

        # Side rims mapped cleanly to border strip (`rim_uv_rect`)
        rim_quads = [
            (0, 4, 5, 1), (3, 2, 6, 7),
            (0, 3, 7, 4), (1, 5, 6, 2),
        ]
        for q in rim_quads:
            fr = self._safe_face([vs[i] for i in q])
            if fr is not None:
                self._set_quad_uv(fr, [(ru0, rv0), (ru1, rv0), (ru1, rv1), (ru0, rv1)])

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
                        vc0 = vb0 + c0 * (vb1 - vb0)
                        vc1 = vb0 + c1 * (vb1 - vb0)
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
                        vc0 = vb0 + c0 * (vb1 - vb0)
                        vc1 = vb0 + c1 * (vb1 - vb0)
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
                        vc0 = vb0 + c0 * (vb1 - vb0)
                        vc1 = vb0 + c1 * (vb1 - vb0)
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

    def add_gable_thatch_roof(
        self,
        cx: float,
        ridge_y: float,
        eave_z: float,
        ridge_z: float,
        half_len_x: float,
        half_span_y: float,
        thickness: float = 0.40,
        sag: float = 0.20,
        corner_flare_x: float = 0.22,
        corner_lift_z: float = 0.24,
        x_segs: int = 8,
        slope_segs: int = 3,
        u_scale: float = 0.28,
        v_scale: float = 0.30,
        v_eave: float = 0.03,
        v_max: Optional[float] = 0.98,
        add_eave_skirt: bool = True,
    ) -> None:
        """
        Build a symmetric curved-profile thatch gable roof (`L-MESH-02`, `L-MESH-03`) with TRUE parametric
        slope UVs (`u` along eave X, `v` from `v_eave` at eave UP to ridge) on BOTH front (-Y) and rear (+Y)
        slopes — zero rear-slope UV cancellation or smearing! Setting `v_max=0.98` (default) fits the full
        eave->ridge thatch texture cleanly into `[v_eave, 0.98]` so Clamp-mode textures never stretch near ridges.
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
                            self._set_quad_uv(ft, [(u1, v0), (u0, v0), (u0, v1), (u1, v1)])
                    if fb is not None:
                        self._set_quad_uv(fb, [(u0, 0.25), (u0, 0.55), (u1, 0.55), (u1, 0.25)])

                # Thick vertical shaggy eave fascia mapped cleanly to the bottom fringe band (`v ∈ [0.00, 0.14]`)
                if side_sign < 0:
                    fe = self._safe_face([bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0]])
                else:
                    fe = self._safe_face([bot_grid[ix + 1][0], bot_grid[ix][0], top_grid[ix][0], top_grid[ix + 1][0]])
                if fe is not None:
                    self._set_quad_uv(fe, [(u0, 0.01), (u1, 0.01), (u1, 0.13), (u0, 0.13)])

            # Gable end verges (X = min and X = max)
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
                        self._set_quad_uv(fg, [(0.05, v0), (0.18, v0), (0.18, v1), (0.05, v1)])

        build_half(-1.0)
        build_half(1.0)

        # Optional 2nd lower overhanging shaggy eave apron (offset cleanly below main eave soffit: zero coplanar Z-fight)
        if add_eave_skirt:
            for side_sign in (-1.0, 1.0):
                self.add_shed_thatch_roof(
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

    def add_shed_thatch_roof(
        self,
        cx: float,
        y_eave: float,
        y_top: float,
        z_eave: float,
        z_top: float,
        half_len_x: float,
        thickness: float = 0.30,
        corner_lift_z: float = 0.10,
        x_segs: int = 4,
        u_scale: float = 0.32,
        v_scale: float = 0.34,
        v_eave: float = 0.02,
        axis: str = "Y",
    ) -> None:
        """
        Single-slope thatch apron (portico roofs, dormer hoods, lower shaggy eave tier) with true parametric
        eave -> top slope UVs (`axis='Y'` slopes along Y; `axis='X'` slopes along X for side dormers).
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
                self._set_quad_uv(fb, [(u0, 0.25), (u0, 0.55), (u1, 0.55), (u1, 0.25)])
            if fe is not None:
                self._set_quad_uv(fe, [(u0, 0.01), (u1, 0.01), (u1, 0.14), (u0, 0.14)])
            if fr is not None:
                self._set_quad_uv(fr, [(u0, 0.45), (u1, 0.45), (u1, 0.65), (u0, 0.65)])

        # Side caps
        if not flip:
            fs0 = self._safe_face([b_top[0], b_eave[0], t_eave[0], t_top[0]])
            fs1 = self._safe_face([b_eave[-1], b_top[-1], t_top[-1], t_eave[-1]])
        else:
            fs0 = self._safe_face([b_eave[0], b_top[0], t_top[0], t_eave[0]])
            fs1 = self._safe_face([b_top[-1], b_eave[-1], t_eave[-1], t_top[-1]])
        for fs in (fs0, fs1):
            if fs is not None:
                self._set_quad_uv(fs, [(0.04, v_eave), (0.20, v_eave), (0.20, v1), (0.04, v1)])

    def add_cupola_thatch_roof(
        self,
        cx: float,
        cy: float,
        z_eave: float,
        z_apex: float,
        half_w: float,
        thickness: float = 0.26,
        corner_lift: float = 0.14,
        u_scale: float = 0.36,
        v_eave: float = 0.02,
    ) -> None:
        """4-sided concave pagoda/cupola thatch cap with true radial eave-to-apex slope UVs and closed soffit."""
        c_eave = [
            (cx - half_w, cy - half_w), (cx + half_w, cy - half_w),
            (cx + half_w, cy + half_w), (cx - half_w, cy + half_w),
        ]
        mid_hw = half_w * 0.50
        z_mid = z_eave + (z_apex - z_eave) * 0.46
        c_mid = [
            (cx - mid_hw, cy - mid_hw), (cx + mid_hw, cy - mid_hw),
            (cx + mid_hw, cy + mid_hw), (cx - mid_hw, cy + mid_hw),
        ]
        ve_top = [self.bm.verts.new((x, y, z_eave + corner_lift)) for (x, y) in c_eave]
        ve_bot = [self.bm.verts.new((x, y, z_eave + corner_lift - thickness)) for (x, y) in c_eave]
        vm_top = [self.bm.verts.new((x, y, z_mid)) for (x, y) in c_mid]
        v_apex = self.bm.verts.new((cx, cy, z_apex))

        eave_u = max(0.55, 2.0 * half_w * u_scale)
        mid_u0, mid_u1 = eave_u * 0.25, eave_u * 0.75
        for k in range(4):
            kn = (k + 1) % 4
            f1 = self._safe_face([ve_top[k], ve_top[kn], vm_top[kn], vm_top[k]])
            if f1 is not None:
                self._set_quad_uv(f1, [(0.0, v_eave), (eave_u, v_eave), (mid_u1, 0.52), (mid_u0, 0.52)])
            f2 = self._safe_face([vm_top[k], vm_top[kn], v_apex])
            if f2 is not None:
                self._set_quad_uv(f2, [(mid_u0, 0.52), (mid_u1, 0.52), (eave_u * 0.5, 0.96)])
            fe = self._safe_face([ve_bot[k], ve_bot[kn], ve_top[kn], ve_top[k]])
            if fe is not None:
                self._set_quad_uv(fe, [(0.0, 0.01), (eave_u, 0.01), (eave_u, 0.14), (0.0, 0.14)])

        fb = self._safe_face(list(reversed(ve_bot)))
        if fb is not None:
            self._set_quad_uv(fb, [(0.1, 0.25), (0.9, 0.25), (0.9, 0.65), (0.1, 0.65)])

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
