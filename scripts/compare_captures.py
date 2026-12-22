#!/usr/bin/env python3
"""Analyze a Unity capture PNG for non-blank variance and optional baseline luma diff.

Usage:
    python scripts/compare_captures.py <capture.png> [baseline.png] [--max-changed <percent>]

Uses Pillow when available and falls back to a zero-dependency stdlib PNG decoder
for standard non-interlaced 8-bit RGB/RGBA PNGs (such as Unity `capture game_view`).
"""
import argparse
import json
import math
import struct
import sys
import zlib
from pathlib import Path


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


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
    luma = bytearray(width * height)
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
            r, g, b = row[i], row[i + 1], row[i + 2]
            luma[dst] = int(r * 0.2126 + g * 0.7152 + b * 0.0722 + 0.5)
            dst += 1
        prev = row
    return width, height, luma


def load_luma(path: Path):
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            rgb = img.convert("RGB")
            width, height = rgb.size
            raw = rgb.tobytes()
        luma = bytearray(width * height)
        for idx, off in enumerate(range(0, len(raw), 3)):
            luma[idx] = int(raw[off] * 0.2126 + raw[off + 1] * 0.7152 + raw[off + 2] * 0.0722 + 0.5)
    except ImportError:
        width, height, luma = _decode_png_stdlib(path)

    total = len(luma)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("baseline", type=Path, nargs="?")
    parser.add_argument("--max-changed", type=float, default=None)
    args = parser.parse_args()

    current = load_luma(args.capture)
    result = {
        "capture": str(args.capture),
        "width": current["width"],
        "height": current["height"],
        "meanLuma": current["meanLuma"],
        "lumaStdDev": current["lumaStdDev"],
        "errors": [],
    }

    if not (8 < current["meanLuma"] < 245 and current["lumaStdDev"] > 12):
        result["errors"].append(
            "Blank, solid-color (check locked desktop / --source camera), or low-variance image"
        )

    if args.baseline is not None:
        base = load_luma(args.baseline)
        result["baseline"] = str(args.baseline)
        if base["width"] != current["width"] or base["height"] != current["height"]:
            result["errors"].append(
                f"Dimension mismatch: {current['width']}x{current['height']} vs {base['width']}x{base['height']}"
            )
        else:
            cur_luma, base_luma = current["luma"], base["luma"]
            delta_sum = 0
            changed = 0
            for a, b in zip(cur_luma, base_luma):
                d = abs(a - b)
                delta_sum += d
                if d > 5:
                    changed += 1
            total = len(cur_luma)
            diff = {
                "meanLumaDelta": round(delta_sum / total, 3),
                "changedPercent": round((changed * 100.0) / total, 3),
            }
            result["diff"] = diff
            if args.max_changed is not None and diff["changedPercent"] > args.max_changed:
                result["errors"].append(
                    f"Changed percent {diff['changedPercent']}% exceeded limit {args.max_changed}%"
                )

    print(json.dumps(result, indent=2))
    if result["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
