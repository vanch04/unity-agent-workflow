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
import tempfile
from pathlib import Path
from typing import Tuple

from build_contact_sheet import build_sheet
from crop_ref import encode_png_rgb, load_rgb_any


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
    print("PASS overlay_compare self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", type=Path, help="Original oblique reference PNG or JPG")
    parser.add_argument("render", nargs="?", type=Path, help="Calibrated Unity camera capture PNG or JPG")
    parser.add_argument("--out", type=Path, help="Output Direct-Overlay PNG path")
    parser.add_argument("--alpha", type=float, default=0.46, help="Render blend opacity over ref (default 0.46)")
    parser.add_argument("--edge-strength", type=float, default=0.65, help="Cyan Sobel edge highlight strength (default 0.65)")
    parser.add_argument("--topdown-ref", type=Path, default=None, help="Optional rectified ground top-down PNG for 2x2 gate sheet")
    parser.add_argument("--topdown-unity", type=Path, default=None, help="Optional Unity TopDown90 PNG for 2x2 gate sheet")
    parser.add_argument("--out-sheet", type=Path, default=None, help="Optional 2x2 Direct-Overlay Gate Sheet output PNG")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.reference or not args.render or not args.out:
        parser.error("Provide reference, render, and --out (or --self-test).")

    rw, rh, rpx = load_rgb_any(args.reference)
    gw, gh, gpx = load_rgb_any(args.render)
    gpx_fit = resize_nn_rgb(gpx, gw, gh, rw, rh)
    ov_rgb, metrics = composite_overlay(rw, rh, rpx, gpx_fit, alpha=args.alpha, edge_strength=args.edge_strength)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    encode_png_rgb(args.out, rw, rh, ov_rgb)

    result = {"out": str(args.out), "metrics": metrics}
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
