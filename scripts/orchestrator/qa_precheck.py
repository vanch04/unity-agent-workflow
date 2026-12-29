#!/usr/bin/env python3
"""
Unity Agent Workflow v4.4 -- Deterministic 0-Token Pre-QA Gate (`qa_precheck.py`).

Runs immediately after staging `<project>/artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/`
and BEFORE invoking AI Blind QA (`agy` CLI or AGY UI `agent()`).

Exit Codes:
  0  : PASS (all deterministic checks passed AND `--static-only` set -> skip AI Blind QA, 0 tokens)
  2  : FAIL (one or more hard deterministic checks failed -> write schema-valid qa-report.json, skip AI Blind QA, 0 tokens)
  10 : PRECHECK_PASS_NEED_VISUAL_QA (all deterministic checks passed -> proceed to Blind QA AI)

Pure Python stdlib (zero third-party dependencies).
"""
import argparse
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VALID_STAGES = (
    "scene-setup",
    "level-layout",
    "asset-library",
    "blender-asset",
    "shader-lookdev",
    "flora-terrain",
    "level-assembly",
)

TIER_MAX_TRIS = {
    "A": 250,
    "B": 1500,
    "C": 12000,
    "D": 25000,
}

EXIT_STATIC_PASS = 0
EXIT_PRECHECK_FAIL = 2
EXIT_NEED_VISUAL_QA = 10


def _make_defect(
    defect_id: str,
    severity: str,
    evidence_image: str,
    region: str,
    observed: str,
    expected: str,
    fix_hint: str,
) -> Dict[str, str]:
    return {
        "id": defect_id,
        "severity": severity,
        "evidenceImage": evidence_image,
        "region": region,
        "observed": observed,
        "expected": expected,
        "fixHint": fix_hint,
    }


def _find_file(
    files: List[Path],
    exact_names: Tuple[str, ...],
    suffixes: Tuple[str, ...] = (),
    exclude_names: Tuple[str, ...] = (),
) -> Optional[Path]:
    low_excl = {n.lower() for n in exclude_names}
    candidates = [f for f in files if f.name.lower() not in low_excl]

    # 1. Exact case-insensitive filename match
    for exact in exact_names:
        target = exact.lower()
        for f in candidates:
            if f.name.lower() == target:
                return f

    # 2. Disambiguated Copy-SandboxItems prefix match (`parent__exact.json`)
    for exact in exact_names:
        tail = "__" + exact.lower()
        for f in candidates:
            if f.name.lower().endswith(tail):
                return f

    # 3. Suffix fallback
    for suf in suffixes:
        s_low = suf.lower()
        for f in candidates:
            if f.name.lower().endswith(s_low):
                return f

    return None


def _load_json_safe(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        raw = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None, f"Expected JSON object in '{path.name}', got {type(data).__name__}."
        return data, None
    except Exception as exc:
        return None, f"Failed to parse JSON '{path.name}': {exc}"


def _as_float(val: Any) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def _as_int(val: Any) -> Optional[int]:
    f = _as_float(val)
    return int(round(f)) if f is not None else None


def _first_present(d: Dict[str, Any], keys: Tuple[str, ...]) -> Any:
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _check_blender_asset(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    stats_file = _find_file(ev_files, ("lod-stats.json",), ("-stats.json",))
    if stats_file is None:
        defects.append(_make_defect(
            "PRE-BLENDER-NO-STATS", "blocker", "none", "qa-sandbox/evidence",
            "Missing lod-stats.json in evidence/.",
            "lod-stats.json emitted by u3d_blender_lib / blender_asset_template.py.",
            "Export asset using scripts/blender/u3d_blender_lib (or blender_asset_template.py) and stage lod-stats.json.",
        ))
        return

    reviewed.append(f"evidence/{stats_file.name}")
    data, err = _load_json_safe(stats_file)
    if err or data is None:
        defects.append(_make_defect(
            "PRE-BLENDER-BAD-JSON", "blocker", stats_file.name, "lod-stats.json",
            err or "Invalid JSON", "Valid lod-stats.json object.",
            "Fix JSON generation in Blender export script.",
        ))
        return

    lods = data.get("lods")
    if not isinstance(lods, list) or len(lods) == 0:
        defects.append(_make_defect(
            "PRE-BLENDER-NO-LODS", "blocker", stats_file.name, "lods",
            "lod-stats.json contains 0 LOD entries.",
            "At least LOD0 (and LOD1/LOD2 for Tier B/C/D) recorded in lods[].",
            "Run u3d_blender_lib.lod_export.build_and_export_lods before staging QA.",
        ))
        return

    lod0_tris = _as_int(lods[0].get("triangles")) if isinstance(lods[0], dict) else None
    tier = str(data.get("tier") or "C").upper()
    max_tris = TIER_MAX_TRIS.get(tier, 12000)
    non_manifold = _as_int(_first_present(data, ("nonManifoldEdges", "nonManifoldCount"))) or 0
    degenerate = _as_int(_first_present(data, ("degenerateFaces", "degenerateCount"))) or 0

    metrics["tier"] = tier
    metrics["lodCount"] = len(lods)
    metrics["lod0Triangles"] = lod0_tris or 0
    metrics["nonManifoldEdges"] = non_manifold
    metrics["degenerateFaces"] = degenerate

    if lod0_tris is None or lod0_tris <= 0:
        defects.append(_make_defect(
            "PRE-BLENDER-EMPTY-LOD0", "blocker", stats_file.name, "lods[0]",
            f"LOD0 triangle count is {lod0_tris}.",
            "LOD0 triangles > 0.",
            "Verify Blender mesh export is non-empty.",
        ))
        return

    if lod0_tris > max_tris:
        defects.append(_make_defect(
            "PRE-BLENDER-TRI-BUDGET", "blocker", stats_file.name, "lods[0].triangles",
            f"LOD0 has {lod0_tris} triangles for Tier {tier}.",
            f"<= {max_tris} triangles for Tier {tier}.",
            "Decimate or re-topologize hero mesh within Tier mobile triangle budget.",
        ))

    if non_manifold > 0:
        defects.append(_make_defect(
            "PRE-BLENDER-NONMANIFOLD", "blocker", stats_file.name, "nonManifoldEdges",
            f"LOD0 has {non_manifold} non-manifold edges.",
            "0 non-manifold edges.",
            "Fix open seams/internal faces in Blender via u3d_blender_lib.mesh_ops.",
        ))

    if degenerate > 0:
        defects.append(_make_defect(
            "PRE-BLENDER-DEGENERATE", "blocker", stats_file.name, "degenerateFaces",
            f"LOD0 has {degenerate} degenerate zero-area faces.",
            "0 degenerate faces.",
            "Run merge-by-distance / dissolve degenerate faces in Blender.",
        ))

    uv_layers = _as_int(data.get("uvLayerCount"))
    zero_uv = _as_int(data.get("zeroAreaUvFaces"))
    if uv_layers is not None:
        metrics["uvLayerCount"] = uv_layers
        if uv_layers <= 0:
            defects.append(_make_defect(
                "PRE-BLENDER-NO-UV", "blocker", stats_file.name, "uvLayerCount",
                "LOD0 has 0 UV layers.",
                ">= 1 UV layer.",
                "Unwrap non-overlapping UVs via u3d_blender_lib.uv_bake.unwrap_non_overlapping.",
            ))
    if zero_uv is not None:
        metrics["zeroAreaUvFaces"] = zero_uv
        if zero_uv > 0:
            defects.append(_make_defect(
                "PRE-BLENDER-ZERO-AREA-UV", "major", stats_file.name, "zeroAreaUvFaces",
                f"LOD0 has {zero_uv} unmapped/zero-area UV face(s) (causes cross-section barcode striping).",
                "0 zero-area UV faces.",
                "Assign planar/bevel UVs to all extruded side faces and re-run mesh_ops.audit_uv_coverage.",
            ))

    # Optional Silhouette IoU / H-W Aspect Drift audit (emitted by overlay_compare.py --out-metrics)
    sil_file = _find_file(ev_files, ("silhouette-metrics.json", "overlay-metrics.json"), ("-metrics.json",))
    if sil_file is not None and sil_file != stats_file:
        reviewed.append(f"evidence/{sil_file.name}")
        sdata, serr = _load_json_safe(sil_file)
        if not serr and sdata is not None:
            iou_val = _as_float(sdata.get("iou"))
            drift_val = _as_float(sdata.get("aspectRatioDriftPct"))
            min_iou = _as_float(sdata.get("minIouThreshold")) or 0.65
            max_drift = _as_float(sdata.get("maxAspectDriftPct")) or 8.0
            if iou_val is not None:
                metrics["silhouetteIou"] = round(iou_val, 4)
                if iou_val < min_iou:
                    defects.append(_make_defect(
                        "PRE-BLENDER-SILHOUETTE-IOU", "major", sil_file.name, "iou",
                        f"Silhouette IoU vs turnaround is {iou_val:.3f}.",
                        f"IoU >= {min_iou:.2f}.",
                        "Match roof height, wing spans, and overall silhouette against Sheet 2A/2B.",
                    ))
            if drift_val is not None:
                metrics["aspectRatioDriftPct"] = round(drift_val, 2)
                if drift_val > max_drift:
                    defects.append(_make_defect(
                        "PRE-BLENDER-ASPECT-DRIFT", "major", sil_file.name, "aspectRatioDriftPct",
                        f"H/W aspect ratio drift vs turnaround is {drift_val:.1f}%.",
                        f"<= {max_drift:.1f}% aspect drift.",
                        "Re-lock sub-band heights with 0.5 m pixel-ruler to match turnaround proportions.",
                    ))

        ov_plinth = _find_file(ev_files, ("overlay-plinth-front.png",), ())
        ov_front = _find_file(ev_files, ("overlay-front.png",), ())
        if ov_plinth is not None and ov_front is not None:
            if (ov_plinth.stat().st_mtime - ov_front.stat().st_mtime) > 60.0:
                defects.append(_make_defect(
                    "PRE-BLENDER-STALE-OVERLAY", "major", ov_front.name, "mtime",
                    f"{ov_front.name} is older than {ov_plinth.name} by >60s (stale overlay risk).",
                    "All overlay-*.png files freshly generated from the clean mannequin-free ortho front render.",
                    "Delete stale overlay-front.png or overwrite it with the clean overlay-plinth-front.png.",
                ))

    if lod0_tris >= 150 and len(lods) < 2:
        defects.append(_make_defect(
            "PRE-BLENDER-MISSING-LOD1", "blocker", stats_file.name, "lods",
            f"Tier {tier} mesh ({lod0_tris} tris) has only {len(lods)} LOD.",
            ">= 2 LOD levels (LOD0 + LOD1) for meshes >= 150 tris.",
            "Generate LOD1 (~38-45%) and LOD2 (~16-20%) via u3d_blender_lib.lod_export.",
        ))

    if lod0_tris > 1200 and len(lods) < 3:
        defects.append(_make_defect(
            "PRE-BLENDER-MISSING-LOD2", "blocker", stats_file.name, "lods",
            f"Hero mesh ({lod0_tris} tris) has only {len(lods)} LOD levels.",
            "3 LOD levels (LOD0, LOD1, LOD2) for meshes > 1,200 tris.",
            "Generate LOD0/LOD1/LOD2 via u3d_blender_lib.lod_export.",
        ))

    if len(lods) >= 2 and lod0_tris >= 150 and isinstance(lods[1], dict):
        lod1_tris = _as_int(lods[1].get("triangles")) or 0
        metrics["lod1Triangles"] = lod1_tris
        max_l1 = math.ceil(lod0_tris * 0.65)
        if lod1_tris <= 0 or lod1_tris > max_l1:
            defects.append(_make_defect(
                "PRE-BLENDER-LOD1-RATIO", "major", stats_file.name, "lods[1].triangles",
                f"LOD1 has {lod1_tris} tris ({(lod1_tris / lod0_tris) * 100:.1f}% of LOD0 {lod0_tris}).",
                f"1..{max_l1} tris (<= 65% of LOD0).",
                "Adjust Decimate ratio for LOD1 to ~0.38-0.45.",
            ))

    if len(lods) >= 3 and lod0_tris > 1200 and isinstance(lods[2], dict):
        lod2_tris = _as_int(lods[2].get("triangles")) or 0
        metrics["lod2Triangles"] = lod2_tris
        max_l2 = math.ceil(lod0_tris * 0.25)
        if lod2_tris <= 0 or lod2_tris > max_l2:
            defects.append(_make_defect(
                "PRE-BLENDER-LOD2-RATIO", "major", stats_file.name, "lods[2].triangles",
                f"LOD2 has {lod2_tris} tris ({(lod2_tris / lod0_tris) * 100:.1f}% of LOD0 {lod0_tris}).",
                f"1..{max_l2} tris (<= 25% of LOD0).",
                "Adjust Decimate ratio for LOD2 to ~0.15-0.20.",
            ))

    if data.get("passed") is False and not defects:
        errs = data.get("errors") or ["lod-stats.json reported passed=false"]
        defects.append(_make_defect(
            "PRE-BLENDER-STATS-FAILED", "blocker", stats_file.name, "passed",
            "; ".join(str(e) for e in errs[:4]),
            "lod-stats.json passed=true.",
            "Resolve all validation errors listed in lod-stats.json.",
        ))


def _check_shader_lookdev(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    audit_file = _find_file(ev_files, ("shader-audit.json",), ("-audit.json",))
    if audit_file is None:
        defects.append(_make_defect(
            "PRE-SHADER-NO-AUDIT", "blocker", "none", "qa-sandbox/evidence",
            "Missing shader-audit.json in evidence/.",
            "shader-audit.json generated by scripts/python/lint_shaders.py or QaCaptureAndInspectTools.cs.",
            "Run lint_shaders.py --out <path>/shader-audit.json and stage it into evidenceFiles.",
        ))
        return

    reviewed.append(f"evidence/{audit_file.name}")
    data, err = _load_json_safe(audit_file)
    if err or data is None:
        defects.append(_make_defect(
            "PRE-SHADER-BAD-JSON", "blocker", audit_file.name, "shader-audit.json",
            err or "Invalid JSON", "Valid shader-audit.json object.",
            "Re-run lint_shaders.py to emit clean JSON.",
        ))
        return

    raw_errors = data.get("errors") if isinstance(data.get("errors"), list) else []
    raw_warnings = data.get("warnings") if isinstance(data.get("warnings"), list) else []
    error_count = _as_int(_first_present(data, ("errorCount", "compileErrors")))
    if error_count is None:
        error_count = len(raw_errors)
    else:
        error_count = max(error_count, len(raw_errors))

    warning_count = _as_int(_first_present(data, ("warningCount", "compileWarnings")))
    if warning_count is None:
        warning_count = len(raw_warnings)
    else:
        warning_count = max(warning_count, len(raw_warnings))

    ortho_violations = _as_int(_first_present(data, ("orthoSafetyViolations", "orthoViolations"))) or 0
    files_list = data.get("files") if isinstance(data.get("files"), list) else []
    unsafe_files = [
        str(item.get("file") or item.get("shaderName") or "unknown")
        for item in files_list
        if isinstance(item, dict) and item.get("orthoSafe") is False
    ]
    if unsafe_files:
        ortho_violations = max(ortho_violations, len(unsafe_files))

    metrics["shaderErrorCount"] = error_count
    metrics["shaderWarningCount"] = warning_count
    metrics["orthoSafetyViolations"] = ortho_violations

    if ortho_violations > 0:
        detail = ", ".join(unsafe_files[:4]) if unsafe_files else f"{ortho_violations} violation(s)"
        defects.append(_make_defect(
            "PRE-SHADER-ORTHO-UNSAFE", "blocker", audit_file.name, "orthoSafetyViolations",
            f"Detected {ortho_violations} Ortho-safety violation(s): {detail}.",
            "0 Ortho-safety violations (depth reads must branch on unity_OrthoParams.w).",
            "Guard SampleSceneDepth/LinearEyeDepth with unity_OrthoParams.w or use URP_MobileOrthoSafeMist.shader.",
        ))

    if error_count > 0:
        sample = "; ".join(
            str(e.get("message") if isinstance(e, dict) else e) for e in raw_errors[:3]
        ) or f"{error_count} error(s)"
        defects.append(_make_defect(
            "PRE-SHADER-ERRORS", "blocker", audit_file.name, "errorCount",
            f"Shader audit reported {error_count} error(s): {sample}.",
            "0 shader compile or lint errors.",
            "Fix shader errors and re-run lint_shaders.py.",
        ))

    if warning_count > 0:
        sample = "; ".join(
            str(w.get("message") if isinstance(w, dict) else w) for w in raw_warnings[:3]
        ) or f"{warning_count} warning(s)"
        defects.append(_make_defect(
            "PRE-SHADER-WARNINGS", "major", audit_file.name, "warningCount",
            f"Shader audit reported {warning_count} warning(s): {sample}.",
            "0 shader warnings (SRP Batcher CBUFFER + multi_compile_instancing clean).",
            "Add CBUFFER_START(UnityPerMaterial) / #pragma multi_compile_instancing and resolve compiler warnings.",
        ))

    if data.get("passed") is False and not defects:
        defects.append(_make_defect(
            "PRE-SHADER-FAILED", "blocker", audit_file.name, "passed",
            "shader-audit.json reported passed=false.",
            "shader-audit.json passed=true.",
            "Inspect shader-audit.json and resolve reported failures.",
        ))


def _check_flora_terrain(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    report_file = _find_file(ev_files, ("grass-report.json",), ("-report.json",))
    if report_file is None:
        defects.append(_make_defect(
            "PRE-FLORA-NO-REPORT", "blocker", "none", "qa-sandbox/evidence",
            "Missing grass-report.json in evidence/.",
            "grass-report.json emitted by FloraAndTerrainTools.PaintDomainWarpedGrassJson.",
            "Run FloraAndTerrainTools.PaintDomainWarpedGrassJson (and verify_terrain_grass_blend.py) and stage grass-report.json.",
        ))
        return

    reviewed.append(f"evidence/{report_file.name}")
    data, err = _load_json_safe(report_file)
    if err or data is None:
        defects.append(_make_defect(
            "PRE-FLORA-BAD-JSON", "blocker", report_file.name, "grass-report.json",
            err or "Invalid JSON", "Valid grass-report.json object.",
            "Fix grass-report.json serialization.",
        ))
        return

    # Optional separate blend report if not merged into grass-report.json
    blend_data: Dict[str, Any] = {}
    if isinstance(data.get("blend"), dict):
        blend_data = data["blend"]
    elif isinstance(data.get("blendAudit"), dict):
        blend_data = data["blendAudit"]
    else:
        for f in ev_files:
            if f != report_file and "blend" in f.name.lower() and f.suffix.lower() == ".json":
                bd, berr = _load_json_safe(f)
                if not berr and bd is not None:
                    reviewed.append(f"evidence/{f.name}")
                    blend_data = bd
                break

    # 1. DetailPrototype engine contract (useInstancing == false, renderMode == "Grass")
    prototypes = data.get("detailPrototypes") or data.get("prototypes")
    if isinstance(prototypes, list) and len(prototypes) > 0:
        instancing_bad = []
        mode_bad = []
        for idx, p in enumerate(prototypes):
            if not isinstance(p, dict):
                continue
            pname = str(p.get("name") or f"proto[{idx}]")
            if p.get("useInstancing") is True:
                instancing_bad.append(pname)
            rm = str(p.get("renderMode") or "")
            if rm and rm.lower() not in ("grass", "detailrendermode.grass"):
                mode_bad.append(f"{pname}={rm}")
        if instancing_bad:
            defects.append(_make_defect(
                "PRE-FLORA-INSTANCING", "blocker", report_file.name, "detailPrototypes.useInstancing",
                f"DetailPrototype(s) have useInstancing=true: {', '.join(instancing_bad[:4])}.",
                "useInstancing=false on all Terrain DetailPrototypes (prevents (0,0,0) starburst).",
                "Set DetailPrototype.useInstancing = false via FloraAndTerrainTools.PaintDomainWarpedGrassJson.",
            ))
        if mode_bad:
            defects.append(_make_defect(
                "PRE-FLORA-RENDERMODE", "blocker", report_file.name, "detailPrototypes.renderMode",
                f"Invalid DetailPrototype renderMode(s): {', '.join(mode_bad[:4])}.",
                "DetailRenderMode.Grass (never VertexLit).",
                "Lock DetailPrototype.renderMode = DetailRenderMode.Grass.",
            ))

    if data.get("useInstancing") is True:
        defects.append(_make_defect(
            "PRE-FLORA-INSTANCING-ROOT", "blocker", report_file.name, "useInstancing",
            "grass-report.json reports useInstancing=true.",
            "useInstancing=false.",
            "Lock useInstancing = false in FloraAndTerrainTools.PaintDomainWarpedGrassJson.",
        ))

    root_rm = data.get("renderMode")
    if root_rm is not None:
        rm_str = str(root_rm)
        metrics["renderMode"] = rm_str
        if rm_str.lower() not in ("grass", "detailrendermode.grass"):
            defects.append(_make_defect(
                "PRE-FLORA-RENDERMODE-ROOT", "blocker", report_file.name, "renderMode",
                f"grass-report.json reports renderMode='{rm_str}'.",
                "renderMode='Grass' (never 'VertexLit').",
                "Switch Terrain DetailPrototypes to DetailRenderMode.Grass.",
            ))

    # 2. Anchored percentage >= 85%
    anchored = _as_float(_first_present(data, ("anchoredPct", "anchoredPercent")))
    if anchored is None and isinstance(data.get("distribution"), dict):
        anchored = _as_float(_first_present(data["distribution"], ("anchoredPct", "anchoredPercent")))
    if anchored is None:
        defects.append(_make_defect(
            "PRE-FLORA-MISSING-ANCHORED", "major", report_file.name, "anchoredPct",
            "Missing anchoredPct in grass-report.json.",
            "anchoredPct >= 85.0.",
            "Emit anchoredPct from FloraAndTerrainTools.PaintDomainWarpedGrassJson.",
        ))
    else:
        metrics["anchoredPct"] = round(anchored, 2)
        if anchored < 85.0:
            defects.append(_make_defect(
                "PRE-FLORA-ANCHORED-LOW", "major", report_file.name, "anchoredPct",
                f"anchoredPct is {anchored:.1f}%.",
                "anchoredPct >= 85.0%.",
                "Anchor grass clusters around trunks/banks/rock edges instead of open-field noise.",
            ))

    # 3. Bridge / boardwalk (>= 0.55 m) & deck (>= 0.45 m) exclusions
    excl = data.get("exclusions") if isinstance(data.get("exclusions"), dict) else data
    bridge_excl = _as_float(_first_present(excl, ("bridgeExclusionMeters", "boardwalkExclusionMeters", "bridgeClearanceMeters")))
    deck_excl = _as_float(_first_present(excl, ("deckExclusionMeters", "deckClearanceMeters")))
    if bridge_excl is not None:
        metrics["bridgeExclusionMeters"] = round(bridge_excl, 3)
        if bridge_excl < 0.55:
            defects.append(_make_defect(
                "PRE-FLORA-BRIDGE-CLEARANCE", "blocker", report_file.name, "bridgeExclusionMeters",
                f"Bridge/boardwalk exclusion is {bridge_excl:.2f} m.",
                ">= 0.55 m bridge/boardwalk clearance.",
                "Increase boardwalkExclusionMeters to >= 0.55 in FloraAndTerrainTools config.",
            ))
    if deck_excl is not None:
        metrics["deckExclusionMeters"] = round(deck_excl, 3)
        if deck_excl < 0.45:
            defects.append(_make_defect(
                "PRE-FLORA-DECK-CLEARANCE", "blocker", report_file.name, "deckExclusionMeters",
                f"Deck exclusion is {deck_excl:.2f} m.",
                ">= 0.45 m deck clearance.",
                "Increase deckExclusionMeters to >= 0.45 in FloraAndTerrainTools config.",
            ))

    # 4. Chromatic blend metrics (verify_terrain_grass_blend.py)
    luma_delta = _as_float(_first_present(blend_data, ("meanLumaDelta",)))
    if luma_delta is None:
        luma_delta = _as_float(_first_present(data, ("meanLumaDelta",)))
    hue_delta = _as_float(_first_present(blend_data, ("meanHueDeltaDeg",)))
    if hue_delta is None:
        hue_delta = _as_float(_first_present(data, ("meanHueDeltaDeg",)))
    clash_pct = _as_float(_first_present(blend_data, ("clashPixelPct",)))
    if clash_pct is None:
        clash_pct = _as_float(_first_present(data, ("clashPixelPct",)))

    if luma_delta is not None:
        metrics["meanLumaDelta"] = round(luma_delta, 2)
        if abs(luma_delta) > 18.0:
            defects.append(_make_defect(
                "PRE-FLORA-LUMA-CLASH", "major", report_file.name, "meanLumaDelta",
                f"|meanLumaDelta| is {abs(luma_delta):.2f} (signed {luma_delta:+.2f}).",
                "|meanLumaDelta| <= 18.0.",
                "Calibrate healthyColor/dryColor or _TerrainColorMap tint to match underlying terrain luminance.",
            ))
    if hue_delta is not None:
        metrics["meanHueDeltaDeg"] = round(hue_delta, 2)
        if hue_delta > 18.0:
            defects.append(_make_defect(
                "PRE-FLORA-HUE-CLASH", "major", report_file.name, "meanHueDeltaDeg",
                f"meanHueDeltaDeg is {hue_delta:.2f} deg.",
                "meanHueDeltaDeg <= 18.0 deg.",
                "Match grass tint hue to underlying TerrainLayer palette.",
            ))
    if clash_pct is not None:
        metrics["clashPixelPct"] = round(clash_pct, 2)
        if clash_pct > 8.0:
            defects.append(_make_defect(
                "PRE-FLORA-CLASH-PCT", "major", report_file.name, "clashPixelPct",
                f"clashPixelPct is {clash_pct:.2f}%.",
                "clashPixelPct <= 8.0%.",
                "Reduce high-contrast grass blade glare and re-run verify_terrain_grass_blend.py.",
            ))

    if data.get("passed") is False and not defects:
        defects.append(_make_defect(
            "PRE-FLORA-REPORT-FAILED", "blocker", report_file.name, "passed",
            "grass-report.json reported passed=false.",
            "grass-report.json passed=true.",
            "Fix reported grass/terrain violations in grass-report.json.",
        ))


def _check_level_assembly(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    budget_file = _find_file(ev_files, ("budget.json",), ("-budget.json", "budget.json"))
    snap_file = _find_file(ev_files, ("playmode-snapshot.json",), ("-snapshot.json",))

    if budget_file is None:
        defects.append(_make_defect(
            "PRE-LEVEL-NO-BUDGET", "blocker", "none", "qa-sandbox/evidence",
            "Missing budget.json in evidence/.",
            "budget.json produced by AuditMobileBudget.cs.",
            "Run AuditMobileBudget.RunJson and stage budget.json in evidenceFiles.",
        ))
    else:
        reviewed.append(f"evidence/{budget_file.name}")
        bdata, berr = _load_json_safe(budget_file)
        if berr or bdata is None:
            defects.append(_make_defect(
                "PRE-LEVEL-BAD-BUDGET", "blocker", budget_file.name, "budget.json",
                berr or "Invalid JSON", "Valid budget.json object.",
                "Re-export budget.json via AuditMobileBudget.RunJson.",
            ))
        else:
            tris = _as_int(_first_present(bdata, ("totalLod0Triangles", "totalTriangles", "lod0Triangles")))
            cap = _as_int(bdata.get("maxSceneLod0Tris")) or 150000
            if tris is not None:
                metrics["totalLod0Triangles"] = tris
                if tris > cap:
                    defects.append(_make_defect(
                        "PRE-LEVEL-TRI-BUDGET", "blocker", budget_file.name, "totalLod0Triangles",
                        f"Scene total LOD0 triangles = {tris}.",
                        f"<= {cap} triangles for active platform budget.",
                        "Reduce dense prop count or tighten LOD0 geometry budgets.",
                    ))
            b_console = _as_int(_first_present(bdata, ("consoleErrors", "consoleErrorCount"))) or 0
            b_shader = _as_int(_first_present(bdata, ("shaderErrors", "shaderErrorCount"))) or 0
            raw_errs = bdata.get("errors") if isinstance(bdata.get("errors"), list) else []
            shader_err_msgs = [
                str(e) for e in raw_errs
                if any(k in str(e).lower() for k in ("shader", "internalerrorshader", "pink", "incompatible built-in"))
            ]
            b_shader = max(b_shader, len(shader_err_msgs))
            metrics["budgetConsoleErrors"] = b_console
            metrics["budgetShaderErrors"] = b_shader
            if b_console > 0:
                defects.append(_make_defect(
                    "PRE-LEVEL-CONSOLE-ERRORS-BUDGET", "blocker", budget_file.name, "consoleErrors",
                    f"budget.json reports {b_console} console error(s).",
                    "0 console errors.",
                    "Resolve all Unity Console errors before QA.",
                ))
            if b_shader > 0:
                defects.append(_make_defect(
                    "PRE-LEVEL-SHADER-ERRORS", "blocker", budget_file.name, "shaderErrors",
                    f"Detected {b_shader} broken/incompatible shader error(s): {'; '.join(shader_err_msgs[:2])}.",
                    "0 shader errors.",
                    "Replace incompatible/pink materials with URP/BIRP package shaders.",
                ))
            if bdata.get("passed") is False and not defects:
                defects.append(_make_defect(
                    "PRE-LEVEL-BUDGET-FAILED", "blocker", budget_file.name, "passed",
                    "; ".join(str(e) for e in raw_errs[:3]) or "budget.json passed=false",
                    "budget.json passed=true.",
                    "Fix all errors reported by AuditMobileBudget.cs.",
                ))

    if snap_file is None:
        defects.append(_make_defect(
            "PRE-LEVEL-NO-SNAPSHOT", "blocker", "none", "qa-sandbox/evidence",
            "Missing playmode-snapshot.json in evidence/.",
            "playmode-snapshot.json produced by SampleSceneProbe.SnapshotJson / Play Mode check.",
            "Run Play Mode probe and stage playmode-snapshot.json in evidenceFiles.",
        ))
    else:
        reviewed.append(f"evidence/{snap_file.name}")
        sdata, serr = _load_json_safe(snap_file)
        if serr or sdata is None:
            defects.append(_make_defect(
                "PRE-LEVEL-BAD-SNAPSHOT", "blocker", snap_file.name, "playmode-snapshot.json",
                serr or "Invalid JSON", "Valid playmode-snapshot.json object.",
                "Re-export playmode-snapshot.json cleanly.",
            ))
        else:
            s_console = _as_int(_first_present(sdata, ("consoleErrors", "errorCount", "consoleErrorCount"))) or 0
            s_shader = _as_int(_first_present(sdata, ("shaderErrors", "shaderErrorCount"))) or 0
            metrics["playmodeConsoleErrors"] = s_console
            metrics["playmodeShaderErrors"] = s_shader
            if s_console > 0:
                defects.append(_make_defect(
                    "PRE-LEVEL-CONSOLE-ERRORS", "blocker", snap_file.name, "consoleErrors",
                    f"Play Mode snapshot reported {s_console} console error(s).",
                    "0 console errors.",
                    "Inspect Unity Console in Play Mode and fix all exceptions/errors.",
                ))
            if s_shader > 0:
                defects.append(_make_defect(
                    "PRE-LEVEL-PLAYMODE-SHADER-ERRORS", "blocker", snap_file.name, "shaderErrors",
                    f"Play Mode snapshot reported {s_shader} shader error(s).",
                    "0 shader errors.",
                    "Fix broken runtime shaders before Play Mode QA.",
                ))
            if sdata.get("passed") is False:
                defects.append(_make_defect(
                    "PRE-LEVEL-PLAYMODE-FAILED", "blocker", snap_file.name, "passed",
                    "playmode-snapshot.json reported passed=false.",
                    "playmode-snapshot.json passed=true.",
                    "Fix Play Mode probe failures (grounding/reset diff/errors).",
                ))

    # Optional: Original Asset Integrity check from ai-asset-report.md
    report_md = _find_file(ev_files, ("ai-asset-report.md",))
    if report_md is not None:
        reviewed.append(f"evidence/{report_md.name}")
        md_text = report_md.read_text(encoding="utf-8-sig", errors="replace")
        m_intact = re.search(r"allOriginalsIntact[`*\s:=]+(true|false)", md_text, re.I)
        if m_intact:
            intact_val = m_intact.group(1).lower() == "true"
            metrics["allOriginalsIntact"] = intact_val
            if not intact_val:
                defects.append(_make_defect(
                    "PRE-LEVEL-ORIGINALS-MUTATED", "blocker", report_md.name, "allOriginalsIntact",
                    "ai-asset-report.md reports allOriginalsIntact=false.",
                    "allOriginalsIntact=true (read-only original artist folders untouched).",
                    "Revert any unauthorized edits outside Assets/_AI_Generated/ and re-run ExportAiAssetReport.cs.",
                ))
        elif re.search(r"originals?\s+mutated|integrity\s*:\s*fail", md_text, re.I):
            metrics["allOriginalsIntact"] = False
            defects.append(_make_defect(
                "PRE-LEVEL-ORIGINALS-MUTATED", "blocker", report_md.name, "integrity",
                "ai-asset-report.md indicates original asset mutation/integrity failure.",
                "allOriginalsIntact=true.",
                "Restore original source assets and re-run ExportAiAssetReport.cs.",
            ))


def _check_scene_setup(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    audit_file = _find_file(ev_files, ("setup-audit.json",), ("setup-audit.json", "hc0-audit.json"))
    if audit_file is None:
        defects.append(_make_defect(
            "PRE-SETUP-NO-AUDIT", "blocker", "none", "qa-sandbox/evidence",
            "Missing setup-audit.json in evidence/.",
            "Valid setup-audit.json confirming UPM packages, sandbox bootstrap, art-direction.md, and production-plan.md.",
            "Run Stage 0 setup verification and stage setup-audit.json in evidenceFiles.",
        ))
        return

    reviewed.append(f"evidence/{audit_file.name}")
    data, err = _load_json_safe(audit_file)
    if err or data is None:
        defects.append(_make_defect(
            "PRE-SETUP-BAD-JSON", "blocker", audit_file.name, "root",
            err or "Invalid JSON.",
            "Valid JSON object in setup-audit.json.",
            "Re-export setup-audit.json as valid UTF-8 JSON.",
        ))
        return

    if data.get("passed") is False:
        defects.append(_make_defect(
            "PRE-SETUP-FAILED", "blocker", audit_file.name, "passed",
            "setup-audit.json reported passed=false.",
            "setup-audit.json passed=true.",
            "Resolve all Stage 0 setup/UPM/sandbox errors before advancing to HC-1.",
        ))

    c_errs = _as_int(_first_present(data, ("consoleErrors", "console_errors", "errorCount"))) or 0
    metrics["setupConsoleErrors"] = c_errs
    if c_errs > 0:
        defects.append(_make_defect(
            "PRE-SETUP-CONSOLE-ERRORS", "blocker", audit_file.name, "consoleErrors",
            f"setup-audit.json reported {c_errs} console error(s).",
            "0 console errors.",
            "Fix Unity Console errors after installing UPM packages and bootstrapping sandbox.",
        ))


def _check_level_layout(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    calib_file = _find_file(
        ev_files,
        ("calibration.json", "placement-catalog.json"),
        ("calibration.json", "placement-catalog.json"),
    )
    if calib_file is None:
        defects.append(_make_defect(
            "PRE-LAYOUT-NO-CALIB", "blocker", "none", "qa-sandbox/evidence",
            "Missing calibration.json or placement-catalog.json in evidence/.",
            "Valid calibration.json / placement-catalog.json with coordinateSpace='world3d' and reprojectionErrorPx < 1.5.",
            "Run rectify_ground_plane.py (Gate 2) and stage calibration.json or placement-catalog.json.",
        ))
    else:
        reviewed.append(f"evidence/{calib_file.name}")
        cdata, cerr = _load_json_safe(calib_file)
        if cerr or cdata is None:
            defects.append(_make_defect(
                "PRE-LAYOUT-BAD-CALIB-JSON", "blocker", calib_file.name, "root",
                cerr or "Invalid JSON.",
                "Valid JSON object.",
                "Re-export calibration.json / placement-catalog.json.",
            ))
        else:
            coord_space = str(cdata.get("coordinateSpace") or "").strip().lower()
            if coord_space and coord_space != "world3d":
                defects.append(_make_defect(
                    "PRE-LAYOUT-NOT-WORLD3D", "blocker", calib_file.name, "coordinateSpace",
                    f"coordinateSpace='{coord_space}' instead of 'world3d'.",
                    "coordinateSpace='world3d' (multi-tier ground-contact calibration).",
                    "Re-run u3d-camera-calib Gate 2 using true 3D elevationTiers.",
                ))
            reproj = _as_float(_first_present(cdata, ("reprojectionErrorPx", "reprojection_error_px", "meanReprojectionErrorPx")))
            if reproj is not None:
                metrics["reprojectionErrorPx"] = reproj
                if reproj >= 1.5:
                    defects.append(_make_defect(
                        "PRE-LAYOUT-REPROJ-HIGH", "major", calib_file.name, "reprojectionErrorPx",
                        f"reprojectionErrorPx={reproj:.3f}px >= 1.5px threshold.",
                        "reprojectionErrorPx < 1.5px.",
                        "Refine ground-contact anchor correspondences in rectify_ground_plane.py (0 roof picks).",
                    ))

    spatial_file = _find_file(ev_files, ("spatial-audit.json",), ("spatial-audit.json",))
    if spatial_file is None:
        defects.append(_make_defect(
            "PRE-LAYOUT-NO-SPATIAL-AUDIT", "blocker", "none", "qa-sandbox/evidence",
            "Missing spatial-audit.json in evidence/.",
            "Valid spatial-audit.json from Gate 2.5 spatial_layout_solver.py with passed=true and 0 errors.",
            "Run scripts/python/spatial_layout_solver.py and stage spatial-audit.json.",
        ))
    else:
        reviewed.append(f"evidence/{spatial_file.name}")
        sdata, serr = _load_json_safe(spatial_file)
        if serr or sdata is None:
            defects.append(_make_defect(
                "PRE-LAYOUT-BAD-SPATIAL-JSON", "blocker", spatial_file.name, "root",
                serr or "Invalid JSON.",
                "Valid JSON object.",
                "Re-run spatial_layout_solver.py to emit valid spatial-audit.json.",
            ))
        else:
            s_errs = sdata.get("errors")
            s_err_cnt = _as_int(_first_present(sdata, ("errorCount", "error_count")))
            if s_err_cnt is None and isinstance(s_errs, list):
                s_err_cnt = len(s_errs)
            metrics["spatialErrorCount"] = s_err_cnt or 0
            if sdata.get("passed") is False or (s_err_cnt or 0) > 0:
                defects.append(_make_defect(
                    "PRE-LAYOUT-SPATIAL-FAILED", "blocker", spatial_file.name, "spatial-audit",
                    f"spatial-audit.json failed (passed={sdata.get('passed')}, errors={s_err_cnt or 0}).",
                    "spatial-audit.json passed=true with 0 errors.",
                    "Fix Gate 2.5 spatial constraints (stair slopes, >=1.70m clearances, >=3.2m stair width, loops).",
                ))

    geo_file = _find_file(ev_files, ("geo.json", "geometry-audit.json"), ("geo.json",))
    if geo_file is not None:
        reviewed.append(f"evidence/{geo_file.name}")
        gdata, gerr = _load_json_safe(geo_file)
        if gerr or gdata is None:
            defects.append(_make_defect(
                "PRE-LAYOUT-BAD-GEO-JSON", "blocker", geo_file.name, "root",
                gerr or "Invalid JSON.",
                "Valid JSON object.",
                "Re-run VerifySceneGeometry.cs.",
            ))
        else:
            g_errs = gdata.get("errors")
            g_cnt = len(g_errs) if isinstance(g_errs, list) else (_as_int(gdata.get("errorCount")) or 0)
            metrics["layoutGeoErrors"] = g_cnt
            if gdata.get("passed") is False or g_cnt > 0:
                defects.append(_make_defect(
                    "PRE-LAYOUT-GEO-FAILED", "blocker", geo_file.name, "geo",
                    f"VerifySceneGeometry reported passed={gdata.get('passed')}, errors={g_cnt}.",
                    "passed=true and 0 geometry errors on graybox/pads.",
                    "Fix floating/buried graybox markers and terrain pads before HC-1.",
                ))


def _check_asset_library(
    ev_files: List[Path],
    defects: List[Dict[str, str]],
    reviewed: List[str],
    metrics: Dict[str, Any],
) -> None:
    lib_file = _find_file(
        ev_files,
        ("library-match-report.json", "asset-library-summary.json"),
        ("library-match-report.json", "asset-library-summary.json"),
    )
    if lib_file is None:
        defects.append(_make_defect(
            "PRE-LIB-NO-REPORT", "blocker", "none", "qa-sandbox/evidence",
            "Missing library-match-report.json or asset-library-summary.json in evidence/.",
            "Valid library-match-report.json or asset-library-summary.json staged in evidence/.",
            "Run IndexAssetLibrary.cs / query_asset_catalog.py and stage the library report.",
        ))
    else:
        reviewed.append(f"evidence/{lib_file.name}")
        ldata, lerr = _load_json_safe(lib_file)
        if lerr or ldata is None:
            defects.append(_make_defect(
                "PRE-LIB-BAD-JSON", "blocker", lib_file.name, "root",
                lerr or "Invalid JSON.",
                "Valid JSON object.",
                "Re-export library report as valid JSON.",
            ))
        else:
            if ldata.get("passed") is False:
                defects.append(_make_defect(
                    "PRE-LIB-FAILED", "blocker", lib_file.name, "passed",
                    f"{lib_file.name} reported passed=false.",
                    "passed=true.",
                    "Resolve library indexing or match-gate failures.",
                ))

    report_md = _find_file(ev_files, ("ai-asset-report.md",))
    if report_md is not None:
        reviewed.append(f"evidence/{report_md.name}")
        md_text = report_md.read_text(encoding="utf-8-sig", errors="replace")
        m_intact = re.search(r"allOriginalsIntact[`*\s:=]+(true|false)", md_text, re.I)
        if m_intact and m_intact.group(1).lower() != "true":
            metrics["allOriginalsIntact"] = False
            defects.append(_make_defect(
                "PRE-LIB-ORIGINALS-MUTATED", "blocker", report_md.name, "allOriginalsIntact",
                "ai-asset-report.md reports allOriginalsIntact=false.",
                "allOriginalsIntact=true (Design-First Read-Only source folders untouched).",
                "Revert edits to original library folders and re-run ExportAiAssetReport.cs.",
            ))


def run_precheck(
    stage: str,
    step_id: str,
    qa_role: str,
    sandbox_dir: Path,
    static_only: bool,
) -> Tuple[int, Dict[str, Any]]:
    evidence_dir = sandbox_dir / "evidence"
    defects: List[Dict[str, str]] = []
    reviewed: List[str] = []
    metrics: Dict[str, Any] = {
        "precheck": True,
        "staticOnly": static_only,
    }

    ev_files = sorted(p for p in evidence_dir.iterdir() if p.is_file()) if evidence_dir.is_dir() else []
    img_files = [p for p in ev_files if p.suffix.lower() in IMAGE_EXTS]
    metrics["evidenceFileCount"] = len(ev_files)
    metrics["evidenceImageCount"] = len(img_files)

    if len(ev_files) == 0:
        defects.append(_make_defect(
            "PRE-COMMON-EMPTY-EVIDENCE", "blocker", "none", "qa-sandbox/evidence",
            "evidence/ directory is empty (0 whitelisted files staged).",
            "At least 1 audit JSON and required render images in evidence/.",
            "Ensure Builder writes outputs to declared qa.evidenceFiles / qaArtifacts paths.",
        ))
    else:
        if not static_only and len(img_files) == 0:
            defects.append(_make_defect(
                "PRE-COMMON-NO-IMAGES", "blocker", "none", "qa-sandbox/evidence",
                "0 image files (.png/.jpg/.webp) staged in evidence/ while staticOnly=false.",
                ">= 1 render or contact-sheet image in evidence/.",
                "Capture required QA renders (preferably consolidated via build_contact_sheet.py) and stage them.",
            ))

        if stage == "scene-setup":
            _check_scene_setup(ev_files, defects, reviewed, metrics)
        elif stage == "level-layout":
            _check_level_layout(ev_files, defects, reviewed, metrics)
        elif stage == "asset-library":
            _check_asset_library(ev_files, defects, reviewed, metrics)
        elif stage == "blender-asset":
            _check_blender_asset(ev_files, defects, reviewed, metrics)
        elif stage == "shader-lookdev":
            _check_shader_lookdev(ev_files, defects, reviewed, metrics)
        elif stage == "flora-terrain":
            _check_flora_terrain(ev_files, defects, reviewed, metrics)
        elif stage == "level-assembly":
            _check_level_assembly(ev_files, defects, reviewed, metrics)

    for img in img_files:
        tag = f"evidence/{img.name}"
        if tag not in reviewed:
            reviewed.append(tag)

    if defects:
        report = {
            "stepId": step_id,
            "stage": stage,
            "qaSkill": qa_role,
            "verdict": "FAIL",
            "summary": f"Deterministic 0-token Pre-QA Gate FAILED ({len(defects)} defect(s)) -- AI Blind QA skipped.",
            "evidenceReviewed": reviewed,
            "metrics": metrics,
            "defects": defects,
        }
        return EXIT_PRECHECK_FAIL, report

    if static_only:
        report = {
            "stepId": step_id,
            "stage": stage,
            "qaSkill": qa_role,
            "verdict": "PASS",
            "summary": "Deterministic 0-token Pre-QA Gate PASSED (static-only mode) -- AI Blind QA skipped.",
            "evidenceReviewed": reviewed,
            "metrics": metrics,
            "defects": [],
        }
        return EXIT_STATIC_PASS, report

    report = {
        "stepId": step_id,
        "stage": stage,
        "qaSkill": qa_role,
        "verdict": "PASS",
        "summary": "Deterministic Pre-QA Gate PASSED -- forwarding to Blind QA AI for visual verification.",
        "evidenceReviewed": reviewed,
        "metrics": metrics,
        "defects": [],
    }
    return EXIT_NEED_VISUAL_QA, report


def _validate_against_qa_schema(report: Dict[str, Any], schema_path: Path) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8-sig"))
    req_root = set(schema.get("required", []))
    allowed_root = set((schema.get("properties") or {}).keys())
    assert req_root.issubset(report.keys()), f"Missing required root keys: {req_root - set(report.keys())}"
    assert set(report.keys()).issubset(allowed_root), f"Unexpected root keys: {set(report.keys()) - allowed_root}"
    assert report["stage"] in VALID_STAGES
    assert report["verdict"] in ("PASS", "FAIL")

    d_schema = schema["properties"]["defects"]["items"]
    req_d = set(d_schema["required"])
    allowed_d = set(d_schema["properties"].keys())
    for d in report["defects"]:
        assert req_d.issubset(d.keys()), f"Missing defect keys: {req_d - set(d.keys())}"
        assert set(d.keys()).issubset(allowed_d), f"Unexpected defect keys: {set(d.keys()) - allowed_d}"
        assert d["severity"] in ("blocker", "major", "minor")


def self_test() -> None:
    schema_path = Path(__file__).resolve().parent / "schemas" / "qa-report-schema.json"
    with tempfile.TemporaryDirectory(prefix="u3d-qa-precheck-test-") as tmp:
        root = Path(tmp)

        def make_sb(name: str, files: Dict[str, Any]) -> Path:
            sb = root / name
            ev = sb / "evidence"
            ev.mkdir(parents=True, exist_ok=True)
            for fname, content in files.items():
                p = ev / fname
                if isinstance(content, bytes):
                    p.write_bytes(content)
                elif isinstance(content, str):
                    p.write_text(content, encoding="utf-8")
                else:
                    p.write_text(json.dumps(content, indent=2), encoding="utf-8")
            return sb

        dummy_png = b"\x89PNG\r\n\x1a\n"

        # 1. blender-asset: PASS (needs visual -> 10), PASS static -> 0, FAIL bad LOD -> 2
        sb_b_ok = make_sb("b_ok", {
            "turnaround-sheet.png": dummy_png,
            "lod-stats.json": {
                "tier": "C",
                "lods": [{"level": 0, "triangles": 3000}, {"level": 1, "triangles": 1100}, {"level": 2, "triangles": 480}],
                "nonManifoldEdges": 0,
                "degenerateFaces": 0,
                "passed": True,
            },
        })
        code, rep = run_precheck("blender-asset", "s1", "qa-blender-asset", sb_b_ok, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        code, rep = run_precheck("blender-asset", "s1", "qa-blender-asset", sb_b_ok, static_only=True)
        assert code == EXIT_STATIC_PASS and rep["verdict"] == "PASS", (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        sb_b_bad = make_sb("b_bad", {
            "turnaround.png": dummy_png,
            "lod-stats.json": {
                "tier": "B",
                "lods": [{"level": 0, "triangles": 2400}, {"level": 1, "triangles": 2000}],
                "nonManifoldEdges": 4,
                "degenerateFaces": 1,
                "uvLayerCount": 1,
                "zeroAreaUvFaces": 6,
            },
            "silhouette-metrics.json": {
                "iou": 0.48,
                "aspectRatioDriftPct": 16.5,
                "passed": False,
            },
        })
        code, rep = run_precheck("blender-asset", "s1", "qa-blender-asset", sb_b_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) >= 7, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 2. shader-lookdev: PASS static -> 0, FAIL ortho violation -> 2
        sb_s_ok = make_sb("s_ok", {
            "shader-audit.json": {"passed": True, "errorCount": 0, "warningCount": 0, "orthoSafetyViolations": 0, "errors": [], "warnings": []},
        })
        code, rep = run_precheck("shader-lookdev", "s2", "qa-shader", sb_s_ok, static_only=True)
        assert code == EXIT_STATIC_PASS and rep["verdict"] == "PASS", (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # Non-static without PNG must FAIL!
        code, rep = run_precheck("shader-lookdev", "s2", "qa-shader", sb_s_ok, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and any(d["id"] == "PRE-COMMON-NO-IMAGES" for d in rep["defects"]), (code, rep)

        sb_s_bad = make_sb("s_bad", {
            "strip.png": dummy_png,
            "shader-audit.json": {"passed": False, "errorCount": 1, "warningCount": 1, "orthoSafetyViolations": 1},
        })
        code, rep = run_precheck("shader-lookdev", "s2", "qa-shader", sb_s_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) == 3, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 3. flora-terrain: PASS -> 10, FAIL instancing + VertexLit + low anchored + clash -> 2
        sb_f_ok = make_sb("f_ok", {
            "flora-sheet.png": dummy_png,
            "grass-report.json": {
                "passed": True,
                "useInstancing": False,
                "renderMode": "Grass",
                "anchoredPct": 91.5,
                "bridgeExclusionMeters": 0.60,
                "deckExclusionMeters": 0.50,
                "meanLumaDelta": -7.4,
                "meanHueDeltaDeg": 6.2,
                "clashPixelPct": 2.1,
            },
        })
        code, rep = run_precheck("flora-terrain", "s3", "qa-flora", sb_f_ok, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)

        sb_f_bad = make_sb("f_bad", {
            "flora-sheet.png": dummy_png,
            "grass-report.json": {
                "useInstancing": True,
                "renderMode": "VertexLit",
                "anchoredPct": 62.0,
                "bridgeExclusionMeters": 0.30,
                "deckExclusionMeters": 0.20,
                "meanLumaDelta": 26.0,
                "meanHueDeltaDeg": 24.0,
                "clashPixelPct": 14.5,
            },
        })
        code, rep = run_precheck("flora-terrain", "s3", "qa-flora", sb_f_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) == 8, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 4. level-assembly: PASS -> 10, FAIL mutated originals + console errors + over budget -> 2
        sb_l_ok = make_sb("l_ok", {
            "overview-panel.png": dummy_png,
            "budget.json": {"passed": True, "totalLod0Triangles": 98000, "errors": []},
            "playmode-snapshot.json": {"consoleErrors": 0, "shaderErrors": 0, "passed": True},
            "ai-asset-report.md": "# AI Asset Report\n- `allOriginalsIntact`: true\n",
        })
        code, rep = run_precheck("level-assembly", "s4", "qa-level", sb_l_ok, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)

        sb_l_bad = make_sb("l_bad", {
            "overview-panel.png": dummy_png,
            "budget.json": {"passed": False, "totalLod0Triangles": 182000, "errors": ["Material M_Bad uses InternalErrorShader"]},
            "playmode-snapshot.json": {"consoleErrors": 2, "shaderErrors": 0},
            "ai-asset-report.md": "# AI Asset Report\n- `allOriginalsIntact`: false\n",
        })
        code, rep = run_precheck("level-assembly", "s4", "qa-level", sb_l_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) >= 4, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 4b. level-assembly PC Desktop budget (maxSceneLod0Tris=500000) must NOT be clamped to 150000
        sb_lv_pc = make_sb("lv_pc", {
            "stress-panel.png": dummy_png,
            "budget.json": {"passed": True, "totalLod0Triangles": 280000, "maxSceneLod0Tris": 500000, "consoleErrors": 0, "shaderErrors": 0},
            "playmode-snapshot.json": {"passed": True, "consoleErrors": 0, "shaderErrors": 0},
        })
        code, rep = run_precheck("level-assembly", "s4_pc", "qa-level", sb_lv_pc, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 5. scene-setup: PASS static -> 0, FAIL consoleErrors -> 2
        sb_su_ok = make_sb("su_ok", {"setup-audit.json": {"passed": True, "consoleErrors": 0}})
        code, rep = run_precheck("scene-setup", "s0", "qa-setup", sb_su_ok, static_only=True)
        assert code == EXIT_STATIC_PASS and rep["verdict"] == "PASS", (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        sb_su_bad = make_sb("su_bad", {"setup-audit.json": {"passed": False, "consoleErrors": 2}})
        code, rep = run_precheck("scene-setup", "s0", "qa-setup", sb_su_bad, static_only=True)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) == 2, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 6. level-layout: PASS -> 10, FAIL high reproj + spatial error -> 2
        sb_ly_ok = make_sb("ly_ok", {
            "tri-view-gate-sheet.png": dummy_png,
            "calibration.json": {"coordinateSpace": "world3d", "reprojectionErrorPx": 0.85},
            "spatial-audit.json": {"passed": True, "errors": []},
            "geo.json": {"passed": True, "errors": []},
        })
        code, rep = run_precheck("level-layout", "s1_ly", "qa-layout", sb_ly_ok, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        sb_ly_bad = make_sb("ly_bad", {
            "tri-view-gate-sheet.png": dummy_png,
            "calibration.json": {"coordinateSpace": "2d_proxy", "reprojectionErrorPx": 3.2},
            "spatial-audit.json": {"passed": False, "errors": ["Stair width < 3.2m"]},
        })
        code, rep = run_precheck("level-layout", "s1_ly", "qa-layout", sb_ly_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) == 3, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        # 7. asset-library: PASS -> 10, FAIL originals mutated -> 2
        sb_al_ok = make_sb("al_ok", {
            "tier1-contact-sheet.png": dummy_png,
            "library-match-report.json": {"passed": True, "matchedCount": 14, "gapCount": 5},
            "ai-asset-report.md": "# AI Asset Report\n- `allOriginalsIntact`: true\n",
        })
        code, rep = run_precheck("asset-library", "s2_al", "qa-asset-library", sb_al_ok, static_only=False)
        assert code == EXIT_NEED_VISUAL_QA, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

        sb_al_bad = make_sb("al_bad", {
            "tier1-contact-sheet.png": dummy_png,
            "library-match-report.json": {"passed": False},
            "ai-asset-report.md": "# AI Asset Report\n- `allOriginalsIntact`: false\n",
        })
        code, rep = run_precheck("asset-library", "s2_al", "qa-asset-library", sb_al_bad, static_only=False)
        assert code == EXIT_PRECHECK_FAIL and len(rep["defects"]) == 2, (code, rep)
        _validate_against_qa_schema(rep, schema_path)

    print("PASS qa_precheck self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=VALID_STAGES)
    parser.add_argument("--step-id", default="step")
    parser.add_argument("--qa-role", default="qa-level")
    parser.add_argument("--sandbox-dir", type=Path)
    parser.add_argument("--static-only", action="store_true")
    parser.add_argument("--out-report", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.stage or not args.sandbox_dir:
        parser.error("--stage and --sandbox-dir are required unless --self-test is set.")

    code, report = run_precheck(
        stage=args.stage,
        step_id=args.step_id,
        qa_role=args.qa_role,
        sandbox_dir=args.sandbox_dir.resolve(),
        static_only=bool(args.static_only),
    )

    if args.out_report and code in (EXIT_STATIC_PASS, EXIT_PRECHECK_FAIL):
        args.out_report.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = args.out_report.with_suffix(args.out_report.suffix + ".tmp")
        tmp_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp_out.replace(args.out_report)

    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
