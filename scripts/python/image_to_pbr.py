#!/usr/bin/env python3
"""
Image-to-PBR Relief & 2.5D Silhouette Contour Extractor for Unity 6 URP Mobile.

Converts crisp AI-generated orthographic artwork / trim sheets / ornament cutouts (PNG or JPG) into:
  1. <stem>_D.png  : Delighted sRGB Albedo (removes low-frequency illumination drift while preserving carved motifs)
  2. <stem>_N.png  : Multi-Scale Tangent-Space Normal Map (OpenGL +Y up for Unity URP Lit)
  3. <stem>_M.png  : URP MaskMap (R=Metallic 0, G=Cavity AO, B=0, A=Smoothness)
  4. Optional --tile-preview <path> : 2x2 tiled seamless check PNG
  5. Optional --contour-out <json>  : Simplified 2.5D polygon contour + planar UVs traced directly from the ref silhouette!

Works with ZERO external pip dependencies (pure stdlib PNG + Windows .NET fallback for JPG inputs).
"""
import argparse
import json
import math
import struct
import tempfile
import zlib
from pathlib import Path
from typing import List, Tuple

from crop_ref import crop_rgb, encode_png_rgb, load_rgb_any


def encode_png_rgba(path: Path, w: int, h: int, rgba: bytes) -> None:
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    stride = w * 4
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def resize_rgb_bilinear(w: int, h: int, rgb: bytes, nw: int, nh: int) -> bytes:
    if (w, h) == (nw, nh):
        return rgb
    out = bytearray(nw * nh * 3)
    sx = w / float(nw)
    sy = h / float(nh)
    for y in range(nh):
        fy = (y + 0.5) * sy - 0.5
        y0 = max(0, min(h - 1, int(math.floor(fy))))
        y1 = min(h - 1, y0 + 1)
        wy = max(0.0, min(1.0, fy - y0))
        row0 = y0 * w * 3
        row1 = y1 * w * 3
        for x in range(nw):
            fx = (x + 0.5) * sx - 0.5
            x0 = max(0, min(w - 1, int(math.floor(fx))))
            x1 = min(w - 1, x0 + 1)
            wx = max(0.0, min(1.0, fx - x0))
            i00 = row0 + x0 * 3
            i10 = row0 + x1 * 3
            i01 = row1 + x0 * 3
            i11 = row1 + x1 * 3
            o = (y * nw + x) * 3
            for c in range(3):
                top = rgb[i00 + c] * (1.0 - wx) + rgb[i10 + c] * wx
                bot = rgb[i01 + c] * (1.0 - wx) + rgb[i11 + c] * wx
                out[o + c] = max(0, min(255, int(round(top * (1.0 - wy) + bot * wy))))
    return bytes(out)


def box_blur_1d(vals: List[float], w: int, h: int, radius: int, wrap_x: bool, wrap_y: bool) -> List[float]:
    if radius <= 0:
        return list(vals)
    # Separable horizontal + vertical O(N) sliding window blur
    tmp = [0.0] * (w * h)
    win = 2 * radius + 1
    inv = 1.0 / win
    for y in range(h):
        row = y * w
        acc = 0.0
        for dx in range(-radius, radius + 1):
            xx = (dx % w) if wrap_x else max(0, min(w - 1, dx))
            acc += vals[row + xx]
        for x in range(w):
            tmp[row + x] = acc * inv
            x_rem = ((x - radius) % w) if wrap_x else max(0, min(w - 1, x - radius))
            x_add = ((x + radius + 1) % w) if wrap_x else max(0, min(w - 1, x + radius + 1))
            acc += vals[row + x_add] - vals[row + x_rem]

    out = [0.0] * (w * h)
    for x in range(w):
        acc = 0.0
        for dy in range(-radius, radius + 1):
            yy = (dy % h) if wrap_y else max(0, min(h - 1, dy))
            acc += tmp[yy * w + x]
        for y in range(h):
            out[y * w + x] = acc * inv
            y_rem = ((y - radius) % h) if wrap_y else max(0, min(h - 1, y - radius))
            y_add = ((y + radius + 1) % h) if wrap_y else max(0, min(h - 1, y + radius + 1))
            acc += tmp[y_add * w + x] - tmp[y_rem * w + x]
    return out


def _hash2(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 16777215.0


def _tile_value_noise(x: int, y: int, w: int, h: int, freq_x: int, freq_y: int, seed: int) -> float:
    fx = (x / float(w)) * freq_x
    fy = (y / float(h)) * freq_y
    ix0 = int(math.floor(fx)) % freq_x
    iy0 = int(math.floor(fy)) % freq_y
    ix1 = (ix0 + 1) % freq_x
    iy1 = (iy0 + 1) % freq_y
    tx = fx - math.floor(fx)
    ty = fy - math.floor(fy)
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    v00 = _hash2(ix0, iy0, seed)
    v10 = _hash2(ix1, iy0, seed)
    v01 = _hash2(ix0, iy1, seed)
    v11 = _hash2(ix1, iy1, seed)
    return (v00 * (1.0 - tx) + v10 * tx) * (1.0 - ty) + (v01 * (1.0 - tx) + v11 * tx) * ty


def _fbm_seamless(x: int, y: int, w: int, h: int, base_fx: int, base_fy: int, seed: int) -> float:
    v1 = _tile_value_noise(x, y, w, h, base_fx, base_fy, seed)
    v2 = _tile_value_noise(x, y, w, h, base_fx * 2, base_fy * 2, seed + 17)
    v3 = _tile_value_noise(x, y, w, h, base_fx * 4, base_fy * 4, seed + 53)
    return 0.52 * v1 + 0.31 * v2 + 0.17 * v3


def generate_pbr_maps(
    w: int,
    h: int,
    rgb: bytes,
    delight_strength: float = 0.45,
    normal_strength: float = 4.2,
    base_smoothness: float = 0.16,
    wrap_x: bool = True,
    wrap_y: bool = False,
    invert_height: bool = False,
    weathering: float = 0.0,
    weather_style: str = "none",
):
    n = w * h
    luma = [0.0] * n
    for i in range(n):
        k = i * 3
        luma[i] = (0.299 * rgb[k] + 0.587 * rgb[k + 1] + 0.114 * rgb[k + 2]) / 255.0

    # 1. Delight Albedo: remove broad illumination drift while preserving carved contrast
    blur_rad = max(8, min(w, h) // 10)
    low_freq = box_blur_1d(luma, w, h, blur_rad, wrap_x, wrap_y)
    mean_luma = sum(luma) / max(1, n)
    albedo = bytearray(n * 3)
    for i in range(n):
        ratio = mean_luma / max(0.12, low_freq[i])
        gain = 1.0 + (ratio - 1.0) * delight_strength
        gain = max(0.72, min(1.35, gain))
        k = i * 3
        albedo[k] = max(0, min(255, int(round(rgb[k] * gain))))
        albedo[k + 1] = max(0, min(255, int(round(rgb[k + 1] * gain))))
        albedo[k + 2] = max(0, min(255, int(round(rgb[k + 2] * gain))))

    # 2. Multi-Scale Relief Heightfield (fine grain + medium carvings + broad bevels)
    h_fine = [1.0 - v if invert_height else v for v in luma]
    h_med = box_blur_1d(h_fine, w, h, max(1, min(w, h) // 256), wrap_x, wrap_y)
    h_broad = box_blur_1d(h_fine, w, h, max(3, min(w, h) // 85), wrap_x, wrap_y)
    height = [0.40 * h_fine[i] + 0.35 * h_med[i] + 0.25 * h_broad[i] for i in range(n)]

    # 3. Sharp Multi-Scale Scharr Tangent-Space Normal Map (Unity +Y up convention)
    normal = bytearray(n * 3)
    # Note: image row y=0 is TOP of image (V=1 in Unity). Increasing V moves to y-1!
    for y in range(h):
        ym = ((y - 1) % h) if wrap_y else max(0, y - 1)
        yp = ((y + 1) % h) if wrap_y else min(h - 1, y + 1)
        for x in range(w):
            xm = ((x - 1) % w) if wrap_x else max(0, x - 1)
            xp = ((x + 1) % w) if wrap_x else min(w - 1, x + 1)
            # Scharr 3x3 kernel for superior rotational isotropy on curved carvings
            tl = height[ym * w + xm]
            tc = height[ym * w + x]
            tr = height[ym * w + xp]
            ml = height[y * w + xm]
            mr = height[y * w + xp]
            bl = height[yp * w + xm]
            bc = height[yp * w + x]
            br = height[yp * w + xp]

            dx = ((3.0 * tr + 10.0 * mr + 3.0 * br) - (3.0 * tl + 10.0 * ml + 3.0 * bl)) / 16.0
            # Unity texture V goes bottom->top, so dH/dV = top - bottom!
            dy = ((3.0 * tl + 10.0 * tc + 3.0 * tr) - (3.0 * bl + 10.0 * bc + 3.0 * br)) / 16.0

            nx = -dx * normal_strength
            ny = -dy * normal_strength
            nz = 1.0
            inv_len = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            k = (y * w + x) * 3
            normal[k] = max(0, min(255, int(round((nx * inv_len * 0.5 + 0.5) * 255.0))))
            normal[k + 1] = max(0, min(255, int(round((ny * inv_len * 0.5 + 0.5) * 255.0))))
            normal[k + 2] = max(0, min(255, int(round((nz * inv_len * 0.5 + 0.5) * 255.0))))

    # 4. URP MaskMap (R=Metallic 0, G=Cavity AO, B=0, A=Smoothness) + Optional Natural Patina/Weathering Pass (L-PBR-01)
    ao_ref = box_blur_1d(height, w, h, max(4, min(w, h) // 48), wrap_x, wrap_y)
    mask = bytearray(n * 4)
    w_amt = max(0.0, min(1.0, weathering)) if weather_style != "none" else 0.0
    # Per-material natural patina palette: (crevice_rgb, moss_or_grime_rgb, damp_bottom_strength, streak_strength)
    style_cfg = {
        "roof":  ((26, 44, 34),  (62, 74, 42),  0.18, 0.24),
        "stone": ((34, 38, 34),  (74, 82, 54),  0.22, 0.16),
        "wood":  ((42, 18, 16),  (58, 38, 28),  0.10, 0.14),
        "gold":  ((74, 46, 18),  (98, 74, 34),  0.06, 0.10),
    }
    crev_col, grime_col, damp_k, streak_k = style_cfg.get(weather_style, ((36, 36, 36), (64, 64, 52), 0.10, 0.12))

    for y in range(h):
        v_norm = 1.0 - (y / float(max(1, h - 1)))  # Unity V=0 at bottom, V=1 at top
        for x in range(w):
            i = y * w + x
            cavity = max(0.0, ao_ref[i] - height[i])
            ao = max(0.28, min(1.0, 1.0 - cavity * (2.6 + 1.4 * w_amt)))
            sm = max(0.04, min(0.72, base_smoothness + (height[i] - 0.5) * (0.14 + 0.10 * w_amt) - cavity * (0.18 + 0.22 * w_amt)))

            if w_amt > 0.0:
                k = i * 3
                r, g, b = float(albedo[k]), float(albedo[k + 1]), float(albedo[k + 2])
                # Seamless multi-octave organic mottling + subtle vertical rain-streaks
                mottle = _fbm_seamless(x, y, w, h, 6, 6, 101)
                grain = _tile_value_noise(x, y, w, h, 32, 32, 313)
                streak = _tile_value_noise(x, y, w, h, 18, 3, 709)
                # 1. Warm earthy crevice patina darkening inside recessed joints/tile valleys
                crev_w = min(0.62, cavity * 3.8 * w_amt)
                r = r * (1.0 - crev_w) + crev_col[0] * crev_w
                g = g * (1.0 - crev_w) + crev_col[1] * crev_w
                b = b * (1.0 - crev_w) + crev_col[2] * crev_w
                # 2. Organic mineral/moss mottling + subtle worn crown lift
                moss_w = max(0.0, (mottle - 0.48) * 1.45) * (0.35 + 1.8 * cavity) * w_amt
                moss_w = min(0.36, moss_w)
                r = r * (1.0 - moss_w) + grime_col[0] * moss_w
                g = g * (1.0 - moss_w) + grime_col[1] * moss_w
                b = b * (1.0 - moss_w) + grime_col[2] * moss_w
                # 3. Micro-grain + vertical rainwater streak + bottom-edge dampness (V near 0 when not wrap_y)
                tone_var = 1.0 + ((mottle - 0.5) * 0.16 + (grain - 0.5) * 0.11 + (streak - 0.5) * streak_k) * w_amt
                if not wrap_y and damp_k > 0.0:
                    damp = max(0.0, (0.24 - v_norm) / 0.24)
                    tone_var *= 1.0 - damp * damp * damp_k * w_amt
                # Subtle sun-worn highlight on raised tile/stone crowns
                crown = max(0.0, height[i] - ao_ref[i])
                tone_var += crown * 0.24 * w_amt
                albedo[k] = max(0, min(255, int(round(r * tone_var))))
                albedo[k + 1] = max(0, min(255, int(round(g * tone_var))))
                albedo[k + 2] = max(0, min(255, int(round(b * tone_var))))
                # Weathered grime/moss lowers local smoothness so worn crowns stand out naturally
                sm = max(0.04, min(0.72, sm - moss_w * 0.35 + crown * 0.16 * w_amt))

            mk = i * 4
            mask[mk] = 0
            mask[mk + 1] = int(round(ao * 255.0))
            mask[mk + 2] = 0
            mask[mk + 3] = int(round(sm * 255.0))

    return bytes(albedo), bytes(normal), bytes(mask)


def make_seamless_rgb(w: int, h: int, rgb: bytes, band: float = 0.14) -> bytes:
    """
    Two-pass offset-strip cosine cross-fade (0.0 px mathematical wrap seam on BOTH X and Y!)
    while keeping ~72% of the tile interior completely untouched and avoiding center-echo repeats.
    """
    b = max(0.04, min(0.35, float(band)))
    bw = max(2, int(round(w * b)))
    bh = max(2, int(round(h * b)))
    y_off = int(round(h * 0.37)) % h
    x_off = int(round(w * 0.37)) % w
    hx = w // 2
    hy = h // 2

    # Pass 1: Horizontal wrap (x=0 <-> x=w-1) blended with half-X + 0.37-Y shifted interior
    tmp = bytearray(w * h * 3)
    wx_lut = [1.0] * w
    for x in range(w):
        d = min(x, w - 1 - x) / float(bw)
        if d < 1.0:
            wx_lut[x] = d * d * (3.0 - 2.0 * d)
    for y in range(h):
        sy = (y + y_off) % h
        for x in range(w):
            s = wx_lut[x]
            dst = (y * w + x) * 3
            if s >= 0.9999:
                tmp[dst : dst + 3] = rgb[dst : dst + 3]
            else:
                sx = (x + hx) % w
                src = (sy * w + sx) * 3
                inv = 1.0 - s
                tmp[dst] = int(round(rgb[dst] * s + rgb[src] * inv))
                tmp[dst + 1] = int(round(rgb[dst + 1] * s + rgb[src + 1] * inv))
                tmp[dst + 2] = int(round(rgb[dst + 2] * s + rgb[src + 2] * inv))

    # Pass 2: Vertical wrap (y=0 <-> y=h-1) blended with 0.37-X + half-Y shifted Pass-1 image
    out = bytearray(w * h * 3)
    wy_lut = [1.0] * h
    for y in range(h):
        d = min(y, h - 1 - y) / float(bh)
        if d < 1.0:
            wy_lut[y] = d * d * (3.0 - 2.0 * d)
    for y in range(h):
        s = wy_lut[y]
        if s >= 0.9999:
            row0 = y * w * 3
            out[row0 : row0 + w * 3] = tmp[row0 : row0 + w * 3]
        else:
            sy = (y + hy) % h
            inv = 1.0 - s
            for x in range(w):
                sx = (x + x_off) % w
                dst = (y * w + x) * 3
                src = (sy * w + sx) * 3
                out[dst] = int(round(tmp[dst] * s + tmp[src] * inv))
                out[dst + 1] = int(round(tmp[dst + 1] * s + tmp[src + 1] * inv))
                out[dst + 2] = int(round(tmp[dst + 2] * s + tmp[src + 2] * inv))
    return bytes(out)


def make_2x2_preview(w: int, h: int, rgb: bytes) -> Tuple[int, int, bytes]:
    tw, th = min(512, w), min(512, h)
    tile = resize_rgb_bilinear(w, h, rgb, tw, th)
    pw, ph = tw * 2, th * 2
    out = bytearray(pw * ph * 3)
    for ty in range(2):
        for tx in range(2):
            for y in range(th):
                src0 = y * tw * 3
                dst0 = ((ty * th + y) * pw + tx * tw) * 3
                out[dst0 : dst0 + tw * 3] = tile[src0 : src0 + tw * 3]
    return pw, ph, bytes(out)


def _rdp(points: List[Tuple[float, float]], eps: float) -> List[Tuple[float, float]]:
    if len(points) <= 2:
        return points
    x1, y1 = points[0]
    x2, y2 = points[-1]
    dx, dy = x2 - x1, y2 - y1
    denom = math.hypot(dx, dy)
    max_d = -1.0
    idx = 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / denom if denom > 1e-9 else math.hypot(px - x1, py - y1)
        if d > max_d:
            max_d = d
            idx = i
    if max_d > eps:
        left = _rdp(points[: idx + 1], eps)
        right = _rdp(points[idx:], eps)
        return left[:-1] + right
    return [points[0], points[-1]]


def _simplify_closed_concave_safe(points: List[Tuple[float, float]], max_points: int) -> List[Tuple[float, float]]:
    """
    Simplifies a closed 2D pixel contour to <= max_points while explicitly protecting sharp
    concave (reflex) vertices so ornate cutouts (dragon crests, scroll notches, lotus petals)
    never lose inner bays (L-MESH-08).
    """
    if len(points) <= max_points:
        return list(points)

    # Compute signed area (y-down pixel space: area > 0 means CW on screen, so interior is on the right)
    area2 = 0.0
    n0 = len(points)
    for i in range(n0):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n0]
        area2 += x1 * y2 - x2 * y1
    orient = 1.0 if area2 >= 0.0 else -1.0

    # First coarse-sample huge pixel loops with gentle RDP (eps=1.2 px) before Visvalingam-style
    # concave-weighted pruning so every real concave corner stays crisp!
    start = points[0]
    far_idx = max(range(len(points)), key=lambda i: (points[i][0] - start[0]) ** 2 + (points[i][1] - start[1]) ** 2)
    s1 = _rdp(points[: far_idx + 1], 1.2)
    s2 = _rdp(points[far_idx:] + [start], 1.2)
    poly = list(s1[:-1] + s2[:-1])
    if len(poly) <= max_points:
        return poly

    while len(poly) > max_points and len(poly) > 3:
        m = len(poly)
        best_idx = 0
        best_cost = float("inf")
        for i in range(m):
            ax, ay = poly[(i - 1) % m]
            bx, by = poly[i]
            cx, cy = poly[(i + 1) % m]
            v1x, v1y = bx - ax, by - ay
            v2x, v2y = cx - bx, cy - by
            cross = v1x * v2y - v1y * v2x
            area = 0.5 * abs(cross)
            # Reflex (concave) corner has cross * orient < 0 -> apply heavy penalty so convex/flat
            # edges decimate first and concave silhouette notches are preserved!
            is_reflex = (cross * orient) < -1e-6
            if is_reflex:
                l1 = math.hypot(v1x, v1y)
                l2 = math.hypot(v2x, v2y)
                sin_turn = abs(cross) / max(1e-6, l1 * l2)
                cost = area * (1.0 + 10.0 * sin_turn)
            else:
                cost = area
            if cost < best_cost:
                best_cost = cost
                best_idx = i
        poly.pop(best_idx)
    return poly


def extract_silhouette_contour(
    w: int,
    h: int,
    rgb: bytes,
    bg_tolerance: float = 24.0,
    max_points: int = 24,
):
    """
    Traces the outer silhouette contour of the largest foreground ornament on a flat neutral studio backdrop
    (samples border corners as background color) and returns normalized (x, y) in [0..1]
    with Unity V-up coordinates ready for clean 2.5D beveled extrusion + planar UV projection!
    """
    # Estimate studio background RGB from the 4 corners
    corners = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]
    br = sum(rgb[(y * w + x) * 3] for x, y in corners) / 4.0
    bg = sum(rgb[(y * w + x) * 3 + 1] for x, y in corners) / 4.0
    bb = sum(rgb[(y * w + x) * 3 + 2] for x, y in corners) / 4.0

    tol2 = bg_tolerance * bg_tolerance * 3.0
    fg = [False] * (w * h)
    for i in range(w * h):
        k = i * 3
        dr, dg, db = rgb[k] - br, rgb[k + 1] - bg, rgb[k + 2] - bb
        if dr * dr + dg * dg + db * db > tol2:
            fg[i] = True

    # Exterior flood-fill from borders -> enclosed holes remain solid foreground
    ext = [False] * (w * h)
    stack = []
    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not fg[idx] and not ext[idx]:
                ext[idx] = True
                stack.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            idx = y * w + x
            if not fg[idx] and not ext[idx]:
                ext[idx] = True
                stack.append((x, y))
    while stack:
        cx, cy = stack.pop()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h:
                ni = ny * w + nx
                if not fg[ni] and not ext[ni]:
                    ext[ni] = True
                    stack.append((nx, ny))

    # Keep strictly the LARGEST connected solid component so stray 1-3 px studio dust specks never hijack tracing!
    raw_solid = [not ext[i] for i in range(w * h)]
    visited = [False] * (w * h)
    best_comp: List[int] = []
    for idx in range(w * h):
        if raw_solid[idx] and not visited[idx]:
            comp = []
            q = [idx]
            visited[idx] = True
            while q:
                cur_i = q.pop()
                comp.append(cur_i)
                cy, cx = divmod(cur_i, w)
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if raw_solid[ni] and not visited[ni]:
                            visited[ni] = True
                            q.append(ni)
            if len(comp) > len(best_comp):
                best_comp = comp

    solid = [False] * (w * h)
    min_x, min_y, max_x, max_y = w, h, -1, -1
    start = None
    for idx in best_comp:
        solid[idx] = True
        y, x = divmod(idx, w)
        if start is None or (y < start[1]) or (y == start[1] and x < start[0]):
            start = (x, y)
        if x < min_x:
            min_x = x
        if x > max_x:
            max_x = x
        if y < min_y:
            min_y = y
        if y > max_y:
            max_y = y
    if start is None or max_x <= min_x or max_y <= min_y:
        raise ValueError("No foreground ornament detected against background.")

    # Moore-neighbor contour tracing around solid silhouette
    dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    boundary: List[Tuple[float, float]] = [start]
    cur = start
    back_dir = 4  # came from left
    max_steps = w * h * 2
    for _ in range(max_steps):
        found = False
        for step in range(1, 9):
            d = (back_dir + step) % 8
            nx, ny = cur[0] + dirs[d][0], cur[1] + dirs[d][1]
            if 0 <= nx < w and 0 <= ny < h and solid[ny * w + nx]:
                cur = (nx, ny)
                back_dir = (d + 4) % 8
                found = True
                break
        if not found or cur == start:
            break
        boundary.append(cur)

    best = _simplify_closed_concave_safe(boundary, max_points=max_points)

    bw = max(1, max_x - min_x)
    bh = max(1, max_y - min_y)
    # Output both normalized local box coords (x in [-0.5..+0.5], y in [0..1]) AND image UVs (u, v with Unity V-up!)
    pts = []
    for px, py in best:
        nx = (px - min_x) / float(bw) - 0.5
        ny = 1.0 - (py - min_y) / float(bh)
        u = px / float(w)
        v = 1.0 - py / float(h)
        pts.append({"x": round(nx, 4), "y": round(ny, 4), "u": round(u, 4), "v": round(v, 4)})

    return {
        "imageWidth": w,
        "imageHeight": h,
        "bbox": {"minX": min_x, "minY": min_y, "maxX": max_x, "maxY": max_y, "aspectWOverH": round(bw / float(bh), 4)},
        "pointCount": len(pts),
        "points": pts,
    }


def extract_alpha_cutout_rgba(
    w: int,
    h: int,
    rgb: bytes,
    albedo_rgb: bytes,
    bg_tolerance: float = 20.0,
    feather: float = None,
    dilate_px: int = 16,
    chroma_mode: str = "auto",
) -> bytes:
    """
    Extracts clean, halo-free RGBA cutout from a flat-backdrop botanical/ornament sheet AND dilates
    solid foreground RGB outward into transparent pixels (mip-bleed) to eliminate mipmap edge fringes.
    chroma_mode:
      - 'white' (RECOMMENDED DEFAULT when corners are #FFFFFF): Pure white studio key with zero colored
        ambient bounce, exact white un-premultiply de-matting C_fg = (C_obs - (1-a)*C_bg)/a, and solid
        inward-to-outward RGB dilation.
      - 'blue' (legacy opt-in for pure-white snow/cloud sprites): cobalt-blue chroma key + despill.
      - 'auto': auto-detects 'white' if 4 corners are near-white (>=225), 'blue' if strongly blue, else neutral RGB.
    """
    n = w * h
    corners = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]
    br = sum(rgb[(y * w + x) * 3] for x, y in corners) / 4.0
    bg = sum(rgb[(y * w + x) * 3 + 1] for x, y in corners) / 4.0
    bb = sum(rgb[(y * w + x) * 3 + 2] for x, y in corners) / 4.0

    is_white_corners = min(br, bg, bb) >= 225.0 and (max(br, bg, bb) - min(br, bg, bb)) <= 24.0
    is_blue_corners = bb > max(br, bg) + 55.0 and bb > 130.0
    use_white = chroma_mode == "white" or (chroma_mode == "auto" and is_white_corners)
    use_blue = (not use_white) and (chroma_mode == "blue" or (chroma_mode == "auto" and is_blue_corners))

    alpha = [0] * n
    t0 = max(1.0, bg_tolerance)
    # Default feather: 108 on white studio backdrops (smooth anti-aliased leaf rim), 24 on blue/neutral.
    # Explicit user --alpha-feather is always respected instead of being silently clamped up!
    eff_feather = (108.0 if use_white else 24.0) if feather is None else max(1.0, float(feather))
    t1 = t0 + eff_feather

    for i in range(n):
        k = i * 3
        r, g, b = float(rgb[k]), float(rgb[k + 1]), float(rgb[k + 2])
        if use_white:
            # Max channel drop from #FFFFFF + chroma preserves sunlit yellow/pink petals & olive tips
            # while cleanly removing pure white background AND enclosed white gaps between blades.
            drop = max(br - r, bg - g, bb - b)
            sat = max(r, g, b) - min(r, g, b)
            d_eff = max(drop, sat * 1.85)
            a_f = max(0.0, min(1.0, (d_eff - t0) / max(1.0, t1 - t0)))
        elif use_blue:
            b_excess = b - max(r, g)
            dist = math.hypot(r - br, math.hypot(g - bg, b - bb))
            if b_excess > 35.0 and dist < t1 * 2.2:
                a_f = max(0.0, min(1.0, (dist - t0 * 1.1) / max(1.0, (t1 - t0) * 1.6)))
                if b_excess > 65.0:
                    a_f = 0.0
            else:
                a_f = max(0.0, min(1.0, (dist - t0) / max(1.0, t1 - t0)))
        else:
            dist = math.hypot(r - br, math.hypot(g - bg, b - bb))
            a_f = max(0.0, min(1.0, (dist - t0) / max(1.0, t1 - t0)))
        alpha[i] = int(round(a_f * 255.0))

    # Build RGB working buffer + exact de-matting on semi-transparent fringe pixels!
    out_r = [albedo_rgb[i * 3] for i in range(n)]
    out_g = [albedo_rgb[i * 3 + 1] for i in range(n)]
    out_b = [albedo_rgb[i * 3 + 2] for i in range(n)]
    if use_white:
        for i in range(n):
            a = alpha[i]
            if 16 <= a < 252:
                # Exact white un-premultiplication: recovers true dark/mid blade RGB before white anti-aliasing!
                af = max(0.22, a / 255.0)
                k = i * 3
                ur = (float(albedo_rgb[k]) - (1.0 - af) * br) / af
                ug = (float(albedo_rgb[k + 1]) - (1.0 - af) * bg) / af
                ub = (float(albedo_rgb[k + 2]) - (1.0 - af) * bb) / af
                out_r[i] = max(0, min(255, int(round(ur))))
                out_g[i] = max(0, min(255, int(round(ug))))
                out_b[i] = max(0, min(255, int(round(ub))))
    elif use_blue:
        for i in range(n):
            if alpha[i] > 0:
                cap = max(out_r[i], out_g[i])
                if out_b[i] > cap + 6:
                    out_b[i] = int(round(cap + (out_b[i] - cap) * (0.25 if alpha[i] > 200 else 0.0)))

    # Multi-pass RGB dilation exclusively from CORE solid pixels (alpha >= 248 on white BG)
    # outward across ALL soft anti-aliased edge & transparent pixels -> 0.00% white rim or mipmap halo!
    solid_thresh = 248 if use_white else 128
    filled = [alpha[i] >= solid_thresh for i in range(n)]
    for _ in range(max(0, dilate_px)):
        next_filled = list(filled)
        nr = list(out_r)
        ng = list(out_g)
        nb = list(out_b)
        changed = False
        for y in range(h):
            row = y * w
            for x in range(w):
                idx = row + x
                if filled[idx]:
                    continue
                sr = sg = sb = cnt = 0
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w:
                        ni = ny * w + nx
                        if filled[ni]:
                            sr += out_r[ni]
                            sg += out_g[ni]
                            sb += out_b[ni]
                            cnt += 1
                if cnt > 0:
                    nr[idx] = sr // cnt
                    ng[idx] = sg // cnt
                    nb[idx] = sb // cnt
                    next_filled[idx] = True
                    changed = True
        filled, out_r, out_g, out_b = next_filled, nr, ng, nb
        if not changed:
            break

    rgba = bytearray(n * 4)
    for i in range(n):
        o = i * 4
        rgba[o] = out_r[i]
        rgba[o + 1] = out_g[i]
        rgba[o + 2] = out_b[i]
        rgba[o + 3] = alpha[i]
    return bytes(rgba)


def compute_bottom_seat_shift(w: int, h: int, rgba: bytes, alpha_thresh: int = 96) -> int:
    """Returns vertical downward pixel shift needed so lowest opaque pixels sit flush at y = h - 1 (Unity V = 0)."""
    for y in range(h - 1, -1, -1):
        row = y * w * 4
        if any(rgba[row + x * 4 + 3] >= alpha_thresh for x in range(w)):
            return max(0, (h - 1) - y)
    return 0


def shift_image_down(w: int, h: int, buf: bytes, bpp: int, shift: int, fill_pixel: Tuple[int, ...] = None, clear_alpha: bool = False) -> bytes:
    """Shifts an RGB (bpp=3) or RGBA (bpp=4) buffer downward by `shift` rows so _D, _N, and _M stay 100% pixel-locked!"""
    if shift <= 0 or shift >= h:
        return buf
    stride = w * bpp
    out = bytearray(h * stride)
    for y in range(shift):
        dst_row = y * stride
        if fill_pixel is not None:
            for x in range(w):
                o = dst_row + x * bpp
                for c in range(bpp):
                    out[o + c] = fill_pixel[c]
        else:
            out[dst_row : dst_row + stride] = buf[0:stride]
            if clear_alpha and bpp == 4:
                for x in range(w):
                    out[dst_row + x * 4 + 3] = 0
    for y in range(h - shift):
        out[(y + shift) * stride : (y + shift + 1) * stride] = buf[y * stride : (y + 1) * stride]
    return bytes(out)


def seat_rgba_flush_bottom(w: int, h: int, rgba: bytes, alpha_thresh: int = 96) -> bytes:
    """
    Shifts an RGBA foliage/grass cutout vertically downward so its lowest opaque pixels sit flush
    on the bottom scanline (y = h - 1 -> Unity V = 0), preventing floating Terrain Detail blades!
    """
    shift = compute_bottom_seat_shift(w, h, rgba, alpha_thresh=alpha_thresh)
    return shift_image_down(w, h, rgba, bpp=4, shift=shift, clear_alpha=True)


def parse_size_spec(spec: str) -> Tuple[int, int]:
    s = (spec or "0").strip().lower()
    if s in ("", "0"):
        return (0, 0)
    if "x" in s:
        a, b = s.split("x", 1)
        return (int(a), int(b))
    n = int(s)
    return (n, n)


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-pbr-test-") as tmp:
        td = Path(tmp)
        src = td / "ornament.png"
        w, h = 64, 64
        rgb = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                dx, dy = x - 32, y - 32
                if dx * dx + dy * dy <= 18 * 18:
                    # Bright sculpted disc with inner groove
                    r = math.hypot(dx, dy)
                    v = 210 if abs(r - 10) > 2 else 120
                    rgb[idx : idx + 3] = bytes([v, v - 8, v - 18])
                else:
                    rgb[idx : idx + 3] = bytes([128, 128, 128])
        encode_png_rgb(src, w, h, bytes(rgb))
        lw, lh, lrgb = load_rgb_any(src)
        albedo, normal, mask = generate_pbr_maps(lw, lh, lrgb)
        assert len(albedo) == w * h * 3 and len(normal) == w * h * 3 and len(mask) == w * h * 4
        albedo_w, _, mask_w = generate_pbr_maps(lw, lh, lrgb, weathering=0.6, weather_style="stone")
        assert len(albedo_w) == w * h * 3 and albedo_w != albedo and len(mask_w) == w * h * 4
        # Normal Z channel should remain predominantly positive (>128)
        mean_nz = sum(normal[i * 3 + 2] for i in range(w * h)) / (w * h)
        assert mean_nz > 180, f"Unexpected normal Z mean {mean_nz}"
        contour = extract_silhouette_contour(lw, lh, lrgb, bg_tolerance=18.0, max_points=16)
        assert 6 <= contour["pointCount"] <= 16, f"Unexpected contour count {contour['pointCount']}"
        # Verify concave (reflex) notch + stray dust resilience in contour extraction (L-MESH-08)
        concave_rgb = bytearray([128, 128, 128] * (w * h))
        concave_rgb[(3 * w + 3) * 3 : (3 * w + 3) * 3 + 3] = bytes([240, 240, 240])  # stray 1px studio dust
        for y in range(14, 50):
            for x in range(14, 50):
                # Deep right-side C-notch (concave bay)
                if not (24 <= y <= 40 and x >= 32):
                    concave_rgb[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([215, 190, 140])
        c_notch = extract_silhouette_contour(w, h, bytes(concave_rgb), bg_tolerance=18.0, max_points=12)
        assert c_notch["bbox"]["minX"] == 14 and c_notch["bbox"]["minY"] == 14, f"Dust polluted contour bbox: {c_notch['bbox']}"
        # Must preserve inner concave vertex near x ~= 0.0 (not bridged straight across x = +0.5!)
        assert any(abs(p["x"]) < 0.15 and 0.20 <= p["y"] <= 0.80 for p in c_notch["points"]), "Concave reflex vertex dropped!"

        # Alpha cutout + White-BG de-matting + synchronized _D/_N/_M seat-bottom + explicit feather test
        white_bg = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                d = math.hypot(x - 32, y - 28)
                if d <= 12.0:
                    white_bg[idx : idx + 3] = bytes([78, 108, 44])  # natural olive grass blade
                elif d <= 13.5:
                    # Simulate 50% anti-aliased blend against #FFFFFF
                    white_bg[idx : idx + 3] = bytes([166, 181, 149])
                else:
                    white_bg[idx : idx + 3] = bytes([255, 255, 255])
        rgba_w = extract_alpha_cutout_rgba(w, h, bytes(white_bg), bytes(white_bg), dilate_px=6, chroma_mode="auto")
        rgba_tight = extract_alpha_cutout_rgba(w, h, bytes(white_bg), bytes(white_bg), feather=35.0, dilate_px=6, chroma_mode="white")
        # Tight explicit feather=35 must yield higher alpha on the 50% edge pixel than default 108!
        edge_px = (28 * w + 45) * 4 + 3
        assert rgba_tight[edge_px] > rgba_w[edge_px], "Explicit --alpha-feather < 108 was ignored in white mode"
        assert rgba_w[(28 * w + 32) * 4 + 3] == 255, "White-BG center foliage pixel must be opaque"
        assert rgba_w[3] == 0, "White-BG corner must be transparent"
        # Dilated fringe pixel 2px outside leaf must carry natural olive green (G > R and G > B, NOT white 255!)
        wf = (28 * w + 47) * 4
        assert rgba_w[wf + 3] == 0 and rgba_w[wf + 1] > rgba_w[wf + 2] and rgba_w[wf + 1] < 160, "White-BG mip-bleed/de-matting failed"
        seat_shift = compute_bottom_seat_shift(w, h, rgba_w)
        assert seat_shift > 0
        seated = shift_image_down(w, h, rgba_w, bpp=4, shift=seat_shift, clear_alpha=True)
        seated_n = shift_image_down(w, h, normal, bpp=3, shift=seat_shift, fill_pixel=(128, 128, 255))
        assert any(seated[((h - 1) * w + x) * 4 + 3] >= 96 for x in range(w)), "seat_rgba_flush_bottom failed"
        assert seated_n[0:3] == bytes([128, 128, 255]), "Normal top padding after seat-bottom must be flat neutral (128,128,255)"
        assert parse_size_spec("1024x512") == (1024, 512) and parse_size_spec("512") == (512, 512)
        # Legacy blue chroma screen self-test (kept for pure-white snow/cloud sprites)
        blue_bg = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                if (x - 32) ** 2 + (y - 32) ** 2 <= 14 ** 2:
                    blue_bg[idx : idx + 3] = bytes([225, 145, 168])
                else:
                    blue_bg[idx : idx + 3] = bytes([16, 80, 216])
        rgba_cut = extract_alpha_cutout_rgba(w, h, bytes(blue_bg), bytes(blue_bg), dilate_px=6, chroma_mode="blue")
        assert rgba_cut[(32 * w + 32) * 4 + 3] == 255, "Center blossom pixel must be opaque"
        assert rgba_cut[3] == 0, "Corner backdrop pixel must be transparent"
        fringe_i = (32 * w + 48) * 4
        assert rgba_cut[fringe_i + 3] == 0 and rgba_cut[fringe_i] > rgba_cut[fringe_i + 2], "Mip-bleed dilation failed"
        # Verify --make-seamless eliminates wrap edge jumps on continuous-interior tiles with mismatched borders
        grad_rgb = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                k = (y * w + x) * 3
                grad_rgb[k] = int(40 + 180 * x / max(1, w - 1))
                grad_rgb[k + 1] = int(50 + 160 * y / max(1, h - 1))
                grad_rgb[k + 2] = 120
        sm = make_seamless_rgb(w, h, bytes(grad_rgb), band=0.16)
        x_jump = sum(abs(sm[(y * w) * 3] - sm[(y * w + w - 1) * 3]) for y in range(h)) / h
        y_jump = sum(abs(sm[x * 3 + 1] - sm[((h - 1) * w + x) * 3 + 1]) for x in range(w)) / w
        assert x_jump < 8.0 and y_jump < 8.0, f"Seamless wrap failed: x_jump={x_jump}, y_jump={y_jump}"
    print("PASS image_to_pbr self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="Input orthographic artwork PNG or JPG")
    parser.add_argument("--out-dir", type=Path, help="Output directory for _D/_N/_M PNGs")
    parser.add_argument("--stem", type=str, help="Output filename stem (e.g. T_Paifang_Trim)")
    parser.add_argument("--box", type=str, default=None, help="Optional normalized crop box x0,y0,x1,y1 before processing")
    parser.add_argument("--size", type=str, default="0", help="Optional resize: N (square NxN) or WxH (e.g. 1024x512; 0 keeps input size)")
    parser.add_argument("--delight", type=float, default=0.45, help="Low-frequency illumination flattening strength (0..1)")
    parser.add_argument("--normal-strength", type=float, default=4.5, help="Tangent-space Normal intensity")
    parser.add_argument("--smoothness", type=float, default=0.16, help="Base URP smoothness for MaskMap A channel")
    parser.add_argument("--wrap-x", action="store_true", help="Tile seamlessly along X")
    parser.add_argument("--wrap-y", action="store_true", help="Tile seamlessly along Y")
    parser.add_argument("--make-seamless", type=float, default=0.0, help="Apply 2-pass offset-strip seamless edge cross-fade band (e.g. 0.14; 0 disables)")
    parser.add_argument("--invert-height", action="store_true", help="Invert luminance->height mapping")
    parser.add_argument("--weathering", type=float, default=0.0, help="Natural patina/crevice/mottling weathering strength (0..1)")
    parser.add_argument("--weather-style", choices=["none", "roof", "stone", "wood", "gold"], default="none", help="Material-specific natural weathering palette")
    parser.add_argument("--tile-preview", type=Path, default=None, help="Optional 2x2 tiled preview PNG path")
    parser.add_argument("--contour-out", type=Path, default=None, help="Optional 2.5D silhouette contour JSON output")
    parser.add_argument("--alpha-cutout", action="store_true", help="Emit RGBA _D.png with clean alpha cutout + RGB mip-bleed dilation (for foliage/botanical atlases)")
    parser.add_argument("--chroma-mode", choices=["auto", "white", "blue"], default="auto", help="Alpha cutout key mode (default auto: white-BG un-premultiply de-matting on #FFFFFF; legacy 'blue' for snow/white sprites)")
    parser.add_argument("--seat-bottom", action="store_true", help="Shift RGBA foliage/grass cutout flush to bottom edge (y=h-1 -> Unity V=0) so Terrain Detail blades never float")
    parser.add_argument("--dilate-px", type=int, default=16, help="RGB edge-bleed dilation passes into transparent pixels (default 16)")
    parser.add_argument("--alpha-feather", type=float, default=None, help="Soft edge transition width (auto: 108 for white BG, 24 for blue/neutral)")
    parser.add_argument("--bg-tolerance", type=float, default=20.0, help="Background color tolerance for contour tracing or alpha cutout")
    parser.add_argument("--max-points", type=int, default=24, help="Max polygon points for 2.5D contour")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.input or not args.out_dir or not args.stem:
        parser.error("Provide input, --out-dir, and --stem (or --self-test).")

    w, h, rgb = load_rgb_any(args.input)
    if args.box:
        parts = [float(v.strip()) for v in args.box.split(",")]
        w, h, rgb = crop_rgb(w, h, rgb, *parts)
    rw, rh = parse_size_spec(args.size)
    if rw > 0 and rh > 0:
        rgb = resize_rgb_bilinear(w, h, rgb, rw, rh)
        w, h = rw, rh
    if args.make_seamless > 0.0:
        rgb = make_seamless_rgb(w, h, rgb, band=args.make_seamless)

    albedo, normal, mask = generate_pbr_maps(
        w, h, rgb,
        delight_strength=args.delight,
        normal_strength=args.normal_strength,
        base_smoothness=args.smoothness,
        wrap_x=args.wrap_x,
        wrap_y=args.wrap_y,
        invert_height=args.invert_height,
        weathering=args.weathering,
        weather_style=args.weather_style,
    )

    out_d = args.out_dir / f"{args.stem}_D.png"
    out_n = args.out_dir / f"{args.stem}_N.png"
    out_m = args.out_dir / f"{args.stem}_M.png"
    seat_shift = 0
    if args.alpha_cutout:
        rgba_d = extract_alpha_cutout_rgba(
            w, h, rgb, albedo,
            bg_tolerance=args.bg_tolerance,
            feather=args.alpha_feather,
            dilate_px=args.dilate_px,
            chroma_mode=args.chroma_mode,
        )
        if args.seat_bottom:
            seat_shift = compute_bottom_seat_shift(w, h, rgba_d)
            if seat_shift > 0:
                rgba_d = shift_image_down(w, h, rgba_d, bpp=4, shift=seat_shift, clear_alpha=True)
                normal = shift_image_down(w, h, normal, bpp=3, shift=seat_shift, fill_pixel=(128, 128, 255))
                mask = shift_image_down(w, h, mask, bpp=4, shift=seat_shift)
        encode_png_rgba(out_d, w, h, rgba_d)
    else:
        encode_png_rgb(out_d, w, h, albedo)
    encode_png_rgb(out_n, w, h, normal)
    encode_png_rgba(out_m, w, h, mask)

    report = {"width": w, "height": h, "albedo": str(out_d), "normal": str(out_n), "maskMap": str(out_m), "seatBottomShiftPx": seat_shift}
    if args.tile_preview:
        pw, ph, prgb = make_2x2_preview(w, h, albedo)
        encode_png_rgb(args.tile_preview, pw, ph, prgb)
        report["tilePreview"] = str(args.tile_preview)
    if args.contour_out:
        contour = extract_silhouette_contour(w, h, rgb, bg_tolerance=args.bg_tolerance, max_points=args.max_points)
        args.contour_out.parent.mkdir(parents=True, exist_ok=True)
        args.contour_out.write_text(json.dumps(contour, indent=2), encoding="utf-8")
        report["contour"] = str(args.contour_out)
        report["contourPoints"] = contour["pointCount"]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
