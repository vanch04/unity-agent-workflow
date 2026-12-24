#!/usr/bin/env python3
"""
Mathematical Ground-Plane Rectification & Camera Calibration (Zero AI Hallucination).

Converts an oblique scene reference (Orthographic/Isometric OR Perspective) directly into:
  1. Solved camera-calibration.json (exact Unity azimuth, elevation, orthoSize / Homography H)
  2. Mathematically rectified 90-deg Top-Down Ground-Plane Orthophoto (Y = 0) with Unity 1 m / 5 m metric grid
  3. Ground-Contact Anchor Verification (anchor-check.png + exact metric X, Z, Height JSON from Y=0 pixel picks)
  4. Optional placement-catalog.json wireframe overlay directly on top of the rectified ground truth

Core Spatial Rules Enforced:
  - Measure EVERY footprint strictly at GROUND CONTACT (Y = 0: plinth bases, wall seams, stair feet, tree trunks),
    NEVER at roof tops (which suffer H * cot(elevation) relief displacement!).
  - Lock Unity +X / +Z axes to the dominant architectural grid (0 / 90 deg Manhattan alignment).

Zero external pip dependencies (uses crop_ref.py and grid_topdown_plan.py pure-stdlib helpers).
"""
import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from crop_ref import encode_png_rgb, load_rgb_any
from grid_topdown_plan import blend_px, draw_line, draw_text, render_metric_grid


# ---------------------------------------------------------------------------
# Pure-Python 3x3 Projective Homography Solver (Gaussian Elimination w/ Pivot)
# ---------------------------------------------------------------------------
def _solve_linear(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise ValueError("Singular matrix while solving homography — check collinear ground corners.")
        m[col], m[piv] = m[piv], m[col]
        div = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= div
        for r in range(n):
            if r != col and abs(m[r][col]) > 1e-15:
                fac = m[r][col]
                for j in range(col, n + 1):
                    m[r][j] -= fac * m[col][j]
    return [m[i][n] for i in range(n)]


def solve_homography(src_pts: Sequence[Tuple[float, float]], dst_pts: Sequence[Tuple[float, float]]) -> List[List[float]]:
    """Solves 3x3 H mapping src (x, y, 1) -> dst (u, v, 1) from 4 point correspondences."""
    if len(src_pts) != 4 or len(dst_pts) != 4:
        raise ValueError("Projective homography requires exactly 4 coplanar ground points.")
    a: List[List[float]] = []
    b: List[float] = []
    for (x, y), (u, v) in zip(src_pts, dst_pts):
        a.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b.append(u)
        a.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b.append(v)
    h = _solve_linear(a, b)
    return [
        [h[0], h[1], h[2]],
        [h[3], h[4], h[5]],
        [h[6], h[7], 1.0],
    ]


def invert_3x3(m: List[List[float]]) -> List[List[float]]:
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-15:
        raise ValueError("Non-invertible 3x3 homography matrix.")
    inv_d = 1.0 / det
    return [
        [(e * i - f * h) * inv_d, (c * h - b * i) * inv_d, (b * f - c * e) * inv_d],
        [(f * g - d * i) * inv_d, (a * i - c * g) * inv_d, (c * d - a * f) * inv_d],
        [(d * h - e * g) * inv_d, (b * g - a * h) * inv_d, (a * e - b * d) * inv_d],
    ]


def apply_h(m: List[List[float]], x: float, y: float) -> Tuple[float, float]:
    w = m[2][0] * x + m[2][1] * y + m[2][2]
    if abs(w) < 1e-12:
        return (0.0, 0.0)
    u = (m[0][0] * x + m[0][1] * y + m[0][2]) / w
    v = (m[1][0] * x + m[1][1] * y + m[1][2]) / w
    return (u, v)


# ---------------------------------------------------------------------------
# Unified Ground-Plane Projector (Ortho Camera / Ortho 3-Pt / Perspective 4-Pt)
# ---------------------------------------------------------------------------
class GroundProjector:
    def __init__(self, calib: Dict, img_w: int, img_h: int):
        self.img_w = img_w
        self.img_h = img_h
        self.mode = calib.get("mode", "ortho_camera")
        self.meta: Dict = {"mode": self.mode, "imageSize": [img_w, img_h]}
        self.az_rad = 0.0
        self.el_rad = 0.5
        self.ppm = 30.0
        self.org_u = img_w * 0.5
        self.org_v = img_h * 0.5
        self.h_world_to_uv: Optional[List[List[float]]] = None
        self.h_uv_to_world: Optional[List[List[float]]] = None

        if self.mode == "ortho_camera" or (self.mode == "ortho_3pt" and "originPointUV" not in calib and "azimuthDeg" in calib):
            self.az_rad = math.radians(float(calib["azimuthDeg"]))
            self.el_rad = math.radians(float(calib["elevationDeg"]))
            self.ppm = float(calib["pixelsPerMeter"])
            self.org_u, self.org_v = float(calib["originUV"][0]), float(calib["originUV"][1])
            self._build_ortho_matrices()

        elif self.mode == "ortho_3pt":
            # Auto-solve exact ortho/isometric camera from 3 ground rectangle corners (O, +X, +Z)
            p0 = calib["originPointUV"]
            px = calib["xAxisPointUV"]
            pz = calib["zAxisPointUV"]
            x0, z0 = float(calib.get("originWorldXZ", [0.0, 0.0])[0]), float(calib.get("originWorldXZ", [0.0, 0.0])[1])
            span_x = float(calib["spanXMeters"])
            span_z = float(calib["spanZMeters"])
            du_x = (float(px[0]) - float(p0[0])) / span_x
            dv_x = (float(px[1]) - float(p0[1])) / span_x
            du_z = (float(pz[0]) - float(p0[0])) / span_z
            dv_z = (float(pz[1]) - float(p0[1])) / span_z

            self.ppm = math.hypot(du_x, du_z)
            self.az_rad = math.atan2(du_z, du_x)
            sin_el = (dv_x * math.sin(self.az_rad) - dv_z * math.cos(self.az_rad)) / max(1e-8, self.ppm)
            self.el_rad = math.asin(max(0.05, min(0.999, sin_el)))
            self.org_u = float(p0[0]) - x0 * du_x - z0 * du_z
            self.org_v = float(p0[1]) - x0 * dv_x - z0 * dv_z
            self._build_ortho_matrices()

            if "checkPoint4UV" in calib:
                cu, cv = float(calib["checkPoint4UV"][0]), float(calib["checkPoint4UV"][1])
                pu, pv = self.world_to_uv(x0 + span_x, z0 + span_z, 0.0)
                self.meta["reprojectionErrorPx"] = round(math.hypot(cu - pu, cv - pv), 3)

        elif self.mode == "perspective_4pt":
            world_quad = [(float(p[0]), float(p[1])) for p in calib["worldQuadXZ"]]
            image_quad = [(float(p[0]), float(p[1])) for p in calib["imageQuadUV"]]
            self.h_world_to_uv = solve_homography(world_quad, image_quad)
            self.h_uv_to_world = invert_3x3(self.h_world_to_uv)
            self.ppm = float(calib.get("verticalPixelsPerMeter", 34.5))
            self.el_rad = math.radians(float(calib.get("approxElevationDeg", 25.0)))
            self.meta["homographyWorldToUV"] = self.h_world_to_uv
            self.meta["homographyUVToWorld"] = self.h_uv_to_world
            self.meta["approxElevationDeg"] = round(math.degrees(self.el_rad), 3)
            self.meta["reliefCotangent"] = round(1.0 / max(1e-6, math.tan(self.el_rad)), 4)
        else:
            raise ValueError(f"Unsupported calibration mode: {self.mode}")

        fx, fz = self.uv_to_world(img_w * 0.5, img_h * 0.5, 0.0)
        self.meta["referenceFocusXZ"] = [round(fx, 4), round(fz, 4)]

    def _build_ortho_matrices(self) -> None:
        cs, sn = math.cos(self.az_rad), math.sin(self.az_rad)
        sel = math.sin(self.el_rad)
        cot_el = 1.0 / max(1e-6, math.tan(self.el_rad))
        # Unity LH (wx, wz, y=0) -> u = org_u + ppm*(cs*wx + sn*wz), v = org_v + ppm*sel*(sn*wx - cs*wz)
        self.h_world_to_uv = [
            [self.ppm * cs, self.ppm * sn, self.org_u],
            [self.ppm * sel * sn, -self.ppm * sel * cs, self.org_v],
            [0.0, 0.0, 1.0],
        ]
        self.h_uv_to_world = invert_3x3(self.h_world_to_uv)
        self.meta.update({
            "azimuthDeg": round(math.degrees(self.az_rad), 4),
            "elevationDeg": round(math.degrees(self.el_rad), 4),
            "pixelsPerMeter": round(self.ppm, 4),
            "originUV": [round(self.org_u, 3), round(self.org_v, 3)],
            "referenceOrthoSize": round(self.img_h / (2.0 * self.ppm), 6),
            "reliefCotangent": round(cot_el, 4),
            "reliefShiftXZPerMeter": [round(cot_el * sn, 5), round(-cot_el * cs, 5)],
            "homographyWorldToUV": self.h_world_to_uv,
            "homographyUVToWorld": self.h_uv_to_world,
        })

    def relief_shift_per_meter_xz(self) -> Tuple[float, float]:
        """Signed (dx/dy, dz/dy) shift added by uv_to_world(u, v, wy) per +1m of ground elevation."""
        shift = self.meta.get("reliefShiftXZPerMeter")
        if shift is not None:
            return (float(shift[0]), float(shift[1]))
        cot_el = 1.0 / max(1e-6, math.tan(self.el_rad))
        return (cot_el * math.sin(self.az_rad), -cot_el * math.cos(self.az_rad))

    def implied_delta_y_from_axis_split(self, axis_split_meters: float, split_axis: str = "x") -> Optional[float]:
        """Infers ground elevation deltaY that produces a naive Y=0 split (val_tier - val_base)."""
        sx, sz = self.relief_shift_per_meter_xz()
        s_axis = sx if split_axis.lower() == "x" else sz
        if abs(s_axis) < 1e-4:
            return None
        return round(-float(axis_split_meters) / s_axis, 3)

    def world_to_uv(self, wx: float, wz: float, wy: float = 0.0) -> Tuple[float, float]:
        u, v = apply_h(self.h_world_to_uv, wx, wz)
        if abs(wy) > 1e-6:
            v -= wy * math.cos(self.el_rad) * self.ppm
        return (u, v)

    def uv_to_world(self, u: float, v: float, wy: float = 0.0) -> Tuple[float, float]:
        v_adj = v + wy * math.cos(self.el_rad) * self.ppm if abs(wy) > 1e-6 else v
        return apply_h(self.h_uv_to_world, u, v_adj)

    def estimate_height_meters(self, base_uv: Tuple[float, float], top_uv: Tuple[float, float]) -> float:
        dv = float(base_uv[1]) - float(top_uv[1])
        denom = max(1e-6, math.cos(self.el_rad) * self.ppm)
        return round(dv / denom, 3)


def warp_ground_plane(
    proj: GroundProjector,
    rw: int,
    rh: int,
    rpx: bytes,
    out_size: int,
    world_width: float,
    center_xz: Tuple[float, float] = (0.0, 0.0),
) -> Tuple[bytes, float, float, float]:
    """Mathematically warps reference ground plane (Y=0) into square Unity Top-Down canvas."""
    out = bytearray(out_size * out_size * 3)
    cx, cz = center_xz
    mpp = world_width / float(out_size)
    m = proj.h_world_to_uv
    m00, m01, m02 = m[0]
    m10, m11, m12 = m[1]
    m20, m21, m22 = m[2]
    is_affine = abs(m20) < 1e-12 and abs(m21) < 1e-12

    for py in range(out_size):
        wz = cz + (0.5 - py / float(out_size)) * world_width
        row_off = py * out_size * 3
        u_z = m01 * wz + m02
        v_z = m11 * wz + m12
        w_z = m21 * wz + m22
        for px in range(out_size):
            wx = cx + (px / float(out_size) - 0.5) * world_width
            if is_affine:
                iu = int(m00 * wx + u_z + 0.5)
                iv = int(m10 * wx + v_z + 0.5)
            else:
                denom = m20 * wx + w_z
                if abs(denom) < 1e-12:
                    iu, iv = -1, -1
                else:
                    iu = int((m00 * wx + u_z) / denom + 0.5)
                    iv = int((m10 * wx + v_z) / denom + 0.5)
            oi = row_off + px * 3
            if 0 <= iu < rw and 0 <= iv < rh:
                ri = (iv * rw + iu) * 3
                out[oi] = rpx[ri]
                out[oi + 1] = rpx[ri + 1]
                out[oi + 2] = rpx[ri + 2]
            else:
                out[oi] = 28
                out[oi + 1] = 31
                out[oi + 2] = 36

    # Origin normalized position inside rectified image
    origin_u_norm = 0.5 - cx / world_width
    origin_v_norm = 0.5 + cz / world_width
    return bytes(out), origin_u_norm, origin_v_norm, mpp


def snap_manhattan_yaw(angle_deg: float, tol_deg: float = 8.0) -> Tuple[float, bool]:
    """Snaps architectural angles within tol_deg of 0/90/180/-90 to exact canonical Manhattan axes."""
    a = ((angle_deg + 180.0) % 360.0) - 180.0
    for target in (-180.0, -90.0, 0.0, 90.0, 180.0):
        if abs(a - target) <= tol_deg:
            return (0.0 if abs(target) == 0.0 else (180.0 if target == -180.0 else target)), True
    return round(a, 2), False


def _parse_elevation_tiers(proj: GroundProjector, anchors_data: Dict) -> Tuple[Dict[str, float], Dict[str, Dict]]:
    """Parses optional elevationTiers (groundY + step/cliff cross-checks) from ground-anchors.json."""
    raw_tiers = anchors_data.get("elevationTiers") or {}
    tier_y: Dict[str, float] = {}
    tier_summary: Dict[str, Dict] = {}
    items = raw_tiers.items() if isinstance(raw_tiers, dict) else [(t["id"], t) for t in raw_tiers if isinstance(t, dict) and "id" in t]
    for tid, spec in items:
        if isinstance(spec, (int, float)):
            gy = float(spec)
            tier_y[tid] = gy
            tier_summary[tid] = {"groundY": round(gy, 3)}
            continue
        rec: Dict = {}
        if "cliffBaseUV" in spec and "cliffTopUV" in spec:
            bu = (float(spec["cliffBaseUV"][0]), float(spec["cliffBaseUV"][1]))
            tu = (float(spec["cliffTopUV"][0]), float(spec["cliffTopUV"][1]))
            rec["measuredCliffHeightMeters"] = proj.estimate_height_meters(bu, tu)
        if "stepCount" in spec:
            rise = float(spec.get("stepRiseMeters", 0.17))
            rec["stepCount"] = int(spec["stepCount"])
            rec["stepEstimateMeters"] = round(int(spec["stepCount"]) * rise, 3)
        if "axisSplitMeters" in spec:
            implied = proj.implied_delta_y_from_axis_split(float(spec["axisSplitMeters"]), spec.get("splitAxis", "x"))
            if implied is not None:
                rec["impliedAxisDeltaY"] = implied
        gy = float(spec.get("groundY", spec.get("yOffset", 0.0)))
        rec["groundY"] = round(gy, 3)
        if "evidence" in spec:
            rec["evidence"] = spec["evidence"]
        tier_y[tid] = gy
        tier_summary[tid] = rec
    return tier_y, tier_summary


def process_anchors(
    proj: GroundProjector,
    rw: int,
    rh: int,
    rpx: bytes,
    anchors_data: Dict,
    out_check_png: Optional[Path] = None,
) -> Dict:
    """Projects ground-contact pixel picks (per-tier groundY or Y=0) to TRUE 3D Unity metric (X, Z, H) and renders anchor-check.png."""
    buf = bytearray(rpx) if out_check_png is not None else None
    results: List[Dict] = []
    tier_y, tier_summary = _parse_elevation_tiers(proj, anchors_data)

    def resolve_ground_y(item: Dict) -> Tuple[float, Optional[str]]:
        tid = item.get("tierId")
        for key in ("groundY", "yOffset", "tierY"):
            if key in item and item[key] is not None:
                return float(item[key]), tid
        if tid is not None:
            if tid not in tier_y:
                raise ValueError(f"Anchor '{item.get('id', '?')}' references unknown tierId '{tid}'.")
            return tier_y[tid], tid
        return 0.0, None

    def draw_dot(u: float, v: float, col: Tuple[int, int, int], rad: int = 5) -> None:
        if buf is None:
            return
        iu, iv = int(round(u)), int(round(v))
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if dx * dx + dy * dy <= rad * rad:
                    blend_px(buf, rw, rh, iu + dx, iv + dy, col, 0.95)
        draw_line(buf, rw, rh, iu - rad - 3, iv, iu + rad + 3, iv, (255, 255, 255), 0.9, 1)
        draw_line(buf, rw, rh, iu, iv - rad - 3, iu, iv + rad + 3, (255, 255, 255), 0.9, 1)

    for item in anchors_data.get("anchors", []):
        aid = item.get("id", "A")
        kind = item.get("kind", "point")
        wy, tid = resolve_ground_y(item)
        rec: Dict = {"id": aid, "kind": kind, "groundY": round(wy, 3)}
        if tid is not None:
            rec["tierId"] = tid
        label = f"{aid[:12]} Y={wy:+.1f}" if abs(wy) > 1e-4 else aid[:14]
        dot_col = (60, 225, 255) if abs(wy) > 1e-4 else (255, 65, 65)

        if kind == "point":
            u, v = float(item["uv"][0]), float(item["uv"][1])
            wx, wz = proj.uv_to_world(u, v, wy)
            rec["uv"] = [u, v]
            rec["worldXZ"] = [round(wx, 3), round(wz, 3)]
            if abs(wy) > 1e-4:
                x0, z0 = proj.uv_to_world(u, v, 0.0)
                rec["projectedY0XZ"] = [round(x0, 3), round(z0, 3)]
            draw_dot(u, v, dot_col)
            if buf is not None:
                draw_text(buf, rw, rh, int(u) + 8, int(v) - 8, label, (140, 245, 255) if abs(wy) > 1e-4 else (255, 235, 90), scale=2)

        elif kind in ("segment", "wall", "facade"):
            p0 = (float(item["uvA"][0]), float(item["uvA"][1]))
            p1 = (float(item["uvB"][0]), float(item["uvB"][1]))
            ax, az = proj.uv_to_world(p0[0], p0[1], wy)
            bx, bz = proj.uv_to_world(p1[0], p1[1], wy)
            length = math.hypot(bx - ax, bz - az)
            raw_yaw = math.degrees(math.atan2(-(bz - az), bx - ax))
            snapped_yaw, is_ortho = snap_manhattan_yaw(raw_yaw)
            rec.update({
                "worldA": [round(ax, 3), round(az, 3)],
                "worldB": [round(bx, 3), round(bz, 3)],
                "midXZ": [round((ax + bx) * 0.5, 3), round((az + bz) * 0.5, 3)],
                "lengthMeters": round(length, 3),
                "rawYawDeg": round(raw_yaw, 2),
                "snappedYawDeg": snapped_yaw,
                "manhattanSnapped": is_ortho,
            })
            if abs(wy) > 1e-4:
                ax0, az0 = proj.uv_to_world(p0[0], p0[1], 0.0)
                bx0, bz0 = proj.uv_to_world(p1[0], p1[1], 0.0)
                rec["projectedY0MidXZ"] = [round((ax0 + bx0) * 0.5, 3), round((az0 + bz0) * 0.5, 3)]
            if buf is not None:
                col = (55, 255, 210) if kind == "facade" else (210, 120, 255)
                draw_line(buf, rw, rh, p0[0], p0[1], p1[0], p1[1], col, 0.95, 3)
                draw_dot(p0[0], p0[1], dot_col, 4)
                draw_dot(p1[0], p1[1], dot_col, 4)
                draw_text(buf, rw, rh, int((p0[0] + p1[0]) * 0.5) - 24, int((p0[1] + p1[1]) * 0.5) + 6, label, col, scale=2)

        elif kind == "quad":
            pts_uv = [(float(p[0]), float(p[1])) for p in item["uvCorners"]]
            pts_w = [proj.uv_to_world(u, v, wy) for u, v in pts_uv]
            xs = [p[0] for p in pts_w]
            zs = [p[1] for p in pts_w]
            rec.update({
                "worldCorners": [[round(x, 3), round(z, 3)] for x, z in pts_w],
                "boundsXZ": {
                    "xMin": round(min(xs), 3), "xMax": round(max(xs), 3),
                    "zMin": round(min(zs), 3), "zMax": round(max(zs), 3),
                    "width": round(max(xs) - min(xs), 3), "depth": round(max(zs) - min(zs), 3),
                },
            })
            if buf is not None:
                for i in range(len(pts_uv)):
                    a, b = pts_uv[i], pts_uv[(i + 1) % len(pts_uv)]
                    draw_line(buf, rw, rh, a[0], a[1], b[0], b[1], (255, 225, 60), 0.95, 3)
                    draw_dot(a[0], a[1], dot_col, 5)
                cx = int(sum(p[0] for p in pts_uv) / len(pts_uv))
                cy = int(sum(p[1] for p in pts_uv) / len(pts_uv))
                draw_text(buf, rw, rh, cx - 30, cy - 8, label, (140, 245, 255) if abs(wy) > 1e-4 else (255, 235, 90), scale=2)

        # Optional vertical height check: baseUV (on tier groundY) -> topUV (directly vertically above base)
        if "heightBaseUV" in item and "heightTopUV" in item:
            bu = (float(item["heightBaseUV"][0]), float(item["heightBaseUV"][1]))
            tu = (float(item["heightTopUV"][0]), float(item["heightTopUV"][1]))
            hm = proj.estimate_height_meters(bu, tu)
            rec["heightMeters"] = hm
            if buf is not None:
                draw_line(buf, rw, rh, bu[0], bu[1], tu[0], tu[1], (80, 255, 120), 0.95, 3)
                draw_dot(tu[0], tu[1], (80, 255, 120), 4)
                draw_text(buf, rw, rh, int(tu[0]) + 6, int(tu[1]) - 6, f"H={hm:.1f}M", (120, 255, 150), scale=2)

        results.append(rec)

    if buf is not None and out_check_png is not None:
        encode_png_rgb(out_check_png, rw, rh, bytes(buf))

    out: Dict = {"coordinateSpace": "world3d", "calibration": proj.meta, "anchors": results}
    if tier_summary:
        out["elevationTiers"] = tier_summary
    return out


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-rectify-test-") as tmp:
        td = Path(tmp)
        src = td / "ref.png"
        w, h = 400, 300
        encode_png_rgb(src, w, h, bytes([120, 115, 100] * (w * h)))

        # 1. Test ortho_camera <-> ortho_3pt exact recovery
        true_calib = {"mode": "ortho_camera", "azimuthDeg": 46.0, "elevationDeg": 28.35, "pixelsPerMeter": 12.0, "originUV": [200.0, 150.0]}
        p_true = GroundProjector(true_calib, w, h)
        u0 = p_true.world_to_uv(-10.0, -8.0, 0.0)
        ux = p_true.world_to_uv(10.0, -8.0, 0.0)
        uz = p_true.world_to_uv(-10.0, 8.0, 0.0)
        u4 = p_true.world_to_uv(10.0, 8.0, 0.0)

        solved = GroundProjector({
            "mode": "ortho_3pt",
            "originPointUV": list(u0), "xAxisPointUV": list(ux), "zAxisPointUV": list(uz),
            "checkPoint4UV": list(u4), "originWorldXZ": [-10.0, -8.0], "spanXMeters": 20.0, "spanZMeters": 16.0,
        }, w, h)
        assert abs(solved.meta["azimuthDeg"] - 46.0) < 1e-3, solved.meta
        assert abs(solved.meta["elevationDeg"] - 28.35) < 1e-3, solved.meta
        assert abs(solved.meta["pixelsPerMeter"] - 12.0) < 1e-3, solved.meta
        assert solved.meta["reprojectionErrorPx"] < 1e-3, solved.meta

        # Height round-trip test
        base_uv = solved.world_to_uv(2.0, -5.0, 0.0)
        top_uv = solved.world_to_uv(2.0, -5.0, 6.4)
        assert abs(solved.estimate_height_meters(base_uv, top_uv) - 6.4) < 1e-2

        # 2. Test perspective_4pt projective homography round-trip
        wq = [(-10.0, -10.0), (10.0, -10.0), (10.0, 10.0), (-10.0, 10.0)]
        iq = [(80.0, 260.0), (320.0, 250.0), (260.0, 110.0), (130.0, 115.0)]
        p_persp = GroundProjector({"mode": "perspective_4pt", "worldQuadXZ": wq, "imageQuadUV": iq}, w, h)
        for (wx, wz), (iu, iv) in zip(wq, iq):
            pu, pv = p_persp.world_to_uv(wx, wz, 0.0)
            assert math.hypot(pu - iu, pv - iv) < 1e-4
            rx, rz = p_persp.uv_to_world(iu, iv, 0.0)
            assert math.hypot(rx - wx, rz - wz) < 1e-4

        # 3. Test rectification + grid + anchor check PNG export
        rw, rh, rpx = load_rgb_any(src)
        rect_rgb, oun, ovn, mpp = warp_ground_plane(solved, rw, rh, rpx, 240, 40.0)
        grgb = render_metric_grid(240, 240, rect_rgb, oun, ovn, mpp)
        out_r = td / "rect.png"
        encode_png_rgb(out_r, 240, 240, grgb)
        assert out_r.stat().st_size > 500

        check_png = td / "check.png"
        rep = process_anchors(solved, rw, rh, rpx, {
            "anchors": [{"id": "GATE", "kind": "facade", "uvA": list(u0), "uvB": list(ux), "heightBaseUV": list(base_uv), "heightTopUV": list(top_uv)}]
        }, check_png)
        assert abs(rep["anchors"][0]["lengthMeters"] - 20.0) < 0.02
        assert rep["anchors"][0]["snappedYawDeg"] == 0.0
        assert check_png.stat().st_size > 500

        # 4. Multi-tier elevation parallax de-projection round-trip (e.g. Lower terrace at dY = -3.4m)
        p_iso = GroundProjector({"mode": "ortho_camera", "azimuthDeg": 45.0, "elevationDeg": 30.6508, "pixelsPerMeter": 4.1451, "originUV": [200.0, 150.0]}, w, h)
        gate_uv = p_iso.world_to_uv(8.7, -52.75, -3.4)
        naive_x, _ = p_iso.uv_to_world(gate_uv[0], gate_uv[1], 0.0)
        split_m = naive_x - 8.7
        assert abs(split_m - 4.057) < 0.02, f"Expected ~4.057m parallax shift, got {split_m}"
        assert abs(p_iso.implied_delta_y_from_axis_split(split_m, "x") - (-3.4)) < 0.02
        mt_rep = process_anchors(p_iso, rw, rh, rpx, {
            "elevationTiers": {
                "MainCourtyard": {"groundY": 0.0, "evidence": "datum"},
                "LowerSect": {"groundY": -3.4, "stepCount": 20, "axisSplitMeters": round(split_m, 3), "splitAxis": "x"},
            },
            "anchors": [{"id": "SectGate", "kind": "point", "tierId": "LowerSect", "uv": list(gate_uv)}],
        })
        assert abs(mt_rep["anchors"][0]["worldXZ"][0] - 8.7) < 0.01, mt_rep["anchors"][0]
        assert abs(mt_rep["anchors"][0]["worldXZ"][1] - (-52.75)) < 0.01, mt_rep["anchors"][0]
        assert abs(mt_rep["elevationTiers"]["LowerSect"]["impliedAxisDeltaY"] - (-3.4)) < 0.02

    print("PASS rectify_ground_plane self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="Oblique source reference PNG or JPG")
    parser.add_argument("--calib", type=Path, help="Camera/homography calibration JSON")
    parser.add_argument("--out-rectified", type=Path, default=None, help="Output mathematically rectified ground-plane PNG")
    parser.add_argument("--save-calib", type=Path, default=None, help="Save solved camera-calibration.json")
    parser.add_argument("--world-width", type=float, default=60.0, help="Rectified ground canvas span in metres (default 60)")
    parser.add_argument("--size", type=int, default=800, help="Rectified output resolution in px (default 800)")
    parser.add_argument("--center", type=str, default="0,0", help="Rectified world center X,Z in metres (default 0,0)")
    parser.add_argument("--catalog", type=Path, default=None, help="Optional placement-catalog.json to overlay on rectified ground")
    parser.add_argument("--anchors", type=Path, default=None, help="Optional ground-anchors.json (Y=0 pixel picks on ref)")
    parser.add_argument("--out-anchor-check", type=Path, default=None, help="Output annotated reference PNG verifying Y=0 picks")
    parser.add_argument("--out-anchors-metric", type=Path, default=None, help="Output projected Unity metric anchors JSON")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.input or not args.calib:
        parser.error("Provide input reference image and --calib JSON (or --self-test).")

    rw, rh, rpx = load_rgb_any(args.input)
    calib = json.loads(args.calib.read_text(encoding="utf-8"))
    proj = GroundProjector(calib, rw, rh)
    summary: Dict = {"calibration": proj.meta}

    if args.save_calib is not None:
        args.save_calib.parent.mkdir(parents=True, exist_ok=True)
        args.save_calib.write_text(json.dumps(proj.meta, indent=2), encoding="utf-8")
        summary["savedCalibration"] = str(args.save_calib)

    if args.out_rectified is not None:
        cx, cz = [float(v.strip()) for v in args.center.split(",")]
        rect_rgb, oun, ovn, mpp = warp_ground_plane(proj, rw, rh, rpx, args.size, args.world_width, (cx, cz))
        grgb = render_metric_grid(args.size, args.size, rect_rgb, oun, ovn, mpp, catalog_path=args.catalog)
        args.out_rectified.parent.mkdir(parents=True, exist_ok=True)
        encode_png_rgb(args.out_rectified, args.size, args.size, grgb)
        summary["rectifiedGround"] = str(args.out_rectified)

    if args.anchors is not None:
        anchors_data = json.loads(args.anchors.read_text(encoding="utf-8"))
        if args.out_anchor_check is not None:
            args.out_anchor_check.parent.mkdir(parents=True, exist_ok=True)
        rep = process_anchors(proj, rw, rh, rpx, anchors_data, args.out_anchor_check)
        if args.out_anchors_metric is not None:
            args.out_anchors_metric.parent.mkdir(parents=True, exist_ok=True)
            args.out_anchors_metric.write_text(json.dumps(rep, indent=2), encoding="utf-8")
            summary["anchorsMetric"] = str(args.out_anchors_metric)
        summary["anchorCount"] = len(rep["anchors"])

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
