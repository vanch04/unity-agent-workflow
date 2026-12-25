#!/usr/bin/env python3
"""
Calibrate a 90-degree Orthographic Top-Down Master Plan into Unity Left-Handed World Space (1 unit = 1 m).

Draws:
  - 1 m minor grid lines and 5 m major grid lines labeled with Unity X (East +X) and Z (North +Z) metres
  - World origin (0, 0) crosshair & cardinal compass (+X East, +Z North)
  - Optional --catalog placement-catalog.json overlay: draws every building/plaza/wall rotated footprint
    (oriented bounding box + front-facing arrow + label) directly over the 90-degree Top-Down plan
    so layout alignment is verified visually BEFORE touching Unity!

Coordinate mapping (Unity Left-Handed, 90-deg top-down where Up = +Z North, Right = +X East):
  X_unity = (u_px - origin_u_px) * meters_per_pixel
  Z_unity = (origin_v_px - v_px) * meters_per_pixel

Zero external pip dependencies required (uses crop_ref.py pure-stdlib PNG + Windows .NET JPG decode).
"""
import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Tuple

from crop_ref import encode_png_rgb, load_rgb_any

# Compact 3x5 bitmap font for crisp metric labels (-0..9, A-Z)
FONT_3X5 = {
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"],
    "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"],
    "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "111"],
    "-": ["000", "000", "111", "000", "000"],
    "+": ["000", "010", "111", "010", "000"],
    "X": ["101", "101", "010", "101", "101"],
    "Z": ["111", "001", "010", "100", "111"],
    "N": ["101", "111", "111", "111", "101"],
    "E": ["111", "100", "110", "100", "111"],
    "M": ["101", "111", "101", "101", "101"],
    "P": ["111", "101", "111", "100", "100"],
    "H": ["101", "101", "111", "101", "101"],
    "T": ["111", "010", "010", "010", "010"],
    "W": ["101", "101", "101", "111", "101"],
    "S": ["111", "100", "111", "001", "111"],
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["111", "100", "100", "100", "111"],
    "D": ["110", "101", "101", "101", "110"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["111", "100", "101", "101", "111"],
    "I": ["111", "010", "010", "010", "111"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "O": ["111", "101", "101", "101", "111"],
    "R": ["110", "101", "110", "101", "101"],
    "U": ["101", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"],
    "Y": ["101", "101", "010", "010", "010"],
    " ": ["000", "000", "000", "000", "000"],
}


def blend_px(buf: bytearray, w: int, h: int, x: int, y: int, col: Tuple[int, int, int], alpha: float) -> None:
    if 0 <= x < w and 0 <= y < h:
        k = (y * w + x) * 3
        inv = 1.0 - alpha
        buf[k] = int(buf[k] * inv + col[0] * alpha)
        buf[k + 1] = int(buf[k + 1] * inv + col[1] * alpha)
        buf[k + 2] = int(buf[k + 2] * inv + col[2] * alpha)


def draw_line(buf: bytearray, w: int, h: int, x0: float, y0: float, x1: float, y1: float, col: Tuple[int, int, int], alpha: float = 0.9, thickness: int = 1) -> None:
    steps = max(1, int(math.hypot(x1 - x0, y1 - y0)))
    r = thickness // 2
    for i in range(steps + 1):
        t = i / float(steps)
        px = int(round(x0 + (x1 - x0) * t))
        py = int(round(y0 + (y1 - y0) * t))
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                blend_px(buf, w, h, px + dx, py + dy, col, alpha)


def draw_text(buf: bytearray, w: int, h: int, x: int, y: int, text: str, col: Tuple[int, int, int], scale: int = 2) -> None:
    text = text.upper()
    # Dark pill backdrop for crisp legibility over bright roofs/ground
    tw = len(text) * 4 * scale + 4
    th = 5 * scale + 4
    for py in range(y - 2, y + th - 2):
        for px in range(x - 2, x + tw - 2):
            blend_px(buf, w, h, px, py, (12, 14, 18), 0.72)
    cx = x
    for ch in text:
        glyph = FONT_3X5.get(ch, FONT_3X5[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            blend_px(buf, w, h, cx + gx * scale + sx, y + gy * scale + sy, col, 1.0)
        cx += 4 * scale


def world_to_px(wx: float, wz: float, origin_u: float, origin_v: float, m_per_px: float) -> Tuple[float, float]:
    return origin_u + wx / m_per_px, origin_v - wz / m_per_px


def render_metric_grid(
    w: int,
    h: int,
    rgb: bytes,
    origin_u_norm: float,
    origin_v_norm: float,
    m_per_px: float,
    minor_step: float = 1.0,
    major_step: float = 5.0,
    catalog_path: Path = None,
) -> bytes:
    buf = bytearray(rgb)
    ou = origin_u_norm * w
    ov = origin_v_norm * h

    min_x = -ou * m_per_px
    max_x = (w - ou) * m_per_px
    min_z = -(h - ov) * m_per_px
    max_z = ov * m_per_px

    # 1 m minor grid lines
    if minor_step > 0 and (minor_step / m_per_px) >= 6.0:
        x_start = math.floor(min_x / minor_step) * minor_step
        xv = x_start
        while xv <= max_x:
            px, _ = world_to_px(xv, 0.0, ou, ov, m_per_px)
            ix = int(round(px))
            for y in range(h):
                blend_px(buf, w, h, ix, y, (255, 255, 255), 0.16)
            xv += minor_step
        z_start = math.floor(min_z / minor_step) * minor_step
        zv = z_start
        while zv <= max_z:
            _, py = world_to_px(0.0, zv, ou, ov, m_per_px)
            iy = int(round(py))
            for x in range(w):
                blend_px(buf, w, h, x, iy, (255, 255, 255), 0.16)
            zv += minor_step

    # 5 m major grid lines + metric coordinate labels
    x_start = math.floor(min_x / major_step) * major_step
    xv = x_start
    while xv <= max_x:
        px, _ = world_to_px(xv, 0.0, ou, ov, m_per_px)
        ix = int(round(px))
        is_axis = abs(xv) < 1e-4
        col = (255, 80, 80) if is_axis else (80, 235, 255)
        alpha = 0.80 if is_axis else 0.45
        for y in range(h):
            blend_px(buf, w, h, ix, y, col, alpha)
            if is_axis:
                blend_px(buf, w, h, ix + 1, y, col, alpha)
        if 8 <= ix <= w - 42:
            draw_text(buf, w, h, ix + 4, 8, f"{int(round(xv))}", col, scale=2)
        xv += major_step

    z_start = math.floor(min_z / major_step) * major_step
    zv = z_start
    while zv <= max_z:
        _, py = world_to_px(0.0, zv, ou, ov, m_per_px)
        iy = int(round(py))
        is_axis = abs(zv) < 1e-4
        col = (90, 255, 110) if is_axis else (80, 235, 255)
        alpha = 0.80 if is_axis else 0.45
        for x in range(w):
            blend_px(buf, w, h, x, iy, col, alpha)
            if is_axis:
                blend_px(buf, w, h, x, iy + 1, col, alpha)
        if 18 <= iy <= h - 18:
            draw_text(buf, w, h, 8, iy - 6, f"{int(round(zv))}", col, scale=2)
        zv += major_step

    # Cardinal compass tag
    draw_text(buf, w, h, w - 135, 8, "+X E  +Z N", (255, 235, 90), scale=2)

    # Optional placement-catalog.json wireframe footprint verification overlay!
    if catalog_path is not None and catalog_path.is_file():
        cat = json.loads(catalog_path.read_text(encoding="utf-8"))
        # Draw roads/plazas/buildings/walls/trees clearly color-coded
        for pl in cat.get("plazas", []):
            if "xMin" in pl:
                x0, x1, z0, z1 = pl["xMin"], pl["xMax"], pl["zMin"], pl["zMax"]
            else:
                hw, hd = pl["width"] * 0.5, pl["depth"] * 0.5
                x0, x1, z0, z1 = pl["x"] - hw, pl["x"] + hw, pl["z"] - hd, pl["z"] + hd
            corners = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
            ppts = [world_to_px(cx, cz, ou, ov, m_per_px) for cx, cz in corners]
            for i in range(4):
                draw_line(buf, w, h, ppts[i][0], ppts[i][1], ppts[(i + 1) % 4][0], ppts[(i + 1) % 4][1], (255, 220, 40), 0.95, 2)

        for rd in cat.get("roads", []):
            pts = rd.get("points")
            if isinstance(pts, list) and len(pts) >= 2:
                for k in range(len(pts) - 1):
                    p0 = world_to_px(pts[k][0], pts[k][1], ou, ov, m_per_px)
                    p1 = world_to_px(pts[k + 1][0], pts[k + 1][1], ou, ov, m_per_px)
                    draw_line(buf, w, h, p0[0], p0[1], p1[0], p1[1], (255, 165, 50), 0.90, 3)
            elif all(k in rd for k in ("ax", "az", "bx", "bz")):
                p0 = world_to_px(rd["ax"], rd["az"], ou, ov, m_per_px)
                p1 = world_to_px(rd["bx"], rd["bz"], ou, ov, m_per_px)
                draw_line(buf, w, h, p0[0], p0[1], p1[0], p1[1], (255, 165, 50), 0.90, 3)

        for wl in cat.get("walls", []):
            p0 = world_to_px(wl["ax"], wl["az"], ou, ov, m_per_px)
            p1 = world_to_px(wl["bx"], wl["bz"], ou, ov, m_per_px)
            draw_line(buf, w, h, p0[0], p0[1], p1[0], p1[1], (190, 120, 255), 0.95, 3)

        for b in cat.get("buildings", []):
            bx, bz = b["x"], b["z"]
            bw, bd = b["width"], b["depth"]
            yaw = math.radians(b.get("yawDeg", 0.0))
            # Unity LH Quaternion.Euler(0, yaw, 0): local (lx, lz) -> (lx*cos + lz*sin, -lx*sin + lz*cos)
            cs, sn = math.cos(yaw), math.sin(yaw)
            hx, hz = bw * 0.5, bd * 0.5
            local_c = [(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)]
            wpts = [world_to_px(bx + lx * cs + lz * sn, bz - lx * sn + lz * cs, ou, ov, m_per_px) for lx, lz in local_c]
            for i in range(4):
                draw_line(buf, w, h, wpts[i][0], wpts[i][1], wpts[(i + 1) % 4][0], wpts[(i + 1) % 4][1], (255, 65, 145), 0.95, 3)
            # Front arrow along local -Z (courtyard facade convention) or +Z if specified
            fdir = b.get("frontSignZ", -1.0)
            cpx = world_to_px(bx, bz, ou, ov, m_per_px)
            fpx = world_to_px(bx + (fdir * hz * 1.15) * sn, bz + (fdir * hz * 1.15) * cs, ou, ov, m_per_px)
            draw_line(buf, w, h, cpx[0], cpx[1], fpx[0], fpx[1], (50, 255, 180), 0.95, 2)
            draw_text(buf, w, h, int(cpx[0]) - 24, int(cpx[1]) - 6, b.get("id", "BLD")[:10], (255, 255, 255), scale=1)

        for tr in cat.get("trees", []):
            cpx = world_to_px(tr["x"], tr["z"], ou, ov, m_per_px)
            rad = max(3, int(round((tr.get("scale", 1.0) * 1.8) / m_per_px)))
            for seg in range(16):
                a0 = seg * math.tau / 16
                a1 = (seg + 1) * math.tau / 16
                draw_line(buf, w, h, cpx[0] + math.cos(a0) * rad, cpx[1] + math.sin(a0) * rad,
                          cpx[0] + math.cos(a1) * rad, cpx[1] + math.sin(a1) * rad, (95, 245, 95), 0.85, 2)

    return bytes(buf)


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-grid-test-") as tmp:
        td = Path(tmp)
        src = td / "topdown.png"
        cat = td / "placement.json"
        out = td / "gridded.png"
        w, h = 200, 200
        encode_png_rgb(src, w, h, bytes([110, 120, 95] * (w * h)))
        cat.write_text(json.dumps({
            "plazas": [{"xMin": -10, "xMax": 10, "zMin": -8, "zMax": 8}],
            "buildings": [{"id": "GATE", "x": 0, "z": -10, "width": 10, "depth": 3.6, "yawDeg": 0}],
            "trees": [{"x": -12, "z": 6, "scale": 1.2}]
        }), encoding="utf-8")
        lw, lh, lrgb = load_rgb_any(src)
        grgb = render_metric_grid(lw, lh, lrgb, 0.5, 0.5, 0.25, catalog_path=cat)
        encode_png_rgb(out, lw, lh, grgb)
        vw, vh, vrgb = load_rgb_any(out)
        assert (vw, vh) == (w, h) and vrgb != lrgb, "Grid overlay produced no pixel changes"
    print("PASS grid_topdown_plan self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="90-deg Top-Down Master Plan PNG or JPG")
    parser.add_argument("--out", type=Path, help="Output gridded PNG path")
    parser.add_argument("--origin", type=str, default="0.5,0.5", help="Normalized (u,v) of Unity world origin (0,0)")
    parser.add_argument("--meters-per-pixel", type=float, default=0.0, help="Direct calibration scale (m/px)")
    parser.add_argument("--world-width", type=float, default=0.0, help="Alternative calibration: total horizontal image width in metres")
    parser.add_argument("--catalog", type=Path, default=None, help="Optional placement-catalog.json to overlay footprints")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.input or not args.out:
        parser.error("Provide input and --out (or --self-test).")

    w, h, rgb = load_rgb_any(args.input)
    ou, ov = [float(v.strip()) for v in args.origin.split(",")]
    if args.meters_per_pixel > 0:
        mpp = args.meters_per_pixel
    elif args.world_width > 0:
        mpp = args.world_width / float(w)
    else:
        parser.error("Specify either --meters-per-pixel or --world-width.")

    grgb = render_metric_grid(w, h, rgb, ou, ov, mpp, catalog_path=args.catalog)
    encode_png_rgb(args.out, w, h, grgb)
    print(json.dumps({
        "input": str(args.input), "out": str(args.out),
        "width": w, "height": h,
        "originNorm": [ou, ov],
        "metersPerPixel": round(mpp, 5),
        "worldExtentMeters": [round(w * mpp, 2), round(h * mpp, 2)],
        "catalogOverlay": str(args.catalog) if args.catalog else None
    }, indent=2))


if __name__ == "__main__":
    main()
