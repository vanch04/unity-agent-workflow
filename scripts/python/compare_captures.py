#!/usr/bin/env python3
"""Analyze Unity capture PNGs for non-blank variance and stateful visual invariants.

Usage:
    python scripts/compare_captures.py <capture.png> [baseline.png]
        [--roi x,y,w,h]
        [--max-changed <percent>]
        [--min-changed <percent>]
        [--max-mean-delta <luma>]
        [--min-mean-delta <luma>]
        [--diff-out <heatmap.png>]
    python scripts/compare_captures.py --self-test

Uses Pillow when available and falls back to a zero-dependency stdlib PNG codec
for standard non-interlaced 8-bit RGB/RGBA PNGs (such as Unity `capture game_view`).
"""
import argparse
import json
import math
import struct
import sys
import tempfile
import zlib
from pathlib import Path


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_rgb_png(path: Path, width: int, height: int, rgb: bytes) -> None:
    """Write a standard 8-bit non-interlaced RGB PNG using stdlib only."""
    if len(rgb) != width * height * 3:
        raise ValueError("RGB buffer length mismatch")
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # Filter type 0 (None)
        start = y * stride
        raw.extend(rgb[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _decode_png_stdlib(path: Path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")
    pos = 8
    width = height = bit_depth = color_type = interlace = 0
    idat = bytearray()
    while pos < len(data):
        length, chunk_type = struct.unpack(">I4s", data[pos : pos + 8])
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif chunk_type == b"IDAT":
            idat.extend(chunk)
        elif chunk_type == b"IEND":
            break
    if bit_depth != 8 or interlace != 0 or color_type not in (2, 6):
        raise ValueError(
            f"Stdlib fallback supports non-interlaced 8-bit RGB/RGBA only "
            f"(got depth={bit_depth}, type={color_type}, interlace={interlace}); install Pillow."
        )
    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(bytes(idat))
    prev = bytearray(stride)
    rgb = bytearray(width * height * 3)
    src = 0
    dst = 0
    for _ in range(height):
        filt = raw[src]
        src += 1
        row = bytearray(raw[src : src + stride])
        src += stride
        if filt == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, up, up_left)) & 0xFF
        elif filt != 0:
            raise ValueError(f"Unsupported PNG filter {filt}")
        for i in range(0, stride, bpp):
            rgb[dst] = row[i]
            rgb[dst + 1] = row[i + 1]
            rgb[dst + 2] = row[i + 2]
            dst += 3
        prev = row
    return width, height, bytes(rgb)


def parse_roi(spec: str):
    parts = [int(p.strip()) for p in spec.split(",")]
    if len(parts) != 4 or parts[0] < 0 or parts[1] < 0 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError(f"Invalid --roi '{spec}': expected x,y,w,h with w>0 and h>0")
    return tuple(parts)


def load_luma(path: Path, roi=None):
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            rgb_img = img.convert("RGB")
            full_w, full_h = rgb_img.size
            if roi is not None:
                rx, ry, rw, rh = roi
                if rx + rw > full_w or ry + rh > full_h:
                    raise ValueError(f"ROI {roi} out of bounds for {full_w}x{full_h} image {path}")
                rgb_img = rgb_img.crop((rx, ry, rx + rw, ry + rh))
            width, height = rgb_img.size
            rgb = rgb_img.tobytes()
    except ImportError:
        full_w, full_h, full_rgb = _decode_png_stdlib(path)
        if roi is not None:
            rx, ry, rw, rh = roi
            if rx + rw > full_w or ry + rh > full_h:
                raise ValueError(f"ROI {roi} out of bounds for {full_w}x{full_h} image {path}")
            cropped = bytearray(rw * rh * 3)
            for y in range(rh):
                src_off = ((ry + y) * full_w + rx) * 3
                dst_off = y * rw * 3
                cropped[dst_off : dst_off + rw * 3] = full_rgb[src_off : src_off + rw * 3]
            width, height, rgb = rw, rh, bytes(cropped)
        else:
            width, height, rgb = full_w, full_h, full_rgb

    total = width * height
    luma = bytearray(total)
    for idx, off in enumerate(range(0, len(rgb), 3)):
        luma[idx] = int(rgb[off] * 0.2126 + rgb[off + 1] * 0.7152 + rgb[off + 2] * 0.0722 + 0.5)

    mean = sum(luma) / total
    squares = sum(v * v for v in luma)
    sigma = math.sqrt(max(0.0, squares / total - mean * mean))
    return {
        "width": width,
        "height": height,
        "luma": luma,
        "meanLuma": round(mean, 3),
        "lumaStdDev": round(sigma, 3),
    }


def evaluate_capture(
    capture_path: Path,
    baseline_path: Path = None,
    roi=None,
    max_changed: float = None,
    min_changed: float = None,
    max_mean_delta: float = None,
    min_mean_delta: float = None,
    pixel_threshold: int = 5,
    diff_out: Path = None,
):
    current = load_luma(capture_path, roi=roi)
    result = {
        "capture": str(capture_path),
        "width": current["width"],
        "height": current["height"],
        "meanLuma": current["meanLuma"],
        "lumaStdDev": current["lumaStdDev"],
        "errors": [],
    }
    if roi is not None:
        result["roi"] = list(roi)

    if not (8 < current["meanLuma"] < 245 and current["lumaStdDev"] > 12):
        result["errors"].append(
            "Blank, solid-color (check locked desktop / --source camera), or low-variance image"
        )

    if baseline_path is not None:
        base = load_luma(baseline_path, roi=roi)
        result["baseline"] = str(baseline_path)
        if base["width"] != current["width"] or base["height"] != current["height"]:
            result["errors"].append(
                f"Dimension mismatch: {current['width']}x{current['height']} vs {base['width']}x{base['height']}"
            )
        else:
            cur_luma, base_luma = current["luma"], base["luma"]
            delta_sum = 0
            changed = 0
            heatmap = bytearray(len(cur_luma) * 3) if diff_out is not None else None
            for idx, (a, b) in enumerate(zip(cur_luma, base_luma)):
                d = abs(a - b)
                delta_sum += d
                if d > pixel_threshold:
                    changed += 1
                if heatmap is not None:
                    off = idx * 3
                    boosted = min(255, d * 4)
                    if d > pixel_threshold:
                        heatmap[off] = 255
                        heatmap[off + 1] = max(0, 255 - boosted)
                        heatmap[off + 2] = 0
                    else:
                        bg = a // 3
                        heatmap[off] = bg
                        heatmap[off + 1] = bg
                        heatmap[off + 2] = bg

            total = len(cur_luma)
            diff = {
                "meanLumaDelta": round(delta_sum / total, 3),
                "changedPercent": round((changed * 100.0) / total, 3),
                "pixelThreshold": pixel_threshold,
            }
            result["diff"] = diff

            if diff_out is not None and heatmap is not None:
                write_rgb_png(diff_out, current["width"], current["height"], bytes(heatmap))
                result["diffOut"] = str(diff_out)

            if max_changed is not None and diff["changedPercent"] > max_changed:
                result["errors"].append(
                    f"Changed percent {diff['changedPercent']}% exceeded --max-changed {max_changed}%"
                )
            if min_changed is not None and diff["changedPercent"] < min_changed:
                result["errors"].append(
                    f"Changed percent {diff['changedPercent']}% below --min-changed {min_changed}%"
                )
            if max_mean_delta is not None and diff["meanLumaDelta"] > max_mean_delta:
                result["errors"].append(
                    f"Mean luma delta {diff['meanLumaDelta']} exceeded --max-mean-delta {max_mean_delta}"
                )
            if min_mean_delta is not None and diff["meanLumaDelta"] < min_mean_delta:
                result["errors"].append(
                    f"Mean luma delta {diff['meanLumaDelta']} below --min-mean-delta {min_mean_delta}"
                )

    result["passed"] = len(result["errors"]) == 0
    return result


def self_test() -> None:
    def make_gradient(w: int, h: int, shift: int = 0) -> bytes:
        buf = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                v = max(0, min(255, int((x * 220) / max(1, w - 1)) + shift))
                off = (y * w + x) * 3
                buf[off] = v
                buf[off + 1] = (v + y * 3) & 0xFF
                buf[off + 2] = max(0, 220 - v)
        return bytes(buf)

    with tempfile.TemporaryDirectory(prefix="u3d-compare-test-") as tmp:
        root = Path(tmp)
        base = root / "base.png"
        same = root / "same.png"
        shifted = root / "shifted.png"
        blank = root / "blank.png"
        diff_png = root / "diff.png"

        write_rgb_png(base, 32, 24, make_gradient(32, 24, 0))
        write_rgb_png(same, 32, 24, make_gradient(32, 24, 0))
        write_rgb_png(shifted, 32, 24, make_gradient(32, 24, 40))
        write_rgb_png(blank, 32, 24, bytes([0, 255, 255] * (32 * 24)))

        r_blank = evaluate_capture(blank)
        assert not r_blank["passed"], "Solid cyan image must fail blank check"

        r_reset = evaluate_capture(same, base, max_mean_delta=2.0, max_changed=0.1)
        assert r_reset["passed"] and r_reset["diff"]["meanLumaDelta"] == 0.0, "Reversible reset check failed"

        r_delta_ok = evaluate_capture(
            shifted, base, min_changed=40.0, min_mean_delta=10.0, roi=(4, 4, 24, 16), diff_out=diff_png
        )
        assert r_delta_ok["passed"] and diff_png.is_file(), "Stateful delta + ROI + heatmap check failed"

        r_delta_fail = evaluate_capture(same, base, min_changed=10.0)
        assert not r_delta_fail["passed"], "Static image must fail --min-changed"

    print("PASS compare_captures self-test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("baseline", type=Path, nargs="?")
    parser.add_argument("--roi", type=str, default=None, help="Crop ROI x,y,w,h before evaluation")
    parser.add_argument("--max-changed", type=float, default=None)
    parser.add_argument("--min-changed", type=float, default=None)
    parser.add_argument("--max-mean-delta", type=float, default=None)
    parser.add_argument("--min-mean-delta", type=float, default=None)
    parser.add_argument("--pixel-threshold", type=int, default=5)
    parser.add_argument("--diff-out", type=Path, default=None, help="Save visual diff heatmap PNG")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        if args.capture is None:
            return

    if args.capture is None:
        parser.error("capture PNG path is required unless --self-test is passed")

    roi = parse_roi(args.roi) if args.roi else None
    result = evaluate_capture(
        args.capture,
        baseline_path=args.baseline,
        roi=roi,
        max_changed=args.max_changed,
        min_changed=args.min_changed,
        max_mean_delta=args.max_mean_delta,
        min_mean_delta=args.min_mean_delta,
        pixel_threshold=args.pixel_threshold,
        diff_out=args.diff_out,
    )

    print(json.dumps(result, indent=2))
    if not result["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
