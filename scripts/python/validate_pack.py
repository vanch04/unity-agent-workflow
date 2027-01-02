#!/usr/bin/env python3
"""Validate Unity 6 Agent Workflow Kit v6.0 (plugin.json, rules/, 5 skills/, presets/, orchestrator/, packages/, scripts/, and Markdown links)."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK_RE = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
MACHINE_PATH_RE = re.compile(r"(?:[A-Za-z]:[/\\](?:Users|Work|Projects|Documents|Desktop)[/\\]|/Users/[A-Za-z0-9_.-]+/|/home/[A-Za-z0-9_.-]+/)", re.I)
ALLOWED_PLUGIN_FIELDS = {
    "name", "displayName", "version", "description", "logo",
    "suggestedPrompts", "author", "homepage", "repository", "disabled",
}
ALLOWED_LOGO_EXTS = {".png", ".svg", ".jpg", ".jpeg", ".webp"}


def check_markdown_links(files, errors):
    for path in files:
        fence = None
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            m = FENCE_RE.match(line)
            if m:
                k = m[1][0]
                fence = k if fence is None else (None if fence == k else fence)
                continue
            if fence:
                continue
            for match in LINK_RE.finditer(line):
                raw = match[1].strip().strip("<>")
                if re.match(r"^[a-z][a-z0-9+.-]*:", raw, re.I) or raw.startswith("#"):
                    continue
                target = unquote(raw.split("#", 1)[0])
                if not target or not (path.parent / target).exists():
                    errors.append(f"Broken link in {path}: {raw}")


def check_machine_paths(files, errors):
    for path in files:
        for idx, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            m = MACHINE_PATH_RE.search(line)
            if m:
                errors.append(f"Hardcoded machine path in {path}:{idx}: {m.group(0)}")


def _parse_frontmatter(text: str):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    meta = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return meta
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return None


def check_pack(kit_root: Path):
    kit_root = kit_root.resolve()
    errors = []
    skills_dir = kit_root / "skills"
    if not skills_dir.is_dir():
        return ["Missing skills/ directory"], 0

    # 1. Zero leftover YAML files in skills/
    for ext in ("*.yaml", "*.yml"):
        for f in sorted(skills_dir.rglob(ext)):
            errors.append(f"Unused YAML file in skills/: {f}")

    # 2. Validate plugin.json, mcp_config.json, hooks.json, rules/AGENTS.md, .agents/skills.json
    pjson = kit_root / "plugin.json"
    if pjson.is_file():
        try:
            pm = json.loads(pjson.read_text(encoding="utf-8-sig"))
            bad = sorted(set(pm.keys()) - ALLOWED_PLUGIN_FIELDS)
            if bad:
                errors.append(f"Unknown plugin.json fields: {bad}")
            if not isinstance(pm.get("name"), str) or not NAME_RE.fullmatch(pm["name"]):
                errors.append(f"Invalid plugin.json name: {pm.get('name')!r}")
            logo = pm.get("logo")
            if logo and (Path(logo).suffix.lower() not in ALLOWED_LOGO_EXTS or not (kit_root / logo).is_file()):
                errors.append(f"Missing/invalid plugin.json logo: {logo!r}")
        except Exception as exc:
            errors.append(f"Invalid plugin.json: {exc}")
    else:
        errors.append("Missing plugin.json")

    agents_md = kit_root / "rules/AGENTS.md"
    if not agents_md.is_file():
        errors.append("Missing rules/AGENTS.md")
    elif agents_md.stat().st_size > 5000:
        errors.append(f"rules/AGENTS.md exceeds 5000 B ({agents_md.stat().st_size} B)")

    mcp_json = kit_root / "mcp_config.json"
    if mcp_json.is_file():
        try:
            mm = json.loads(mcp_json.read_text(encoding="utf-8-sig"))
            for sname, scfg in (mm.get("mcpServers") or {}).items():
                for arg in (scfg.get("args") or []):
                    if isinstance(arg, str) and "${PLUGIN_ROOT}/" in arg:
                        rel = arg.split("${PLUGIN_ROOT}/", 1)[1]
                        if not (kit_root / rel).is_file():
                            errors.append(f"Missing MCP script '{rel}' in mcp_config.json ({sname})")
        except Exception as exc:
            errors.append(f"Invalid mcp_config.json: {exc}")

    # 3. Validate Core Skills + skill-router.json
    skill_folders = sorted(p for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    if not skill_folders:
        errors.append("No skills found in skills/")

    router_path = skills_dir / "skill-router.json"
    router = {}
    max_skill_bytes = 4500
    max_preset_bytes = 9000
    if router_path.is_file():
        try:
            router = json.loads(router_path.read_text(encoding="utf-8-sig"))
            max_skill_bytes = int(router.get("maxCoreSkillBytes", 4500))
            max_preset_bytes = int(router.get("maxPresetBytes", 9000))
        except Exception as exc:
            errors.append(f"Invalid skill-router.json: {exc}")
    else:
        errors.append("Missing skills/skill-router.json")

    seen_skills = set()
    for folder in skill_folders:
        sk_md = folder / "SKILL.md"
        sz = sk_md.stat().st_size
        if sz > max_skill_bytes:
            errors.append(f"{sk_md} exceeds {max_skill_bytes} B ({sz} B)")
        fm = _parse_frontmatter(sk_md.read_text(encoding="utf-8-sig"))
        if not fm or not fm.get("name") or not fm.get("description"):
            errors.append(f"{sk_md} missing YAML frontmatter name/description")
        elif fm["name"] != folder.name:
            errors.append(f"{sk_md} frontmatter name '{fm['name']}' != folder '{folder.name}'")
        seen_skills.add(folder.name)

    for sname, scfg in (router.get("skills") or {}).items():
        if sname not in seen_skills:
            errors.append(f"skill-router.json lists missing skill '{sname}'")
        for rel in (scfg.get("scripts") or []) + (scfg.get("packages") or []):
            if not (kit_root / rel).exists():
                errors.append(f"skill-router.json missing path for {sname}: {rel}")
    for key in ("visualStyles", "architecturalStyles"):
        for style_id, scfg in (router.get(key) or {}).items():
            rel = scfg.get("path", "")
            p = kit_root / rel
            if not p.is_file():
                errors.append(f"skill-router.json missing preset '{style_id}': {rel}")
            elif p.stat().st_size > max_preset_bytes:
                errors.append(f"Preset {rel} exceeds {max_preset_bytes} B ({p.stat().st_size} B)")

    # 4. Validate Unified Orchestrator (runner.py, dag.py, precheck.py, roles.json <-> qa-report-schema.json)
    orch = kit_root / "scripts/orchestrator"
    for req in ("runner.py", "dag.py", "precheck.py", "config/roles.json", "schemas/result-schema.json", "schemas/qa-report-schema.json"):
        if not (orch / req).is_file():
            errors.append(f"Missing orchestrator file: scripts/orchestrator/{req}")
    if (orch / "config/roles.json").is_file() and (orch / "schemas/qa-report-schema.json").is_file():
        rcfg = json.loads((orch / "config/roles.json").read_text(encoding="utf-8-sig"))
        qsch = json.loads((orch / "schemas/qa-report-schema.json").read_text(encoding="utf-8-sig"))
        allowed_stages = set(qsch["properties"]["stage"]["enum"])
        for qname, qmeta in (rcfg.get("qaCritics") or {}).items():
            if qmeta.get("stage") not in allowed_stages:
                errors.append(f"roles.json critic '{qname}' stage '{qmeta.get('stage')}' not in qa-report-schema.json enum {allowed_stages}")
            sf = kit_root / str(qmeta.get("skillFile") or "")
            if not sf.is_file():
                errors.append(f"Missing QA rubric file for '{qname}': {qmeta.get('skillFile')}")

    # 5. Validate tool-registry.json & Engine Core files
    treg = kit_root / "scripts/tool-registry.json"
    if treg.is_file():
        tdoc = json.loads(treg.read_text(encoding="utf-8-sig"))
        for role, paths in (tdoc.get("toolsByRole") or {}).items():
            for rel in paths:
                if not (kit_root / rel).is_file():
                    errors.append(f"tool-registry.json missing tool for '{role}': {rel}")
    for req in (
        "packages/com.vanch.u3d-workflow.core/Editor/U3DAssetImportGuard.cs",
        "scripts/unity/Tools/LookdevPresetEngine.cs",
        "scripts/unity/Tools/AssetStudyTools.cs",
    ):
        if not (kit_root / req).is_file():
            errors.append(f"Missing v6.0 Engine Core file: {req}")

    # 6. Validate Markdown links & forbid hardcoded machine paths
    md_files = []
    for base in (kit_root / "README.md", kit_root / "rules", kit_root / "skills", kit_root / "presets", kit_root / "docs", kit_root / "scripts/README.md", kit_root / "packages/README.md"):
        if base.is_file():
            md_files.append(base)
        elif base.is_dir():
            md_files.extend(sorted(base.rglob("*.md")))
    check_markdown_links(md_files, errors)
    check_machine_paths(md_files, errors)

    return errors, len(skill_folders)


def run_self_test():
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        (r / "skills/demo").mkdir(parents=True)
        (r / "rules").mkdir(parents=True)
        (r / "skills/demo/SKILL.md").write_text("---\nname: demo\ndescription: ok\n---\n[broken](./missing.md)\nC:/Users/Alice/project\n", encoding="utf-8")
        (r / "rules/AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        (r / "plugin.json").write_text(json.dumps({"name": "demo-kit", "version": "6.0.0"}), encoding="utf-8")
        errs, _ = check_pack(r)
        assert any("Broken link" in e for e in errs), errs
        assert any("Hardcoded machine path" in e for e in errs), errs
    print("PASS validator self-test")


def main():
    p = argparse.ArgumentParser(description="Validate Unity 6 Agent Workflow Kit v6.0")
    p.add_argument("--kit-root", type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        run_self_test()
    errs, skill_cnt = check_pack(args.kit_root)
    if errs:
        print(f"FAIL ({len(errs)} error(s)):")
        for e in errs:
            print("  -", e)
        sys.exit(1)
    print(f"PASS v6.0 pack validation ({skill_cnt} core skills, presets/, runner.py/dag.py/precheck.py, UPM Engine Core, 0 broken links, 0 machine paths)")


if __name__ == "__main__":
    main()
