#!/usr/bin/env python3
"""
Unity Agent Workflow v4.8 -- Deterministic 0-Token FBX, Prefab LODGroup & Slot Auditor (`audit_fbx_and_prefabs.py`).

100% pure Python stdlib (< 50 ms, ZERO Unity Editor launch, ZERO Blender launch, ZERO AI tokens).
Catches silent cross-stage defects before Blind QA or Stage 3 assembly:
  1. FBX Disk LOD Integrity (`FBX-MISSING-LOD0`, `FBX-SINGLE-LOD2`):
     Scans binary/ASCII `.fbx` bytes on disk to confirm every multi-LOD FBX actually contains `_LOD0`
     (catches Blender selection-reset bugs that silently export only `_LOD2` while `lods-sheet.png` looks fine).
  2. Prefab YAML LODGroup Parity (`PREFAB-LOD-MISMATCH`, `PREFAB-NO-LODGROUP`, `PREFAB-NEGATIVE-SCALE`):
     Maps `.fbx.meta` GUIDs to `.prefab` YAML files, checking LOD tier count parity, negative scales,
     and broken/null material references.
  3. Orthographic Camera Forced-LOD2 Audit (`PREFAB-ORTHO-FORCED-LOD2`):
     Reads `orthographicSize` from `calibration.json` / `.unity` scene (or `--ortho-size`) and checks
     `screenRelativeHeight = m_Size / (2 * orthoSize)` against the Prefab's `LOD1` threshold so small
     props under wide Isometric Orthographic cameras do not silently render at `LOD2`.
  4. Slot JSON Reference Audit (`SLOT-MISSING-PREFAB`):
     Verifies every `prefabPath` in `slots-*.json` exists on disk before Unity runs `LevelAssemblyTools.cs`.
  5. Blender Script & Blueprint Consistency Audit (`SCRIPT-BLOAT-WARN`, `SCRIPT-BLOAT-MAJOR`,
     `SCRIPT-PROCEDURAL-PIL-FORBIDDEN`, `BLUEPRINT-INVALID`):
     Optional (`--scripts-dir`, `--material-lib`, `--blueprint`) 0-token checks catching 2,000+-line monolithic
     Blender scripts, ad-hoc PIL/ImageDraw procedural textures when `material-library.json` exists, and broken
     blueprint archetypes/sockets.

Usage:
  python -B scripts/python/audit_fbx_and_prefabs.py --project <project> [--target-dir Assets/_AI_Generated] \
      [--scene <scene.unity>] [--ortho-size 60.86] [--scripts-dir AgentBuilders/Blender] \
      [--material-lib <path>/material-library.json] [--blueprint <path>/<asset>-blueprint.json] \
      [--out <path>/fbx-prefab-audit.json]
  python -B scripts/python/audit_fbx_and_prefabs.py --self-test
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LOD_NAME_RE = re.compile(rb"[A-Za-z0-9_]+_LOD([0-9])")
META_GUID_RE = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
SRH_RE = re.compile(r"screenRelativeHeight:\s*([0-9.eE+-]+)")
LOD_SIZE_RE = re.compile(r"LODGroup:[\s\S]*?m_Size:\s*([0-9.eE+-]+)")
SRC_GUID_RE = re.compile(r"guid:\s*([0-9a-fA-F]{32})")
NEG_SCALE_RE = re.compile(r"m_LocalScale:\s*\{x:\s*([0-9.eE+-]+),\s*y:\s*([0-9.eE+-]+),\s*z:\s*([0-9.eE+-]+)\}")
NULL_MAT_RE = re.compile(r"m_Materials\.Array\.data\[\d+\]\s*\n\s*value:\s*\n\s*objectReference:\s*\{fileID:\s*0\}")
ORTHO_SIZE_RE = re.compile(r"orthographic:\s*1[\s\S]{0,160}?orthographic size:\s*([0-9.eE+-]+)")
BPY_IMPORT_RE = re.compile(r"^\s*(?:import\s+bpy|from\s+bpy\b)", re.MULTILINE)
PIL_TEX_GEN_RE = re.compile(r"(?:\bfrom\s+PIL\s+import\b|\bimport\s+PIL\b|\bImageDraw\b)")
VALID_ARCHETYPES = {"ARCH_SHELL", "ORGANIC_SCULPT", "NATURAL_MASS", "REPEATABLE_PART"}
SCRIPT_BLOAT_WARN_LINES = 1200
SCRIPT_BLOAT_MAJOR_LINES = 2000


UV_MIN_COVERAGE_PCT = 55.0
UV_MAX_ISLANDS_ERROR = 150
UV_MAX_ISLANDS_WARN = 90
ARCH_TRIM_AO_RE = re.compile(r"(?:trim|v_band|eave|cornice|vertex_color|color_attributes|WeatheredArch|ao_|base_ao)", re.I)
ARCH_BUILDER_HINT_RE = re.compile(r"(?:PartBuilder|add_gable_roof|add_shed_roof|add_cupola_roof|add_framed_panel)")


def _audit_lod_stats_uvs(
    project_root: Path,
    scan_root: Path,
    errors: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
) -> Dict[str, int]:
    """0-token UV Coverage, Island Fragmentation & Zero-Area UV Gate across all lod-stats.json files (Pillar 3)."""
    st = {"lodStatsScanned": 0, "uvLowCoverageErrors": 0, "uvFragmentedErrors": 0, "uvZeroAreaErrors": 0}
    if not scan_root.is_dir():
        return st
    for sf in sorted(scan_root.rglob("*lod-stats.json")):
        st["lodStatsScanned"] += 1
        rel = sf.relative_to(project_root).as_posix() if sf.resolve().is_relative_to(project_root.resolve()) else sf.name
        try:
            doc = json.loads(sf.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        if not isinstance(doc, dict):
            continue
        z_uv = doc.get("zeroAreaUvFaces")
        if isinstance(z_uv, (int, float)) and int(z_uv) > 0:
            st["uvZeroAreaErrors"] += 1
            errors.append({
                "id": "UV-ZERO-AREA-FACES",
                "file": rel,
                "zeroAreaUvFaces": int(z_uv),
                "message": f"LOD0 has {int(z_uv)} zero-area UV face(s) (<= 1e-8 threshold) causing barcode striping.",
                "fixHint": "Assign clean non-degenerate UVs (min_area > 1e-8) and re-run mesh_ops.audit_uv_coverage.",
            })
        fl_pct = doc.get("flippedUvPct")
        if isinstance(fl_pct, (int, float)) and float(fl_pct) > 5.0:
            errors.append({
                "id": "UV-FLIPPED-FACES",
                "file": rel,
                "flippedUvPct": round(float(fl_pct), 2),
                "message": f"LOD0 has {float(fl_pct):.1f}% negative-winding flipped UV faces (> 5.0% cap).",
                "fixHint": "Ensure positive CCW UV winding via PartBuilder or unwrap_organic_seams.",
            })
        uv_mode = str(doc.get("uvSpaceMode") or "").lower()
        if uv_mode == "packed_01":
            cov = doc.get("uvCoveragePct")
            if isinstance(cov, (int, float)) and float(cov) < UV_MIN_COVERAGE_PCT:
                st["uvLowCoverageErrors"] += 1
                errors.append({
                    "id": "UV-LOW-COVERAGE",
                    "file": rel,
                    "uvCoveragePct": round(float(cov), 2),
                    "threshold": UV_MIN_COVERAGE_PCT,
                    "message": f"Packed [0,1] UV coverage is {float(cov):.1f}% (< {UV_MIN_COVERAGE_PCT:.0f}% floor).",
                    "fixHint": "Re-unwrap with uv_bake.unwrap_organic_seams(island_margin=0.008) instead of smart_project.",
                })
            isl = doc.get("uvIslandCount")
            if isinstance(isl, (int, float)):
                isl_i = int(isl)
                if isl_i > UV_MAX_ISLANDS_ERROR:
                    st["uvFragmentedErrors"] += 1
                    errors.append({
                        "id": "UV-ISLAND-FRAGMENTATION",
                        "file": rel,
                        "uvIslandCount": isl_i,
                        "threshold": UV_MAX_ISLANDS_ERROR,
                        "message": f"Packed [0,1] UV has {isl_i} fragmented islands (> {UV_MAX_ISLANDS_ERROR} cap; confetti seam bloat).",
                        "fixHint": "Replace smart_project with uv_bake.unwrap_organic_seams (6-axis normal-clustered LSCM).",
                    })
                elif isl_i > UV_MAX_ISLANDS_WARN:
                    warnings.append({
                        "id": "UV-ISLAND-COUNT-HIGH",
                        "file": rel,
                        "uvIslandCount": isl_i,
                        "threshold": UV_MAX_ISLANDS_WARN,
                        "message": f"Packed [0,1] UV has {isl_i} islands (recommended <= {UV_MAX_ISLANDS_WARN}).",
                    })
    return st


def _load_material_library_ids(project_root: Path, scan_root: Path, material_lib_arg: Optional[str]) -> Tuple[Optional[str], set]:
    cand_paths: List[Path] = []
    if material_lib_arg:
        mp = Path(material_lib_arg)
        cand_paths.append(mp if mp.is_absolute() else (project_root / mp))
    elif scan_root.is_dir():
        cand_paths.extend(sorted(scan_root.rglob("material-library.json")))
    for p in cand_paths:
        if p.is_file():
            try:
                doc = json.loads(p.read_text(encoding="utf-8-sig"))
                mats = doc.get("materials") if isinstance(doc, dict) else None
                if isinstance(mats, dict) and mats:
                    rel = p.relative_to(project_root).as_posix() if p.resolve().is_relative_to(project_root.resolve()) else str(p)
                    return rel, set(mats.keys())
            except Exception:
                continue
    return None, set()


def _audit_blender_scripts(
    project_root: Path,
    scripts_dir_arg: Optional[str],
    has_material_lib: bool,
    errors: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
) -> Dict[str, int]:
    stats = {"scriptsScanned": 0, "scriptBloatErrors": 0, "scriptBloatWarnings": 0, "proceduralPilViolations": 0}
    if not scripts_dir_arg:
        return stats
    sdir = Path(scripts_dir_arg)
    if not sdir.is_absolute():
        sdir = (project_root / sdir).resolve()
    if sdir.is_file():
        py_files = [sdir]
    elif sdir.is_dir():
        py_files = sorted(sdir.rglob("*.py"))
    else:
        return stats
    for pyf in py_files:
        if pyf.name.startswith("__"):
            continue
        txt = pyf.read_text(encoding="utf-8", errors="ignore")
        if not BPY_IMPORT_RE.search(txt):
            continue
        stats["scriptsScanned"] += 1
        rel = pyf.relative_to(project_root).as_posix() if pyf.resolve().is_relative_to(project_root.resolve()) else pyf.name
        line_count = len(txt.splitlines())
        if line_count > SCRIPT_BLOAT_MAJOR_LINES:
            stats["scriptBloatErrors"] += 1
            errors.append({
                "id": "SCRIPT-BLOAT-MAJOR",
                "file": rel,
                "lines": line_count,
                "message": f"Blender builder script has {line_count} lines (exceeds hard ceiling {SCRIPT_BLOAT_MAJOR_LINES}). Monolithic scripts cause domino UV/LOD regressions.",
                "fixHint": "Split by the 4 Geometry Archetypes & 4 Split Triggers (L-MESH-19) and reuse u3d_blender_lib.organic_primitives.",
            })
        elif line_count > SCRIPT_BLOAT_WARN_LINES:
            stats["scriptBloatWarnings"] += 1
            warnings.append({
                "id": "SCRIPT-BLOAT-WARN",
                "file": rel,
                "lines": line_count,
                "message": f"Blender builder script has {line_count} lines (recommended <= 800-1,000, warn > {SCRIPT_BLOAT_WARN_LINES}).",
                "fixHint": "Consider splitting ORGANIC_SCULPT or REPEATABLE_PART out into separate blueprint sub-assets.",
            })
        if has_material_lib and PIL_TEX_GEN_RE.search(txt) and "# u3d-allow-pil" not in txt:
            stats["proceduralPilViolations"] += 1
            errors.append({
                "id": "SCRIPT-PROCEDURAL-PIL-FORBIDDEN",
                "file": rel,
                "message": "Blender builder script imports PIL/ImageDraw to synthesize ad-hoc textures while map material-library.json exists.",
                "fixHint": "Load locked _D/_N/_M/_E plates via u3d_blender_lib.organic_primitives.load_shared_material() instead of PIL/ImageDraw.",
            })
        if ARCH_BUILDER_HINT_RE.search(txt) and not ARCH_TRIM_AO_RE.search(txt) and "# u3d-allow-plain-tile" not in txt:
            warnings.append({
                "id": "ARCH-MISSING-TRIM-OR-AO",
                "file": rel,
                "message": "Architecture builder lacks trim-sheet alignment or base/eave AO darkening (risk of flat raw box-tiling).",
                "fixHint": "Bind horizontal trim/eave v_band UVs and base/eave AO vertex darkening or URP_MobileWeatheredArch.",
            })
    return stats


def _audit_blueprints(
    project_root: Path,
    scan_root: Path,
    blueprint_arg: Optional[str],
    mat_ids: set,
    errors: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
) -> int:
    bp_files: List[Path] = []
    if blueprint_arg:
        bp = Path(blueprint_arg)
        bp_files.append(bp if bp.is_absolute() else (project_root / bp))
    elif scan_root.is_dir():
        bp_files.extend(sorted(scan_root.rglob("*-blueprint.json")))
    scanned = 0
    for bp in bp_files:
        if not bp.is_file():
            continue
        scanned += 1
        rel = bp.relative_to(project_root).as_posix() if bp.resolve().is_relative_to(project_root.resolve()) else bp.name
        try:
            doc = json.loads(bp.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            errors.append({"id": "BLUEPRINT-BAD-JSON", "file": rel, "message": f"Invalid blueprint JSON: {exc}"})
            continue
        subs = doc.get("subAssets") if isinstance(doc, dict) else None
        if not isinstance(subs, list) or not subs:
            errors.append({"id": "BLUEPRINT-NO-SUBASSETS", "file": rel, "message": "Blueprint defines 0 subAssets."})
            continue
        sub_ids = set()
        for sa in subs:
            if not isinstance(sa, dict):
                continue
            sid = str(sa.get("id") or "").strip()
            if sid:
                sub_ids.add(sid)
            arch = str(sa.get("archetype") or "").strip()
            if arch not in VALID_ARCHETYPES:
                errors.append({
                    "id": "BLUEPRINT-ARCHETYPE-INVALID",
                    "file": rel,
                    "subAsset": sid,
                    "message": f"subAsset '{sid}' has invalid archetype '{arch}' (expected one of {sorted(VALID_ARCHETYPES)}).",
                })
            if mat_ids:
                for mid in sa.get("materials") or []:
                    if str(mid) not in mat_ids:
                        warnings.append({
                            "id": "BLUEPRINT-UNKNOWN-MATERIAL",
                            "file": rel,
                            "subAsset": sid,
                            "materialId": str(mid),
                            "message": f"subAsset '{sid}' references material '{mid}' missing from material-library.json.",
                        })
        for sock in (doc.get("sockets") or []):
            if not isinstance(sock, dict):
                continue
            tgt = str(sock.get("targetSubAsset") or "").strip()
            if tgt and tgt not in sub_ids:
                errors.append({
                    "id": "BLUEPRINT-DANGLING-SOCKET",
                    "file": rel,
                    "socket": str(sock.get("name") or "?"),
                    "message": f"Socket '{sock.get('name')}' targets unknown subAsset '{tgt}'.",
                })
    return scanned


def _scan_fbx_lods(fbx_path: Path) -> Dict[str, Any]:
    raw = fbx_path.read_bytes()
    by_level: Dict[int, List[str]] = {}
    for m in LOD_NAME_RE.finditer(raw):
        lvl = int(m.group(1).decode("ascii"))
        name = m.group(0).decode("ascii", errors="ignore")
        lst = by_level.setdefault(lvl, [])
        if name not in lst:
            lst.append(name)
    levels = sorted(by_level.keys())
    return {
        "sizeBytes": len(raw),
        "lodLevels": levels,
        "lodMeshCounts": {str(k): len(v) for k, v in sorted(by_level.items())},
        "sampleMeshes": [n for k in levels for n in by_level[k][:4]],
    }


def _detect_ortho_size(project_root: Path, scene_arg: Optional[str], explicit_ortho: Optional[float]) -> Optional[float]:
    if explicit_ortho is not None and explicit_ortho > 0:
        return float(explicit_ortho)
    if scene_arg:
        sp = Path(scene_arg)
        if not sp.is_absolute():
            sp = project_root / sp
        if sp.is_file():
            m = ORTHO_SIZE_RE.search(sp.read_text(encoding="utf-8", errors="ignore"))
            if m:
                try:
                    return float(m.group(1))
                except ValueError:
                    pass
    for cal in sorted((project_root / "Assets/_AI_Generated").rglob("calibration.json")) if (project_root / "Assets/_AI_Generated").is_dir() else []:
        try:
            d = json.loads(cal.read_text(encoding="utf-8-sig"))
            val = d.get("referenceOrthoSize") or d.get("orthoSize")
            if isinstance(val, (int, float)) and float(val) > 0:
                return float(val)
        except Exception:
            pass
    return None


def _build_fbx_guid_map(scan_root: Path, project_root: Path) -> Dict[str, Tuple[str, Dict[str, Any]]]:
    guid_map: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    for fbx in sorted(scan_root.rglob("*.fbx")):
        info = _scan_fbx_lods(fbx)
        rel = fbx.relative_to(project_root).as_posix()
        meta = fbx.with_name(fbx.name + ".meta")
        if meta.is_file():
            m = META_GUID_RE.search(meta.read_text(encoding="utf-8", errors="ignore"))
            if m:
                guid_map[m.group(1).lower()] = (rel, info)
    return guid_map


def audit_project(
    project_root: Path,
    target_rel: str = "Assets/_AI_Generated",
    scene_rel: Optional[str] = None,
    ortho_size: Optional[float] = None,
    scripts_dir: Optional[str] = None,
    material_lib: Optional[str] = None,
    blueprint: Optional[str] = None,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    scan_root = (project_root / target_rel).resolve() if not Path(target_rel).is_absolute() else Path(target_rel).resolve()
    if not scan_root.is_dir():
        return {
            "schemaVersion": 1,
            "passed": False,
            "errorCount": 1,
            "warningCount": 0,
            "errors": [{"id": "AUDIT-MISSING-DIR", "file": target_rel, "message": f"Target folder not found: {scan_root}"}],
            "warnings": [],
            "metrics": {},
        }

    eff_ortho = _detect_ortho_size(project_root, scene_rel, ortho_size)
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    # 1. Audit all FBX files on disk
    fbx_files = sorted(scan_root.rglob("*.fbx"))
    fbx_guid_map = _build_fbx_guid_map(scan_root, project_root)
    fbx_missing_lod0 = 0
    for fbx in fbx_files:
        rel = fbx.relative_to(project_root).as_posix()
        info = _scan_fbx_lods(fbx)
        lvls = info["lodLevels"]
        if lvls and 0 not in lvls:
            fbx_missing_lod0 += 1
            errors.append({
                "id": "FBX-MISSING-LOD0",
                "file": rel,
                "lodLevels": lvls,
                "message": f"FBX contains LOD level(s) {lvls} WITHOUT LOD0 (likely Blender selection-reset bug exporting only LOD{lvls[-1]}).",
                "fixHint": "Select all LOD0/LOD1/LOD2 objects immediately before bpy.ops.export_scene.fbx(use_selection=True) and re-export.",
            })
        elif len(lvls) >= 2 and (max(lvls) != len(lvls) - 1):
            warnings.append({
                "id": "FBX-NONCONTIGUOUS-LODS",
                "file": rel,
                "lodLevels": lvls,
                "message": f"FBX has non-contiguous LOD levels {lvls}.",
            })

    # 2. Audit all Prefab YAMLs on disk
    prefab_files = sorted(scan_root.rglob("*.prefab"))
    prefab_lod_mismatches = 0
    ortho_forced_lod2 = 0
    neg_scale_prefabs = 0
    for pf in prefab_files:
        rel = pf.relative_to(project_root).as_posix()
        txt = pf.read_text(encoding="utf-8", errors="ignore")
        has_lod = "LODGroup:" in txt
        srh_vals = [float(x) for x in SRH_RE.findall(txt)]
        size_m = LOD_SIZE_RE.search(txt)
        lod_size = float(size_m.group(1)) if size_m else None

        # Negative scale check (L-MESH-10)
        for sx, sy, sz in NEG_SCALE_RE.findall(txt):
            if float(sx) < 0 or float(sy) < 0 or float(sz) < 0:
                neg_scale_prefabs += 1
                errors.append({
                    "id": "PREFAB-NEGATIVE-SCALE",
                    "file": rel,
                    "message": f"Prefab contains negative local scale ({sx}, {sy}, {sz}) which flips face winding.",
                    "fixHint": "Mirror via rot Y = 180 deg with positive scale (1,1,1).",
                })
                break

        # Broken/null material override check
        if NULL_MAT_RE.search(txt):
            errors.append({
                "id": "PREFAB-NULL-MATERIAL",
                "file": rel,
                "message": "Prefab overrides m_Materials slot with null (fileID: 0).",
                "fixHint": "Bind valid Material asset to every MeshRenderer slot.",
            })

        # Match source FBX via GUID
        src_fbx_rel = None
        src_fbx_info = None
        for g in SRC_GUID_RE.findall(txt):
            hit = fbx_guid_map.get(g.lower())
            if hit is not None:
                src_fbx_rel, src_fbx_info = hit
                break

        if src_fbx_info is not None:
            fbx_lvls = src_fbx_info["lodLevels"]
            if fbx_lvls and 0 not in fbx_lvls:
                prefab_lod_mismatches += 1
                errors.append({
                    "id": "PREFAB-WRAPS-LOD2-ONLY-FBX",
                    "file": rel,
                    "sourceFbx": src_fbx_rel,
                    "message": f"Prefab wraps FBX '{src_fbx_rel}' which only has LOD levels {fbx_lvls} (missing LOD0).",
                    "fixHint": "Re-export source FBX with LOD0/LOD1/LOD2 and re-wire Prefab LODGroup.",
                })
            elif len(fbx_lvls) >= 2 and (not has_lod or len(srh_vals) < len(fbx_lvls)):
                prefab_lod_mismatches += 1
                errors.append({
                    "id": "PREFAB-LOD-MISMATCH",
                    "file": rel,
                    "sourceFbx": src_fbx_rel,
                    "message": f"Source FBX '{src_fbx_rel}' has {len(fbx_lvls)} LOD levels {fbx_lvls} but Prefab LODGroup wires {len(srh_vals)} tier(s).",
                    "fixHint": "Wire all _LOD0/_LOD1/_LOD2 renderers into Prefab LODGroup (never dump all renderers into 1 tier).",
                })

        # Orthographic Camera Forced-LOD2 Check (0-token math!)
        if has_lod and eff_ortho is not None and lod_size is not None and len(srh_vals) >= 3:
            screen_rel_h = lod_size / (2.0 * eff_ortho)
            lod1_thr = srh_vals[1]
            if screen_rel_h < lod1_thr:
                ortho_forced_lod2 += 1
                warnings.append({
                    "id": "PREFAB-ORTHO-FORCED-LOD2",
                    "file": rel,
                    "mSize": round(lod_size, 3),
                    "orthoSize": round(eff_ortho, 2),
                    "screenRelHeight": round(screen_rel_h, 4),
                    "lod1Threshold": lod1_thr,
                    "message": f"At orthoSize={eff_ortho:.1f}m, screenRelativeHeight={screen_rel_h:.4f} < LOD1 threshold {lod1_thr} -> renders as LOD2 in overview!",
                    "fixHint": f"Lower LOD0/LOD1 thresholds (e.g. {max(0.015, round(screen_rel_h * 0.75, 3))}/{max(0.008, round(screen_rel_h * 0.35, 3))}/0.002) or increase QualitySettings.lodBias for wide Ortho views.",
                })

    # 3. Audit slots-*.json prefabPath references
    slot_files = sorted(scan_root.rglob("slots-*.json"))
    missing_slot_prefabs = 0
    for sf in slot_files:
        srel = sf.relative_to(project_root).as_posix()
        try:
            sdoc = json.loads(sf.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            errors.append({"id": "SLOT-BAD-JSON", "file": srel, "message": f"Invalid JSON: {exc}"})
            continue
        slots = sdoc.get("slots") if isinstance(sdoc, dict) else None
        if not isinstance(slots, list):
            continue
        seen_missing = set()
        for sl in slots:
            if not isinstance(sl, dict):
                continue
            pp = str(sl.get("prefabPath") or "").strip()
            if pp and pp not in seen_missing and not (project_root / pp).is_file():
                seen_missing.add(pp)
                missing_slot_prefabs += 1
                errors.append({
                    "id": "SLOT-MISSING-PREFAB",
                    "file": srel,
                    "prefabPath": pp,
                    "message": f"Slot spec references missing prefab '{pp}'.",
                    "fixHint": "Create/wire the missing prefab or update prefabPath in slots-*.json.",
                })

    # 4. Optional Blender Script, Blueprint & UV Quality Gate (0-token, Pillar 3)
    mat_lib_rel, mat_ids = _load_material_library_ids(project_root, scan_root, material_lib)
    script_stats = _audit_blender_scripts(project_root, scripts_dir, bool(mat_ids), errors, warnings)
    bp_scanned = _audit_blueprints(project_root, scan_root, blueprint, mat_ids, errors, warnings)
    uv_stats = _audit_lod_stats_uvs(project_root, scan_root, errors, warnings)

    return {
        "schemaVersion": 1,
        "passed": len(errors) == 0,
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "orthoSizeMeters": eff_ortho,
        "materialLibrary": mat_lib_rel,
        "metrics": {
            "fbxScanned": len(fbx_files),
            "fbxMissingLod0": fbx_missing_lod0,
            "prefabsScanned": len(prefab_files),
            "prefabLodMismatches": prefab_lod_mismatches,
            "prefabNegativeScales": neg_scale_prefabs,
            "orthoForcedLod2Warnings": ortho_forced_lod2,
            "slotFilesScanned": len(slot_files),
            "missingSlotPrefabs": missing_slot_prefabs,
            "blueprintsScanned": bp_scanned,
            **script_stats,
            **uv_stats,
        },
        "errors": errors,
        "warnings": warnings,
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-fbx-audit-test-") as tmp:
        proj = Path(tmp)
        root = proj / "Assets/_AI_Generated/Demo"
        root.mkdir(parents=True)

        # Case 1: Good 3-LOD FBX + matching 3-tier Prefab + Ortho-safe thresholds
        fbx_ok = root / "SM_Good.fbx"
        fbx_ok.write_bytes(b"Kaydara FBX Binary  \x00SM_Good_LOD0\x00SM_Good_LOD1\x00SM_Good_LOD2\x00")
        (root / "SM_Good.fbx.meta").write_text("fileFormatVersion: 2\nguid: 11111111111111111111111111111111\n", encoding="utf-8")
        (root / "PF_Good.prefab").write_text(
            "m_LocalScale: {x: 1, y: 1, z: 1}\n"
            "LODGroup:\n  m_Size: 12.0\n  m_LODs:\n"
            "  - screenRelativeHeight: 0.08\n  - screenRelativeHeight: 0.03\n  - screenRelativeHeight: 0.005\n"
            "guid: 11111111111111111111111111111111\n",
            encoding="utf-8",
        )
        r_ok = audit_project(proj, "Assets/_AI_Generated/Demo", ortho_size=60.0)
        assert r_ok["passed"] and r_ok["errorCount"] == 0 and r_ok["warningCount"] == 0, r_ok

        # Case 2: LOD2-only FBX + 1-LOD Prefab + Ortho forced-LOD2 Prefab + missing slot prefab
        fbx_bad = root / "SM_Broken.fbx"
        fbx_bad.write_bytes(b"Kaydara FBX Binary  \x00SM_Broken_LOD2\x00")
        (root / "SM_Broken.fbx.meta").write_text("fileFormatVersion: 2\nguid: 22222222222222222222222222222222\n", encoding="utf-8")
        (root / "PF_Broken.prefab").write_text(
            "m_LocalScale: {x: -1, y: 1, z: 1}\n"
            "LODGroup:\n  m_Size: 4.0\n  m_LODs:\n  - screenRelativeHeight: 0.01\n"
            "guid: 22222222222222222222222222222222\n",
            encoding="utf-8",
        )
        (root / "PF_OrthoDrop.prefab").write_text(
            "m_LocalScale: {x: 1, y: 1, z: 1}\n"
            "LODGroup:\n  m_Size: 4.0\n  m_LODs:\n"
            "  - screenRelativeHeight: 0.12\n  - screenRelativeHeight: 0.045\n  - screenRelativeHeight: 0.005\n"
            "guid: 11111111111111111111111111111111\n",
            encoding="utf-8",
        )
        (root / "slots-demo.json").write_text(json.dumps({"slots": [{"id": "s1", "prefabPath": "Assets/_AI_Generated/Demo/PF_Missing.prefab"}]}), encoding="utf-8")

        r_bad = audit_project(proj, "Assets/_AI_Generated/Demo", ortho_size=60.86)
        err_ids = {e["id"] for e in r_bad["errors"]}
        warn_ids = {w["id"] for w in r_bad["warnings"]}
        assert not r_bad["passed"]
        assert {"FBX-MISSING-LOD0", "PREFAB-WRAPS-LOD2-ONLY-FBX", "PREFAB-NEGATIVE-SCALE", "SLOT-MISSING-PREFAB"}.issubset(err_ids), err_ids
        assert "PREFAB-ORTHO-FORCED-LOD2" in warn_ids, warn_ids

        # Case 3: Blender script bloat (> 2000 lines), forbidden PIL procedural textures, and invalid blueprint
        mlib = root / "material-library.json"
        mlib.write_text(json.dumps({"schemaVersion": 1, "materials": {"stone_masonry": {"albedo": "t.png"}}}), encoding="utf-8")
        sdir = proj / "AgentBuilders/Blender"
        sdir.mkdir(parents=True)
        (sdir / "build_bloat_pil.py").write_text("import bpy\nfrom PIL import Image, ImageDraw\n" + ("# pad\n" * 2050), encoding="utf-8")
        (sdir / "build_warn.py").write_text("import bpy\n" + ("# pad\n" * 1250), encoding="utf-8")
        bp = root / "hero-blueprint.json"
        bp.write_text(json.dumps({
            "schemaVersion": 1,
            "subAssets": [{"id": "Hero_Shell", "archetype": "BOGUS_TYPE", "materials": ["missing_mat"]}],
            "sockets": [{"name": "Sock_A", "pos": [0, 0, 0], "rotY": 0, "targetSubAsset": "Ghost_Part"}],
        }), encoding="utf-8")
        r_cons = audit_project(proj, "Assets/_AI_Generated/Demo", scripts_dir="AgentBuilders/Blender")
        c_errs = {e["id"] for e in r_cons["errors"]}
        c_warns = {w["id"] for w in r_cons["warnings"]}
        assert {"SCRIPT-BLOAT-MAJOR", "SCRIPT-PROCEDURAL-PIL-FORBIDDEN", "BLUEPRINT-ARCHETYPE-INVALID", "BLUEPRINT-DANGLING-SOCKET"}.issubset(c_errs), c_errs
        assert {"SCRIPT-BLOAT-WARN", "BLUEPRINT-UNKNOWN-MATERIAL"}.issubset(c_warns), c_warns

        # Case 4: Pillar 3 UV Coverage (<55%), Fragmentation (>150 islands) & Zero-Area UV audit via lod-stats.json
        (root / "lod-stats.json").write_text(json.dumps({
            "uvSpaceMode": "packed_01",
            "uvCoveragePct": 28.4,
            "uvIslandCount": 480,
            "zeroAreaUvFaces": 5,
            "flippedUvPct": 8.5,
        }), encoding="utf-8")
        r_uv = audit_project(proj, "Assets/_AI_Generated/Demo")
        uv_errs = {e["id"] for e in r_uv["errors"]}
        assert {"UV-LOW-COVERAGE", "UV-ISLAND-FRAGMENTATION", "UV-ZERO-AREA-FACES", "UV-FLIPPED-FACES"}.issubset(uv_errs), uv_errs

    print("PASS audit_fbx_and_prefabs self-test (0-token FBX/LOD0, Prefab parity, Ortho LOD2, slots, script bloat/PIL, blueprint & UV gate)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", type=Path, help="Unity project root")
    ap.add_argument("--target-dir", default="Assets/_AI_Generated", help="Relative folder under project to audit")
    ap.add_argument("--scene", default=None, help="Optional .unity scene path for auto-reading orthographicSize")
    ap.add_argument("--ortho-size", type=float, default=None, help="Explicit Orthographic camera size in meters")
    ap.add_argument("--scripts-dir", default=None, help="Optional Blender builder scripts directory for bloat/PIL audit")
    ap.add_argument("--material-lib", default=None, help="Optional material-library.json path")
    ap.add_argument("--blueprint", default=None, help="Optional <asset>-blueprint.json path")
    ap.add_argument("--out", type=Path, default=None, help="Write JSON report (e.g. fbx-prefab-audit.json)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.project:
        ap.error("--project is required unless --self-test is set.")

    res = audit_project(
        args.project,
        target_rel=args.target_dir,
        scene_rel=args.scene,
        ortho_size=args.ortho_size,
        scripts_dir=args.scripts_dir,
        material_lib=args.material_lib,
        blueprint=args.blueprint,
    )
    payload = json.dumps(res, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
