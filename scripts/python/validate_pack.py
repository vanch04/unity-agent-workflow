#!/usr/bin/env python3
"""Validate the portable Unity 6 skill/plugin pack (plugin.json, rules/, skills/, lessons/, scripts/, docs/, and Markdown links)."""
import argparse
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote

NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
MACHINE_PATH = re.compile(r"(?:[A-Za-z]:[/\\](?:Users|Work|Projects|Documents|Desktop)[/\\]|/Users/[A-Za-z0-9_.-]+/|/home/[A-Za-z0-9_.-]+/)", re.I)
ALLOWED_PLUGIN_FIELDS = {
    "name", "displayName", "version", "description", "logo",
    "suggestedPrompts", "author", "homepage", "repository", "disabled",
}
ALLOWED_LOGO_EXTS = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
HOOK_TOOL_EVENTS = {"PreToolUse", "PostToolUse"}
HOOK_FLAT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation", "Stop"}
ALLOWED_HOOK_KEYS = {"enabled"} | HOOK_TOOL_EVENTS | HOOK_FLAT_EVENTS
REL_SCRIPT_TOKEN = re.compile(r"(?:^|\s)(?:\./)?((?:scripts|hooks)/[^\s\"']+\.(?:py|sh|ps1|mjs|js|cmd|bat))(?:\s|$)")


def discover_skills(pack: Path):
    """Discover skills in either flat 1-level layout (Plugin-native) or legacy core/ + specialized/ layout."""
    found = []
    tiers = [pack / "core", pack / "specialized"]
    if any(t.is_dir() for t in tiers):
        for tier_dir in tiers:
            if not tier_dir.is_dir():
                continue
            for folder in sorted(p for p in tier_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
                found.append((tier_dir.name, folder))
    else:
        for folder in sorted(p for p in pack.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
            found.append(("flat", folder))
    return found


def check_markdown_links(files, errors):
    for path in files:
        fence = None
        for line in path.read_text(encoding="utf-8").splitlines():
            marker = FENCE.match(line)
            if marker:
                kind = marker[1][0]
                fence = kind if fence is None else None if fence == kind else fence
                continue
            if fence:
                continue
            for match in LINK.finditer(line):
                raw = match[1].strip().strip("<>")
                if re.match(r"^[a-z][a-z0-9+.-]*:", raw, re.I) or raw.startswith("#"):
                    continue
                target = unquote(raw.split("#", 1)[0])
                if not target or not (path.parent / target).exists():
                    errors.append(f"Broken link in {path}: {raw}")


def check_hardcoded_machine_paths(files, errors):
    for path in files:
        for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            m = MACHINE_PATH.search(line)
            if m:
                errors.append(f"Hardcoded machine path in {path}:{idx}: {m.group(0)}")


def check_pack(pack: Path, kit_root: Path = None):
    errors = []
    discovered = discover_skills(pack)
    if not discovered:
        return ["No skills found"], 0

    # 1. Forbid leftover Codex YAML metadata inside the skill pack.
    for leftover in sorted(pack.rglob("*.yaml")):
        errors.append(f"Unused YAML file should be removed: {leftover}")
    for leftover in sorted(pack.rglob("*.yml")):
        errors.append(f"Unused YAML file should be removed: {leftover}")

    # 2. Validate native Antigravity plugin.json & rules/AGENTS.md if present at kit_root.
    if kit_root is not None:
        plugin_json = kit_root / "plugin.json"
        if plugin_json.is_file():
            try:
                pmeta = json.loads(plugin_json.read_text(encoding="utf-8"))
                unknown = sorted(set(pmeta.keys()) - ALLOWED_PLUGIN_FIELDS)
                if unknown:
                    errors.append(f"Unknown top-level field(s) in {plugin_json}: {unknown}")
                pname = pmeta.get("name", "")
                if not isinstance(pname, str) or not NAME.fullmatch(pname):
                    errors.append(f"Invalid plugin.json name: {pname!r}")
                logo = pmeta.get("logo")
                if logo is not None:
                    if (
                        not isinstance(logo, str)
                        or not logo.strip()
                        or re.match(r"^(?:https?://|/|[A-Za-z]:[/\\])", logo)
                        or Path(logo).suffix.lower() not in ALLOWED_LOGO_EXTS
                    ):
                        errors.append(f"Invalid plugin.json logo (must be relative image path): {logo!r}")
                    elif not (kit_root / logo).is_file():
                        errors.append(f"Missing plugin.json logo file: {kit_root / logo}")
                if not (kit_root / "rules/AGENTS.md").is_file():
                    errors.append(f"Missing rules/AGENTS.md for plugin at {kit_root}")
            except (ValueError, TypeError) as exc:
                errors.append(f"Invalid JSON in {plugin_json}: {exc}")

        mcp_json = kit_root / "mcp_config.json"
        if mcp_json.is_file():
            try:
                mmeta = json.loads(mcp_json.read_text(encoding="utf-8"))
                servers = mmeta.get("mcpServers") if isinstance(mmeta, dict) else None
                if not isinstance(servers, dict) or not servers:
                    errors.append(f"Invalid mcp_config.json (missing non-empty 'mcpServers' object): {mcp_json}")
                else:
                    for sname, scfg in servers.items():
                        if not isinstance(scfg, dict) or not isinstance(scfg.get("command"), str) or not scfg["command"].strip():
                            errors.append(f"Invalid MCP server '{sname}' in {mcp_json}: missing 'command'")
                            continue
                        for arg in scfg.get("args") or []:
                            if isinstance(arg, str) and "${PLUGIN_ROOT}/" in arg:
                                rel = arg.split("${PLUGIN_ROOT}/", 1)[1]
                                if not (kit_root / rel).is_file():
                                    errors.append(f"Missing MCP server script '{rel}' referenced by {mcp_json} server '{sname}'")
            except (ValueError, TypeError) as exc:
                errors.append(f"Invalid JSON in {mcp_json}: {exc}")

        hooks_json = kit_root / "hooks.json"
        if hooks_json.is_file():
            try:
                hmeta = json.loads(hooks_json.read_text(encoding="utf-8"))
                if not isinstance(hmeta, dict):
                    errors.append(f"Invalid hooks.json root (expected object): {hooks_json}")
                else:
                    for hname, hcfg in hmeta.items():
                        if not isinstance(hcfg, dict):
                            errors.append(f"Invalid hook '{hname}' in {hooks_json}: expected object")
                            continue
                        bad_keys = sorted(set(hcfg.keys()) - ALLOWED_HOOK_KEYS)
                        if bad_keys:
                            errors.append(f"Unknown event/field(s) in hooks.json '{hname}': {bad_keys}")
                        handlers = []
                        for ev in HOOK_TOOL_EVENTS:
                            if ev in hcfg:
                                groups = hcfg[ev]
                                if not isinstance(groups, list):
                                    errors.append(f"hooks.json '{hname}.{ev}' must be an array")
                                    continue
                                for grp in groups:
                                    if not isinstance(grp, dict) or not isinstance(grp.get("matcher"), str) or not isinstance(grp.get("hooks"), list):
                                        errors.append(f"Invalid matcher group in hooks.json '{hname}.{ev}'")
                                        continue
                                    handlers.extend(grp["hooks"])
                        for ev in HOOK_FLAT_EVENTS:
                            if ev in hcfg:
                                if not isinstance(hcfg[ev], list):
                                    errors.append(f"hooks.json '{hname}.{ev}' must be an array")
                                    continue
                                handlers.extend(hcfg[ev])
                        for hobj in handlers:
                            cmd = hobj.get("command") if isinstance(hobj, dict) else None
                            if not isinstance(cmd, str) or not cmd.strip():
                                errors.append(f"Missing command string in hooks.json '{hname}'")
                                continue
                            for sm in REL_SCRIPT_TOKEN.finditer(cmd):
                                spath = sm.group(1)
                                if not (kit_root / spath).is_file():
                                    errors.append(f"Missing hook script '{spath}' referenced by hooks.json '{hname}'")
            except (ValueError, TypeError) as exc:
                errors.append(f"Invalid JSON in {hooks_json}: {exc}")

    # 3. Load skill-router.json for 3-tier validation & size-budget enforcement.
    router_path = pack / "skill-router.json"
    router = None
    max_core_bytes = 6000
    max_spec_bytes = 6000
    max_lesson_bytes = 12000
    max_router_bytes = 7500
    if router_path.is_file():
        try:
            router_bytes = router_path.read_bytes()
            router = json.loads(router_bytes.decode("utf-8"))
            max_core_bytes = int(router.get("maxCoreSkillBytes", 6000))
            max_spec_bytes = int(router.get("maxSpecializedSkillBytes", 6000))
            max_lesson_bytes = int(router.get("maxLessonFileBytes", 12000))
            max_router_bytes = int(router.get("maxRouterBytes", 7500))
            if len(router_bytes) > max_router_bytes:
                errors.append(f"Router bloat at {router_path}: {len(router_bytes)} bytes exceeds {max_router_bytes}-byte budget")
        except (ValueError, TypeError) as exc:
            errors.append(f"Invalid JSON in {router_path}: {exc}")

    r_skills_meta = router.get("skills", {}) if router is not None else {}

    disk_skills = {}
    for layout_tier, folder in discovered:
        path = folder / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        size_bytes = len(text.encode("utf-8"))
        logical_tier = (
            r_skills_meta.get(folder.name, {}).get("tier", layout_tier)
            if layout_tier == "flat"
            else layout_tier
        )
        budget = max_core_bytes if logical_tier == "core" else max_spec_bytes
        if size_bytes > budget:
            errors.append(f"Skill bloat at {path}: {size_bytes} bytes exceeds {budget}-byte budget")

        header = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
        if not header:
            errors.append(f"Invalid frontmatter at {path}")
            continue
        fields = {}
        for line in header[1].splitlines():
            match = re.fullmatch(r"([a-z-]+):\s*(.+)", line)
            if not match:
                errors.append(f"Unsupported frontmatter line at {path}")
                continue
            key, value = match.groups()
            if key in fields:
                errors.append(f"Duplicate field {key} at {path}")
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    errors.append(f"Invalid quoted value at {path}")
            fields[key] = value
        name, desc = fields.get("name", ""), fields.get("description", "")
        if not NAME.fullmatch(name) or len(name) > 64 or name != folder.name:
            errors.append(f"Invalid or mismatched skill name at {path}")
        if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
            errors.append(f"Invalid description at {path}")
        if name in disk_skills:
            errors.append(f"Duplicate skill name '{name}' across tiers")
        disk_skills[name] = (layout_tier, path.relative_to(pack).as_posix())

    # 4. Validate skill-router.json matches disk 1:1 (paths, logical tiers, delegates, scripts, lessons, styles).
    if router is not None:
        r_skills = router.get("skills", {})
        if set(r_skills.keys()) != set(disk_skills.keys()):
            missing_in_router = sorted(set(disk_skills.keys()) - set(r_skills.keys()))
            extra_in_router = sorted(set(r_skills.keys()) - set(disk_skills.keys()))
            if missing_in_router:
                errors.append(f"Skills missing from skill-router.json: {missing_in_router}")
            if extra_in_router:
                errors.append(f"Unknown skills in skill-router.json: {extra_in_router}")
        for name, entry in r_skills.items():
            if name not in disk_skills:
                continue
            layout_tier, rel_path = disk_skills[name]
            rtier = entry.get("tier")
            if rtier not in ("core", "specialized"):
                errors.append(f"Invalid router tier for {name}: {rtier!r} (expected 'core' or 'specialized')")
            if layout_tier != "flat" and rtier != layout_tier:
                errors.append(f"Router tier mismatch for {name}: router={rtier} disk={layout_tier}")
            if entry.get("path") != rel_path:
                errors.append(f"Router path mismatch for {name}: router={entry.get('path')} disk={rel_path}")
            parent = entry.get("parent")
            if parent and parent not in disk_skills:
                errors.append(f"Unknown parent '{parent}' for {name} in skill-router.json")
            for role, target in entry.get("delegates", {}).items():
                if target not in disk_skills:
                    errors.append(f"Unknown delegate '{target}' ({role}) for {name} in skill-router.json")
            if kit_root is not None:
                for sc in entry.get("scripts", []):
                    if not (kit_root / sc).exists():
                        errors.append(f"Missing script '{sc}' referenced by {name} in skill-router.json")
                for pkg in entry.get("packages", []):
                    pp = kit_root / pkg
                    if not pp.is_dir() or not (pp / "package.json").is_file():
                        errors.append(f"Missing UPM package '{pkg}' referenced by {name} in skill-router.json")
                for ls in entry.get("lessons", []):
                    lp = kit_root / ls
                    if not lp.is_file():
                        errors.append(f"Missing Tier-3 lesson '{ls}' referenced by {name} in skill-router.json")
                    elif len(lp.read_bytes()) > max_lesson_bytes:
                        errors.append(f"Tier-3 lesson bloat at {lp}: {len(lp.read_bytes())} bytes exceeds {max_lesson_bytes}-byte budget")

        if kit_root is not None:
            lessons_index = router.get("lessonsIndex")
            if lessons_index and not (kit_root / lessons_index).is_file():
                errors.append(f"Missing lessonsIndex '{lessons_index}' in skill-router.json")
            for st_key, st_cfg in router.get("architecturalStyles", {}).items():
                sp = kit_root / st_cfg.get("path", "")
                if not sp.is_file():
                    errors.append(f"Missing architectural style '{st_key}' path '{st_cfg.get('path')}' in skill-router.json")
                elif len(sp.read_bytes()) > max_lesson_bytes:
                    errors.append(f"Architectural style bloat at {sp}: {len(sp.read_bytes())} bytes exceeds {max_lesson_bytes}-byte budget")
            vstyles = router.get("visualStyles", {})
            for vs_key, vs_cfg in vstyles.items():
                vp = kit_root / vs_cfg.get("path", "")
                if not vp.is_file():
                    errors.append(f"Missing visual style '{vs_key}' path '{vs_cfg.get('path')}' in skill-router.json")
                elif len(vp.read_bytes()) > max_lesson_bytes:
                    errors.append(f"Visual style bloat at {vp}: {len(vp.read_bytes())} bytes exceeds {max_lesson_bytes}-byte budget")
            for p_name, p_cfg in router.get("visualStylePresets", {}).items():
                prim = p_cfg.get("primary") or []
                if len(prim) != 2 or prim[0] not in vstyles:
                    errors.append(f"Invalid primary visualStyle in preset '{p_name}': {prim}")
                total_w = float(prim[1]) if len(prim) == 2 else 0.0
                for sec in p_cfg.get("secondary", []) or []:
                    if len(sec) != 2 or sec[0] not in vstyles:
                        errors.append(f"Invalid secondary visualStyle in preset '{p_name}': {sec}")
                    else:
                        total_w += float(sec[1])
                if abs(total_w - 1.0) > 0.02:
                    errors.append(f"Visual style preset '{p_name}' weights sum to {total_w:.2f} (expected 1.0)")

        for stage_name, stage_cfg in router.get("stages", {}).items():
            for grp in ("core", "specialized"):
                for sname in stage_cfg.get(grp, []):
                    if sname not in disk_skills:
                        errors.append(f"Unknown skill '{sname}' in stage '{stage_name}' of skill-router.json")

        ext_unity = router.get("externalUnityPlugin") or {}
        for sk_name, ext_list in (ext_unity.get("delegatesBySkill") or {}).items():
            if sk_name not in disk_skills:
                errors.append(f"Unknown skill '{sk_name}' in externalUnityPlugin.delegatesBySkill of skill-router.json")
            if not isinstance(ext_list, list) or not all(isinstance(x, str) and x.strip() for x in ext_list):
                errors.append(f"Invalid externalUnityPlugin delegates list for '{sk_name}' in skill-router.json")

        for opt_plug, opt_cfg in (router.get("optionalExternalPlugins") or {}).items():
            if not isinstance(opt_cfg, dict):
                errors.append(f"Invalid optionalExternalPlugins entry '{opt_plug}' in skill-router.json")
                continue
            for sk_name, ext_list in (opt_cfg.get("delegatesBySkill") or {}).items():
                if sk_name not in disk_skills:
                    errors.append(f"Unknown skill '{sk_name}' in optionalExternalPlugins.{opt_plug}.delegatesBySkill of skill-router.json")
                if not isinstance(ext_list, list) or not all(isinstance(x, str) and x.strip() for x in ext_list):
                    errors.append(f"Invalid optionalExternalPlugins.{opt_plug} delegates list for '{sk_name}' in skill-router.json")

    # 5. Validate .agents/skills.json discovery entries point to real 1-level skill directories.
    if kit_root is not None:
        skills_json = kit_root / ".agents/skills.json"
        if skills_json.is_file():
            try:
                cfg = json.loads(skills_json.read_text(encoding="utf-8"))
                entry_dirs = [kit_root / e["path"] for e in cfg.get("entries", []) if "path" in e]
                for d in entry_dirs:
                    if not d.is_dir():
                        errors.append(f".agents/skills.json entry directory does not exist: {d}")
                discovered_by_cfg = set()
                for d in entry_dirs:
                    if d.is_dir():
                        for p in d.iterdir():
                            if p.is_dir() and (p / "SKILL.md").is_file():
                                discovered_by_cfg.add(p.name)
                if discovered_by_cfg != set(disk_skills.keys()):
                    errors.append(
                        f".agents/skills.json discovery mismatch: cfg={sorted(discovered_by_cfg)} disk={sorted(disk_skills.keys())}"
                    )
            except (ValueError, TypeError) as exc:
                errors.append(f"Invalid JSON in {skills_json}: {exc}")

    # 6. Validate shared Unity 6 UPM packages under packages/ & enforce Single Source of Truth.
    if kit_root is not None:
        if (kit_root / "scripts/unity/Templates").exists():
            errors.append(
                "Duplicate mirror directory 'scripts/unity/Templates/' is forbidden; keep shared shaders & sample builders strictly in packages/"
            )
        packages_dir = kit_root / "packages"
        if packages_dir.is_dir():
            local_pkg_names = set()
            pkg_manifests = []
            for pdir in sorted(p for p in packages_dir.iterdir() if p.is_dir()):
                pjson = pdir / "package.json"
                if not pjson.is_file():
                    continue
                try:
                    pm = json.loads(pjson.read_text(encoding="utf-8"))
                    pname = pm.get("name", "")
                    if not isinstance(pname, str) or pname != pdir.name or not re.fullmatch(r"[a-z0-9]+(?:\.[a-z0-9-]+)+", pname):
                        errors.append(f"Invalid or mismatched UPM package name in {pjson}: {pname!r}")
                    if not pm.get("version"):
                        errors.append(f"Missing version in {pjson}")
                    local_pkg_names.add(pname)
                    pkg_manifests.append((pdir, pjson, pm))
                except (ValueError, TypeError) as exc:
                    errors.append(f"Invalid JSON in {pjson}: {exc}")
                for asmdef in sorted(pdir.rglob("*.asmdef")):
                    try:
                        json.loads(asmdef.read_text(encoding="utf-8"))
                    except (ValueError, TypeError) as exc:
                        errors.append(f"Invalid JSON in {asmdef}: {exc}")
            for pdir, pjson, pm in pkg_manifests:
                for dep_name in (pm.get("dependencies") or {}).keys():
                    if dep_name in local_pkg_names:
                        errors.append(
                            f"Unpublished sibling UPM dependency '{dep_name}' in {pjson} breaks Git-URL/out-of-order installs"
                        )
                for sample in pm.get("samples", []) or []:
                    spath = sample.get("path", "")
                    if not spath or not (pdir / spath).is_dir():
                        errors.append(f"Missing UPM sample path '{spath}' in {pjson}")

    # 7. Validate v4.7 Specialist Orchestrator, Pre-QA Gate, DAG/Batch runners, Tool Registry & Pure-ASCII PowerShell scripts.
    if kit_root is not None:
        orch_dir = kit_root / "scripts/orchestrator"
        known_roles = set()
        if orch_dir.is_dir():
            for req_py in ("qa_precheck.py", "dag_scheduler.py", "batch_runner.py"):
                if not (orch_dir / req_py).is_file():
                    errors.append(f"Missing orchestrator core script: {orch_dir / req_py}")
            qa_stage_enum = None
            for jf in (
                orch_dir / "config/roles.json",
                orch_dir / "config/builder-settings.json",
                orch_dir / "config/qa-settings.json",
                orch_dir / "schemas/result-schema.json",
                orch_dir / "schemas/qa-report-schema.json",
                kit_root / "docs/templates/pipeline.template.json",
                kit_root / "docs/templates/batch-queue.template.json",
            ):
                if jf.is_file():
                    try:
                        jdoc = json.loads(jf.read_text(encoding="utf-8-sig"))
                        if jf.name == "qa-report-schema.json" and isinstance(jdoc, dict):
                            st_enum = ((jdoc.get("properties") or {}).get("stage") or {}).get("enum")
                            if isinstance(st_enum, list):
                                qa_stage_enum = set(st_enum)
                    except (ValueError, TypeError) as exc:
                        errors.append(f"Invalid JSON in {jf}: {exc}")
            roles_json = orch_dir / "config/roles.json"
            if roles_json.is_file():
                try:
                    rcfg = json.loads(roles_json.read_text(encoding="utf-8-sig"))
                    qa_critics = rcfg.get("qaCritics") or {}
                    known_roles = set((rcfg.get("roles") or {}).keys())
                    for rname, rmeta in (rcfg.get("roles") or {}).items():
                        for sk in rmeta.get("skills") or []:
                            if sk not in disk_skills:
                                errors.append(f"Unknown skill '{sk}' in roles.json role '{rname}'")
                        if "unityPluginSkills" in rmeta:
                            ups = rmeta.get("unityPluginSkills")
                            if not isinstance(ups, list) or not all(isinstance(x, str) and x.strip() for x in ups):
                                errors.append(f"Invalid unityPluginSkills list in roles.json role '{rname}'")
                        for ls in rmeta.get("lessons") or []:
                            lp = kit_root / "lessons" / ls if not str(ls).startswith("lessons/") else kit_root / ls
                            if not lp.is_file():
                                errors.append(f"Missing lesson '{ls}' in roles.json role '{rname}'")
                        pq = rmeta.get("pairedQa")
                        if pq and pq not in qa_critics:
                            errors.append(f"Unknown pairedQa '{pq}' in roles.json role '{rname}'")
                    for qname, qmeta in qa_critics.items():
                        sf = qmeta.get("skillFile", "")
                        if not sf or not (kit_root / sf).is_file():
                            errors.append(f"Missing QA skillFile '{sf}' for critic '{qname}' in roles.json")
                        qstage = qmeta.get("stage")
                        if qa_stage_enum is not None and qstage and qstage not in qa_stage_enum:
                            errors.append(
                                f"QA critic '{qname}' stage '{qstage}' in roles.json is missing from qa-report-schema.json enum {sorted(qa_stage_enum)}"
                            )
                except (ValueError, TypeError):
                    pass

        tool_reg_path = kit_root / "scripts/tool-registry.json"
        if tool_reg_path.is_file():
            try:
                raw_reg = tool_reg_path.read_bytes()
                reg = json.loads(raw_reg.decode("utf-8-sig"))
                max_reg = int(reg.get("maxRegistryBytes", 4096))
                if len(raw_reg) > max_reg:
                    errors.append(f"Tool registry bloat at {tool_reg_path}: {len(raw_reg)} bytes exceeds {max_reg}-byte budget")
                req_tool_keys = {"id", "roles", "path", "entry", "verifiedOn", "argsSummary", "outputs", "forbidsRewriting"}
                seen_ids = set()
                for t in reg.get("tools") or []:
                    if not isinstance(t, dict):
                        errors.append(f"Invalid tool entry in {tool_reg_path}: expected object")
                        continue
                    missing_k = sorted(req_tool_keys - set(t.keys()))
                    if missing_k:
                        errors.append(f"Tool '{t.get('id', '?')}' in {tool_reg_path} missing fields: {missing_k}")
                    tid = str(t.get("id") or "")
                    if tid in seen_ids:
                        errors.append(f"Duplicate tool id '{tid}' in {tool_reg_path}")
                    seen_ids.add(tid)
                    tpath = str(t.get("path") or "")
                    if not tpath or not (kit_root / tpath).exists():
                        errors.append(f"Missing tool path '{tpath}' for '{tid}' in {tool_reg_path}")
                    if known_roles:
                        for tr in t.get("roles") or []:
                            if tr not in known_roles:
                                errors.append(f"Unknown role '{tr}' for tool '{tid}' in {tool_reg_path}")
            except (ValueError, TypeError) as exc:
                errors.append(f"Invalid JSON in {tool_reg_path}: {exc}")

        scripts_dir = kit_root / "scripts"
        if scripts_dir.is_dir():
            for ps1 in sorted(scripts_dir.rglob("*.ps1")):
                raw_ps = ps1.read_bytes()
                bad_pos = next((i for i, b in enumerate(raw_ps) if b > 127), None)
                if bad_pos is not None:
                    line_no = raw_ps[:bad_pos].count(b"\n") + 1
                    errors.append(f"Non-ASCII byte in PowerShell script {ps1}:{line_no} (must be pure ASCII for PS 5.1)")

    # 8. Check ALL local Markdown links across the entire portable kit.
    md_files = list(pack.rglob("*.md"))
    if kit_root is not None:
        for extra in ("AGENTS.md", "README.md", "artifacts/handoff.md"):
            p = kit_root / extra
            if p.is_file():
                md_files.append(p)
        for sub in ("rules", "lessons", "docs", "scripts", "packages"):
            sd = kit_root / sub
            if sd.is_dir():
                md_files.extend(sd.rglob("*.md"))
    sorted_md = sorted(set(md_files))
    check_markdown_links(sorted_md, errors)
    check_hardcoded_machine_paths(sorted_md, errors)

    return errors, len(disk_skills)


def self_test():
    with tempfile.TemporaryDirectory(prefix="u3d-skill-check-") as directory:
        kit = Path(directory)
        pack = kit / "skills"
        core_skill = pack / "u3d-boss"
        spec_skill = pack / "u3d-leaf"
        core_skill.mkdir(parents=True)
        spec_skill.mkdir(parents=True)
        (kit / ".agents").mkdir(parents=True)
        (kit / "rules").mkdir(parents=True)
        (kit / "lessons/arch-styles").mkdir(parents=True)
        (kit / "lessons/art-styles").mkdir(parents=True)
        (kit / "plugin.json").write_text(json.dumps({"name": "u3d-fixture", "version": "3.0.0"}), encoding="utf-8")
        (kit / "rules/AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        (kit / ".agents/skills.json").write_text(json.dumps({"entries": [{"path": "skills"}]}), encoding="utf-8")
        (kit / "lessons/README.md").write_text("# Lessons\n", encoding="utf-8")
        (kit / "lessons/mesh.md").write_text("# Mesh\n", encoding="utf-8")
        (kit / "lessons/arch-styles/east.md").write_text("# East\n", encoding="utf-8")
        (kit / "lessons/art-styles/pbr.md").write_text("# PBR\n", encoding="utf-8")
        (core_skill / "SKILL.md").write_text(
            '---\nname: u3d-boss\ndescription: "Core orchestrator fixture."\n---\n[leaf](../u3d-leaf/SKILL.md)\n',
            encoding="utf-8",
        )
        (spec_skill / "SKILL.md").write_text(
            '---\nname: u3d-leaf\ndescription: "Specialized leaf fixture."\n---\n[fixture](fixture.md)\n',
            encoding="utf-8",
        )
        (spec_skill / "fixture.md").write_text("Fixture", encoding="utf-8")
        router = {
            "version": "3.0",
            "maxCoreSkillBytes": 6000,
            "maxSpecializedSkillBytes": 6000,
            "maxLessonFileBytes": 12000,
            "lessonsIndex": "lessons/README.md",
            "architecturalStyles": {"east": {"path": "lessons/arch-styles/east.md"}},
            "visualStyles": {"pbr": {"path": "lessons/art-styles/pbr.md"}},
            "stages": {"s1": {"core": ["u3d-boss"], "specialized": ["u3d-leaf"]}},
            "skills": {
                "u3d-boss": {"tier": "core", "path": "u3d-boss/SKILL.md", "delegates": {"step": "u3d-leaf"}},
                "u3d-leaf": {"tier": "specialized", "parent": "u3d-boss", "path": "u3d-leaf/SKILL.md", "lessons": ["lessons/mesh.md"]},
            },
        }
        (pack / "skill-router.json").write_text(json.dumps(router), encoding="utf-8")

        errs, cnt = check_pack(pack, kit)
        assert not errs and cnt == 2, f"Valid fixture rejected: {errs}"

        # Detect leftover YAML
        (core_skill / "legacy.yaml").write_text("x: 1\n", encoding="utf-8")
        assert any("Unused YAML" in e for e in check_pack(pack, kit)[0]), "Unused YAML undetected"
        (core_skill / "legacy.yaml").unlink()

        # Detect unknown plugin.json key and invalid/missing logo
        (kit / "plugin.json").write_text(json.dumps({"name": "u3d-fixture", "bogus": 1}), encoding="utf-8")
        assert any("Unknown top-level field" in e for e in check_pack(pack, kit)[0]), "Unknown plugin key undetected"
        (kit / "plugin.json").write_text(json.dumps({"name": "u3d-fixture", "logo": "https://example.com/logo.svg"}), encoding="utf-8")
        assert any("Invalid plugin.json logo" in e for e in check_pack(pack, kit)[0]), "URL logo undetected"
        (kit / "plugin.json").write_text(json.dumps({"name": "u3d-fixture", "logo": "assets/missing.svg"}), encoding="utf-8")
        assert any("Missing plugin.json logo" in e for e in check_pack(pack, kit)[0]), "Missing logo undetected"
        (kit / "assets").mkdir(parents=True)
        (kit / "assets/logo.svg").write_text("<svg/>\n", encoding="utf-8")
        (kit / "plugin.json").write_text(json.dumps({"name": "u3d-fixture", "version": "3.0.0", "logo": "assets/logo.svg"}), encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid logo rejected"

        # Validate mcp_config.json schema & ${PLUGIN_ROOT} script reference
        (kit / "scripts/mcp").mkdir(parents=True, exist_ok=True)
        (kit / "scripts/mcp/srv.py").write_text("# srv\n", encoding="utf-8")
        (kit / "mcp_config.json").write_text(json.dumps({
            "mcpServers": {"u3d-dashboard": {"command": "python", "args": ["-B", "${PLUGIN_ROOT}/scripts/mcp/srv.py"]}}
        }), encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid mcp_config.json rejected"
        (kit / "mcp_config.json").write_text(json.dumps({
            "mcpServers": {"u3d-dashboard": {"command": "python", "args": ["-B", "${PLUGIN_ROOT}/scripts/mcp/missing.py"]}}
        }), encoding="utf-8")
        assert any("Missing MCP server script" in e for e in check_pack(pack, kit)[0]), "Missing MCP script undetected"
        (kit / "mcp_config.json").unlink()

        # Validate hooks.json schema & script reference
        (kit / "scripts/python").mkdir(parents=True, exist_ok=True)
        (kit / "scripts/python/guard.py").write_text("# guard\n", encoding="utf-8")
        (kit / "hooks.json").write_text(json.dumps({
            "g": {"PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "python -B scripts/python/guard.py"}]}]}
        }), encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid hooks.json rejected"
        (kit / "hooks.json").write_text(json.dumps({
            "g": {"BadEvent": [], "PreToolUse": [{"matcher": "run_command", "hooks": [{"command": "python -B scripts/python/missing.py"}]}]}
        }), encoding="utf-8")
        h_errs = check_pack(pack, kit)[0]
        assert any("Unknown event" in e for e in h_errs) and any("Missing hook script" in e for e in h_errs), h_errs
        (kit / "hooks.json").unlink()

        # Detect broken link
        (spec_skill / "fixture.md").unlink()
        assert any("Broken link" in e for e in check_pack(pack, kit)[0]), "Broken link undetected"
        (spec_skill / "fixture.md").write_text("Fixture", encoding="utf-8")

        # Detect hardcoded machine path
        (spec_skill / "fixture.md").write_text("Bad path: C:/Users/Alice/Desktop/proj\n", encoding="utf-8")
        assert any("Hardcoded machine path" in e for e in check_pack(pack, kit)[0]), "Machine path undetected"
        (spec_skill / "fixture.md").write_text("Fixture", encoding="utf-8")

        # Detect unpublished sibling UPM dependency inside packages/
        pcore = kit / "packages/com.example.core"
        pbirp = kit / "packages/com.example.birp"
        pcore.mkdir(parents=True)
        pbirp.mkdir(parents=True)
        (pcore / "package.json").write_text(json.dumps({"name": "com.example.core", "version": "1.0.0"}), encoding="utf-8")
        (pbirp / "package.json").write_text(
            json.dumps({"name": "com.example.birp", "version": "1.0.0", "dependencies": {"com.example.core": "1.0.0"}}),
            encoding="utf-8",
        )
        assert any("Unpublished sibling UPM dependency" in e for e in check_pack(pack, kit)[0]), "Sibling UPM dep undetected"
        (pbirp / "package.json").write_text(json.dumps({"name": "com.example.birp", "version": "1.0.0"}), encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid UPM packages rejected"

        # Detect forbidden duplicate scripts/unity/Templates mirror
        (kit / "scripts/unity/Templates").mkdir(parents=True)
        assert any("scripts/unity/Templates" in e for e in check_pack(pack, kit)[0]), "Duplicate Templates dir undetected"
        (kit / "scripts/unity/Templates").rmdir()

        # Validate v4.7 orchestrator config, qa_precheck.py, dag_scheduler.py, batch_runner.py, stage enum parity, tool-registry.json, and pure ASCII .ps1
        (kit / "scripts/orchestrator/config").mkdir(parents=True)
        (kit / "scripts/orchestrator/schemas").mkdir(parents=True)
        (kit / "scripts/orchestrator/qa-skills").mkdir(parents=True)
        (kit / "scripts/orchestrator/qa-skills/qa-test.md").write_text("# QA\n", encoding="utf-8")
        (kit / "scripts/orchestrator/schemas/qa-report-schema.json").write_text(json.dumps({
            "type": "object",
            "properties": {"stage": {"type": "string", "enum": ["test-stage"]}},
        }), encoding="utf-8")
        (kit / "scripts/orchestrator/config/roles.json").write_text(json.dumps({
            "roles": {"r1": {"skills": ["u3d-boss"], "lessons": ["mesh.md"], "pairedQa": "qa-test"}},
            "qaCritics": {"qa-test": {"stage": "test-stage", "skillFile": "scripts/orchestrator/qa-skills/qa-test.md"}},
        }), encoding="utf-8")
        assert any("qa_precheck.py" in e for e in check_pack(pack, kit)[0]), "Missing qa_precheck.py undetected"
        (kit / "scripts/orchestrator/qa_precheck.py").write_text("# precheck\n", encoding="utf-8")
        (kit / "scripts/orchestrator/dag_scheduler.py").write_text("# dag\n", encoding="utf-8")
        (kit / "scripts/orchestrator/batch_runner.py").write_text("# batch\n", encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid orchestrator config rejected"
        (kit / "scripts/orchestrator/config/roles.json").write_text(json.dumps({
            "roles": {"r1": {"skills": ["u3d-boss"], "lessons": ["mesh.md"], "pairedQa": "qa-test"}},
            "qaCritics": {"qa-test": {"stage": "unregistered-stage", "skillFile": "scripts/orchestrator/qa-skills/qa-test.md"}},
        }), encoding="utf-8")
        assert any("missing from qa-report-schema.json enum" in e for e in check_pack(pack, kit)[0]), "Stage enum drift undetected"
        (kit / "scripts/orchestrator/config/roles.json").write_text(json.dumps({
            "roles": {"r1": {"skills": ["u3d-boss"], "lessons": ["mesh.md"], "pairedQa": "qa-test"}},
            "qaCritics": {"qa-test": {"stage": "test-stage", "skillFile": "scripts/orchestrator/qa-skills/qa-test.md"}},
        }), encoding="utf-8")

        # Validate tool-registry.json path check & size budget
        (kit / "scripts/tool-registry.json").write_text(json.dumps({
            "version": "4.4",
            "maxRegistryBytes": 4096,
            "tools": [{
                "id": "t1", "roles": ["r1"], "path": "scripts/orchestrator/qa_precheck.py",
                "entry": "CLI", "verifiedOn": "Py3", "argsSummary": "--self-test",
                "outputs": ["qa-report.json"], "forbidsRewriting": True,
            }],
        }), encoding="utf-8")
        assert not check_pack(pack, kit)[0], "Valid tool-registry.json rejected"
        (kit / "scripts/tool-registry.json").write_text(json.dumps({
            "version": "4.4",
            "maxRegistryBytes": 4096,
            "tools": [{
                "id": "t1", "roles": ["r1"], "path": "scripts/missing.py",
                "entry": "CLI", "verifiedOn": "Py3", "argsSummary": "", "outputs": [], "forbidsRewriting": True,
            }],
        }), encoding="utf-8")
        assert any("Missing tool path" in e for e in check_pack(pack, kit)[0]), "Missing tool path undetected"
        (kit / "scripts/tool-registry.json").unlink()

        # Detect non-ASCII byte in .ps1 script
        (kit / "scripts/orchestrator/test.ps1").write_text("# bad em-dash \u2014 here\n", encoding="utf-8")
        assert any("Non-ASCII byte" in e for e in check_pack(pack, kit)[0]), "Non-ASCII .ps1 undetected"
        (kit / "scripts/orchestrator/test.ps1").write_text("# clean ascii -- here\n", encoding="ascii")
        assert not check_pack(pack, kit)[0], "Clean ASCII .ps1 rejected"

        (kit / "scripts/orchestrator/config/roles.json").write_text(json.dumps({
            "roles": {"r1": {"skills": ["u3d-missing"], "pairedQa": "qa-test"}},
            "qaCritics": {"qa-test": {"skillFile": "scripts/orchestrator/qa-skills/missing.md"}},
        }), encoding="utf-8")
        disp_errs = check_pack(pack, kit)[0]
        assert any("Unknown skill" in e for e in disp_errs) and any("Missing QA skillFile" in e for e in disp_errs), disp_errs
        (kit / "scripts/orchestrator/config/roles.json").write_text(json.dumps({
            "roles": {"r1": {"skills": ["u3d-boss"], "lessons": ["mesh.md"], "pairedQa": "qa-test"}},
            "qaCritics": {"qa-test": {"skillFile": "scripts/orchestrator/qa-skills/qa-test.md"}},
        }), encoding="utf-8")

        # Detect skill bloat
        (spec_skill / "SKILL.md").write_text(
            '---\nname: u3d-leaf\ndescription: "Too large."\n---\n' + ("x" * 6500),
            encoding="utf-8",
        )
        assert any("Skill bloat" in e for e in check_pack(pack, kit)[0]), "Skill bloat undetected"

    print("PASS validator self-test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=Path(__file__).resolve().parents[2] / "skills")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    pack = args.pack.resolve()
    kit = pack.parent if (pack.parent / ".agents/skills.json").is_file() or (pack.parent / "plugin.json").is_file() else None
    errors, count = check_pack(pack, kit)
    if errors:
        for error in errors:
            print(error)
        raise SystemExit(1)
    print(f"PASS {count} skills, plugin.json, rules/AGENTS.md, skill-router.json, .agents/skills.json, lessons/arch-styles+art-styles, zero YAML, and all Markdown links")


if __name__ == "__main__":
    main()
