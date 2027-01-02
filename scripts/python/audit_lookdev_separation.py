#!/usr/bin/env python3
"""
Unity Agent Workflow v5.0 -- 0-Token Environment Look-Dev & Water/Shore/Terrain Separation Gate.

100% pure Python stdlib (uses `crop_ref.load_rgb_any` / `encode_png_rgb`, zero pip dependencies).

Prevents washed-out flat lighting, missing environment shaders, and murky olive-grey water soup
BEFORE Stage 2 asset generation unlocks (`step-03-shader-lookdev-gate`):
  1. Mandatory 3-Shader Environment Pack Presence (when `--shader-audit` or `--shaders-dir` is given):
     Verifies all 3 stylized environment shader families exist (or are referenced cleanly):
       - Water (`URP_MobileStylizedWater` / `*Water*.shader`)
       - Weathered Architecture (`URP_MobileWeatheredArch` / `*WeatheredArch*.shader`)
       - Ortho-Safe Mist (`URP_MobileOrthoSafeMist` / `*Mist*.shader`)
  2. Water vs. Shore vs. Terrain Chromatic & Luminance Separation (`--image <render.png>`):
     - Supports explicit normalized ROIs (`--water-roi`, `--shore-roi`, `--terrain-roi` as `x,y,w,h` in 0..1)
       for any exotic biome (lava, crimson swamp, dark ice), OR automatic HSV/boundary segmentation
       (cool/emerald/teal/azure water cluster + morphological 4px shore boundary ring + land terrain).
     - Enforces:
       * `waterMeanSat >= min_water_sat` (default 0.16 — rejects dead murky grey-brown mud water)
       * `waterTerrainRgbDist >= min_rgb_dist` (default 26.0) AND (`waterTerrainHueDeltaDeg >= 20.0`
         OR `waterTerrainLumaDelta >= 16.0`) — proves clear visual separation between water & terrain
       * `shoreContrastDelta >= min_shore_contrast` (default 14.0) — proves legible shoreline/foam band
       * `frameDynamicRange >= min_dynamic_range` (default 65.0, p95 - p05 luma) — proves directional
         sun shadows & ACES contrast (rejects flat ungraded ambient wash).
  3. Optional `--out-visual <png>` 2-panel audit strip (Input | Water=Cyan / Shore=White / Terrain=Green).

Usage:
  python -B scripts/python/audit_lookdev_separation.py --image lookdev-overview.png \
      [--shader-audit shader-audit.json] [--water-roi 0.1,0.5,0.2,0.2] \
      [--shore-roi 0.3,0.5,0.1,0.1] [--terrain-roi 0.5,0.2,0.3,0.3] \
      [--out lookdev-separation.json] [--out-visual lookdev-separation-audit.png]
  python -B scripts/python/audit_lookdev_separation.py --self-test
"""
import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from crop_ref import encode_png_rgb, load_rgb_any

MANDATORY_SHADER_FAMILIES = {
    "water": ("stylizedwater", "swampwater", "mobilewater", "water"),
    "weathered_arch": ("weatheredarch", "archweather", "weathered"),
    "ortho_mist": ("orthosafemist", "driftingmist", "mist", "fogsheet"),
}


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


def _luma(r: int, g: int, b: int) -> float:
    return 0.299 * r + 0.587 * g + 0.114 * b


def _circ_hue_diff(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return 360.0 - d if d > 180.0 else d


def _circular_mean_hue(hues: Sequence[float]) -> float:
    if not hues:
        return 0.0
    sx = sum(math.cos(math.radians(h)) for h in hues)
    sy = sum(math.sin(math.radians(h)) for h in hues)
    if abs(sx) < 1e-6 and abs(sy) < 1e-6:
        return 0.0
    return (math.degrees(math.atan2(sy, sx)) + 360.0) % 360.0


def _parse_roi(raw: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    if not raw:
        return None
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"ROI must have 4 comma-separated floats (x,y,w,h in 0..1), got: {raw}")
    return parts[0], parts[1], parts[2], parts[3]


def _check_mandatory_shaders(
    shader_audit_path: Optional[Path],
    shaders_dirs: Sequence[Path],
    require_water: bool = True,
) -> Dict[str, Any]:
    names: List[str] = []
    if shader_audit_path and shader_audit_path.is_file():
        try:
            doc = json.loads(shader_audit_path.read_text(encoding="utf-8-sig"))
            for row in (doc.get("files") or []):
                if isinstance(row, dict):
                    names.append(str(row.get("shaderName") or ""))
                    names.append(str(row.get("file") or ""))
            for extra in (doc.get("boundShaders") or doc.get("availableShaders") or []):
                names.append(str(extra))
        except Exception:
            pass
    for d in shaders_dirs:
        if d.is_dir():
            for sf in d.rglob("*.shader"):
                names.append(sf.stem)
                names.append(sf.name)
    norm = [n.lower().replace("_", "").replace("-", "").replace(" ", "") for n in names if n]

    found: Dict[str, bool] = {}
    missing: List[str] = []
    for fam, tokens in MANDATORY_SHADER_FAMILIES.items():
        if fam == "water" and not require_water:
            found[fam] = True
            continue
        hit = any(any(tok in n for tok in tokens) for n in norm)
        found[fam] = hit
        if not hit:
            missing.append(fam)
    return {
        "checked": bool(shader_audit_path or shaders_dirs),
        "found": found,
        "missing": missing,
    }


def _collect_roi_stats(
    rgb: bytes,
    w: int,
    h: int,
    roi: Tuple[float, float, float, float],
    step: int,
    mask_buf: Optional[bytearray],
    tag_color: Tuple[int, int, int],
) -> Dict[str, Any]:
    x0 = max(0, min(w - 1, int(roi[0] * w)))
    y0 = max(0, min(h - 1, int(roi[1] * h)))
    x1 = max(x0 + 1, min(w, int((roi[0] + roi[2]) * w)))
    y1 = max(y0 + 1, min(h, int((roi[1] + roi[3]) * h)))
    rs, gs, bs, lumas, sats, hues = [], [], [], [], [], []
    for y in range(y0, y1, step):
        row_off = y * w
        for x in range(x0, x1, step):
            k = (row_off + x) * 3
            r, g, b = rgb[k], rgb[k + 1], rgb[k + 2]
            rs.append(r)
            gs.append(g)
            bs.append(b)
            lumas.append(_luma(r, g, b))
            hh, ss, _ = _rgb_to_hsv_deg(r, g, b)
            sats.append(ss)
            if ss >= 0.08:
                hues.append(hh)
            if mask_buf is not None:
                mask_buf[k : k + 3] = bytes(tag_color)
    return _summarize_pixels(rs, gs, bs, lumas, sats, hues)


def _summarize_pixels(
    rs: List[int],
    gs: List[int],
    bs: List[int],
    lumas: List[float],
    sats: List[float],
    hues: List[float],
) -> Dict[str, Any]:
    cnt = len(lumas)
    if cnt == 0:
        return {
            "pixelCount": 0,
            "meanRgb": [0.0, 0.0, 0.0],
            "meanLuma": 0.0,
            "p90Luma": 0.0,
            "meanSat": 0.0,
            "meanHueDeg": 0.0,
        }
    sl = sorted(lumas)
    return {
        "pixelCount": cnt,
        "meanRgb": [
            round(sum(rs) / cnt, 2),
            round(sum(gs) / cnt, 2),
            round(sum(bs) / cnt, 2),
        ],
        "meanLuma": round(sum(lumas) / cnt, 2),
        "p90Luma": round(sl[int(0.90 * (cnt - 1))], 2),
        "meanSat": round(sum(sats) / cnt, 4),
        "meanHueDeg": round(_circular_mean_hue(hues), 2),
    }


def _auto_segment_regions(
    rgb: bytes,
    w: int,
    h: int,
    water_hue_min: float,
    water_hue_max: float,
    out_mask: Optional[bytearray],
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], List[float]]:
    """Downsampled 2D segmentation into Water, Shore (morphological boundary ring), and Terrain."""
    step = max(1, min(4, max(w, h) // 360))
    gw = max(1, (w + step - 1) // step)
    gh = max(1, (h + step - 1) // step)
    # Labels: 0=neutral/excluded, 1=water, 2=terrain, 3=shore
    labels = bytearray(gw * gh)
    all_lumas: List[float] = []

    for gy in range(gh):
        sy = min(h - 1, gy * step)
        row_off = sy * w
        for gx in range(gw):
            sx = min(w - 1, gx * step)
            k = (row_off + sx) * 3
            r, g, b = rgb[k], rgb[k + 1], rgb[k + 2]
            lum = _luma(r, g, b)
            all_lumas.append(lum)
            hh, ss, vv = _rgb_to_hsv_deg(r, g, b)
            idx = gy * gw + gx
            # Ignore pure-black letterbox / border UI chrome
            if vv < 0.06:
                labels[idx] = 0
                continue
            # Water candidate: within water hue band (jade-turquoise/cyan/azure/blue) with blue dominance over red
            in_water_hue = (
                (water_hue_min <= hh <= water_hue_max)
                if water_hue_min <= water_hue_max
                else (hh >= water_hue_min or hh <= water_hue_max)
            )
            if in_water_hue and ss >= 0.14 and b >= r + 8 and (g >= r + 8 or b >= g):
                labels[idx] = 1
            elif ss >= 0.08 and lum >= 22.0 and lum <= 232.0:
                # Vegetative / earth / timber / rock terrain candidate
                labels[idx] = 2
            else:
                labels[idx] = 0

    # Derive Shore ring: non-water pixels within 2 grid cells of a water pixel (catches foam & wet bank!)
    shore_flags = bytearray(gw * gh)
    for gy in range(gh):
        for gx in range(gw):
            idx = gy * gw + gx
            if labels[idx] == 1:
                continue
            near_w = False
            for dy in (-2, -1, 0, 1, 2):
                ny = gy + dy
                if ny < 0 or ny >= gh:
                    continue
                for dx in (-2, -1, 0, 1, 2):
                    nx = gx + dx
                    if 0 <= nx < gw and labels[ny * gw + nx] == 1:
                        near_w = True
                        break
                if near_w:
                    break
            if near_w:
                shore_flags[idx] = 1

    buckets: Dict[str, Tuple[List[int], List[int], List[int], List[float], List[float], List[float]]] = {
        "water": ([], [], [], [], [], []),
        "shore": ([], [], [], [], [], []),
        "terrain": ([], [], [], [], [], []),
    }

    for gy in range(gh):
        sy = min(h - 1, gy * step)
        row_off = sy * w
        for gx in range(gw):
            sx = min(w - 1, gx * step)
            k = (row_off + sx) * 3
            r, g, b = rgb[k], rgb[k + 1], rgb[k + 2]
            idx = gy * gw + gx
            lbl = labels[idx]
            if shore_flags[idx]:
                bname = "shore"
                col = (245, 245, 245)
            elif lbl == 1:
                bname = "water"
                col = (35, 215, 230)
            elif lbl == 2:
                bname = "terrain"
                col = (72, 185, 82)
            else:
                bname = ""
                col = (36, 40, 46)

            if bname:
                lum = _luma(r, g, b)
                hh, ss, _ = _rgb_to_hsv_deg(r, g, b)
                br, bg, bb, bl, bs, bh = buckets[bname]
                br.append(r)
                bg.append(g)
                bb.append(b)
                bl.append(lum)
                bs.append(ss)
                if ss >= 0.08:
                    bh.append(hh)
            if out_mask is not None:
                # Paint corresponding block on visualization buffer
                for py in range(sy, min(h, sy + step)):
                    po = py * w
                    for px in range(sx, min(w, sx + step)):
                        pk = (po + px) * 3
                        out_mask[pk : pk + 3] = bytes(col)

    return (
        _summarize_pixels(*buckets["water"]),
        _summarize_pixels(*buckets["shore"]),
        _summarize_pixels(*buckets["terrain"]),
        all_lumas,
    )


def audit_lookdev_separation(
    image_path: Path,
    *,
    shader_audit_path: Optional[Path] = None,
    shaders_dirs: Sequence[Path] = (),
    require_water: bool = True,
    water_roi: Optional[Tuple[float, float, float, float]] = None,
    shore_roi: Optional[Tuple[float, float, float, float]] = None,
    terrain_roi: Optional[Tuple[float, float, float, float]] = None,
    water_hue_min: float = 155.0,
    water_hue_max: float = 245.0,
    min_water_sat: float = 0.16,
    min_terrain_sat: float = 0.18,
    min_water_terrain_rgb_dist: float = 26.0,
    min_hue_delta_deg: float = 20.0,
    min_luma_delta: float = 16.0,
    min_shore_contrast: float = 14.0,
    min_dynamic_range: float = 72.0,
    min_p95_luma: float = 125.0,
    min_p05_luma: float = 30.0,
    max_crushed_black_pct: float = 3.5,
    neutral_biome: bool = False,
    night_mode: bool = False,
    out_visual: Optional[Path] = None,
) -> Dict[str, Any]:
    w, h, rgb = load_rgb_any(image_path)
    mask_buf = bytearray(w * h * 3) if out_visual is not None else None
    if mask_buf is not None:
        # Dark base for unselected regions in ROI mode
        for i in range(w * h):
            k = i * 3
            lv = int(_luma(rgb[k], rgb[k + 1], rgb[k + 2]) * 0.35)
            mask_buf[k : k + 3] = bytes((lv, lv, lv))

    all_lumas: List[float] = []
    if water_roi and terrain_roi:
        step = max(1, min(4, max(w, h) // 360))
        water_st = _collect_roi_stats(rgb, w, h, water_roi, step, mask_buf, (35, 215, 230))
        terrain_st = _collect_roi_stats(rgb, w, h, terrain_roi, step, mask_buf, (72, 185, 82))
        if shore_roi:
            shore_st = _collect_roi_stats(rgb, w, h, shore_roi, step, mask_buf, (245, 245, 245))
        else:
            shore_st = _summarize_pixels([], [], [], [], [], [])
        for y in range(0, h, step):
            ro = y * w
            for x in range(0, w, step):
                k = (ro + x) * 3
                all_lumas.append(_luma(rgb[k], rgb[k + 1], rgb[k + 2]))
        mode = "explicit_roi"
    else:
        water_st, shore_st, terrain_st, all_lumas = _auto_segment_regions(
            rgb, w, h, water_hue_min, water_hue_max, mask_buf
        )
        mode = "auto_segment"

    sl = sorted(all_lumas) if all_lumas else [0.0]
    p05 = sl[int(0.05 * (len(sl) - 1))]
    p95 = sl[int(0.95 * (len(sl) - 1))]
    dyn_range = round(p95 - p05, 2)
    crushed_black_pct = round(100.0 * sum(1 for lv in sl if lv < 25.0) / max(1, len(sl)), 2)

    wr, wg, wb = water_st["meanRgb"]
    tr, tg, tb = terrain_st["meanRgb"]
    wt_rgb_dist = round(math.sqrt((wr - tr) ** 2 + (wg - tg) ** 2 + (wb - tb) ** 2), 2)
    wt_luma_delta = round(abs(water_st["meanLuma"] - terrain_st["meanLuma"]), 2)
    wt_hue_delta = round(_circ_hue_diff(water_st["meanHueDeg"], terrain_st["meanHueDeg"]), 2)

    if shore_st["pixelCount"] > 0:
        shore_contrast = round(
            max(
                abs(shore_st["meanLuma"] - water_st["meanLuma"]),
                abs(shore_st["p90Luma"] - water_st["meanLuma"]),
                abs(shore_st["meanLuma"] - terrain_st["meanLuma"]),
            ),
            2,
        )
    else:
        shore_contrast = 0.0

    shader_check = _check_mandatory_shaders(shader_audit_path, shaders_dirs, require_water=require_water)

    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if shader_check["checked"] and shader_check["missing"]:
        errors.append({
            "id": "LOOKDEV-MISSING-MANDATORY-SHADERS",
            "missing": shader_check["missing"],
            "message": (
                f"Missing mandatory Stage 1 environment shader family(ies): {', '.join(shader_check['missing'])}. "
                "Bind URP_MobileStylizedWater, URP_MobileWeatheredArch, and URP_MobileOrthoSafeMist before Stage 2."
            ),
        })

    eff_dyn_range = min_dynamic_range * (0.72 if night_mode else 1.0)
    if dyn_range < eff_dyn_range:
        errors.append({
            "id": "LOOKDEV-FLAT-LIGHTING",
            "frameDynamicRange": dyn_range,
            "threshold": round(eff_dyn_range, 1),
            "message": (
                f"Frame luminance dynamic range (p95-p05) is only {dyn_range:.1f} (< {eff_dyn_range:.1f}). "
                "Enable ACES Tonemapping + Directional Sun Shadows and separate sunlit vs. shaded values."
            ),
        })

    if (not night_mode) and p95 < min_p95_luma:
        errors.append({
            "id": "LOOKDEV-UNDEREXPOSED-HIGHLIGHTS",
            "p95Luma": round(p95, 2),
            "threshold": min_p95_luma,
            "message": (
                f"Daylight frame p95 luminance is only {p95:.1f} (< {min_p95_luma:.1f}) -- lacks directional sunlit highlights / ACES exposure."
            ),
        })

    if (not night_mode) and (crushed_black_pct > max_crushed_black_pct or p05 < min_p05_luma):
        errors.append({
            "id": "LOOKDEV-CRUSHED-BLACK-SHADOWS",
            "crushedBlackPct": crushed_black_pct,
            "maxCrushedBlackPct": max_crushed_black_pct,
            "p05Luma": round(p05, 2),
            "minP05Luma": min_p05_luma,
            "message": (
                f"Daylight frame has crushed-black shadows (crushedBlackPct={crushed_black_pct:.2f}% > {max_crushed_black_pct:.1f}% "
                f"or p05Luma={p05:.1f} < {min_p05_luma:.1f}) -- dirty ink-black cast shadows / over-dark grading. "
                "Lower sun.shadowStrength (0.50..0.68), raise chromatic ambientSky/Ground fill, remove negative SMH shadow offsets & excessive contrast (>14) over ACES, and fix double-darkened _BaseColor materials."
            ),
        })

    if (not neutral_biome) and terrain_st["pixelCount"] >= 12 and terrain_st["meanSat"] < min_terrain_sat:
        errors.append({
            "id": "LOOKDEV-DESATURATED-TERRAIN",
            "terrainMeanSat": terrain_st["meanSat"],
            "threshold": min_terrain_sat,
            "message": (
                f"Terrain/architecture mean saturation is only {terrain_st['meanSat']:.3f} (< {min_terrain_sat:.2f}) -- "
                "reads as washed-out grey/beige mud (calibrate SharedPlates & TerrainLayer swatches before Stage 2)."
            ),
        })

    if require_water:
        total_sampled = max(1, len(all_lumas))
        water_coverage_pct = round(100.0 * water_st["pixelCount"] / total_sampled, 2)
        if water_st["pixelCount"] < 12 or (mode == "auto_segment" and water_coverage_pct < 0.8):
            errors.append({
                "id": "LOOKDEV-NO-DISTINGUISHABLE-WATER",
                "waterPixels": water_st["pixelCount"],
                "waterCoveragePct": water_coverage_pct,
                "message": (
                    f"Could not detect luminous stylized water region ({water_coverage_pct:.2f}% of frame). "
                    "Water appears murky/desaturated/muddy or absent; bind URP_MobileStylizedWater with clear depth color separation."
                ),
            })
        else:
            if water_st["meanSat"] < min_water_sat:
                errors.append({
                    "id": "LOOKDEV-MURKY-WATER-SAT",
                    "waterMeanSat": water_st["meanSat"],
                    "threshold": min_water_sat,
                    "message": (
                        f"Water mean saturation is {water_st['meanSat']:.3f} (< {min_water_sat:.2f}) -- reads as flat grey/muddy soup."
                    ),
                })
            if terrain_st["pixelCount"] >= 12:
                sep_ok = (wt_rgb_dist >= min_water_terrain_rgb_dist) and (
                    wt_hue_delta >= min_hue_delta_deg or wt_luma_delta >= min_luma_delta
                )
                if not sep_ok:
                    errors.append({
                        "id": "LOOKDEV-WATER-TERRAIN-COLLAPSE",
                        "waterTerrainRgbDist": wt_rgb_dist,
                        "waterTerrainHueDeltaDeg": wt_hue_delta,
                        "waterTerrainLumaDelta": wt_luma_delta,
                        "message": (
                            f"Water vs. Terrain separation too weak (RGB dist={wt_rgb_dist:.1f}, "
                            f"dHue={wt_hue_delta:.1f}deg, dLuma={wt_luma_delta:.1f}). "
                            "Separate shallow water tint from terrain bank hue/value."
                        ),
                    })
            if shore_st["pixelCount"] >= 6 and shore_contrast < min_shore_contrast:
                warnings.append({
                    "id": "LOOKDEV-WEAK-SHORE-CONTRAST",
                    "shoreContrastDelta": shore_contrast,
                    "threshold": min_shore_contrast,
                    "message": (
                        f"Shoreline/foam contrast is low ({shore_contrast:.1f} < {min_shore_contrast:.1f}); "
                        "increase _FoamStrength/_FoamWidth or warm bank-to-water value transition."
                    ),
                })
    else:
        water_coverage_pct = 0.0

    if out_visual is not None and mask_buf is not None:
        ds = 2 if w > 800 else 1
        sw, sh = w // ds, h // ds
        out_w, out_h = sw * 2, sh
        sheet = bytearray(out_w * out_h * 3)
        for y in range(sh):
            sy = y * ds
            for x in range(sw):
                sx = x * ds
                si = (sy * w + sx) * 3
                d0 = (y * out_w + x) * 3
                d1 = (y * out_w + sw + x) * 3
                sheet[d0 : d0 + 3] = rgb[si : si + 3]
                sheet[d1 : d1 + 3] = mask_buf[si : si + 3]
        out_visual.parent.mkdir(parents=True, exist_ok=True)
        encode_png_rgb(out_visual, out_w, out_h, bytes(sheet))

    return {
        "schemaVersion": 1,
        "passed": len(errors) == 0,
        "mode": mode,
        "requireWater": require_water,
        "image": image_path.name,
        "mandatoryShaders": shader_check,
        "metrics": {
            "frameDynamicRange": dyn_range,
            "p05Luma": round(p05, 2),
            "p95Luma": round(p95, 2),
            "crushedBlackPct": crushed_black_pct,
            "waterCoveragePct": water_coverage_pct,
            "waterMeanLuma": water_st["meanLuma"],
            "waterMeanSat": water_st["meanSat"],
            "waterMeanHueDeg": water_st["meanHueDeg"],
            "terrainMeanLuma": terrain_st["meanLuma"],
            "terrainMeanSat": terrain_st["meanSat"],
            "terrainMeanHueDeg": terrain_st["meanHueDeg"],
            "shoreMeanLuma": shore_st["meanLuma"],
            "shoreP90Luma": shore_st["p90Luma"],
            "waterTerrainRgbDist": wt_rgb_dist,
            "waterTerrainLumaDelta": wt_luma_delta,
            "waterTerrainHueDeltaDeg": wt_hue_delta,
            "shoreContrastDelta": shore_contrast,
        },
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "visualAudit": str(out_visual) if out_visual else None,
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-lookdev-test-") as tmp:
        td = Path(tmp)
        w, h = 96, 96

        # Case 1: Luminous turquoise water + crisp white foam shore + emerald/ochre terrain + directional shadow contrast
        good = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                k = (y * w + x) * 3
                if x < 34:
                    good[k : k + 3] = bytes((52, 178, 168))      # Aquamarine shallow water
                elif x < 38:
                    good[k : k + 3] = bytes((232, 240, 236))     # Shoreline foam ring
                elif x < 64:
                    good[k : k + 3] = bytes((142, 128, 74))      # Warm ochre bank
                elif y < 48:
                    good[k : k + 3] = bytes((72, 126, 58))       # Sunlit emerald turf
                else:
                    good[k : k + 3] = bytes((28, 44, 34))        # Deep directional shadow
        p_good = td / "good.png"
        encode_png_rgb(p_good, w, h, bytes(good))

        sh_ok = td / "shader-audit-ok.json"
        sh_ok.write_text(json.dumps({
            "passed": True,
            "files": [
                {"file": "URP_MobileStylizedWater.shader", "shaderName": "UnityAgentWorkflow/URP_MobileStylizedWater"},
                {"file": "URP_MobileWeatheredArch.shader", "shaderName": "UnityAgentWorkflow/URP_MobileWeatheredArch"},
                {"file": "URP_MobileOrthoSafeMist.shader", "shaderName": "UnityAgentWorkflow/URP_MobileOrthoSafeMist"},
            ],
        }), encoding="utf-8")

        r_good = audit_lookdev_separation(
            p_good,
            shader_audit_path=sh_ok,
            out_visual=td / "good_vis.png",
        )
        assert r_good["passed"], f"Expected luminous lookdev to PASS: {r_good}"
        assert (td / "good_vis.png").is_file()

        # Case 2: Murky olive-grey flat water + washed-out flat grey terrain + missing mandatory shaders -> FAIL!
        bad = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                k = (y * w + x) * 3
                if x < 40:
                    bad[k : k + 3] = bytes((98, 102, 92))        # Murky olive-grey water soup
                else:
                    bad[k : k + 3] = bytes((112, 114, 102))      # Flat washed-out olive-grey terrain
        p_bad = td / "bad.png"
        encode_png_rgb(p_bad, w, h, bytes(bad))
        sh_bad = td / "shader-audit-bad.json"
        sh_bad.write_text(json.dumps({"passed": True, "files": []}), encoding="utf-8")

        r_bad = audit_lookdev_separation(p_bad, shader_audit_path=sh_bad)
        err_ids = {e["id"] for e in r_bad["errors"]}
        assert not r_bad["passed"]
        assert {"LOOKDEV-MISSING-MANDATORY-SHADERS", "LOOKDEV-FLAT-LIGHTING", "LOOKDEV-NO-DISTINGUISHABLE-WATER"}.issubset(err_ids), err_ids

        # Case 3: Explicit ROI mode catches murky grey water even when forced into water_roi
        r_roi_bad = audit_lookdev_separation(
            p_bad,
            water_roi=(0.05, 0.1, 0.3, 0.8),
            terrain_roi=(0.55, 0.1, 0.35, 0.8),
        )
        roi_ids = {e["id"] for e in r_roi_bad["errors"]}
        assert not r_roi_bad["passed"]
        assert {"LOOKDEV-MURKY-WATER-SAT", "LOOKDEV-WATER-TERRAIN-COLLAPSE"}.issubset(roi_ids), roi_ids

        # Case 4: Crushed-black shadows in daylight mode MUST FAIL with LOOKDEV-CRUSHED-BLACK-SHADOWS (passes in night_mode)
        crushed = bytearray(good)
        for y in range(60, h):
            for x in range(40, w):
                k = (y * w + x) * 3
                crushed[k : k + 3] = bytes((8, 10, 9))
        p_crushed = td / "crushed.png"
        encode_png_rgb(p_crushed, w, h, bytes(crushed))
        r_crushed = audit_lookdev_separation(p_crushed, shader_audit_path=sh_ok)
        cr_ids = {e["id"] for e in r_crushed["errors"]}
        assert not r_crushed["passed"]
        assert "LOOKDEV-CRUSHED-BLACK-SHADOWS" in cr_ids, cr_ids
        r_night = audit_lookdev_separation(p_crushed, shader_audit_path=sh_ok, night_mode=True)
        assert r_night["passed"], f"Expected night_mode to allow dark shadows: {r_night}"

    print("PASS audit_lookdev_separation self-test")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, help="Stage 1/step-03 lookdev render PNG/JPG")
    ap.add_argument("--shader-audit", type=Path, default=None, help="Optional shader-audit.json for 3-shader presence check")
    ap.add_argument("--shaders-dir", action="append", type=Path, default=[], help="Optional shader folder(s) to scan for 3 mandatory shaders")
    ap.add_argument("--no-water", action="store_true", help="Map has no water biome (skip water/shore checks, keep lighting & arch/mist shader checks)")
    ap.add_argument("--water-roi", default=None, help="Optional normalized x,y,w,h water ROI")
    ap.add_argument("--shore-roi", default=None, help="Optional normalized x,y,w,h shoreline ROI")
    ap.add_argument("--terrain-roi", default=None, help="Optional normalized x,y,w,h terrain ROI")
    ap.add_argument("--water-hue-min", type=float, default=155.0)
    ap.add_argument("--water-hue-max", type=float, default=245.0)
    ap.add_argument("--min-water-sat", type=float, default=0.16)
    ap.add_argument("--min-terrain-sat", type=float, default=0.18)
    ap.add_argument("--min-rgb-dist", type=float, default=26.0)
    ap.add_argument("--min-hue-delta", type=float, default=20.0)
    ap.add_argument("--min-luma-delta", type=float, default=16.0)
    ap.add_argument("--min-shore-contrast", type=float, default=14.0)
    ap.add_argument("--min-dynamic-range", type=float, default=72.0)
    ap.add_argument("--min-p95-luma", type=float, default=125.0)
    ap.add_argument("--min-p05-luma", type=float, default=30.0)
    ap.add_argument("--max-crushed-black-pct", type=float, default=3.5)
    ap.add_argument("--neutral-biome", action="store_true", help="Exempt intentionally desaturated snow/ash/monochrome biomes from min-terrain-sat")
    ap.add_argument("--night-mode", action="store_true", help="Relax highlight ceiling for dark/nocturnal lighting")
    ap.add_argument("--out", type=Path, default=None, help="Output lookdev-separation.json path")
    ap.add_argument("--out-visual", type=Path, default=None, help="Optional 2-panel visual audit PNG")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.image or not args.image.is_file():
        ap.error("Provide a valid --image path or --self-test.")

    res = audit_lookdev_separation(
        args.image,
        shader_audit_path=args.shader_audit,
        shaders_dirs=args.shaders_dir,
        require_water=not args.no_water,
        water_roi=_parse_roi(args.water_roi),
        shore_roi=_parse_roi(args.shore_roi),
        terrain_roi=_parse_roi(args.terrain_roi),
        water_hue_min=args.water_hue_min,
        water_hue_max=args.water_hue_max,
        min_water_sat=args.min_water_sat,
        min_terrain_sat=args.min_terrain_sat,
        min_water_terrain_rgb_dist=args.min_rgb_dist,
        min_hue_delta_deg=args.min_hue_delta,
        min_luma_delta=args.min_luma_delta,
        min_shore_contrast=args.min_shore_contrast,
        min_dynamic_range=args.min_dynamic_range,
        min_p95_luma=args.min_p95_luma,
        min_p05_luma=args.min_p05_luma,
        max_crushed_black_pct=args.max_crushed_black_pct,
        neutral_biome=args.neutral_biome,
        night_mode=args.night_mode,
        out_visual=args.out_visual,
    )
    payload = json.dumps(res, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
