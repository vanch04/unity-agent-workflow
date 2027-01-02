#!/usr/bin/env python3
"""
Direct-Overlay Verification Gate (Unity Graybox / Final Render directly over Reference Image).

Eliminates "side-by-side blindness" by compositing the calibrated Unity camera capture directly on top
of the original reference image with crisp Sobel edge-highlighted silhouettes so even 20 cm positional,
rotational, or height mismatches stand out immediately.

Optionally stitches a 2x2 Direct-Overlay Gate Sheet when --topdown-ref and --topdown-unity are supplied.

Zero external pip dependencies (reuses crop_ref.py and build_contact_sheet.py).
"""
import argparse
import json
import math
import struct
import tempfile
import zlib
from collections import deque
from pathlib import Path
from typing import Optional, Tuple

from build_contact_sheet import build_sheet
from crop_ref import encode_png_rgb, load_rgb_any


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode_png_alpha_stdlib(path: Path) -> Optional[Tuple[int, int, bytes, Optional[bytes]]]:
    """
    Pure-stdlib PNG decoder for colorType 4 (Grayscale+Alpha) and colorType 6 (RGBA).
    Returns (w, h, rgb_bytes, alpha_bytes_or_None) when PNG has an alpha channel; returns None
    for non-PNG or non-alpha PNGs so caller can delegate directly to load_rgb_any().
    """
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos = 8
    w = h = bit_depth = color_type = interlace = 0
    idat = bytearray()
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
            if bit_depth != 8 or interlace != 0 or color_type not in (4, 6):
                return None
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    if w <= 0 or h <= 0 or not idat:
        return None

    raw = zlib.decompress(bytes(idat))
    bpp = 4 if color_type == 6 else 2
    stride = w * bpp
    recon = bytearray(h * stride)
    src = 0
    for y in range(h):
        ftype = raw[src]
        src += 1
        row_start = y * stride
        for i in range(stride):
            x = raw[src + i]
            a = recon[row_start + i - bpp] if i >= bpp else 0
            b = recon[row_start - stride + i] if y > 0 else 0
            c = recon[row_start - stride + i - bpp] if (y > 0 and i >= bpp) else 0
            if ftype == 0:
                val = x
            elif ftype == 1:
                val = (x + a) & 0xFF
            elif ftype == 2:
                val = (x + b) & 0xFF
            elif ftype == 3:
                val = (x + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                val = (x + _paeth(a, b, c)) & 0xFF
            else:
                return None
            recon[row_start + i] = val
        src += stride

    n = w * h
    rgb = bytearray(n * 3)
    alpha = bytearray(n)
    min_a = 255
    if color_type == 6:
        for i in range(n):
            si = i * 4
            di = i * 3
            rgb[di] = recon[si]
            rgb[di + 1] = recon[si + 1]
            rgb[di + 2] = recon[si + 2]
            av = recon[si + 3]
            alpha[i] = av
            if av < min_a:
                min_a = av
    else:
        for i in range(n):
            si = i * 2
            di = i * 3
            gv = recon[si]
            rgb[di] = gv
            rgb[di + 1] = gv
            rgb[di + 2] = gv
            av = recon[si + 1]
            alpha[i] = av
            if av < min_a:
                min_a = av
    return w, h, bytes(rgb), (bytes(alpha) if min_a < 250 else None)


def load_rgb_and_alpha(path: Path) -> Tuple[int, int, bytes, Optional[bytes]]:
    """Loads RGB bytes plus optional stdlib alpha bytes (only when PNG has transparent pixels, min_alpha < 250)."""
    decoded = _decode_png_alpha_stdlib(path)
    if decoded is not None:
        return decoded
    w, h, rgb = load_rgb_any(path)
    return w, h, rgb, None


def resize_nn_alpha(src: Optional[bytes], sw: int, sh: int, dw: int, dh: int) -> Optional[bytes]:
    if src is None or (sw == dw and sh == dh):
        return src
    out = bytearray(dw * dh)
    for y in range(dh):
        sy = min(sh - 1, int(y * sh / dh))
        srow = sy * sw
        drow = y * dw
        for x in range(dw):
            sx = min(sw - 1, int(x * sw / dw))
            out[drow + x] = src[srow + sx]
    return bytes(out)


def resize_nn_rgb(src: bytes, sw: int, sh: int, dw: int, dh: int) -> bytes:
    if sw == dw and sh == dh:
        return src
    out = bytearray(dw * dh * 3)
    for y in range(dh):
        sy = min(sh - 1, int(y * sh / dh))
        srow = sy * sw * 3
        drow = y * dw * 3
        for x in range(dw):
            sx = min(sw - 1, int(x * sw / dw))
            si = srow + sx * 3
            di = drow + x * 3
            out[di] = src[si]
            out[di + 1] = src[si + 1]
            out[di + 2] = src[si + 2]
    return bytes(out)


def composite_overlay(
    w: int,
    h: int,
    ref_rgb: bytes,
    ren_rgb: bytes,
    alpha: float = 0.45,
    edge_strength: float = 0.70,
    edge_threshold: float = 22.0,
) -> Tuple[bytes, dict]:
    """Produces alpha-blended overlay with crisp cyan Sobel silhouette edges of the Unity render."""
    # Precompute luma of render for fast 3x3 Sobel silhouette extraction
    n = w * h
    luma = [0] * n
    for i in range(n):
        k = i * 3
        luma[i] = (ren_rgb[k] * 77 + ren_rgb[k + 1] * 150 + ren_rgb[k + 2] * 29) >> 8

    out = bytearray(n * 3)
    inv_a = 1.0 - alpha
    edge_pixels = 0
    luma_diff_sum = 0.0

    for y in range(h):
        ym = max(0, y - 1) * w
        yc = y * w
        yp = min(h - 1, y + 1) * w
        for x in range(w):
            xm = max(0, x - 1)
            xp = min(w - 1, x + 1)
            idx = yc + x
            k = idx * 3

            r = ref_rgb[k] * inv_a + ren_rgb[k] * alpha
            g = ref_rgb[k + 1] * inv_a + ren_rgb[k + 1] * alpha
            b = ref_rgb[k + 2] * inv_a + ren_rgb[k + 2] * alpha

            ref_l = (ref_rgb[k] * 77 + ref_rgb[k + 1] * 150 + ref_rgb[k + 2] * 29) >> 8
            luma_diff_sum += abs(ref_l - luma[idx])

            if edge_strength > 0.0 and 0 < x < w - 1 and 0 < y < h - 1:
                gx = (
                    -luma[ym + xm] + luma[ym + xp]
                    - 2 * luma[yc + xm] + 2 * luma[yc + xp]
                    - luma[yp + xm] + luma[yp + xp]
                )
                gy = (
                    -luma[ym + xm] - 2 * luma[ym + x] - luma[ym + xp]
                    + luma[yp + xm] + 2 * luma[yp + x] + luma[yp + xp]
                )
                mag = (abs(gx) + abs(gy)) * 0.25
                if mag > edge_threshold:
                    edge_pixels += 1
                    e = min(1.0, (mag - edge_threshold) / 48.0) * edge_strength
                    r = r * (1.0 - e) + 30.0 * e
                    g = g * (1.0 - e) + 250.0 * e
                    b = b * (1.0 - e) + 255.0 * e

            out[k] = min(255, max(0, int(r)))
            out[k + 1] = min(255, max(0, int(g)))
            out[k + 2] = min(255, max(0, int(b)))

    metrics = {
        "width": w,
        "height": h,
        "alpha": alpha,
        "edgeStrength": edge_strength,
        "meanLumaDelta": round(luma_diff_sum / max(1, n), 3),
        "renderEdgeCoveragePct": round(edge_pixels * 100.0 / max(1, n), 2),
    }
    return bytes(out), metrics


def extract_foreground_mask(
    w: int,
    h: int,
    rgb: bytes,
    bg_tol: Optional[float] = None,
    alpha: Optional[bytes] = None,
) -> bytearray:
    """
    Pure-stdlib foreground mask resilient to dark interior materials & shadows:
      1. If PNG alpha is supplied with real transparency (min_alpha < 250), classifies foreground via alpha >= 16.
      2. Otherwise estimates backdrop RGB from the 4 corners, auto-selects bg_tol=5.0 on flat studio backdrops
         (corner_spread <= 4) or 16.0 on noisy/gradient backdrops unless overridden, and runs iterative 4-way
         border-connected BFS flood-fill so enclosed dark areas inside the silhouette remain foreground (1).
    """
    n = w * h
    if n == 0:
        return bytearray()

    if alpha is not None and len(alpha) == n and min(alpha) < 250:
        return bytearray(1 if a >= 16 else 0 for a in alpha)

    cx0 = min(2, w - 1)
    cx1 = max(0, w - 3)
    cy0 = min(2, h - 1)
    cy1 = max(0, h - 3)
    corners = [(cx0, cy0), (cx1, cy0), (cx0, cy1), (cx1, cy1)]
    c_rgb = [(rgb[(y * w + x) * 3], rgb[(y * w + x) * 3 + 1], rgb[(y * w + x) * 3 + 2]) for x, y in corners]
    br = sum(c[0] for c in c_rgb) / 4.0
    bg = sum(c[1] for c in c_rgb) / 4.0
    bb = sum(c[2] for c in c_rgb) / 4.0

    if bg_tol is None:
        # Measure spread across four 5x5 corner patches (inset 1px) so clean flat studio PNGs (spread <= 2)
        # select tight bg_tol=5.0, while JPEG-compressed turnaround crops or gradient backdrops (spread >= 4)
        # cleanly fall back to bg_tol=16.0 without tripping on compression dust.
        patch_rgb = []
        pw = min(5, w)
        ph = min(5, h)
        for ox, oy in (
            (min(1, w - pw), min(1, h - ph)),
            (max(0, w - pw - 1), min(1, h - ph)),
            (min(1, w - pw), max(0, h - ph - 1)),
            (max(0, w - pw - 1), max(0, h - ph - 1)),
        ):
            for dy in range(ph):
                row_off = (oy + dy) * w
                for dx in range(pw):
                    k = (row_off + ox + dx) * 3
                    patch_rgb.append((rgb[k], rgb[k + 1], rgb[k + 2]))
        corner_spread = max(
            max(c[ch] for c in patch_rgb) - min(c[ch] for c in patch_rgb)
            for ch in range(3)
        )
        eff_tol = 5.0 if corner_spread <= 3 else 16.0
    else:
        eff_tol = float(bg_tol)

    tol2 = eff_tol * eff_tol * 3.0
    mask = bytearray(b"\x01") * n
    q: deque = deque()

    def try_seed(idx: int) -> None:
        if mask[idx]:
            k = idx * 3
            dr = rgb[k] - br
            dg = rgb[k + 1] - bg
            db = rgb[k + 2] - bb
            if dr * dr + dg * dg + db * db <= tol2:
                mask[idx] = 0
                q.append(idx)

    # Seed from all 4 image borders
    last_row = (h - 1) * w
    for x in range(w):
        try_seed(x)
        try_seed(last_row + x)
    for y in range(1, h - 1):
        row = y * w
        try_seed(row)
        try_seed(row + w - 1)

    # Iterative 4-way BFS flood-fill (zero recursion)
    popleft = q.popleft
    append = q.append
    while q:
        idx = popleft()
        x = idx % w
        if x > 0:
            ni = idx - 1
            if mask[ni]:
                k = ni * 3
                dr, dg, db = rgb[k] - br, rgb[k + 1] - bg, rgb[k + 2] - bb
                if dr * dr + dg * dg + db * db <= tol2:
                    mask[ni] = 0
                    append(ni)
        if x + 1 < w:
            ni = idx + 1
            if mask[ni]:
                k = ni * 3
                dr, dg, db = rgb[k] - br, rgb[k + 1] - bg, rgb[k + 2] - bb
                if dr * dr + dg * dg + db * db <= tol2:
                    mask[ni] = 0
                    append(ni)
        if idx >= w:
            ni = idx - w
            if mask[ni]:
                k = ni * 3
                dr, dg, db = rgb[k] - br, rgb[k + 1] - bg, rgb[k + 2] - bb
                if dr * dr + dg * dg + db * db <= tol2:
                    mask[ni] = 0
                    append(ni)
        if idx + w < n:
            ni = idx + w
            if mask[ni]:
                k = ni * 3
                dr, dg, db = rgb[k] - br, rgb[k + 1] - bg, rgb[k + 2] - bb
                if dr * dr + dg * dg + db * db <= tol2:
                    mask[ni] = 0
                    append(ni)

    return mask


def compute_silhouette_metrics(
    w: int,
    h: int,
    ref_rgb: bytes,
    ren_rgb: bytes,
    bg_tol: Optional[float] = None,
    min_iou: float = 0.65,
    max_aspect_drift_pct: float = 8.0,
    ref_alpha: Optional[bytes] = None,
    ren_alpha: Optional[bytes] = None,
) -> dict:
    """
    Quantitative silhouette overlap & proportion gate (pure stdlib, 0 OpenCV/scipy):
    computes IoU, bounding boxes, H/W aspect ratio drift %, and centroid drift px.
    """
    ref_m = extract_foreground_mask(w, h, ref_rgb, bg_tol=bg_tol, alpha=ref_alpha)
    ren_m = extract_foreground_mask(w, h, ren_rgb, bg_tol=bg_tol, alpha=ren_alpha)

    inter = 0
    union = 0
    r_x0, r_x1, r_y0, r_y1, r_sx, r_sy, r_cnt = w, -1, h, -1, 0, 0, 0
    g_x0, g_x1, g_y0, g_y1, g_sx, g_sy, g_cnt = w, -1, h, -1, 0, 0, 0

    for y in range(h):
        row = y * w
        for x in range(w):
            rm = ref_m[row + x]
            gm = ren_m[row + x]
            if rm:
                r_cnt += 1
                r_sx += x
                r_sy += y
                if x < r_x0: r_x0 = x
                if x > r_x1: r_x1 = x
                if y < r_y0: r_y0 = y
                if y > r_y1: r_y1 = y
            if gm:
                g_cnt += 1
                g_sx += x
                g_sy += y
                if x < g_x0: g_x0 = x
                if x > g_x1: g_x1 = x
                if y < g_y0: g_y0 = y
                if y > g_y1: g_y1 = y
            if rm and gm:
                inter += 1
            if rm or gm:
                union += 1

    iou = float(inter) / float(union) if union > 0 else 0.0
    ref_bbox = [r_x0, r_y0, r_x1 - r_x0 + 1, r_y1 - r_y0 + 1] if r_cnt > 0 else [0, 0, 0, 0]
    ren_bbox = [g_x0, g_y0, g_x1 - g_x0 + 1, g_y1 - g_y0 + 1] if g_cnt > 0 else [0, 0, 0, 0]
    ref_aspect = (ref_bbox[3] / float(ref_bbox[2])) if ref_bbox[2] > 0 else 0.0
    ren_aspect = (ren_bbox[3] / float(ren_bbox[2])) if ren_bbox[2] > 0 else 0.0
    aspect_drift_pct = (
        abs(ren_aspect - ref_aspect) / ref_aspect * 100.0
        if ref_aspect > 1e-6 and ren_aspect > 1e-6
        else 100.0
    )

    ref_c = [round(r_sx / r_cnt, 2), round(r_sy / r_cnt, 2)] if r_cnt > 0 else [0.0, 0.0]
    ren_c = [round(g_sx / g_cnt, 2), round(g_sy / g_cnt, 2)] if g_cnt > 0 else [0.0, 0.0]
    cdist = math.hypot(ren_c[0] - ref_c[0], ren_c[1] - ref_c[1])

    passed = (iou >= min_iou) and (aspect_drift_pct <= max_aspect_drift_pct)
    return {
        "schemaVersion": 1,
        "iou": round(iou, 4),
        "minIouThreshold": min_iou,
        "referenceBBox": ref_bbox,
        "renderBBox": ren_bbox,
        "referenceAspectHW": round(ref_aspect, 4),
        "renderAspectHW": round(ren_aspect, 4),
        "aspectRatioDriftPct": round(aspect_drift_pct, 2),
        "maxAspectDriftPct": max_aspect_drift_pct,
        "referenceCentroid": ref_c,
        "renderCentroid": ren_c,
        "centroidDriftPx": round(cdist, 2),
        "passed": passed,
    }


def detect_studio_plinth(
    w: int,
    h: int,
    rgb: bytes,
    bg_tol: Optional[float] = None,
    alpha: Optional[bytes] = None,
) -> Tuple[float, float, float]:
    """
    Auto-detects normalized (x0, x1, yBase) of an isolated asset's bottom plinth band on a flat
    neutral studio backdrop (or transparent alpha PNG). Uses the bottom 12% vertical slice of the
    detected silhouette so wide upturned upper roof eaves never distort plinth width (L-REF-02)!
    """
    mask = extract_foreground_mask(w, h, rgb, bg_tol=bg_tol, alpha=alpha)

    min_y, max_y = h, -1
    for y in range(h):
        row = y * w
        for x in range(w):
            if mask[row + x]:
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_y <= min_y:
        return (0.2, 0.8, 0.85)

    band_top = max(min_y, max_y - max(2, int(round((max_y - min_y) * 0.12))))
    px0, px1 = w, -1
    for y in range(band_top, max_y + 1):
        row = y * w
        for x in range(w):
            if mask[row + x]:
                if x < px0:
                    px0 = x
                if x > px1:
                    px1 = x
    if px1 <= px0:
        return (0.2, 0.8, (max_y + 0.5) / float(h))
    return (px0 / float(w), (px1 + 1.0) / float(w), (max_y + 1.0) / float(h))


def fit_alpha_by_plinth(
    rw: int,
    rh: int,
    gw: int,
    gh: int,
    g_alpha: Optional[bytes],
    ref_plinth: Tuple[float, float, float],
    ren_plinth: Tuple[float, float, float],
) -> Optional[bytes]:
    """Applies the exact same uniform plinth transform to the render's alpha channel (0 outside frame)."""
    if g_alpha is None:
        return None
    rx0, rx1, ry_base = ref_plinth
    gx0, gx1, gy_base = ren_plinth
    ref_pw = max(2.0, (rx1 - rx0) * rw)
    ren_pw = max(2.0, (gx1 - gx0) * gw)
    inv_scale = ren_pw / ref_pw

    ref_cx = (rx0 + rx1) * 0.5 * rw
    ren_cx = (gx0 + gx1) * 0.5 * gw
    ref_by = ry_base * rh
    ren_by = gy_base * gh

    out = bytearray(rw * rh)
    for y in range(rh):
        sy = int(round((y - ref_by) * inv_scale + ren_by))
        if 0 <= sy < gh:
            srow = sy * gw
            drow = y * rw
            for x in range(rw):
                sx = int(round((x - ref_cx) * inv_scale + ren_cx))
                if 0 <= sx < gw:
                    out[drow + x] = g_alpha[srow + sx]
    return bytes(out)


def fit_render_by_plinth(
    rw: int,
    rh: int,
    gw: int,
    gh: int,
    gpx: bytes,
    ref_plinth: Tuple[float, float, float],
    ren_plinth: Tuple[float, float, float],
) -> Tuple[bytes, dict]:
    """
    Uniformly scales (1:1 aspect, ZERO squish!) and translates the 3D render into ref canvas (rw x rh)
    so the render's Plinth Width & Y=0 baseline lock pixel-for-pixel onto the reference plinth (L-REF-02).
    """
    rx0, rx1, ry_base = ref_plinth
    gx0, gx1, gy_base = ren_plinth
    ref_pw = max(2.0, (rx1 - rx0) * rw)
    ren_pw = max(2.0, (gx1 - gx0) * gw)
    scale = ref_pw / ren_pw

    ref_cx = (rx0 + rx1) * 0.5 * rw
    ren_cx = (gx0 + gx1) * 0.5 * gw
    ref_by = ry_base * rh
    ren_by = gy_base * gh

    # Background fill sampled from render top-left corner
    bg_r, bg_g, bg_b = gpx[0], gpx[1], gpx[2]
    out = bytearray(rw * rh * 3)
    inv_scale = 1.0 / scale
    for y in range(rh):
        sy = int(round((y - ref_by) * inv_scale + ren_by))
        drow = y * rw * 3
        if 0 <= sy < gh:
            srow = sy * gw * 3
            for x in range(rw):
                sx = int(round((x - ref_cx) * inv_scale + ren_cx))
                di = drow + x * 3
                if 0 <= sx < gw:
                    si = srow + sx * 3
                    out[di] = gpx[si]
                    out[di + 1] = gpx[si + 1]
                    out[di + 2] = gpx[si + 2]
                else:
                    out[di], out[di + 1], out[di + 2] = bg_r, bg_g, bg_b
        else:
            for x in range(rw):
                di = drow + x * 3
                out[di], out[di + 1], out[di + 2] = bg_r, bg_g, bg_b

    align_info = {
        "refPlinthNorm": [round(rx0, 4), round(rx1, 4), round(ry_base, 4)],
        "renPlinthNorm": [round(gx0, 4), round(gx1, 4), round(gy_base, 4)],
        "refPlinthWidthPx": round(ref_pw, 1),
        "uniformScale": round(scale, 4),
    }
    return bytes(out), align_info


def draw_plinth_rulers(w: int, h: int, rgb: bytes, ref_plinth: Tuple[float, float, float]) -> bytes:
    """Draws Y=0 gold baseline, Plinth Left/Right guide ticks, and 10% height sub-band rulers (L-REF-02)."""
    out = bytearray(rgb)
    rx0, rx1, ry_base = ref_plinth
    px0 = max(0, min(w - 1, int(round(rx0 * w))))
    px1 = max(0, min(w - 1, int(round(rx1 * w))))
    py_base = max(0, min(h - 1, int(round(ry_base * h))))
    pw = max(10, px1 - px0)

    def blend_px(x: int, y: int, cr: int, cg: int, cb: int, a: float) -> None:
        if 0 <= x < w and 0 <= y < h:
            k = (y * w + x) * 3
            inv = 1.0 - a
            out[k] = int(out[k] * inv + cr * a)
            out[k + 1] = int(out[k + 1] * inv + cg * a)
            out[k + 2] = int(out[k + 2] * inv + cb * a)

    # Horizontal sub-band lines every 10% of plinth width upward from Y=0
    step = max(8, int(round(pw * 0.10)))
    band_idx = 0
    y = py_base
    while y >= 0:
        is_major = (band_idx % 5 == 0)
        for x in range(0, w, 1 if band_idx == 0 else (2 if is_major else 4)):
            if band_idx == 0:
                blend_px(x, y, 255, 215, 40, 0.85)  # Gold Y=0 baseline
            elif is_major:
                blend_px(x, y, 255, 220, 90, 0.48)
            else:
                blend_px(x, y, 210, 230, 255, 0.28)
        band_idx += 1
        y = py_base - band_idx * step

    # Vertical Plinth Left, Center, and Right reference lines
    pcx = (px0 + px1) // 2
    for vx, col, alpha_v in ((px0, (255, 175, 45), 0.65), (px1, (255, 175, 45), 0.65), (pcx, (120, 240, 255), 0.40)):
        for y in range(0, h, 3):
            blend_px(vx, y, col[0], col[1], col[2], alpha_v)
    return bytes(out)


def parse_plinth_arg(
    spec: str,
    w: int,
    h: int,
    rgb: bytes,
    bg_tol: Optional[float] = None,
    alpha: Optional[bytes] = None,
) -> Tuple[float, float, float]:
    if not spec or spec.strip().lower() == "auto":
        return detect_studio_plinth(w, h, rgb, bg_tol=bg_tol, alpha=alpha)
    parts = [float(p.strip()) for p in spec.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Plinth spec '{spec}' must be 'auto' or 'x0,x1,yBase' in [0..1]")
    return (parts[0], parts[1], parts[2])


def _encode_png_with_alpha(path: Path, w: int, h: int, color_type: int, payload: bytes) -> None:
    """Minimal stdlib PNG writer for self-test (colorType 4 Gray+Alpha or 6 RGBA)."""
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    bpp = 4 if color_type == 6 else 2
    stride = w * bpp
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(payload[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-overlay-test-") as tmp:
        td = Path(tmp)
        ref = td / "ref.png"
        ren = td / "ren.png"
        out = td / "overlay.png"
        w, h = 160, 100
        ref_buf = bytearray([95, 105, 85] * (w * h))
        ren_buf = bytearray([110, 100, 90] * (w * h))
        # Draw a crisp box inside render so Sobel edge detection fires
        for y in range(25, 75):
            for x in range(40, 120):
                k = (y * w + x) * 3
                ren_buf[k], ren_buf[k + 1], ren_buf[k + 2] = 225, 130, 60
        encode_png_rgb(ref, w, h, bytes(ref_buf))
        encode_png_rgb(ren, w, h, bytes(ren_buf))
        rw, rh, rpx = load_rgb_any(ref)
        gw, gh, gpx = load_rgb_any(ren)
        ov, metrics = composite_overlay(rw, rh, rpx, resize_nn_rgb(gpx, gw, gh, rw, rh))
        encode_png_rgb(out, rw, rh, ov)
        assert out.is_file() and out.stat().st_size > 150
        ow, oh, _ = load_rgb_any(out)
        assert (ow, oh) == (w, h)
        assert metrics["renderEdgeCoveragePct"] > 0.5, metrics

        # Plinth-Anchored 50/50 elevation overlay self-test (L-REF-02: uniform scale, zero squish!)
        p_ref = bytearray([128, 128, 128] * (w * h))
        p_ren = bytearray([128, 128, 128] * (w * h))
        # Wide roof + narrower plinth in ref (x=50..110, base y=85) vs zoomed-out render (x=65..95, base y=90)
        for y in range(30, 55):
            for x in range(30, 130):
                p_ref[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([60, 140, 110])
        for y in range(55, 86):
            for x in range(50, 110):
                p_ref[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([185, 175, 160])
        for y in range(62, 75):
            for x in range(55, 105):
                p_ren[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([60, 140, 110])
        for y in range(75, 91):
            for x in range(65, 95):
                p_ren[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([185, 175, 160])
        rp = detect_studio_plinth(w, h, bytes(p_ref))
        gp = detect_studio_plinth(w, h, bytes(p_ren))
        fitted, align = fit_render_by_plinth(w, h, w, h, bytes(p_ren), rp, gp)
        assert 1.85 <= align["uniformScale"] <= 2.15, f"Expected ~2.0x plinth uniform scale, got {align}"
        ruled = draw_plinth_rulers(w, h, fitted, rp)
        assert len(ruled) == w * h * 3

        # Pure-stdlib Silhouette IoU & H/W Aspect Drift self-test
        sil_good = compute_silhouette_metrics(w, h, bytes(p_ref), fitted)
        assert sil_good["passed"] and sil_good["iou"] >= 0.80 and sil_good["aspectRatioDriftPct"] <= 8.0, sil_good

        # Squashed/tall silhouette must FAIL aspect drift & IoU
        p_bad = bytearray([128, 128, 128] * (w * h))
        for y in range(10, 86):
            for x in range(62, 98):
                p_bad[(y * w + x) * 3 : (y * w + x) * 3 + 3] = bytes([185, 175, 160])
        sil_bad = compute_silhouette_metrics(w, h, bytes(p_ref), bytes(p_bad))
        assert not sil_bad["passed"] and sil_bad["aspectRatioDriftPct"] > 20.0, sil_bad

        # Dark-core enclosed silhouette on flat dark studio backdrop (51, 51, 52):
        # flood-fill + adaptive bg_tol must NOT hollow out the dark interior core!
        dark_bg = bytes([51, 51, 52])
        d_ref = bytearray(dark_bg * (w * h))
        d_ren = bytearray(dark_bg * (w * h))
        for y in range(20, 85):
            for x in range(40, 120):
                k = (y * w + x) * 3
                d_ref[k : k + 3] = bytes([120, 118, 114])
                # Render has a subtle dark-stone rim (58, 58, 59) enclosing a core IDENTICAL to backdrop (51, 51, 52)
                is_rim = (y < 24 or y >= 81 or x < 44 or x >= 116)
                d_ren[k : k + 3] = bytes([58, 58, 59]) if is_rim else dark_bg
        dark_mask = extract_foreground_mask(w, h, bytes(d_ren))
        assert dark_mask[50 * w + 80] == 1, "Flood-fill hollowed out enclosed dark core!"
        sil_dark = compute_silhouette_metrics(w, h, bytes(d_ref), bytes(d_ren))
        assert sil_dark["passed"] and sil_dark["iou"] >= 0.95, f"Dark core failed IoU: {sil_dark}"

        # RGBA (colorType 6) and Grayscale+Alpha (colorType 4) foreground extraction self-test
        rgba_p = td / "rgba_dark.png"
        ga_p = td / "ga_dark.png"
        rgba_raw = bytearray(w * h * 4)
        ga_raw = bytearray(w * h * 2)
        for y in range(h):
            for x in range(w):
                inside = (20 <= y < 85 and 40 <= x < 120)
                av = 255 if inside else 0
                i4 = (y * w + x) * 4
                rgba_raw[i4 : i4 + 4] = bytes([51, 51, 52, av])
                i2 = (y * w + x) * 2
                ga_raw[i2 : i2 + 2] = bytes([51, av])
        _encode_png_with_alpha(rgba_p, w, h, 6, bytes(rgba_raw))
        _encode_png_with_alpha(ga_p, w, h, 4, bytes(ga_raw))
        aw, ah, argb, a_alp = load_rgb_and_alpha(rgba_p)
        bw, bh, brgb, b_alp = load_rgb_and_alpha(ga_p)
        assert a_alp is not None and b_alp is not None
        sil_rgba = compute_silhouette_metrics(aw, ah, bytes(d_ref), argb, ren_alpha=a_alp)
        sil_ga = compute_silhouette_metrics(bw, bh, bytes(d_ref), brgb, ren_alpha=b_alp)
        assert sil_rgba["passed"] and sil_rgba["iou"] == 1.0, sil_rgba
        assert sil_ga["passed"] and sil_ga["iou"] == 1.0, sil_ga
    print("PASS overlay_compare self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", type=Path, help="Original oblique reference or turnaround panel PNG/JPG")
    parser.add_argument("render", nargs="?", type=Path, help="Calibrated Unity camera capture PNG or JPG")
    parser.add_argument("--out", type=Path, help="Output Direct-Overlay PNG path")
    parser.add_argument("--mode", choices=("full", "plinth"), default="full", help="'full' stretches render to ref frame; 'plinth' locks uniform 1:1 Plinth Width + Y=0 baseline with sub-band rulers (L-REF-02)")
    parser.add_argument("--ref-plinth", type=str, default="auto", help="Normalized x0,x1,yBase of plinth in reference (or 'auto' for studio backdrop)")
    parser.add_argument("--ren-plinth", type=str, default="auto", help="Normalized x0,x1,yBase of plinth in Unity render (or 'auto' for studio backdrop)")
    parser.add_argument("--alpha", type=float, default=0.46, help="Render blend opacity over ref (default 0.46)")
    parser.add_argument("--edge-strength", type=float, default=0.65, help="Cyan Sobel edge highlight strength (default 0.65)")
    parser.add_argument("--topdown-ref", type=Path, default=None, help="Optional rectified ground top-down PNG for 2x2 gate sheet")
    parser.add_argument("--topdown-unity", type=Path, default=None, help="Optional Unity TopDown90 PNG for 2x2 gate sheet")
    parser.add_argument("--out-sheet", type=Path, default=None, help="Optional 2x2 Direct-Overlay Gate Sheet output PNG")
    parser.add_argument("--out-metrics", type=Path, default=None, help="Optional JSON output for Silhouette IoU & H/W Aspect Drift (consumable by qa_precheck.py)")
    parser.add_argument("--bg-tol", type=float, default=None, help="Optional RGB backdrop tolerance override (default: None = auto 5.0 flat / 16.0 noisy)")
    parser.add_argument("--min-iou", type=float, default=0.65, help="Minimum silhouette IoU for pass (default 0.65)")
    parser.add_argument("--max-aspect-drift", type=float, default=8.0, help="Maximum H/W aspect ratio drift pct (default 8.0)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.reference or not args.render or not args.out:
        parser.error("Provide reference, render, and --out (or --self-test).")

    rw, rh, rpx, r_alpha = load_rgb_and_alpha(args.reference)
    gw, gh, gpx, g_alpha = load_rgb_and_alpha(args.render)
    # Guard against low-res cropped turnaround quadrants (e.g. 434x382px) causing PRE-BLENDER-LOWRES-OVERLAY (< 600x400px)
    # while preserving exact aspect ratio and keeping high-res render detail crisp.
    min_out_w, min_out_h = 640, 480
    if rw < min_out_w or rh < min_out_h:
        up = max(min_out_w / float(max(1, rw)), min_out_h / float(max(1, rh)))
        new_rw = max(min_out_w, int(round(rw * up)))
        new_rh = max(min_out_h, int(round(rh * up)))
        rpx = resize_nn_rgb(rpx, rw, rh, new_rw, new_rh)
        r_alpha = resize_nn_alpha(r_alpha, rw, rh, new_rw, new_rh)
        rw, rh = new_rw, new_rh
    plinth_align = None
    if args.mode == "plinth":
        ref_p = parse_plinth_arg(args.ref_plinth, rw, rh, rpx, bg_tol=args.bg_tol, alpha=r_alpha)
        ren_p = parse_plinth_arg(args.ren_plinth, gw, gh, gpx, bg_tol=args.bg_tol, alpha=g_alpha)
        gpx_fit, plinth_align = fit_render_by_plinth(rw, rh, gw, gh, gpx, ref_p, ren_p)
        g_alpha_fit = fit_alpha_by_plinth(rw, rh, gw, gh, g_alpha, ref_p, ren_p)
        ov_rgb, metrics = composite_overlay(rw, rh, rpx, gpx_fit, alpha=args.alpha, edge_strength=args.edge_strength)
        ov_rgb = draw_plinth_rulers(rw, rh, ov_rgb, ref_p)
    else:
        gpx_fit = resize_nn_rgb(gpx, gw, gh, rw, rh)
        g_alpha_fit = resize_nn_alpha(g_alpha, gw, gh, rw, rh)
        ov_rgb, metrics = composite_overlay(rw, rh, rpx, gpx_fit, alpha=args.alpha, edge_strength=args.edge_strength)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    encode_png_rgb(args.out, rw, rh, ov_rgb)

    result = {"out": str(args.out), "mode": args.mode, "metrics": metrics}
    if plinth_align is not None:
        result["plinthAlignment"] = plinth_align
    if args.mode == "plinth" or args.out_metrics is not None:
        sil = compute_silhouette_metrics(
            rw, rh, rpx, gpx_fit,
            bg_tol=args.bg_tol,
            min_iou=args.min_iou,
            max_aspect_drift_pct=args.max_aspect_drift,
            ref_alpha=r_alpha,
            ren_alpha=g_alpha_fit,
        )
        result["silhouette"] = sil
        if args.out_metrics is not None:
            args.out_metrics.parent.mkdir(parents=True, exist_ok=True)
            args.out_metrics.write_text(json.dumps(sil, indent=2) + "\n", encoding="utf-8")
    if args.out_sheet and args.topdown_ref and args.topdown_unity:
        args.out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet_info = build_sheet(
            [
                (args.topdown_ref, "RECTIFIED-GROUND-Y0"),
                (args.topdown_unity, "UNITY-TOPDOWN-90"),
                (args.out, "DIRECT-OVERLAY-50-50"),
                (args.render, "UNITY-REF-CAMERA"),
            ],
            args.out_sheet,
            cols=2,
            tile_size=(720, 480),
        )
        result["sheet"] = sheet_info

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
