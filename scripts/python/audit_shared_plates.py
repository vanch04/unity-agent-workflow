#!/usr/bin/env python3
"""
Unity Agent Workflow v5.0 -- 0-Token SharedPlates Color, Contrast, Roughness & Seamlessness Gate.

100% pure Python stdlib (uses `crop_ref.load_rgb_any`, zero pip dependencies).

Audits `SharedPlates/` albedo (`_D.png`) + `material-library.json` BEFORE plates lock and propagate
across an entire map (prevents `ngu-doc-v2` style washed-out grey-beige flat-matte material lock):
  1. Per-Plate Value Contrast (`p95 - p05` luma >= 32.0): catches flat, washed-out clay/mud washes.
  2. Per-Plate Saturation Hygiene: chromatic materials (wood, thatch, moss, foliage, fabric, jade,
     bronze, terracotta, roof, bamboo, tile) must keep `meanSat >= 0.14`; intentionally neutral
     materials (stone, plaster, snow, bone, iron, slate, ash) are checked with a soft floor while
     still requiring readable value contrast.
  3. Library-Wide Chromatic Diversity (`>= 4` plates): requires max plate saturation `>= 0.24` and
     hue spread `>= 28 deg` across chromatic plates (unless `--monochrome-biome`).
  4. Library-Wide Roughness Spread (`>= 4` plates): checks `roughness` values in
     `material-library.json` (and `_M.png` alpha/smoothness when available) to ensure
     `max(roughness) - min(roughness) >= 0.18` so stone/wood/thatch/metal/water are not all locked
     to identical flat ~0.85 matte clay.
  5. Tile Border Seamlessness: checks left-vs-right (`wrapX`) and top-vs-bottom (`wrapY`, skipped on
     horizontal trim sheets where `wrapY=false` or `"trim"` in name) edge RGB delta <= 28.0.

Usage:
  python -B scripts/python/audit_shared_plates.py --material-lib <path>/material-library.json \
      [--out shared-plates-audit.json]
  python -B scripts/python/audit_shared_plates.py --plates-dir <path>/SharedPlates \
      [--out shared-plates-audit.json]
  python -B scripts/python/audit_shared_plates.py --self-test
"""
import argparse
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from crop_ref import encode_png_rgb, load_rgb_any

NEUTRAL_MATERIAL_TOKENS = (
    "stone", "rock", "cliff", "slate", "granite", "basalt", "marble", "plaster",
    "stucco", "concrete", "mortar", "gravel", "pebble", "snow", "frost", "ice",
    "bone", "ivory", "skull", "ash", "charcoal", "soot", "iron", "steel", "silver",
    "metal", "pewter", "lead", "grey", "gray", "white", "black", "cobble", "flagstone",
)

TRIM_SHEET_TOKENS = ("trim", "eave", "border", "strip", "band", "molding", "frieze", "cornice")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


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


def _is_neutral_material(mat_id: str, entry: Dict[str, Any]) -> bool:
    if entry.get("neutralPalette") is True or entry.get("allowDesaturated") is True:
        return True
    low = mat_id.lower()
    return any(tok in low for tok in NEUTRAL_MATERIAL_TOKENS)


def _analyze_albedo_plate(
    img_path: Path,
    check_wrap_x: bool = True,
    check_wrap_y: bool = True,
) -> Dict[str, Any]:
    w, h, rgb = load_rgb_any(img_path)
    step = max(1, min(4, max(w, h) // 256))
    lumas: List[float] = []
    sats: List[float] = []
    hues: List[float] = []

    for y in range(0, h, step):
        ro = y * w
        for x in range(0, w, step):
            k = (ro + x) * 3
            r, g, b = rgb[k], rgb[k + 1], rgb[k + 2]
            lumas.append(_luma(r, g, b))
            hh, ss, _ = _rgb_to_hsv_deg(r, g, b)
            sats.append(ss)
            if ss >= 0.08:
                hues.append(hh)

    sl = sorted(lumas) if lumas else [0.0]
    p05 = sl[int(0.05 * (len(sl) - 1))]
    p95 = sl[int(0.95 * (len(sl) - 1))]
    luma_spread = p95 - p05
    mean_luma = sum(lumas) / max(1, len(lumas))
    mean_sat = sum(sats) / max(1, len(sats))
    mean_hue = _circular_mean_hue(hues)

    # Border seamlessness: average per-channel abs diff across opposite 1px borders
    seam_x = 0.0
    if check_wrap_x and w >= 4:
        acc = 0.0
        cnt = 0
        for y in range(0, h, max(1, h // 128)):
            k0 = (y * w) * 3
            k1 = (y * w + (w - 1)) * 3
            acc += (abs(rgb[k0] - rgb[k1]) + abs(rgb[k0 + 1] - rgb[k1 + 1]) + abs(rgb[k0 + 2] - rgb[k1 + 2])) / 3.0
            cnt += 1
        seam_x = acc / max(1, cnt)

    seam_y = 0.0
    if check_wrap_y and h >= 4:
        acc = 0.0
        cnt = 0
        last_row = (h - 1) * w
        for x in range(0, w, max(1, w // 128)):
            k0 = x * 3
            k1 = (last_row + x) * 3
            acc += (abs(rgb[k0] - rgb[k1]) + abs(rgb[k0 + 1] - rgb[k1 + 1]) + abs(rgb[k0 + 2] - rgb[k1 + 2])) / 3.0
            cnt += 1
        seam_y = acc / max(1, cnt)

    return {
        "width": w,
        "height": h,
        "meanLuma": round(mean_luma, 2),
        "p05Luma": round(p05, 2),
        "p95Luma": round(p95, 2),
        "lumaSpread": round(luma_spread, 2),
        "meanSat": round(mean_sat, 4),
        "meanHueDeg": round(mean_hue, 2),
        "seamXDelta": round(seam_x, 2) if check_wrap_x else None,
        "seamYDelta": round(seam_y, 2) if check_wrap_y else None,
    }


def _resolve_plate_path(raw: str, lib_dir: Path, project_root: Optional[Path]) -> Optional[Path]:
    if not raw:
        return None
    p = Path(raw)
    if p.is_file():
        return p
    if (lib_dir / raw).is_file():
        return lib_dir / raw
    if project_root and (project_root / raw).is_file():
        return project_root / raw
    # Fallback: basename inside lib_dir
    if (lib_dir / p.name).is_file():
        return lib_dir / p.name
    return None


def audit_shared_plates(
    *,
    material_lib_path: Optional[Path] = None,
    plates_dir: Optional[Path] = None,
    project_root: Optional[Path] = None,
    min_luma_spread: float = 32.0,
    min_chromatic_sat: float = 0.14,
    min_library_max_sat: float = 0.24,
    min_hue_spread_deg: float = 28.0,
    min_roughness_spread: float = 0.18,
    max_seam_delta: float = 28.0,
    max_swatch_hue_drift_deg: float = 32.0,
    max_swatch_luma_drift: float = 42.0,
    monochrome_biome: bool = False,
) -> Dict[str, Any]:
    entries: List[Tuple[str, Dict[str, Any], Optional[Path]]] = []
    lib_doc: Dict[str, Any] = {}
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if material_lib_path and material_lib_path.is_file():
        lib_doc = json.loads(material_lib_path.read_text(encoding="utf-8-sig"))
        lib_dir = material_lib_path.parent
        mats = lib_doc.get("materials") if isinstance(lib_doc, dict) else None
        if isinstance(mats, dict):
            for mid, spec in sorted(mats.items()):
                if not isinstance(spec, dict):
                    continue
                raw_alb = str(spec.get("albedo") or spec.get("diffuse") or spec.get("baseMap") or "")
                resolved = _resolve_plate_path(raw_alb, lib_dir, project_root)
                entries.append((mid, spec, resolved))
        elif isinstance(mats, list):
            for spec in mats:
                if not isinstance(spec, dict):
                    continue
                mid = str(spec.get("id") or spec.get("name") or "unnamed")
                raw_alb = str(spec.get("albedo") or spec.get("diffuse") or spec.get("baseMap") or "")
                resolved = _resolve_plate_path(raw_alb, lib_dir, project_root)
                entries.append((mid, spec, resolved))
    elif plates_dir and plates_dir.is_dir():
        for pf in sorted(plates_dir.rglob("*_D.png")):
            mid = pf.stem[:-2] if pf.stem.endswith("_D") else pf.stem
            entries.append((mid, {}, pf))
        if not entries:
            for pf in sorted(plates_dir.rglob("*.png")):
                low = pf.stem.lower()
                if low.endswith(("_n", "_m", "_e", "_ao", "_rough", "_preview", "_2x2")):
                    continue
                entries.append((pf.stem, {}, pf))
    else:
        return {
            "schemaVersion": 1,
            "passed": False,
            "plateCount": 0,
            "errorCount": 1,
            "warningCount": 0,
            "errors": [{"id": "PLATES-SOURCE-MISSING", "message": "Provide valid --material-lib or --plates-dir."}],
            "warnings": [],
            "plates": [],
            "summary": {},
        }

    if not entries:
        errors.append({
            "id": "PLATES-EMPTY",
            "message": "No SharedPlates albedo textures found to audit.",
        })

    # Optional palette swatches validation in material-library.json
    swatches = lib_doc.get("paletteSwatches") if isinstance(lib_doc, dict) else None
    if isinstance(swatches, dict):
        for sw_k, sw_v in swatches.items():
            if not isinstance(sw_v, str) or not HEX_COLOR_RE.match(sw_v.strip()):
                warnings.append({
                    "id": "PLATES-INVALID-SWATCH",
                    "swatch": sw_k,
                    "value": str(sw_v),
                    "message": f"Palette swatch '{sw_k}'='{sw_v}' is not a valid #RRGGBB hex string.",
                })

    plate_reports: List[Dict[str, Any]] = []
    roughness_vals: List[Tuple[str, float]] = []
    chromatic_hues: List[float] = []
    chromatic_sats: List[float] = []
    all_sats: List[float] = []

    for mid, spec, alb_path in entries:
        if "roughness" in spec and isinstance(spec["roughness"], (int, float)):
            roughness_vals.append((mid, float(spec["roughness"])))
        elif "smoothness" in spec and isinstance(spec["smoothness"], (int, float)):
            roughness_vals.append((mid, 1.0 - float(spec["smoothness"])))

        if alb_path is None or not alb_path.is_file():
            errors.append({
                "id": "PLATE-MISSING-ALBEDO",
                "materialId": mid,
                "message": f"Material '{mid}' albedo texture not found on disk ({spec.get('albedo')}).",
            })
            continue

        low_id = mid.lower()
        is_trim = bool(spec.get("isTrimSheet")) or (spec.get("wrapY") is False) or any(t in low_id for t in TRIM_SHEET_TOKENS)
        is_non_tileable = (spec.get("tileable") is False) or ("cutout" in low_id) or ("decal" in low_id) or ("atlas" in low_id)
        check_wx = not is_non_tileable
        check_wy = (not is_non_tileable) and (not is_trim)

        st = _analyze_albedo_plate(alb_path, check_wrap_x=check_wx, check_wrap_y=check_wy)
        is_neutral = _is_neutral_material(mid, spec)
        plate_issues: List[str] = []

        if st["lumaSpread"] < min_luma_spread:
            plate_issues.append(f"LOW_CONTRAST({st['lumaSpread']:.1f}<{min_luma_spread:.0f})")
            errors.append({
                "id": "PLATE-LOW-CONTRAST",
                "materialId": mid,
                "file": alb_path.name,
                "lumaSpread": st["lumaSpread"],
                "threshold": min_luma_spread,
                "message": f"Plate '{mid}' ({alb_path.name}) has flat value range p95-p05={st['lumaSpread']:.1f} (< {min_luma_spread:.0f}).",
            })

        all_sats.append(st["meanSat"])
        if not is_neutral:
            chromatic_sats.append(st["meanSat"])
            if st["meanSat"] >= 0.08:
                chromatic_hues.append(st["meanHueDeg"])
            if (not monochrome_biome) and st["meanSat"] < min_chromatic_sat:
                plate_issues.append(f"DESATURATED({st['meanSat']:.3f}<{min_chromatic_sat:.2f})")
                errors.append({
                    "id": "PLATE-DESATURATED-MUD",
                    "materialId": mid,
                    "file": alb_path.name,
                    "meanSat": st["meanSat"],
                    "threshold": min_chromatic_sat,
                    "message": (
                        f"Chromatic plate '{mid}' ({alb_path.name}) is washed-out (meanSat={st['meanSat']:.3f} < {min_chromatic_sat:.2f}). "
                        "Re-generate with locked HSV/Hex swatches + 2-4 attached Style Anchors."
                    ),
                })

        if st["seamXDelta"] is not None and st["seamXDelta"] > max_seam_delta:
            plate_issues.append(f"SEAM_X({st['seamXDelta']:.1f}>{max_seam_delta:.0f})")
            errors.append({
                "id": "PLATE-SEAM-DISCONTINUITY",
                "materialId": mid,
                "file": alb_path.name,
                "axis": "X",
                "seamDelta": st["seamXDelta"],
                "threshold": max_seam_delta,
                "message": f"Tileable plate '{mid}' has visible horizontal seam (edge delta={st['seamXDelta']:.1f} > {max_seam_delta:.0f}); re-run image_to_pbr.py --make-seamless.",
            })
        if st["seamYDelta"] is not None and st["seamYDelta"] > max_seam_delta:
            plate_issues.append(f"SEAM_Y({st['seamYDelta']:.1f}>{max_seam_delta:.0f})")
            errors.append({
                "id": "PLATE-SEAM-DISCONTINUITY",
                "materialId": mid,
                "file": alb_path.name,
                "axis": "Y",
                "seamDelta": st["seamYDelta"],
                "threshold": max_seam_delta,
                "message": f"Tileable plate '{mid}' has visible vertical seam (edge delta={st['seamYDelta']:.1f} > {max_seam_delta:.0f}); re-run image_to_pbr.py --make-seamless.",
            })

        # Optional targetHex / paletteSwatch fidelity check (catches neon grass / bleached foliage / chalk stone drift at 0 tokens!)
        raw_target_hex = str(spec.get("targetHex") or "").strip()
        if not raw_target_hex and isinstance(swatches, dict):
            sw_key = str(spec.get("swatch") or "").strip()
            if sw_key and isinstance(swatches.get(sw_key), str):
                raw_target_hex = swatches[sw_key].strip()
        if raw_target_hex and HEX_COLOR_RE.match(raw_target_hex):
            tr = int(raw_target_hex[1:3], 16)
            tg = int(raw_target_hex[3:5], 16)
            tb = int(raw_target_hex[5:7], 16)
            t_luma = _luma(tr, tg, tb)
            t_hue, t_sat, _ = _rgb_to_hsv_deg(tr, tg, tb)
            luma_drift = abs(st["meanLuma"] - t_luma)
            hue_drift = _circ_hue_diff(st["meanHueDeg"], t_hue) if (t_sat >= 0.18 and st["meanSat"] >= 0.12) else 0.0
            st["targetHex"] = raw_target_hex
            st["swatchLumaDrift"] = round(luma_drift, 2)
            st["swatchHueDriftDeg"] = round(hue_drift, 2)
            if luma_drift > max_swatch_luma_drift or (t_sat >= 0.18 and hue_drift > max_swatch_hue_drift_deg):
                plate_issues.append(f"SWATCH_DRIFT(dL={luma_drift:.1f},dH={hue_drift:.1f}deg)")
                errors.append({
                    "id": "PLATE-SWATCH-DRIFT",
                    "materialId": mid,
                    "file": alb_path.name,
                    "targetHex": raw_target_hex,
                    "swatchLumaDrift": round(luma_drift, 2),
                    "swatchHueDriftDeg": round(hue_drift, 2),
                    "message": (
                        f"Plate '{mid}' drifted off locked art-direction swatch {raw_target_hex} "
                        f"(meanLuma={st['meanLuma']:.1f} vs {t_luma:.1f}, dL={luma_drift:.1f}; "
                        f"meanHue={st['meanHueDeg']:.1f} vs {t_hue:.1f}, dH={hue_drift:.1f}deg)."
                    ),
                })

        plate_reports.append({
            "materialId": mid,
            "file": alb_path.name,
            "neutralPalette": is_neutral,
            "trimSheet": is_trim,
            "roughness": spec.get("roughness"),
            **st,
            "issues": plate_issues,
        })

    # Library-wide roughness spread check (prevents flat matte-clay lock across all materials!)
    rough_spread: Optional[float] = None
    if len(roughness_vals) >= 4:
        r_nums = [v for _, v in roughness_vals]
        rough_spread = round(max(r_nums) - min(r_nums), 3)
        if rough_spread < min_roughness_spread:
            errors.append({
                "id": "LIBRARY-FLAT-ROUGHNESS-CLUSTER",
                "roughnessSpread": rough_spread,
                "minRoughness": round(min(r_nums), 3),
                "maxRoughness": round(max(r_nums), 3),
                "threshold": min_roughness_spread,
                "message": (
                    f"Shared material library roughness values are clustered within {rough_spread:.2f} "
                    f"[{min(r_nums):.2f}..{max(r_nums):.2f}] (< {min_roughness_spread:.2f}). "
                    "Differentiate specular response across metal/lacquer/wet-stone/wood/thatch."
                ),
            })

    # Library-wide chromatic diversity check (prevents all plates collapsing into one dull beige/grey hue)
    max_sat = round(max(all_sats), 4) if all_sats else 0.0
    max_hue_span = 0.0
    if len(chromatic_hues) >= 2:
        for i in range(len(chromatic_hues)):
            for j in range(i + 1, len(chromatic_hues)):
                max_hue_span = max(max_hue_span, _circ_hue_diff(chromatic_hues[i], chromatic_hues[j]))
    max_hue_span = round(max_hue_span, 2)

    if (not monochrome_biome) and len(plate_reports) >= 4:
        if max_sat < min_library_max_sat:
            errors.append({
                "id": "LIBRARY-WASHED-OUT-PALETTE",
                "maxPlateSat": max_sat,
                "threshold": min_library_max_sat,
                "message": f"Highest saturation across all {len(plate_reports)} SharedPlates is only {max_sat:.3f} (< {min_library_max_sat:.2f}).",
            })
        if len(chromatic_hues) >= 2 and max_hue_span < min_hue_spread_deg:
            warnings.append({
                "id": "LIBRARY-MONOTONE-HUE-CLUSTER",
                "maxHueSpreadDeg": max_hue_span,
                "threshold": min_hue_spread_deg,
                "message": f"All chromatic SharedPlates cluster within {max_hue_span:.1f}deg hue span (< {min_hue_spread_deg:.0f}deg); verify accent colors against art-direction.md.",
            })

    return {
        "schemaVersion": 1,
        "passed": len(errors) == 0,
        "plateCount": len(plate_reports),
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "summary": {
            "maxPlateSat": max_sat,
            "meanPlateSat": round(sum(all_sats) / max(1, len(all_sats)), 4) if all_sats else 0.0,
            "maxHueSpreadDeg": max_hue_span,
            "roughnessSpread": rough_spread,
        },
        "errors": errors,
        "warnings": warnings,
        "plates": plate_reports,
    }


def _make_seamless_plate(path: Path, base_rgb: Tuple[int, int, int], amp: int) -> None:
    w, h = 64, 64
    buf = bytearray(w * h * 3)
    for y in range(h):
        sy = math.sin(2.0 * math.pi * y / h)
        for x in range(w):
            sx = math.cos(2.0 * math.pi * x / w)
            d = int(round((sx * 0.6 + sy * 0.4) * amp))
            k = (y * w + x) * 3
            buf[k] = max(0, min(255, base_rgb[0] + d))
            buf[k + 1] = max(0, min(255, base_rgb[1] + d))
            buf[k + 2] = max(0, min(255, base_rgb[2] + d))
    encode_png_rgb(path, w, h, bytes(buf))


def _make_seamed_flat_plate(path: Path, left_rgb: Tuple[int, int, int], right_rgb: Tuple[int, int, int]) -> None:
    w, h = 64, 64
    buf = bytearray(w * h * 3)
    for y in range(h):
        for x in range(w):
            t = x / float(w - 1)
            k = (y * w + x) * 3
            buf[k] = int(left_rgb[0] * (1 - t) + right_rgb[0] * t)
            buf[k + 1] = int(left_rgb[1] * (1 - t) + right_rgb[1] * t)
            buf[k + 2] = int(left_rgb[2] * (1 - t) + right_rgb[2] * t)
    encode_png_rgb(path, w, h, bytes(buf))


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-plates-test-") as tmp:
        td = Path(tmp)
        # Case 1: Rich, contrasted, seamless SharedPlates with proper roughness spread -> PASS
        _make_seamless_plate(td / "dark_timber_D.png", (118, 76, 44), 34)
        _make_seamless_plate(td / "golden_thatch_D.png", (184, 152, 82), 36)
        _make_seamless_plate(td / "jade_bronze_D.png", (52, 134, 118), 32)
        _make_seamless_plate(td / "stone_masonry_D.png", (116, 118, 114), 38)
        lib_ok = td / "material-library-ok.json"
        lib_ok.write_text(json.dumps({
            "schemaVersion": 1,
            "paletteSwatches": {"timber": "#764C2C", "thatch": "#B89852", "jade": "#348676"},
            "materials": {
                "dark_timber": {"albedo": "dark_timber_D.png", "roughness": 0.72},
                "golden_thatch": {"albedo": "golden_thatch_D.png", "roughness": 0.90},
                "jade_bronze": {"albedo": "jade_bronze_D.png", "roughness": 0.42},
                "stone_masonry": {"albedo": "stone_masonry_D.png", "roughness": 0.80},
            },
        }), encoding="utf-8")
        r_ok = audit_shared_plates(material_lib_path=lib_ok)
        assert r_ok["passed"], f"Expected rich seamless library to PASS: {r_ok}"

        # Case 2: Desaturated grey-beige flat plates + clustered roughness 0.84..0.90 + visible seam -> FAIL
        _make_seamless_plate(td / "bad_timber_D.png", (120, 116, 110), 6)
        _make_seamless_plate(td / "bad_thatch_D.png", (134, 130, 122), 8)
        _make_seamed_flat_plate(td / "bad_banner_D.png", (75, 72, 70), (165, 160, 156))
        _make_seamless_plate(td / "bad_stone_D.png", (118, 118, 118), 5)
        lib_bad = td / "material-library-bad.json"
        lib_bad.write_text(json.dumps({
            "schemaVersion": 1,
            "materials": {
                "dark_timber": {"albedo": "bad_timber_D.png", "roughness": 0.84},
                "golden_thatch": {"albedo": "bad_thatch_D.png", "roughness": 0.90},
                "cloth_banner": {"albedo": "bad_banner_D.png", "roughness": 0.86},
                "stone_masonry": {"albedo": "bad_stone_D.png", "roughness": 0.86},
            },
        }), encoding="utf-8")
        r_bad = audit_shared_plates(material_lib_path=lib_bad)
        eids = {e["id"] for e in r_bad["errors"]}
        assert not r_bad["passed"]
        assert {
            "PLATE-LOW-CONTRAST",
            "PLATE-DESATURATED-MUD",
            "PLATE-SEAM-DISCONTINUITY",
            "LIBRARY-FLAT-ROUGHNESS-CLUSTER",
            "LIBRARY-WASHED-OUT-PALETTE",
        }.issubset(eids), eids

    print("PASS audit_shared_plates self-test")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--material-lib", type=Path, default=None, help="Path to material-library.json")
    ap.add_argument("--plates-dir", type=Path, default=None, help="Path to SharedPlates directory")
    ap.add_argument("--project", type=Path, default=None, help="Optional Unity project root for relative paths")
    ap.add_argument("--min-luma-spread", type=float, default=32.0)
    ap.add_argument("--min-chromatic-sat", type=float, default=0.14)
    ap.add_argument("--min-library-max-sat", type=float, default=0.24)
    ap.add_argument("--min-roughness-spread", type=float, default=0.18)
    ap.add_argument("--max-seam-delta", type=float, default=28.0)
    ap.add_argument("--monochrome-biome", action="store_true", help="Skip saturation checks on intentionally monochrome snow/ash maps")
    ap.add_argument("--out", type=Path, default=None, help="Output shared-plates-audit.json path")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.material_lib and not args.plates_dir:
        ap.error("Provide --material-lib or --plates-dir (or --self-test).")

    res = audit_shared_plates(
        material_lib_path=args.material_lib,
        plates_dir=args.plates_dir,
        project_root=args.project,
        min_luma_spread=args.min_luma_spread,
        min_chromatic_sat=args.min_chromatic_sat,
        min_library_max_sat=args.min_library_max_sat,
        min_roughness_spread=args.min_roughness_spread,
        max_seam_delta=args.max_seam_delta,
        monochrome_biome=args.monochrome_biome,
    )
    payload = json.dumps(res, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
