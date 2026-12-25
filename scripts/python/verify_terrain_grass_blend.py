#!/usr/bin/env python3
"""
Quantitative Terrain-to-Grass Chromatic Blend & Intentional Coverage Self-QA Auditor.

Compares paired same-camera renders:
  - <terrain_only.png> (Terrain with drawTreesAndFoliage / grass details OFF)
  - <with_grass.png>   (Terrain with grass & botanical details ON)

Computes exact objective metrics on every pixel where grass rendered (|on - off| > threshold):
  1. coveragePct       : % of visible frame pixels occupied by grass (catches over-carpeting OR invisible grass)
  2. meanLumaDelta     : Signed brightness shift (grass - underlying terrain, 0..255) — catches glowing neon (+25+)
                         or dark pasted-stamp (-25-) contrast cliffs!
  3. p90AbsLumaDelta   : 90th-percentile absolute luminance mismatch across grass pixels
  4. meanHueDeltaDeg   : Mean circular hue shift (degrees, excluding high-chroma floral petals) — proves grass blends
                         harmoniously with the TerrainLayer palette underneath!
  5. clashPixelPct     : % of grass pixels exhibiting harsh unblended clash (|ΔL| > 34 and not a small flower bloom)
  6. Optional --out-heatmap <png> : 3-panel visual audit (Terrain OFF | Grass ON | Chromatic Blend Heatmap:
     Green = seamless |ΔL|<=18, Cyan/Gold = soft sunlit/floral accent, Red = harsh unblended clash!).

Zero external pip dependencies (pure stdlib PNG loader/writer via crop_ref).
"""
import argparse
import json
import math
import struct
import tempfile
import zlib
from pathlib import Path
from typing import Dict, Tuple

from crop_ref import encode_png_rgb, load_rgb_any


def _rgb_to_hsv_deg(r: int, g: int, b: int) -> Tuple[float, float, float]:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx = max(rf, gf, bf)
    mn = min(rf, gf, bf)
    df = mx - mn
    if df < 1e-6:
        h = 0.0
    elif mx == rf:
        h = (60.0 * ((gf - bf) / df) + 360.0) % 360.0
    elif mx == gf:
        h = (60.0 * ((bf - rf) / df) + 120.0) % 360.0
    else:
        h = (60.0 * ((rf - gf) / df) + 240.0) % 360.0
    s = 0.0 if mx < 1e-6 else (df / mx)
    return h, s, mx


def _circ_hue_diff(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return 360.0 - d if d > 180.0 else d


def audit_terrain_grass_blend(
    off_path: Path,
    on_path: Path,
    diff_thresh: float = 6.5,
    max_abs_luma_delta: float = 20.0,
    max_hue_delta_deg: float = 18.0,
    max_clash_pct: float = 8.0,
    min_coverage_pct: float = 1.0,
    max_coverage_pct: float = 42.0,
    out_heatmap: Path = None,
) -> Dict:
    w1, h1, rgb_off = load_rgb_any(off_path)
    w2, h2, rgb_on = load_rgb_any(on_path)
    if (w1, h1) != (w2, h2):
        raise ValueError(f"Dimension mismatch: {w1}x{h1} vs {w2}x{h2}")

    w, h = w1, h1
    n = w * h
    grass_px = 0
    luma_deltas = []
    abs_luma_deltas = []
    hue_deltas = []
    clash_px = 0
    floral_px = 0

    hm_rgb = bytearray(n * 3) if out_heatmap is not None else None

    for i in range(n):
        k = i * 3
        r0, g0, b0 = rgb_off[k], rgb_off[k + 1], rgb_off[k + 2]
        r1, g1, b1 = rgb_on[k], rgb_on[k + 1], rgb_on[k + 2]
        dr = abs(r1 - r0)
        dg = abs(g1 - g0)
        db = abs(b1 - b0)
        dist = math.sqrt((dr * dr + dg * dg + db * db) / 3.0)

        if hm_rgb is not None:
            # Desaturated dark base for untouched pixels
            base_l = int(0.299 * r0 + 0.587 * g0 + 0.114 * b0)
            hm_rgb[k] = base_l // 2
            hm_rgb[k + 1] = base_l // 2
            hm_rgb[k + 2] = base_l // 2

        if dist < diff_thresh:
            continue

        h0, s0, _ = _rgb_to_hsv_deg(r0, g0, b0)
        h1, s1, _ = _rgb_to_hsv_deg(r1, g1, b1)
        dh = _circ_hue_diff(h1, h0)

        # Skip grass tips silhouetted in front of non-terrain backgrounds (cyan lake water or neutral grey/dark walls/woodpiles)
        # so the blend metric measures strictly grass-to-TerrainLayer chromatic harmony!
        is_water_bg = (b0 > r0 + 14 and g0 > r0 + 10)
        is_neutral_struct_bg = (s0 < 0.16)
        if is_water_bg or is_neutral_struct_bg:
            if hm_rgb is not None:
                hm_rgb[k : k + 3] = bytes([110, 145, 165])  # Muted slate-blue = silhouette over non-terrain object/water
            continue

        grass_px += 1
        l0 = 0.299 * r0 + 0.587 * g0 + 0.114 * b0
        l1 = 0.299 * r1 + 0.587 * g1 + 0.114 * b1
        dl = l1 - l0
        adl = abs(dl)
        luma_deltas.append(dl)
        abs_luma_deltas.append(adl)

        # Detect intentional warm floral blossoms (yellow/pink/rose accents) so they aren't falsely flagged as clashes
        is_flower = (r1 > g1 * 1.05 and s1 > 0.28) or (r1 > 165 and g1 > 140 and b1 < 110 and s1 > 0.35)
        if is_flower:
            floral_px += 1
        else:
            hue_deltas.append(dh)

        is_clash = (not is_flower) and (adl > 32.0 or (dh > 32.0 and s1 > 0.20))
        if is_clash:
            clash_px += 1

        if hm_rgb is not None:
            if is_flower:
                hm_rgb[k : k + 3] = bytes([245, 210, 70])     # Gold = intentional floral accent
            elif is_clash:
                hm_rgb[k : k + 3] = bytes([235, 55, 50])      # Red = harsh unblended contrast/hue clash
            elif adl <= 18.0 and dh <= 18.0:
                hm_rgb[k : k + 3] = bytes([62, 205, 92])      # Green = seamless terrain-layer blend!
            else:
                hm_rgb[k : k + 3] = bytes([90, 200, 215])     # Cyan = moderate sunlit highlight/shade

    coverage_pct = (grass_px / float(max(1, n))) * 100.0
    mean_luma_delta = (sum(luma_deltas) / len(luma_deltas)) if luma_deltas else 0.0
    mean_abs_luma = (sum(abs_luma_deltas) / len(abs_luma_deltas)) if abs_luma_deltas else 0.0
    sorted_abs = sorted(abs_luma_deltas)
    p90_abs_luma = sorted_abs[int(0.90 * (len(sorted_abs) - 1))] if sorted_abs else 0.0
    mean_hue_delta = (sum(hue_deltas) / len(hue_deltas)) if hue_deltas else 0.0
    clash_pct = (clash_px / float(max(1, grass_px))) * 100.0
    floral_pct = (floral_px / float(max(1, grass_px))) * 100.0

    issues = []
    if coverage_pct < min_coverage_pct:
        issues.append(f"LOW_COVERAGE ({coverage_pct:.2f}% < {min_coverage_pct}%)")
    if coverage_pct > max_coverage_pct:
        issues.append(f"OVER_CARPETED ({coverage_pct:.2f}% > {max_coverage_pct}%)")
    if abs(mean_luma_delta) > max_abs_luma_delta:
        issues.append(f"LUMA_SHIFT ({mean_luma_delta:+.1f} exceeds +/-{max_abs_luma_delta})")
    if mean_hue_delta > max_hue_delta_deg:
        issues.append(f"HUE_CLASH ({mean_hue_delta:.1f}deg > {max_hue_delta_deg}deg)")
    if clash_pct > max_clash_pct:
        issues.append(f"HARSH_CLASH_PIXELS ({clash_pct:.1f}% > {max_clash_pct}%)")

    if out_heatmap is not None and hm_rgb is not None:
        # Assemble 3-column horizontal audit strip: [Terrain OFF | Grass ON | Blend Heatmap]
        # Downsample 2x if width > 800 to keep sheet crisp & compact
        step = 2 if w > 800 else 1
        sw, sh = w // step, h // step
        out_w, out_h = sw * 3, sh
        sheet = bytearray(out_w * out_h * 3)
        panels = [rgb_off, rgb_on, hm_rgb]
        for y in range(sh):
            sy = y * step
            for x in range(sw):
                sx = x * step
                src_i = (sy * w + sx) * 3
                for pi, pbuf in enumerate(panels):
                    dst_i = (y * out_w + (pi * sw + x)) * 3
                    sheet[dst_i : dst_i + 3] = pbuf[src_i : src_i + 3]
        encode_png_rgb(out_heatmap, out_w, out_h, bytes(sheet))

    return {
        "passed": len(issues) == 0,
        "coveragePct": round(coverage_pct, 2),
        "grassPixels": grass_px,
        "meanLumaDelta": round(mean_luma_delta, 2),
        "meanAbsLumaDelta": round(mean_abs_luma, 2),
        "p90AbsLumaDelta": round(p90_abs_luma, 2),
        "meanHueDeltaDeg": round(mean_hue_delta, 2),
        "clashPixelPct": round(clash_pct, 2),
        "floralAccentPct": round(floral_pct, 2),
        "issues": issues,
        "heatmap": str(out_heatmap) if out_heatmap else None,
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-grass-blend-test-") as tmp:
        td = Path(tmp)
        w, h = 64, 64
        base = bytearray(w * h * 3)
        good = bytearray(w * h * 3)
        bad = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                k = (y * w + x) * 3
                base[k : k + 3] = bytes([96, 118, 56])
                if 16 <= x < 36 and 16 <= y < 36:
                    # Seamless harmonious grass (within +-14 luma, <8 deg hue)
                    good[k : k + 3] = bytes([88, 108, 48])
                    # Neon glowing cyan-lime clash (should FAIL!)
                    bad[k : k + 3] = bytes([185, 235, 165])
                else:
                    good[k : k + 3] = bytes([96, 118, 56])
                    bad[k : k + 3] = bytes([96, 118, 56])
        p_off, p_good, p_bad = td / "off.png", td / "good.png", td / "bad.png"
        encode_png_rgb(p_off, w, h, bytes(base))
        encode_png_rgb(p_good, w, h, bytes(good))
        encode_png_rgb(p_bad, w, h, bytes(bad))
        r_good = audit_terrain_grass_blend(p_off, p_good, out_heatmap=td / "hm.png")
        assert r_good["passed"], f"Expected good blend to pass: {r_good}"
        assert (td / "hm.png").exists(), "Heatmap strip not created"
        r_bad = audit_terrain_grass_blend(p_off, p_bad)
        assert not r_bad["passed"] and any("LUMA_SHIFT" in s or "HARSH_CLASH" in s for s in r_bad["issues"]), f"Expected neon clash to fail: {r_bad}"
    print("PASS verify_terrain_grass_blend self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terrain_off", nargs="?", type=Path, help="Render with Terrain Details OFF")
    parser.add_argument("terrain_on", nargs="?", type=Path, help="Render with Terrain Details ON (same camera)")
    parser.add_argument("--out-heatmap", type=Path, default=None, help="Output 3-panel blend audit heatmap PNG")
    parser.add_argument("--max-luma-delta", type=float, default=20.0)
    parser.add_argument("--max-hue-delta", type=float, default=18.0)
    parser.add_argument("--max-clash-pct", type=float, default=8.0)
    parser.add_argument("--max-coverage-pct", type=float, default=42.0)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.terrain_off or not args.terrain_on:
        parser.error("Provide terrain_off and terrain_on PNGs (or --self-test).")
    res = audit_terrain_grass_blend(
        args.terrain_off, args.terrain_on,
        max_abs_luma_delta=args.max_luma_delta,
        max_hue_delta_deg=args.max_hue_delta,
        max_clash_pct=args.max_clash_pct,
        max_coverage_pct=args.max_coverage_pct,
        out_heatmap=args.out_heatmap,
    )
    print(json.dumps(res, indent=2))
    if not res["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
