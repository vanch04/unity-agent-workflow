#!/usr/bin/env python3
"""Build Contact-Sheet Grids and Scale Lineups from Unity capture PNGs.

Inspired by jx3d's check-npc.mjs & verify-village-npcs.mjs (7x5 grids + scale lineup),
allowing AI agents and reviewers to inspect multi-angle studies or dozens of NPCs/props
in one labeled PNG instead of opening dozens of separate screenshots.

Usage:
    # 4-angle architectural study turnaround (front, quarter, side, rear)
    python scripts/build_contact_sheet.py artifacts/qa-runs/house/*.png \
        --out artifacts/qa-runs/house/sheet.png --cols 2 --tile 480x320

    # 35-NPC contact sheet ordered by JSON manifest
    python -B scripts/python/build_contact_sheet.py --manifest Assets/Data/npc-manifest.json \
        --input-dir artifacts/qa-runs/npcs --out artifacts/qa-runs/npcs/front-grid.png \
        --cols 7 --tile 240x360 --crop 340,115,240,360

    # Shared-scale lineup with horizontal height guide lines
    python scripts/build_contact_sheet.py img1.png img2.png img3.png \
        --mode lineup --out artifacts/qa-runs/npcs/scale-lineup.png --tile 260x420

    python scripts/build_contact_sheet.py --self-test
"""
import argparse
import json
import math
import struct
import sys
import tempfile
import zlib
from pathlib import Path

# Built-in 5x7 uppercase bitmap font so labels render cleanly with ZERO external dependencies.
FONT_5X7 = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    ":": (0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00),
    "/": (0x01, 0x02, 0x04, 0x08, 0x10, 0x00, 0x00),
    "|": (0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
}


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
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(rgb[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=4)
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
        raise ValueError(f"Unsupported PNG format in {path}; install Pillow for non-8-bit/indexed PNGs.")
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


def load_rgb(path: Path, crop=None, resize=None):
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            rgb_img = img.convert("RGB")
            if crop is not None:
                cx, cy, cw, ch = crop
                rgb_img = rgb_img.crop((cx, cy, cx + cw, cy + ch))
            if resize is not None and rgb_img.size != resize:
                rgb_img = rgb_img.resize(resize, Image.Resampling.LANCZOS)
            return rgb_img.size[0], rgb_img.size[1], rgb_img.tobytes()
    except ImportError:
        from crop_ref import load_rgb_any

        w, h, rgb = load_rgb_any(path)
        if crop is not None:
            cx, cy, cw, ch = crop
            out = bytearray(cw * ch * 3)
            for y in range(ch):
                src_off = ((cy + y) * w + cx) * 3
                dst_off = y * cw * 3
                out[dst_off : dst_off + cw * 3] = rgb[src_off : src_off + cw * 3]
            w, h, rgb = cw, ch, bytes(out)
        if resize is not None and (w, h) != resize:
            tw, th = resize
            out = bytearray(tw * th * 3)
            for y in range(th):
                sy = min(h - 1, int(y * h / th))
                for x in range(tw):
                    sx = min(w - 1, int(x * w / tw))
                    src_off = (sy * w + sx) * 3
                    dst_off = (y * tw + x) * 3
                    out[dst_off : dst_off + 3] = rgb[src_off : src_off + 3]
            w, h, rgb = tw, th, bytes(out)
        return w, h, rgb


def draw_rect(canvas: bytearray, cw: int, ch: int, x: int, y: int, w: int, h: int, color):
    r, g, b = color
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(cw, x + w), min(ch, y + h)
    for py in range(y0, y1):
        row = py * cw * 3
        for px in range(x0, x1):
            off = row + px * 3
            canvas[off] = r
            canvas[off + 1] = g
            canvas[off + 2] = b


def draw_text(canvas: bytearray, cw: int, ch: int, x: int, y: int, text: str, color, scale: int = 2):
    r, g, b = color
    cursor = x
    for char in text.upper():
        glyph = FONT_5X7.get(char, FONT_5X7[" "])
        for row_idx, bits in enumerate(glyph):
            for col_idx in range(5):
                if bits & (1 << (4 - col_idx)):
                    for sy in range(scale):
                        py = y + row_idx * scale + sy
                        if not (0 <= py < ch):
                            continue
                        for sx in range(scale):
                            px = cursor + col_idx * scale + sx
                            if 0 <= px < cw:
                                off = (py * cw + px) * 3
                                canvas[off] = r
                                canvas[off + 1] = g
                                canvas[off + 2] = b
        cursor += 6 * scale


def blit_rgb(canvas: bytearray, cw: int, src: bytes, sw: int, sh: int, dx: int, dy: int):
    row_bytes = sw * 3
    for y in range(sh):
        src_off = y * row_bytes
        dst_off = ((dy + y) * cw + dx) * 3
        canvas[dst_off : dst_off + row_bytes] = src[src_off : src_off + row_bytes]


def build_sheet(items, out_path: Path, cols: int, tile_size, mode: str = "grid", crop=None):
    if not items:
        raise ValueError("No input images provided")
    tw, th = tile_size
    caption_h = 28
    pad = 6
    cell_w = tw
    cell_h = th + caption_h

    if mode == "lineup":
        cols = len(items)
        rows = 1
    else:
        cols = max(1, min(cols, len(items)))
        rows = math.ceil(len(items) / cols)

    canvas_w = cols * cell_w + (cols + 1) * pad
    canvas_h = rows * cell_h + (rows + 1) * pad
    canvas = bytearray([24, 24, 22] * (canvas_w * canvas_h))

    for idx, (img_path, label) in enumerate(items):
        col = idx % cols
        row = idx // cols
        x = pad + col * (cell_w + pad)
        y = pad + row * (cell_h + pad)
        _, _, tile_rgb = load_rgb(img_path, crop=crop, resize=(tw, th))
        blit_rgb(canvas, canvas_w, tile_rgb, tw, th, x, y)
        draw_rect(canvas, canvas_w, canvas_h, x, y + th, tw, caption_h, (36, 35, 32))
        max_chars = max(4, (tw - 12) // 12)
        draw_text(canvas, canvas_w, canvas_h, x + 6, y + th + 7, label[:max_chars], (235, 225, 205), scale=2)

    if mode == "lineup":
        # Subtle horizontal height-comparison guide lines across all tiles (25%, 50%, 75% of tile height).
        for frac in (0.25, 0.50, 0.75):
            gy = pad + int(th * frac)
            for gx in range(pad, canvas_w - pad, 4):
                off = (gy * canvas_w + gx) * 3
                canvas[off] = min(255, canvas[off] + 45)
                canvas[off + 1] = min(255, canvas[off + 1] + 40)
                canvas[off + 2] = min(255, canvas[off + 2] + 20)

    write_rgb_png(out_path, canvas_w, canvas_h, bytes(canvas))
    return {
        "out": str(out_path),
        "mode": mode,
        "count": len(items),
        "cols": cols,
        "rows": rows,
        "width": canvas_w,
        "height": canvas_h,
    }


def parse_tile(spec: str):
    parts = spec.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid --tile '{spec}': expected WxH (e.g. 320x420)")
    w, h = int(parts[0]), int(parts[1])
    if w <= 0 or h <= 0:
        raise ValueError("Tile dimensions must be positive")
    return (w, h)


def parse_crop(spec: str):
    parts = [int(p.strip()) for p in spec.split(",")]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError(f"Invalid --crop '{spec}': expected x,y,w,h")
    return tuple(parts)


def resolve_manifest(manifest_path: Path, input_dir: Path):
    entries = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    items = []
    for entry in entries:
        file_name = entry.get("file") or entry.get("image") or f"{entry['id']}.png"
        img_path = input_dir / file_name
        if not img_path.is_file():
            raise FileNotFoundError(f"Manifest entry missing image: {img_path}")
        prefix = f"{int(entry['id']):02d} " if "id" in entry else ""
        stature = f" {entry['stature']:.2f}M" if "stature" in entry else ""
        label = f"{prefix}{entry.get('label', entry.get('name', img_path.stem))}{stature}"
        items.append((img_path, label))
    return items


def self_test() -> None:
    def solid_box(w: int, h: int, color):
        buf = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                off = (y * w + x) * 3
                buf[off] = (color[0] + x) & 0xFF
                buf[off + 1] = (color[1] + y) & 0xFF
                buf[off + 2] = color[2]
        return bytes(buf)

    with tempfile.TemporaryDirectory(prefix="u3d-contact-test-") as tmp:
        root = Path(tmp)
        palette = [(160, 80, 60), (60, 140, 90), (70, 95, 175), (170, 140, 65)]
        manifest = []
        for idx, color in enumerate(palette, start=1):
            p = root / f"npc-{idx}.png"
            write_rgb_png(p, 64, 80, solid_box(64, 80, color))
            manifest.append({"id": idx, "name": f"NPC_{idx}", "file": p.name, "stature": 1.6 + idx * 0.05})
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        items = resolve_manifest(manifest_path, root)
        grid_out = root / "grid.png"
        grid_meta = build_sheet(items, grid_out, cols=2, tile_size=(96, 120), mode="grid", crop=(4, 4, 56, 72))
        assert grid_out.is_file() and grid_meta["rows"] == 2 and grid_meta["cols"] == 2

        lineup_out = root / "lineup.png"
        lineup_meta = build_sheet(items, lineup_out, cols=4, tile_size=(96, 120), mode="lineup")
        assert lineup_out.is_file() and lineup_meta["rows"] == 1 and lineup_meta["cols"] == 4

    print("PASS build_contact_sheet self-test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="*")
    parser.add_argument("--manifest", type=Path, default=None, help="JSON list of {id, name, file, stature}")
    parser.add_argument("--input-dir", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--tile", type=str, default="320x320", help="Output tile size WxH")
    parser.add_argument("--crop", type=str, default=None, help="Optional input crop x,y,w,h before resizing")
    parser.add_argument("--mode", choices=("grid", "lineup"), default="grid")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        if args.out is None:
            return

    if args.out is None:
        parser.error("--out is required unless running --self-test")

    if args.manifest is not None:
        items = resolve_manifest(args.manifest, args.input_dir)
    else:
        items = [(p, p.stem) for p in args.images]

    meta = build_sheet(
        items,
        args.out,
        cols=args.cols,
        tile_size=parse_tile(args.tile),
        mode=args.mode,
        crop=parse_crop(args.crop) if args.crop else None,
    )
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
