#!/usr/bin/env python3
"""
Unity Agent Workflow v6.0 -- Lean 0-Token Hard Technical Pre-Check (`precheck.py`).

Replaces the bloated 2,046-line `qa_precheck.py` with ONLY objective binary technical invariants
(ZERO Goodhart's Law cosmetic traps, ZERO Blender-Cycles asset approvals!).

Exit Codes:
  0  : STATIC_PASS (all hard invariants passed & `--static-only` -> skip Blind QA AI, 0 tokens)
  2  : PRECHECK_FAIL (one or more hard invariants failed -> write qa-report.json, 0 AI tokens)
  10 : NEED_UNITY_VISUAL_QA (all hard invariants passed -> proceed to Unity-Render Blind QA AI)
"""
import argparse
import json
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VALID_STAGES = ("layout", "lookdev", "assets", "assembly", "qa")
EXIT_STATIC_PASS = 0
EXIT_PRECHECK_FAIL = 2
EXIT_NEED_VISUAL_QA = 10


def _defect(did: str, ev: str, region: str, observed: str, expected: str, fix: str) -> Dict[str, str]:
    return {
        "id": did,
        "severity": "blocker",
        "evidenceImage": ev,
        "region": region,
        "observed": observed,
        "expected": expected,
        "fixHint": fix,
    }


def _find(files: List[Path], names: Tuple[str, ...]) -> Optional[Path]:
    low_map = {f.name.lower(): f for f in files}
    for n in names:
        nl = n.lower()
        if nl in low_map:
            return low_map[nl]
        for fname, fpath in low_map.items():
            if fname.endswith("__" + nl):
                return fpath
    return None


def _load_json(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return None, f"Expected JSON object in '{path.name}'."
        return data, None
    except Exception as exc:
        return None, f"Invalid JSON in '{path.name}': {exc}"


def _read_image_dims(path: Path) -> Optional[Tuple[int, int]]:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return (int(w), int(h)) if (w > 0 and h > 0) else None
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i, n = 2, len(data)
        while i + 9 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            m = data[i]
            i += 1
            if m in (0xD8, 0xD9, 0x01) or (0xD0 <= m <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg = struct.unpack(">H", data[i:i + 2])[0]
            if seg < 2 or i + seg > n:
                break
            if m in (0xC0, 0xC1, 0xC2, 0xC3):
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return (int(w), int(h)) if (w > 0 and h > 0) else None
            i += seg
    return None


def _check_images(stage: str, ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any], static_only: bool) -> None:
    imgs = [p for p in ev_files if p.suffix.lower() in IMAGE_EXTS]
    metrics["evidenceImageCount"] = len(imgs)
    if static_only:
        return
    if not imgs:
        defects.append(_defect(
            "PRE-NO-UNITY-IMAGES", "none", "evidence/",
            "0 rendered Unity evidence images found.",
            "At least 1 crisp Unity RenderTexture PNG (>= 512x360).",
            "Capture real Unity renders before submitting to Blind QA.",
        ))
        return

    for img in imgs:
        reviewed.append(f"evidence/{img.name}")
        dims = _read_image_dims(img)
        if dims is None:
            defects.append(_defect(
                "PRE-CORRUPT-IMAGE", img.name, "header",
                f"Image '{img.name}' has invalid PNG/JPEG header or 0 bytes.",
                "Valid non-empty PNG/JPEG image.",
                "Re-capture the Unity screenshot cleanly.",
            ))
        elif dims[0] < 512 or dims[1] < 360:
            defects.append(_defect(
                "PRE-LOWRES-IMAGE", img.name, "resolution",
                f"Image '{img.name}' is {dims[0]}x{dims[1]} (< 512x360).",
                "At least 1280x720 (or >= 512x360) sharp Unity capture so Blind QA can inspect textures & normals.",
                "Render Unity captures at 1280x720 or 1920x1080.",
            ))

    # Enforce Unity-Render QA on `assets` stage (NEVER approve Blender-Cycles-only captures!)
    if stage == "assets":
        unity_imgs = [
            p for p in imgs
            if any(tok in p.name.lower() for tok in ("unity-", "unity_", "study-", "flora-", "library-", "tier1-"))
        ]
        metrics["unityAssetImageCount"] = len(unity_imgs)
        if not unity_imgs:
            defects.append(_defect(
                "PRE-ASSET-CYCLES-ONLY", imgs[0].name, "evidence/",
                f"Only non-Unity image(s) staged ({', '.join(p.name for p in imgs[:3])}); missing Unity Study Render.",
                "Real Unity renders (`unity-hero-3q.png`, `unity-turnaround.png`, `unity-lods.png`, or `flora-sheet.png`).",
                "Run AssetStudyTools.ImportAndCaptureUnityStudyJson (or let runner.py Unity Study Hook capture it) — NEVER grade assets on Blender Cycles renders.",
            ))


def _check_asset_audit(ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any]) -> None:
    f = _find(ev_files, ("asset-audit.json",))
    if not f:
        return
    reviewed.append(f"evidence/{f.name}")
    data, err = _load_json(f)
    if err or not data:
        defects.append(_defect("PRE-ASSET-AUDIT-JSON", f.name, "root", err or "Invalid", "Valid JSON", "Re-run AssetStudyTools."))
        return
    errs = data.get("errors") if isinstance(data.get("errors"), list) else []
    metrics["assetAuditPassed"] = bool(data.get("passed", len(errs) == 0))
    if data.get("passed") is False or errs:
        defects.append(_defect(
            "PRE-ASSET-AUDIT-FAIL", f.name, "errors",
            f"AssetStudyTools audit failed ({len(errs)} error(s)): {'; '.join(str(e) for e in errs[:3])}",
            "passed=true, 0 errors (Normals=Import, valid LODs, 0 missing materials/pink shaders).",
            "Fix reported prefab/FBX importer errors and re-capture Unity Study.",
        ))


def _check_lookdev_integrity(ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any]) -> None:
    f = _find(ev_files, ("lookdev-integrity.json",))
    if not f:
        return
    reviewed.append(f"evidence/{f.name}")
    data, err = _load_json(f)
    if err or not data:
        defects.append(_defect("PRE-LOOKDEV-JSON", f.name, "root", err or "Invalid", "Valid JSON", "Re-run SampleSceneProbe.AuditLookdevJson."))
        return

    recalc = data.get("recalculatedNormalMapMeshes") if isinstance(data.get("recalculatedNormalMapMeshes"), list) else []
    c0 = data.get("cascade0RangeMeters")
    issues = data.get("issues") if isinstance(data.get("issues"), list) else []
    metrics["lookdevPassed"] = bool(data.get("passed", False))
    metrics["recalculatedNormalMapCount"] = len(recalc)
    if isinstance(c0, (int, float)):
        metrics["cascade0RangeMeters"] = float(c0)

    if recalc:
        defects.append(_defect(
            "PRE-LOOKDEV-RECALC-NORMALS", f.name, "recalculatedNormalMapMeshes",
            f"{len(recalc)} normal-mapped FBX mesh(es) use Calculate normals instead of Import: {', '.join(str(x) for x in recalc[:3])}.",
            "0 meshes with recalculated normals (U3DAssetImportGuard / ModelImporterNormals.Import + CalculateMikk).",
            "Reimport FBX with ModelImporterNormals.Import + CalculateMikk.",
        ))
    if isinstance(c0, (int, float)) and float(c0) > 60.0:
        defects.append(_defect(
            "PRE-LOOKDEV-CASCADE0-BLURRY", f.name, "cascade0RangeMeters",
            f"URP Cascade 0 spans {float(c0):.1f} m (> 60 m), blurring close-up architectural shadows.",
            "Cascade 0 <= 45–60 m via LookdevPresetEngine.cs.",
            "Run LookdevPresetEngine.ApplyProfileJson to tighten cascade4Split.x.",
        ))
    if data.get("passed") is False or issues:
        defects.append(_defect(
            "PRE-LOOKDEV-INTEGRITY-FAIL", f.name, "issues",
            f"LookDev integrity failed: {'; '.join(str(x) for x in issues[:3]) or 'passed=false'}",
            "passed=true with ACES Tonemapping, 0 double-darkened/glossy materials, and reachable shadows.",
            "Run LookdevPresetEngine.ApplyProfileJson and re-capture.",
        ))


def _check_geo(ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any]) -> None:
    f = _find(ev_files, ("geo.json",))
    if not f:
        return
    reviewed.append(f"evidence/{f.name}")
    data, err = _load_json(f)
    if err or not data:
        defects.append(_defect("PRE-GEO-JSON", f.name, "root", err or "Invalid", "Valid JSON", "Re-run VerifySceneGeometry.RunJson."))
        return
    ec = int(data.get("errorCount") or 0)
    mp = int(data.get("missingPrefabCount") or 0)
    ps = int(data.get("pinkOrMissingShaderCount") or 0)
    metrics.update({"geoErrorCount": ec, "missingPrefabCount": mp, "pinkOrMissingShaderCount": ps})
    if data.get("passed") is False or ec > 0 or mp > 0 or ps > 0:
        defects.append(_defect(
            "PRE-GEO-HARD-ERROR", f.name, "errors",
            f"VerifySceneGeometry failed (errors={ec}, missingPrefabs={mp}, pinkShaders={ps}).",
            "0 hard geometry/prefab/shader errors.",
            "Fix floating/disconnected objects or missing prefabs/shaders listed in geo.json.",
        ))


def _check_budget(ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any]) -> None:
    f = _find(ev_files, ("budget.json",))
    if not f:
        return
    reviewed.append(f"evidence/{f.name}")
    data, err = _load_json(f)
    if err or not data:
        defects.append(_defect("PRE-BUDGET-JSON", f.name, "root", err or "Invalid", "Valid JSON", "Re-run AuditMobileBudget.RunFinalJson."))
        return
    errs = data.get("errors") if isinstance(data.get("errors"), list) else []
    metrics["totalLod0Triangles"] = data.get("totalLod0Triangles")
    metrics["budgetPassed"] = bool(data.get("passed", len(errs) == 0))
    if data.get("passed") is False or errs:
        defects.append(_defect(
            "PRE-BUDGET-FAIL", f.name, "errors",
            f"AuditMobileBudget failed ({len(errs)} error(s)): {'; '.join(str(e) for e in errs[:3])}",
            "passed=true within scene/per-instance/terrain/grove budgets.",
            "Trim excess tris or swap heavy trees to <=120t Grove prefabs.",
        ))


def _check_playmode(ev_files: List[Path], defects: List[Dict[str, str]], reviewed: List[str], metrics: Dict[str, Any]) -> None:
    f = _find(ev_files, ("playmode-snapshot.json",))
    if not f:
        return
    reviewed.append(f"evidence/{f.name}")
    data, err = _load_json(f)
    if err or not data:
        defects.append(_defect("PRE-PLAYMODE-JSON", f.name, "root", err or "Invalid", "Valid JSON", "Re-run SampleSceneProbe."))
        return
    ce = int(data.get("consoleErrors") or 0)
    cf = bool(data.get("compilationFailed", False))
    metrics.update({"consoleErrors": ce, "compilationFailed": cf})
    if ce > 0 or cf:
        defects.append(_defect(
            "PRE-CONSOLE-ERRORS", f.name, "consoleErrors",
            f"Unity consoleErrors={ce}, compilationFailed={cf}.",
            "0 console errors and clean compilation.",
            "Fix all Unity compile/runtime errors before proceeding.",
        ))


def run_precheck(
    stage: str,
    step_id: str,
    sandbox_dir: Path,
    qa_skill: str,
    static_only: bool = False,
) -> Tuple[int, Dict[str, Any]]:
    ev_dir = sandbox_dir / "evidence"
    ev_files = sorted(p for p in ev_dir.rglob("*") if p.is_file()) if ev_dir.is_dir() else []

    defects: List[Dict[str, str]] = []
    reviewed: List[str] = []
    metrics: Dict[str, Any] = {"precheckEngine": "v6.0-hard-invariants"}

    _check_images(stage, ev_files, defects, reviewed, metrics, static_only)
    _check_asset_audit(ev_files, defects, reviewed, metrics)
    _check_lookdev_integrity(ev_files, defects, reviewed, metrics)
    _check_geo(ev_files, defects, reviewed, metrics)
    _check_budget(ev_files, defects, reviewed, metrics)
    _check_playmode(ev_files, defects, reviewed, metrics)

    if defects:
        report = {
            "stepId": step_id,
            "stage": stage,
            "qaSkill": qa_skill,
            "verdict": "FAIL",
            "summary": f"0-token precheck FAILED ({len(defects)} hard technical defect(s)): " + "; ".join(d["id"] for d in defects[:4]),
            "evidenceReviewed": sorted(set(reviewed)),
            "metrics": metrics,
            "defects": defects,
        }
        return EXIT_PRECHECK_FAIL, report

    if static_only:
        report = {
            "stepId": step_id,
            "stage": stage,
            "qaSkill": qa_skill,
            "verdict": "PASS",
            "summary": "0-token static technical precheck PASSED (no visual QA required).",
            "evidenceReviewed": sorted(set(reviewed)),
            "metrics": metrics,
            "defects": [],
        }
        return EXIT_STATIC_PASS, report

    return EXIT_NEED_VISUAL_QA, {
        "stepId": step_id,
        "stage": stage,
        "qaSkill": qa_skill,
        "verdict": "PASS",
        "summary": "0-token hard technical precheck PASSED; proceeding to Unity-Render Blind QA.",
        "evidenceReviewed": sorted(set(reviewed)),
        "metrics": metrics,
        "defects": [],
    }


def _make_png_stub(w: int, h: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00\x00\x00\x00\x00"


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # 1. Cycles-only asset render must FAIL (enforces Unity-Render QA!)
        s1 = root / "s1"
        (s1 / "evidence").mkdir(parents=True)
        (s1 / "evidence/turnaround-sheet.png").write_bytes(_make_png_stub(1280, 720))
        rc1, rep1 = run_precheck("assets", "step-3a", s1, "qa-asset")
        assert rc1 == EXIT_PRECHECK_FAIL and any(d["id"] == "PRE-ASSET-CYCLES-ONLY" for d in rep1["defects"]), (rc1, rep1)

        # 2. Clean Unity Study render + passing asset-audit -> NEED_VISUAL_QA (10)
        s2 = root / "s2"
        (s2 / "evidence").mkdir(parents=True)
        (s2 / "evidence/unity-hero-3q.png").write_bytes(_make_png_stub(1280, 720))
        (s2 / "evidence/asset-audit.json").write_text(json.dumps({"passed": True, "errors": []}), encoding="utf-8")
        rc2, _ = run_precheck("assets", "step-3a", s2, "qa-asset")
        assert rc2 == EXIT_NEED_VISUAL_QA, rc2

        # 3. Lookdev recalculated normals + blurry cascade 0 -> FAIL (2)
        s3 = root / "s3"
        (s3 / "evidence").mkdir(parents=True)
        (s3 / "evidence/vertical-slice.png").write_bytes(_make_png_stub(1280, 720))
        (s3 / "evidence/lookdev-integrity.json").write_text(json.dumps({
            "passed": False,
            "recalculatedNormalMapMeshes": ["PF_Lotus.fbx"],
            "cascade0RangeMeters": 129.6,
            "issues": ["blurry cascade 0"],
        }), encoding="utf-8")
        rc3, rep3 = run_precheck("lookdev", "step-2", s3, "qa-lookdev")
        ids3 = {d["id"] for d in rep3["defects"]}
        assert rc3 == EXIT_PRECHECK_FAIL and "PRE-LOOKDEV-RECALC-NORMALS" in ids3 and "PRE-LOOKDEV-CASCADE0-BLURRY" in ids3, (rc3, ids3)

        # 4. Static-only Play Mode pass -> EXIT_STATIC_PASS (0)
        s4 = root / "s4"
        (s4 / "evidence").mkdir(parents=True)
        (s4 / "evidence/playmode-snapshot.json").write_text(json.dumps({"consoleErrors": 0, "compilationFailed": False}), encoding="utf-8")
        rc4, rep4 = run_precheck("qa", "step-5", s4, "qa-world", static_only=True)
        assert rc4 == EXIT_STATIC_PASS and rep4["verdict"] == "PASS", (rc4, rep4)

    print("PASS precheck.py self-test (4/4 hard-invariant scenarios)")


def main() -> None:
    p = argparse.ArgumentParser(description="Unity Agent Workflow v6.0 0-Token Hard Technical Pre-Check")
    p.add_argument("--stage", choices=VALID_STAGES)
    p.add_argument("--step-id", default="step")
    p.add_argument("--sandbox", type=Path)
    p.add_argument("--qa-skill", default="qa-world")
    p.add_argument("--out", type=Path)
    p.add_argument("--static-only", action="store_true")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        _self_test()
        return
    if not args.stage or not args.sandbox:
        p.error("--stage and --sandbox are required.")
    rc, rep = run_precheck(args.stage, args.step_id, args.sandbox, args.qa_skill, args.static_only)
    if args.out and rc in (EXIT_STATIC_PASS, EXIT_PRECHECK_FAIL):
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    sys.exit(rc)


if __name__ == "__main__":
    main()
