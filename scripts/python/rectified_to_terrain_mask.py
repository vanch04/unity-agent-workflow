#!/usr/bin/env python3
"""
Extract a clean pure-image Unity Terrain Land/Water/Road/Grass/Moss mask directly
from a raw visual reference image + solved camera-calibration.json (from rectify_ground_plane.py),
OR from an already-rectified orthophoto PNG.

Replaces legacy 2D Unity Tilemap prefabs completely: 100% derived mathematically from
the visual reference image with zero grid-line or label artifacts!

Usage:
    # Preferred: warp raw reference cleanly via solved calibration.json (zero grid artifacts!)
    python -B scripts/python/rectified_to_terrain_mask.py <reference.png> \
        --calib <camera-calibration.json> --world-width 360 --center-xz=-17.35,12.79 \
        --grid 256 --out-json <terrain-mask.json> --out-png <preview.png>

    # Self-test
    python -B scripts/python/rectified_to_terrain_mask.py --self-test
"""
import argparse
import colorsys
import json
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from crop_ref import encode_png_rgb, load_rgb_any
from rectify_ground_plane import GroundProjector, warp_ground_plane


BIOME_PALETTES: Dict[str, List[Tuple[str, Tuple[int, int, int]]]] = {
    "snow": [
        ("G", (226, 232, 240)),
        ("D", (156, 148, 138)),
        ("P", (118, 122, 130)),
        ("W", (62, 118, 146)),
        ("M", (54, 72, 62)),
    ],
    "desert": [
        ("G", (214, 184, 126)),
        ("D", (176, 138, 86)),
        ("P", (152, 142, 128)),
        ("W", (58, 138, 148)),
        ("M", (118, 92, 62)),
    ],
    "autumn": [
        ("G", (166, 122, 54)),
        ("G", (178, 86, 48)),
        ("D", (152, 130, 96)),
        ("P", (142, 140, 136)),
        ("W", (72, 126, 134)),
        ("M", (76, 68, 44)),
    ],
    "urban": [
        ("G", (86, 124, 68)),
        ("D", (78, 82, 88)),
        ("P", (154, 156, 160)),
        ("W", (54, 112, 146)),
        ("M", (46, 50, 56)),
    ],
    "steppe": [
        ("G", (154, 164, 92)),
        ("G", (134, 148, 78)),
        ("D", (166, 140, 98)),
        ("P", (148, 144, 134)),
        ("W", (74, 128, 154)),
        ("M", (88, 96, 54)),
    ],
    "jungle": [
        ("G", (72, 124, 64)),
        ("D", (126, 98, 72)),
        ("P", (128, 132, 124)),
        ("W", (46, 108, 96)),
        ("M", (34, 66, 40)),
    ],
}


def classify_pixel(
    r: int,
    g: int,
    b: int,
    bg_rgb: Optional[Tuple[int, int, int]] = None,
    bg_tol: int = 6,
    biome: str = "temperate",
    prototypes: Optional[List[Tuple[str, Tuple[int, int, int]]]] = None,
) -> str:
    """
    Classifies a ground-plane RGB pixel into semantic terrain codes:
      '.' = Out-of-frame void (rgb ~(28,31,36) or explicit --bg-rgb editor backdrop)
      'W' = Lake/river/pond water
      'D' = Dirt road / packed earth / trail / asphalt road
      'P' = Paved stone courtyard / plaza / structure
      'M' = Deep forest / dark mossy shadow / cliff accent
      'G' = Dominant biome base ground (meadow, snowfield, desert sand, autumn grass)
    """
    if abs(r - 28) <= 4 and abs(g - 31) <= 4 and abs(b - 36) <= 4:
        return "."
    if bg_rgb is not None:
        if abs(r - bg_rgb[0]) <= bg_tol and abs(g - bg_rgb[1]) <= bg_tol and abs(b - bg_rgb[2]) <= bg_tol:
            return "."

    active_protos = prototypes if prototypes else BIOME_PALETTES.get(biome.lower())
    if active_protos:
        best_code = "G"
        best_d2 = 1e18
        for code, (pr, pg, pb) in active_protos:
            d2 = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_code = code
        return best_code

    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    h, s, v = colorsys.rgb_to_hsv(rf, gf, bf)
    h_deg = h * 360.0

    # Teal-cyan OR muted jade-celadon water (distinct from warm yellow-green grass where b << r)
    if (b >= r + 10 and g >= r + 14 and 130.0 <= h_deg <= 225.0 and v >= 0.30) or (
        b >= r - 2 and g >= r + 14 and 118.0 <= h_deg <= 225.0 and 0.14 <= s <= 0.48 and v >= 0.26
    ):
        return "W"

    # Neutral grey stone paving / roofs
    if s < 0.16 and v >= 0.34:
        return "P"

    # Warm packed dirt roads / tan paths
    if 18.0 <= h_deg <= 68.0 and v >= 0.33 and (r >= g - 10) and (r > b + 12):
        return "D"

    # Dark forest / moss shadow
    if v < 0.34:
        return "M"

    # Pink/magenta blossom canopy over grass -> classify as MeadowGrass ('G') so foliage/grass stays green underneath
    if (h_deg >= 290.0 or h_deg <= 18.0) and s >= 0.14 and v >= 0.30:
        return "G"

    # Meadow grass
    if 60.0 <= h_deg <= 155.0:
        return "G"

    return "D" if r > g else "G"


def majority_filter(grid: List[List[str]], passes: int = 1) -> List[List[str]]:
    gh = len(grid)
    gw = len(grid[0]) if gh else 0
    cur = [row[:] for row in grid]
    for _ in range(passes):
        nxt = [row[:] for row in cur]
        for y in range(gh):
            y0, y1 = max(0, y - 1), min(gh - 1, y + 1)
            for x in range(gw):
                if cur[y][x] == ".":
                    continue
                x0, x1 = max(0, x - 1), min(gw - 1, x + 1)
                counts: Dict[str, int] = {}
                for yy in range(y0, y1 + 1):
                    for xx in range(x0, x1 + 1):
                        c = cur[yy][xx]
                        if c != ".":
                            counts[c] = counts.get(c, 0) + 1
                if counts:
                    nxt[y][x] = max(counts.items(), key=lambda kv: kv[1])[0]
        cur = nxt
    return cur


def load_palette_json(palette_path: Path) -> Tuple[Optional[Tuple[int, int, int]], int, List[Tuple[str, Tuple[int, int, int]]]]:
    doc = json.loads(palette_path.read_text(encoding="utf-8"))
    bg = tuple(int(v) for v in doc["backgroundRGB"]) if "backgroundRGB" in doc else None
    bg_tol = int(doc.get("bgTolerance", 8))
    protos: List[Tuple[str, Tuple[int, int, int]]] = []
    for item in doc.get("prototypes", []):
        rgb = item["rgb"]
        protos.append((str(item["code"]), (int(rgb[0]), int(rgb[1]), int(rgb[2]))))
    if not protos:
        raise ValueError(f"Palette JSON '{palette_path}' must define non-empty 'prototypes'.")
    return bg, bg_tol, protos


def _portable_project_path(path: Optional[Path]) -> str:
    """Serialize a path relative to the Unity project without leaking absolute machine directories."""
    if path is None:
        return ""
    if not path.is_absolute():
        return path.as_posix()
    resolved = path.resolve()
    for anc in resolved.parents:
        if (anc / "Assets").is_dir():
            return resolved.relative_to(anc).as_posix()
    parts = resolved.parts
    for marker in ("Assets", "artifacts", "docs"):
        if marker in parts:
            idx = parts.index(marker)
            return Path(*parts[idx:]).as_posix()
    return resolved.name


def extract_terrain_mask(
    image_path: Path,
    world_width: float,
    center_xz: Tuple[float, float],
    grid_size: int = 256,
    smooth_passes: int = 1,
    calib_path: Optional[Path] = None,
    bg_rgb: Optional[Tuple[int, int, int]] = None,
    biome: str = "temperate",
    palette_path: Optional[Path] = None,
) -> Dict:
    rw, rh, rpx = load_rgb_any(image_path)
    bg_tol = 6
    prototypes = None
    if palette_path is not None:
        p_bg, bg_tol, prototypes = load_palette_json(palette_path)
        if bg_rgb is None and p_bg is not None:
            bg_rgb = p_bg

    if calib_path is not None:
        calib = json.loads(calib_path.read_text(encoding="utf-8"))
        proj = GroundProjector(calib, rw, rh)
        warp_size = max(512, grid_size * 3)
        rpx, _, _, _ = warp_ground_plane(proj, rw, rh, rpx, warp_size, world_width, center_xz=center_xz)
        rw = rh = warp_size

    grid: List[List[str]] = []
    counts: Dict[str, int] = {}
    for gy in range(grid_size):
        sy_f = (1.0 - (gy + 0.5) / float(grid_size)) * rh
        sy0 = max(0, min(rh - 1, int(sy_f) - 1))
        sy1 = max(0, min(rh - 1, int(sy_f) + 1))
        row: List[str] = []
        for gx in range(grid_size):
            sx_f = ((gx + 0.5) / float(grid_size)) * rw
            sx0 = max(0, min(rw - 1, int(sx_f) - 1))
            sx1 = max(0, min(rw - 1, int(sx_f) + 1))
            votes: Dict[str, int] = {}
            for py in range(sy0, sy1 + 1):
                for px in range(sx0, sx1 + 1):
                    idx = (py * rw + px) * 3
                    c = classify_pixel(rpx[idx], rpx[idx + 1], rpx[idx + 2], bg_rgb=bg_rgb, bg_tol=bg_tol, biome=biome, prototypes=prototypes)
                    votes[c] = votes.get(c, 0) + 1
            row.append(max(votes.items(), key=lambda kv: kv[1])[0])
        grid.append(row)

    if smooth_passes > 0:
        grid = majority_filter(grid, passes=smooth_passes)

    for row in grid:
        for c in row:
            counts[c] = counts.get(c, 0) + 1

    half = world_width * 0.5
    cx, cz = center_xz
    return {
        "sourceImage": _portable_project_path(image_path),
        "calibrationJson": _portable_project_path(calib_path),
        "biome": biome if palette_path is None else f"custom:{palette_path.name}",
        "gridSize": grid_size,
        "worldWidthMeters": round(world_width, 3),
        "worldMinX": round(cx - half, 3),
        "worldMaxX": round(cx + half, 3),
        "worldMinZ": round(cz - half, 3),
        "worldMaxZ": round(cz + half, 3),
        "legend": {
            ".": "OutOfFrameVoid",
            "W": "Water",
            "G": "MeadowGrass",
            "M": "ForestMoss",
            "D": "DirtRoad",
            "P": "PavedOrStructure",
        },
        "classCounts": counts,
        "rowsBottomUp": ["".join(r) for r in grid],
    }


def render_mask_preview(mask: Dict, out_png: Path, scale: int = 2) -> None:
    gs = mask["gridSize"]
    w, h = gs * scale, gs * scale
    buf = bytearray(w * h * 3)
    palette = {
        ".": (26, 30, 36),
        "W": (62, 162, 168),
        "G": (112, 166, 76),
        "M": (58, 102, 52),
        "D": (196, 164, 114),
        "P": (176, 174, 164),
    }
    rows = mask["rowsBottomUp"]
    for gy in range(gs):
        py0 = (gs - 1 - gy) * scale
        row = rows[gy]
        for gx, ch in enumerate(row):
            r, g, b = palette.get(ch, (120, 120, 120))
            px0 = gx * scale
            for dy in range(scale):
                base = ((py0 + dy) * w + px0) * 3
                for dx in range(scale):
                    off = base + dx * 3
                    buf[off] = r
                    buf[off + 1] = g
                    buf[off + 2] = b
    out_png.parent.mkdir(parents=True, exist_ok=True)
    encode_png_rgb(out_png, w, h, bytes(buf))


def self_test() -> None:
    w, h = 64, 64
    buf = bytearray(w * h * 3)
    for y in range(h):
        for x in range(w):
            idx = (y * w + x) * 3
            if x < 16:
                col = (95, 168, 152)
            elif 28 <= x <= 36:
                col = (182, 156, 110)
            else:
                col = (106, 148, 66)
            buf[idx : idx + 3] = bytes(col)
    with tempfile.TemporaryDirectory(prefix="u3d-rtmask-test-") as tmp:
        img = Path(tmp) / "rect.png"
        encode_png_rgb(img, w, h, bytes(buf))
        m = extract_terrain_mask(img, world_width=100.0, center_xz=(0.0, 0.0), grid_size=32, smooth_passes=0)
        assert m["classCounts"].get("W", 0) > 100
        assert m["classCounts"].get("D", 0) > 50
        assert m["classCounts"].get("G", 0) > 300
        assert not re.search(r"[A-Za-z]:[/\\]|^/", m["sourceImage"]), f"Absolute path leaked: {m['sourceImage']}"
        prev = Path(tmp) / "prev.png"
        render_mask_preview(m, prev, scale=2)
        assert prev.is_file() and prev.stat().st_size > 100

        # Test biome='snow' & custom --palette JSON (snowfield must NOT misclassify as stone 'P'!)
        snow_buf = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                col = (60, 118, 144) if x < 16 else ((154, 148, 140) if 28 <= x <= 36 else (228, 234, 242))
                snow_buf[idx : idx + 3] = bytes(col)
        snow_img = Path(tmp) / "snow.png"
        encode_png_rgb(snow_img, w, h, bytes(snow_buf))
        ms = extract_terrain_mask(snow_img, world_width=100.0, center_xz=(0.0, 0.0), grid_size=32, smooth_passes=0, biome="snow")
        assert ms["classCounts"].get("G", 0) > 300 and ms["classCounts"].get("W", 0) > 100, ms["classCounts"]

        pal_path = Path(tmp) / "pal.json"
        pal_path.write_text(json.dumps({
            "backgroundRGB": [28, 31, 36],
            "prototypes": [{"code": "G", "rgb": [228, 234, 242]}, {"code": "D", "rgb": [154, 148, 140]}, {"code": "W", "rgb": [60, 118, 144]}],
        }), encoding="utf-8")
        mp = extract_terrain_mask(snow_img, world_width=100.0, center_xz=(0.0, 0.0), grid_size=32, smooth_passes=0, palette_path=pal_path)
        assert mp["classCounts"].get("G", 0) > 300 and mp["classCounts"].get("D", 0) > 50, mp["classCounts"]

        # Verify steppe & jungle presets classify cleanly
        assert classify_pixel(152, 162, 90, biome="steppe") == "G"
        assert classify_pixel(164, 138, 96, biome="steppe") == "D"
        assert classify_pixel(36, 68, 42, biome="jungle") == "M"
        assert classify_pixel(48, 110, 98, biome="jungle") == "W"
    print("PASS rectified_to_terrain_mask self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", type=Path, help="Raw reference PNG (with --calib) or already-rectified PNG")
    parser.add_argument("--calib", type=Path, default=None, help="Solved camera-calibration.json for clean grid-free warping")
    parser.add_argument("--world-width", type=float, default=360.0)
    parser.add_argument("--center-xz", type=str, default="0,0")
    parser.add_argument("--grid", type=int, default=256)
    parser.add_argument("--smooth", type=int, default=1)
    parser.add_argument("--biome", choices=["temperate", "autumn", "snow", "desert", "steppe", "jungle", "urban"], default="temperate", help="Built-in biome color classifier preset (default temperate)")
    parser.add_argument("--palette", type=Path, default=None, help="Custom biome RGB prototype palette JSON (overrides --biome)")
    parser.add_argument("--bg-rgb", type=str, default=None, help="Optional editor backdrop RGB to treat as '.' void, e.g. '73,73,73'")
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--out-png", type=Path, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.image or not args.image.is_file():
        parser.error("Provide a valid image path or --self-test")

    cx, cz = (float(v) for v in args.center_xz.split(","))
    bg_rgb = tuple(int(v) for v in args.bg_rgb.split(",")) if args.bg_rgb else None
    mask = extract_terrain_mask(
        args.image, args.world_width, (cx, cz),
        grid_size=args.grid, smooth_passes=args.smooth, calib_path=args.calib, bg_rgb=bg_rgb,
        biome=args.biome, palette_path=args.palette,
    )
    if args.out_png:
        render_mask_preview(mask, args.out_png, scale=2)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(mask, indent=2), encoding="utf-8")

    summary = {k: v for k, v in mask.items() if k != "rowsBottomUp"}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
