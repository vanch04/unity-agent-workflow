#!/usr/bin/env python3
"""
Static Shader Hygiene & Ortho-Safety Linter for Unity 6 URP/BIRP (`shader-audit.json` for Blind QA `qa-shader`).

Zero external pip dependencies (pure Python stdlib).

Checks every `.shader` / `.hlsl` file under target directories or files for:
  1. `ORTHO_DEPTH_UNSAFE` (error): Depth-texture sampling (`SampleSceneDepth`, `_CameraDepthTexture`,
     `LinearEyeDepth`, `Linear01Depth`) WITHOUT an Orthographic projection branch (`unity_OrthoParams`).
     Prevents blown-out white mist/water glare under Orthographic isometric cameras!
  2. `URP_CGPROGRAM_MIX` (error): Legacy `CGPROGRAM` block inside a `UniversalPipeline` shader.
  3. `URP_MISSING_CBUFFER` (warning): URP shader with `Properties` missing `CBUFFER_START(UnityPerMaterial)`
     (breaks SRP Batcher).
  4. `MISSING_INSTANCING` (warning): Non-terrain shader missing `multi_compile_instancing`
     (breaks GPU Instancing).

Usage:
    python -B scripts/python/lint_shaders.py packages/com.vanch.u3d-workflow.urp/Shaders --out shader-audit.json
    python -B scripts/python/lint_shaders.py <project>/Assets/_AI_Generated --out <project>/artifacts/qa-runs/shader-audit.json
    python -B scripts/python/lint_shaders.py --self-test
"""
import argparse
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List

SHADER_EXTS = {".shader", ".hlsl", ".cginc"}
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
LINE_COMMENT = re.compile(r"//[^\n]*")
SHADER_NAME_RE = re.compile(r'Shader\s+"([^"]+)"')
DEPTH_CALL_RE = re.compile(r"\b(SampleSceneDepth|LinearEyeDepth|Linear01Depth|_CameraDepthTexture)\b")
ORTHO_GUARD_RE = re.compile(r"\bunity_OrthoParams\b")


def _strip_comments(text: str) -> str:
    text = BLOCK_COMMENT.sub("", text)
    return LINE_COMMENT.sub("", text)


def _portable_path(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.name


def lint_shader_file(path: Path, base_dir: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    code = _strip_comments(raw)
    name_m = SHADER_NAME_RE.search(code)
    shader_name = name_m.group(1) if name_m else path.name

    is_urp = '"RenderPipeline"' in code and '"UniversalPipeline"' in code
    is_terrain = (
        '"SplatCount"' in code
        or "TerrainLitInput.hlsl" in code
        or "_Control" in code and "_Splat0" in code
    )
    has_properties = bool(re.search(r"\bProperties\s*\{", code))
    uses_depth = bool(DEPTH_CALL_RE.search(code))
    has_ortho_guard = bool(ORTHO_GUARD_RE.search(code))
    has_instancing = "multi_compile_instancing" in code or "instancing_options" in code
    has_cbuffer = "CBUFFER_START(UnityPerMaterial)" in code

    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    if uses_depth and not has_ortho_guard:
        errors.append({
            "rule": "ORTHO_DEPTH_UNSAFE",
            "message": (
                "Samples scene depth or calls LinearEyeDepth/Linear01Depth without branching on "
                "unity_OrthoParams.w (causes glare/depth corruption in Orthographic cameras)."
            ),
        })

    if is_urp and re.search(r"\bCGPROGRAM\b", code):
        errors.append({
            "rule": "URP_CGPROGRAM_MIX",
            "message": "UniversalPipeline shader uses legacy CGPROGRAM instead of HLSLPROGRAM.",
        })

    if path.suffix.lower() == ".shader":
        if is_urp and has_properties and not is_terrain and not has_cbuffer:
            warnings.append({
                "rule": "URP_MISSING_CBUFFER",
                "message": "URP shader missing CBUFFER_START(UnityPerMaterial) (breaks SRP Batcher).",
            })
        if not is_terrain and not has_instancing:
            warnings.append({
                "rule": "MISSING_INSTANCING",
                "message": "Shader missing #pragma multi_compile_instancing.",
            })

    return {
        "file": _portable_path(path, base_dir),
        "shaderName": shader_name,
        "pipeline": "URP" if is_urp else ("HLSL/Include" if path.suffix.lower() != ".shader" else "BIRP/Generic"),
        "usesSceneDepth": uses_depth,
        "orthoSafe": (not uses_depth) or has_ortho_guard,
        "gpuInstancing": has_instancing or is_terrain,
        "srpBatcherCbuffer": has_cbuffer if is_urp else None,
        "errors": errors,
        "warnings": warnings,
    }


def lint_targets(targets: List[Path], base_dir: Path) -> Dict[str, Any]:
    files: List[Path] = []
    for t in targets:
        if t.is_file() and t.suffix.lower() in SHADER_EXTS:
            files.append(t)
        elif t.is_dir():
            for p in sorted(t.rglob("*")):
                if p.is_file() and p.suffix.lower() in SHADER_EXTS:
                    files.append(p)
    files = sorted(set(files))

    per_file = [lint_shader_file(f, base_dir) for f in files]
    all_errors = [
        {"file": row["file"], "shaderName": row["shaderName"], **err}
        for row in per_file
        for err in row["errors"]
    ]
    all_warnings = [
        {"file": row["file"], "shaderName": row["shaderName"], **warn}
        for row in per_file
        for warn in row["warnings"]
    ]
    ortho_violations = sum(1 for e in all_errors if e["rule"] == "ORTHO_DEPTH_UNSAFE")

    return {
        "schemaVersion": 1,
        "passed": len(all_errors) == 0,
        "scannedFiles": len(per_file),
        "errorCount": len(all_errors),
        "warningCount": len(all_warnings),
        "orthoSafetyViolations": ortho_violations,
        "errors": all_errors,
        "warnings": all_warnings,
        "files": per_file,
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-lint-shader-") as tmp:
        root = Path(tmp)
        good = root / "GoodMist.shader"
        good.write_text(
            'Shader "Test/GoodMist" { Properties { _A("A", Float) = 1 } '
            'SubShader { Tags { "RenderPipeline"="UniversalPipeline" } Pass { HLSLPROGRAM\n'
            '#pragma multi_compile_instancing\n'
            'CBUFFER_START(UnityPerMaterial) float _A; CBUFFER_END\n'
            'float d = SampleSceneDepth(uv); float e = (unity_OrthoParams.w > 0.5) ? d : LinearEyeDepth(d, _ZBufferParams);\n'
            'ENDHLSL } } }\n',
            encoding="utf-8",
        )
        bad = root / "BadMist.shader"
        bad.write_text(
            'Shader "Test/BadMist" { Properties { _A("A", Float) = 1 } '
            'SubShader { Tags { "RenderPipeline"="UniversalPipeline" } Pass { HLSLPROGRAM\n'
            'float d = SampleSceneDepth(uv); float e = LinearEyeDepth(d, _ZBufferParams);\n'
            'ENDHLSL } } }\n',
            encoding="utf-8",
        )
        r_good = lint_targets([good], root)
        assert r_good["passed"] and r_good["errorCount"] == 0 and r_good["warningCount"] == 0, r_good

        r_bad = lint_targets([bad], root)
        assert not r_bad["passed"] and r_bad["orthoSafetyViolations"] == 1, r_bad
        assert any(w["rule"] == "URP_MISSING_CBUFFER" for w in r_bad["warnings"]), r_bad
        assert any(w["rule"] == "MISSING_INSTANCING" for w in r_bad["warnings"]), r_bad

    print("PASS lint_shaders self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", type=Path, help="Shader files or directories to lint")
    parser.add_argument("--out", type=Path, default=None, help="Optional output JSON path (e.g. shader-audit.json)")
    parser.add_argument("--fail-on-warnings", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.targets:
        parser.error("Provide at least one shader file or directory, or --self-test.")

    base = Path.cwd()
    report = lint_targets(args.targets, base)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)

    if not report["passed"] or (args.fail_on_warnings and report["warningCount"] > 0):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
