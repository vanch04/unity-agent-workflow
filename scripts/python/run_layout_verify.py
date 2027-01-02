#!/usr/bin/env python3
"""
1-Shot Stage-1 Layout Verification & Capture Runner (0 AI Tokens).

Executes the entire Gate 4 verification & evidence-capture chain in a single
deterministic command so Builder agents never spend 6-8 tool turns or forget
geo.json / audit-mobile-budget.json / overlay_compare.py:
  1. LevelAssemblyTools.CaptureSelfQaViewsJson (qa-views.json -> PNGs)
  2. VerifySceneGeometry.RunJson               (-> geo.json)
  3. AuditMobileBudget.RunJson                 (-> audit-mobile-budget.json)
  4. QaCaptureAndInspectTools.InspectShadersAndDetailsJson (-> shader-audit.json)
  5. overlay_compare.py                        (-> overlay-macro-overview.png + tri-view-gate-sheet.png)

Usage:
  python -B scripts/python/run_layout_verify.py \
      --project C:/path/to/unity-project --map-id ngu-doc-v2 \
      --ref artifacts/references/ngu-doc-v2/01_overview.jpg
  python -B scripts/python/run_layout_verify.py --self-test
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


KIT_ROOT = Path(__file__).resolve().parents[2]
UNITY_TOOLS = KIT_ROOT / "scripts" / "unity" / "Tools"
UNITY_CHECKS = KIT_ROOT / "scripts" / "unity" / "Checks"
OVERLAY_PY = KIT_ROOT / "scripts" / "python" / "overlay_compare.py"


def _run(cmd: List[str], cwd: Path) -> Dict[str, Any]:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    return {
        "command": " ".join(cmd),
        "exitCode": proc.returncode,
        "_stdoutFull": proc.stdout or "",
        "stdoutTail": (proc.stdout or "")[-800:],
        "stderrTail": (proc.stderr or "")[-600:],
    }


def _unity_run_cmd(project: Path, cs_file: Path, entry: str, args_json: str) -> List[str]:
    return [
        "unity", "command", "script", "run",
        "--project-path", str(project),
        "--caller", "plugin",
        "--skill", "u3d-level-layout",
        "--",
        "--file", str(cs_file),
        "--entry", entry,
        "--args", args_json,
    ]


def build_command_plan(project: Path, map_id: str, ref_rel: str, qa_dir_rel: str) -> List[Dict[str, Any]]:
    data_rel = f"Assets/_AI_Generated/Maps/{map_id}/Data"
    catalog_rel = f"{data_rel}/placement-catalog.json"
    qa_views_rel = f"{data_rel}/qa-views.json"
    shader_inspect_rel = f"{data_rel}/shader-inspect.json"
    return [
        {
            "step": "capture_views",
            "cmd": _unity_run_cmd(
                project,
                UNITY_TOOLS / "LevelAssemblyTools.cs",
                "LevelAssemblyTools.CaptureSelfQaViewsJson",
                json.dumps([qa_views_rel]),
            ),
        },
        {
            "step": "verify_scene_geometry",
            "cmd": _unity_run_cmd(
                project,
                UNITY_CHECKS / "VerifySceneGeometry.cs",
                "VerifySceneGeometry.RunJson",
                json.dumps([catalog_rel]),
            ),
            "saveJsonTo": f"{qa_dir_rel}/geo.json",
        },
        {
            "step": "audit_mobile_budget",
            "cmd": _unity_run_cmd(
                project,
                UNITY_CHECKS / "AuditMobileBudget.cs",
                "AuditMobileBudget.RunJson",
                "[]",
            ),
            "saveJsonTo": f"{qa_dir_rel}/audit-mobile-budget.json",
        },
        {
            "step": "inspect_shaders",
            "cmd": _unity_run_cmd(
                project,
                UNITY_TOOLS / "QaCaptureAndInspectTools.cs",
                "QaCaptureAndInspectTools.InspectShadersAndDetailsJson",
                json.dumps([shader_inspect_rel]),
            ),
            "saveJsonTo": f"{qa_dir_rel}/shader-audit.json",
        },
        {
            "step": "overlay_compare",
            "cmd": [
                sys.executable, "-B", str(OVERLAY_PY),
                ref_rel,
                f"{qa_dir_rel}/overview-iso.png",
                "--mode", "full",
                "--out", f"{qa_dir_rel}/overlay-macro-overview.png",
                "--topdown-ref", f"{qa_dir_rel}/rectified-ground.png",
                "--topdown-unity", f"{qa_dir_rel}/topdown-90.png",
                "--out-sheet", f"{qa_dir_rel}/tri-view-gate-sheet.png",
            ],
        },
    ]


def _extract_json_block(text: str) -> str:
    s = text.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        return s[start : end + 1]
    return s


def run_self_test() -> None:
    plan = build_command_plan(Path("C:/tmp/proj"), "demo-map", "artifacts/references/demo-map/01_overview.jpg", "artifacts/qa-runs/demo-map/step-02-layout")
    assert len(plan) == 5, f"Expected 5 verification steps, got {len(plan)}"
    assert [p["step"] for p in plan] == [
        "capture_views",
        "verify_scene_geometry",
        "audit_mobile_budget",
        "inspect_shaders",
        "overlay_compare",
    ]
    assert OVERLAY_PY.is_file(), f"Missing overlay_compare.py at {OVERLAY_PY}"
    print("PASS run_layout_verify self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="Unity project root")
    parser.add_argument("--map-id", type=str, help="Map ID (e.g. ngu-doc-v2)")
    parser.add_argument("--ref", type=str, help="Project-relative primary overview ref path")
    parser.add_argument("--qa-dir", type=str, default=None, help="Project-relative QA output dir (default: artifacts/qa-runs/<mapId>/step-02-layout)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return
    if not args.project or not args.map_id or not args.ref:
        parser.error("Provide --project, --map-id, and --ref (or --self-test)")

    qa_dir_rel = args.qa_dir or f"artifacts/qa-runs/{args.map_id}/step-02-layout"
    qa_abs = args.project / qa_dir_rel
    qa_abs.mkdir(parents=True, exist_ok=True)

    # Mirror placement-catalog.json into QA folder for Blind QA sandbox
    src_cat = args.project / f"Assets/_AI_Generated/Maps/{args.map_id}/Data/placement-catalog.json"
    if src_cat.is_file():
        shutil.copy2(src_cat, qa_abs / "placement-catalog.json")

    plan = build_command_plan(args.project, args.map_id, args.ref, qa_dir_rel)
    results = []
    passed = True
    for item in plan:
        res = _run(item["cmd"], args.project)
        res["step"] = item["step"]
        if res["exitCode"] == 0 and item.get("saveJsonTo"):
            out_path = args.project / item["saveJsonTo"]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            json_text = _extract_json_block(res.get("_stdoutFull") or res["stdoutTail"])
            if json_text.startswith("{"):
                out_path.write_text(json_text, encoding="utf-8")
        res.pop("_stdoutFull", None)
        if res["exitCode"] != 0:
            passed = False
        results.append(res)
        if not passed:
            break

    summary = {"passed": passed, "mapId": args.map_id, "qaDir": qa_dir_rel, "steps": results}
    print(json.dumps(summary, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
