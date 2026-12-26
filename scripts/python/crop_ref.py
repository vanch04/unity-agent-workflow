#!/usr/bin/env python3
"""
Crop exact regions directly from an approved Master Turnaround image (PNG or JPG)
to anchor Recursive Sub-Part reference generation and prevent ref drift.

Zero external pip dependencies required: uses Pillow when available, pure-stdlib PNG
otherwise, and Windows .NET System.Drawing transparently for JPG inputs.

Examples:
  python -B scripts/crop_ref.py turnaround.jpg --box 0.02,0.12,0.40,0.62 --out crop-roof.png
  python -B scripts/crop_ref.py --self-test
"""
import argparse
import os
import struct
import subprocess
import tempfile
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
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
            if bit_depth != 8 or interlace != 0 or color_type not in (2, 6):
                raise ValueError(f"Unsupported PNG format ({bit_depth}-bit type {color_type}) in {path}")
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    bpp = 4 if color_type == 6 else 3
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
                raise ValueError(f"Unknown PNG filter {ftype}")
            recon[row_start + i] = val
        src += stride
    if bpp == 4:
        rgb = bytearray(w * h * 3)
        j = 0
        for i in range(0, len(recon), 4):
            rgb[j] = recon[i]
            rgb[j + 1] = recon[i + 1]
            rgb[j + 2] = recon[i + 2]
            j += 3
        return w, h, bytes(rgb)
    return w, h, bytes(recon)


def encode_png_rgb(path: Path, w: int, h: int, rgb: bytes) -> None:
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    stride = w * 3
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(rgb[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def load_rgb_any(path: Path):
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            im = im.convert("RGB")
            return im.width, im.height, im.tobytes()
    except ImportError:
        pass

    sig = path.read_bytes()[:8]
    if sig == b"\x89PNG\r\n\x1a\n":
        return _decode_png_stdlib(path)

    if os.name == "nt":
        with tempfile.TemporaryDirectory(prefix="u3d-jpg2png-") as tmp:
            out_png = Path(tmp) / "converted.png"
            ps = (
                "Add-Type -AssemblyName System.Drawing; "
                f"$i=[System.Drawing.Image]::FromFile('{str(path).replace(chr(39), chr(39)*2)}'); "
                f"$i.Save('{str(out_png).replace(chr(39), chr(39)*2)}',[System.Drawing.Imaging.ImageFormat]::Png); $i.Dispose()"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
            return _decode_png_stdlib(out_png)
    raise RuntimeError(f"Install Pillow or supply PNG input (cannot decode {path.suffix} without PIL on this OS)")


def crop_rgb(w: int, h: int, rgb: bytes, x0: float, y0: float, x1: float, y1: float):
    px0 = max(0, min(w - 1, int(round(x0 * w))))
    py0 = max(0, min(h - 1, int(round(y0 * h))))
    px1 = max(px0 + 1, min(w, int(round(x1 * w))))
    py1 = max(py0 + 1, min(h, int(round(y1 * h))))
    cw, ch = px1 - px0, py1 - py0
    out = bytearray(cw * ch * 3)
    src_stride = w * 3
    dst_stride = cw * 3
    for y in range(ch):
        s0 = (py0 + y) * src_stride + px0 * 3
        out[y * dst_stride : (y + 1) * dst_stride] = rgb[s0 : s0 + dst_stride]
    return cw, ch, bytes(out)


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-crop-test-") as tmp:
        src = Path(tmp) / "src.png"
        dst = Path(tmp) / "dst.png"
        w, h = 40, 20
        rgb = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                rgb[idx] = x * 6
                rgb[idx + 1] = y * 12
                rgb[idx + 2] = 100
        encode_png_rgb(src, w, h, bytes(rgb))
        lw, lh, lrgb = load_rgb_any(src)
        cw, ch, crgb = crop_rgb(lw, lh, lrgb, 0.25, 0.25, 0.75, 0.75)
        encode_png_rgb(dst, cw, ch, crgb)
        vw, vh, vrgb = load_rgb_any(dst)
        assert (vw, vh) == (20, 10), f"Expected 20x10 got {vw}x{vh}"
        assert vrgb[0] == 10 * 6 and vrgb[1] == 5 * 12, "Crop pixel offset mismatch"
    print("PASS crop_ref self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="Input turnaround PNG or JPG")
    parser.add_argument("--box", type=str, help="Normalized crop box x0,y0,x1,y1 in [0..1]")
    parser.add_argument("--out", type=Path, help="Output cropped PNG path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.input or not args.box or not args.out:
        parser.error("Provide input, --box x0,y0,x1,y1, and --out <path> (or --self-test).")

    parts = [float(v.strip()) for v in args.box.split(",")]
    if len(parts) != 4:
        parser.error("--box must have 4 comma-separated floats: x0,y0,x1,y1")
    w, h, rgb = load_rgb_any(args.input)
    cw, ch, crgb = crop_rgb(w, h, rgb, *parts)
    encode_png_rgb(args.out, cw, ch, crgb)
    print(f'{{"input":"{args.input}","out":"{args.out}","srcWidth":{w},"srcHeight":{h},"width":{cw},"height":{ch}}}')


if __name__ == "__main__":
    main()
