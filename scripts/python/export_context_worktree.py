#!/usr/bin/env python3
"""
Export deterministic Unity Project Context & Worktree Snapshots for AI Sessions.

Works portably from ANY installed kit location (<kit>/scripts/python/) against ANY external
Unity 6 project (--project <path>) without requiring projects to live inside the kit:
  - Per-Project Snapshot: <project>/docs/PROJECT_WORKTREE.md
  - Optional Kit Snapshot (--kit-snapshot <out.md>): inventory of skills, lessons, and scripts.

Zero external pip dependencies (pure Python stdlib).

Usage:
    # Export worktree context snapshot for ANY external Unity 6 project
    python -B <kit>/scripts/python/export_context_worktree.py --project "<project>"

    # Run built-in self-test
    python -B <kit>/scripts/python/export_context_worktree.py --self-test
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

IGNORED_DIRS = {
    ".git", "__pycache__", "node_modules",
    "Library", "Temp", "Logs", "obj", "Build", "Builds", "UserSettings", ".vs", ".idea",
    "qa-runs",
}

# Multi-scene containers whose per-scene child folders stay collapsed to 1 summary line each
# so PROJECT_WORKTREE.md remains compact (< 6 KB) even on 50-100+ scene production games!
COLLAPSE_CHILDREN_PARENTS = {"Maps", "scenes"}

KEY_UNITY_PACKAGES = (
    "com.unity.render-pipelines.universal",
    "com.unity.pipeline",
    "com.unity.inputsystem",
    "com.unity.cinemachine",
    "com.unity.ai.navigation",
    "com.unity.addressables",
    "com.unity.test-framework",
    "com.unity.burst",
    "com.unity.collections",
    "com.vanch.u3d-workflow.core",
    "com.vanch.u3d-workflow.birp",
    "com.vanch.u3d-workflow.urp",
)


def _run_git(root: Path, args: Sequence[str]) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return proc.returncode, (proc.stdout or "").strip()
    except Exception:
        return 1, ""


def collect_git_info(root: Path) -> Dict:
    code, branch = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
    if code != 0:
        return {"isGitRepo": False}
    _, head = _run_git(root, ["log", "-n", "1", "--oneline"])
    _, wt_raw = _run_git(root, ["worktree", "list"])
    _, st_raw = _run_git(root, ["status", "--porcelain"])
    counts = {"modified": 0, "added": 0, "deleted": 0, "untracked": 0}
    for line in st_raw.splitlines():
        if not line:
            continue
        code2 = line[:2]
        if code2 == "??":
            counts["untracked"] += 1
        elif "D" in code2:
            counts["deleted"] += 1
        elif "A" in code2:
            counts["added"] += 1
        else:
            counts["modified"] += 1
    worktrees = [ln.strip() for ln in wt_raw.splitlines() if ln.strip()]
    return {
        "isGitRepo": True,
        "branch": branch or "detached",
        "head": head or "<no commits>",
        "worktrees": worktrees,
        "statusCounts": counts,
    }


def parse_skill_frontmatter(skill_md: Path) -> Tuple[str, str]:
    text = skill_md.read_text(encoding="utf-8")
    m = re.match(r"\A---\s*\n(.*?)\n---", text, re.S)
    name, desc = skill_md.parent.name, ""
    if not m:
        return name, desc
    for line in m.group(1).splitlines():
        kv = re.match(r"^(name|description):\s*(.+)$", line.strip())
        if not kv:
            continue
        k, v = kv.group(1), kv.group(2).strip()
        if v.startswith('"') and v.endswith('"'):
            try:
                v = json.loads(v)
            except ValueError:
                v = v.strip('"')
        if k == "name":
            name = v
        elif k == "description":
            desc = v
    return name, desc


def first_doc_line(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    in_doc = False
    for line in lines[:35]:
        s = line.strip()
        if not s or s.startswith("#!"):
            continue
        if s.startswith('"""') or s.startswith("'''"):
            rest = s[3:].strip().rstrip('"\'')
            if rest:
                return rest
            in_doc = True
            continue
        if in_doc:
            if s.endswith('"""') or s.endswith("'''"):
                s = s[:-3].strip()
            if s:
                return s
            continue
        if s.startswith("///"):
            clean = re.sub(r"<[^>]+>", "", s[3:]).strip()
            if clean:
                return clean
        elif s.startswith("//"):
            clean = s[2:].strip()
            if clean and not clean.startswith("="):
                return clean
    return ""


def render_tree_lines(
    base: Path,
    max_depth: int = 3,
    exclude_names: Optional[set] = None,
    hide_extensions: Tuple[str, ...] = (".meta", ".pyc"),
    summarize_large_dir: int = 12,
    prefix: str = "",
    depth: int = 0,
) -> List[str]:
    if not base.exists() or not base.is_dir():
        return []
    excl = exclude_names or IGNORED_DIRS
    entries = []
    for p in sorted(base.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if p.name in excl:
            continue
        if p.is_file() and p.suffix.lower() in hide_extensions:
            continue
        entries.append(p)

    lines: List[str] = []
    dirs = [e for e in entries if e.is_dir()]
    files = [e for e in entries if e.is_file()]

    ordered = dirs + (files if len(files) <= summarize_large_dir else [])
    if len(files) > summarize_large_dir:
        ordered_items = [(e, False) for e in dirs] + [(None, True)]
    else:
        ordered_items = [(e, False) for e in ordered]

    for idx, (item, is_summary) in enumerate(ordered_items):
        is_last = idx == len(ordered_items) - 1
        branch = "`-- " if is_last else "|-- "
        child_prefix = prefix + ("    " if is_last else "|   ")
        if is_summary:
            ext_counts: Dict[str, int] = {}
            for f in files:
                ext = f.suffix.lower() or "<no-ext>"
                ext_counts[ext] = ext_counts.get(ext, 0) + 1
            summary_str = ", ".join(f"{cnt} {ext}" for ext, cnt in sorted(ext_counts.items()))
            lines.append(f"{prefix}{branch}[{len(files)} files: {summary_str}]")
            continue

        assert item is not None
        if item.is_dir():
            sub_files = sum(
                1 for x in item.rglob("*")
                if x.is_file() and x.suffix.lower() not in hide_extensions and not (set(x.relative_to(item).parts) & excl)
            )
            collapse_here = (depth + 1 >= max_depth) or (base.name in COLLAPSE_CHILDREN_PARENTS)
            if collapse_here:
                lines.append(f"{prefix}{branch}{item.name}/ ({sub_files} files)")
            else:
                lines.append(f"{prefix}{branch}{item.name}/")
                lines.extend(render_tree_lines(
                    item, max_depth=max_depth, exclude_names=excl,
                    hide_extensions=hide_extensions, summarize_large_dir=summarize_large_dir,
                    prefix=child_prefix, depth=depth + 1,
                ))
        else:
            lines.append(f"{prefix}{branch}{item.name}")
    return lines


def detect_unity_version(project_dir: Path) -> str:
    pv = project_dir / "ProjectSettings" / "ProjectVersion.txt"
    if not pv.is_file():
        return "unknown"
    for line in pv.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("m_EditorVersion:"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def detect_unity_packages(project_dir: Path) -> List[Tuple[str, str]]:
    mf = project_dir / "Packages" / "manifest.json"
    if not mf.is_file():
        return []
    try:
        deps = json.loads(mf.read_text(encoding="utf-8")).get("dependencies", {})
    except Exception:
        return []
    return [(k, str(deps[k])) for k in KEY_UNITY_PACKAGES if k in deps]


def detect_build_scenes(project_dir: Path) -> List[str]:
    eb = project_dir / "ProjectSettings" / "EditorBuildSettings.asset"
    if not eb.is_file():
        return []
    scenes: List[str] = []
    for line in eb.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*path:\s*(.+\.unity)\s*$", line)
        if m:
            scenes.append(m.group(1).strip())
    return scenes


def summarize_json_catalog(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return "invalid JSON"
    if not isinstance(data, dict):
        return f"list ({len(data)} items)" if isinstance(data, list) else "JSON"
    parts: List[str] = []
    for k in ("plazas", "roads", "buildings", "walls", "trees", "shrubs", "boulders", "villagers", "anchors"):
        if isinstance(data.get(k), list):
            parts.append(f"{len(data[k])} {k}")
    if "mode" in data and "azimuthDeg" in data:
        parts.append(f"mode={data['mode']}, az={data['azimuthDeg']} deg, el={data.get('elevationDeg')} deg")
    elif "mode" in data:
        parts.append(f"mode={data['mode']}")
    return ", ".join(parts) if parts else f"{len(data)} keys"


def _portable_paths(kit_root: Path, project_dir: Path) -> Tuple[str, str, str, str]:
    """Return portable (project_label, kit_label, cmd_kit_prefix, cmd_project_arg) with zero machine paths."""
    kit_res = kit_root.resolve()
    proj_res = project_dir.resolve()
    try:
        rel_proj = proj_res.relative_to(kit_res).as_posix()
        rel_kit = Path(os.path.relpath(kit_res, proj_res)).as_posix()
        return rel_proj, rel_kit, "", rel_proj
    except ValueError:
        return f"<project> ({proj_res.name})", "<kit>", "<kit>/", "<project>"


def export_kit_snapshot(kit_root: Path, out_path: Path) -> Path:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git = collect_git_info(kit_root)
    router_path = kit_root / "skills" / "skill-router.json"
    router_skills = {}
    if router_path.is_file():
        try:
            router_skills = json.loads(router_path.read_text(encoding="utf-8")).get("skills", {})
        except Exception:
            pass

    lines: List[str] = [
        "# Portable Skill Kit Snapshot (`unity-agent-workflow`)",
        "",
        "> Auto-generated by `scripts/python/export_context_worktree.py --kit-snapshot`.",
        "",
        f"- **Generated:** `{now}`",
        f"- **Kit Root:** `<kit>` (`{kit_root.name}`)",
    ]
    if git.get("isGitRepo"):
        lines.append(f"- **Git Branch / HEAD:** `{git['branch']}` (`{git['head']}`)")

    skills_dir = kit_root / "skills"
    lines.extend(["", "## Skills (`skills/`)", "", "| Tier | Skill | Entry | Summary |", "| --- | --- | --- | --- |"])
    if skills_dir.is_dir():
        for folder in sorted(skills_dir.iterdir(), key=lambda x: x.name.lower()):
            sfile = folder / "SKILL.md"
            if folder.is_dir() and sfile.is_file():
                sname, sdesc = parse_skill_frontmatter(sfile)
                tier = router_skills.get(sname, {}).get("tier", "flat")
                short = sdesc[:120] + ("..." if len(sdesc) > 120 else "")
                lines.append(f"| `{tier}` | `{sname}` | `{sfile.relative_to(kit_root).as_posix()}` | {short} |")

    lessons_dir = kit_root / "lessons"
    if lessons_dir.is_dir():
        lines.extend(["", "## Tier-3 Lessons & Styles (`lessons/`)", "", "| File | Size |", "| --- | --- |"])
        for lf in sorted(lessons_dir.rglob("*.md")):
            lines.append(f"| `{lf.relative_to(kit_root).as_posix()}` | `{lf.stat().st_size}` B |")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def export_project_worktree(kit_root: Path, project_dir: Path, max_depth: int = 3) -> Path:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git = collect_git_info(project_dir)
    uver = detect_unity_version(project_dir)
    pkgs = detect_unity_packages(project_dir)
    build_scenes = detect_build_scenes(project_dir)

    all_scenes = sorted((project_dir / "Assets").rglob("*.unity"))
    region_scenes = [s.relative_to(project_dir).as_posix() for s in all_scenes if "Regions" in s.parts]
    study_scenes = [s.relative_to(project_dir).as_posix() for s in all_scenes if "Studies" in s.parts]
    legacy_scenes = [s.relative_to(project_dir).as_posix() for s in all_scenes if "Legacy" in s.parts]
    other_scenes = [
        s.relative_to(project_dir).as_posix()
        for s in all_scenes
        if not ({"Regions", "Studies", "Legacy"} & set(s.parts))
    ]

    proj_label, kit_label, cmd_kit_prefix, cmd_proj_arg = _portable_paths(kit_root, project_dir)

    lines: List[str] = [
        f"# Project Context & Worktree Snapshot — `{project_dir.name}`",
        "",
        "> Auto-generated by `<kit>/scripts/python/export_context_worktree.py`. Read alongside `docs/PROJECT_CONTEXT.md` and `artifacts/game-progress.md` at session start; re-run after structural/scene changes or before handoff.",
        "",
        "## 1. Environment & Worktree Identity",
        "",
        f"- **Generated:** `{now}`",
        f"- **Project Path:** `{proj_label}`",
        f"- **Workflow Kit Path:** `{kit_label}`",
        f"- **Unity Version:** `{uver}`",
    ]
    if git.get("isGitRepo"):
        lines.append(f"- **Git Branch / HEAD:** `{git['branch']}` (`{git['head']}`)")
    if pkgs:
        lines.append("- **Key Packages (`Packages/manifest.json`):** " + ", ".join(f"`{k}@{v}`" for k, v in pkgs))

    lines.extend([
        "",
        "## 2. Scenes & Build Settings",
        "",
        "- **Region Scenes:** " + (", ".join(f"`{s}`" for s in region_scenes) or "*(none)*"),
        "- **Study / Gate Scenes:** " + (", ".join(f"`{s}`" for s in study_scenes) or "*(none)*"),
        "- **Legacy / Archived Scenes:** " + (", ".join(f"`{s}`" for s in legacy_scenes) or "*(none)*"),
    ])
    if other_scenes:
        lines.append("- **Other Scenes:** " + ", ".join(f"`{s}`" for s in other_scenes))
    if build_scenes:
        lines.append("- **EditorBuildSettings Scenes:** " + ", ".join(f"`{s}`" for s in build_scenes))

    # Multi-scene index summary (docs/SCENES_INDEX.json) so agents route directly to 1 scene box!
    scenes_index_path = project_dir / "docs" / "SCENES_INDEX.json"
    if scenes_index_path.is_file():
        try:
            sidx = json.loads(scenes_index_path.read_text(encoding="utf-8-sig"))
            s_entries = sidx.get("scenes") or []
            active_id = sidx.get("activeSceneId") or "(none)"
            lines.extend([
                "",
                f"### Registered Multi-Scene Index (`docs/SCENES_INDEX.json` — `{len(s_entries)}` scenes, active: `{active_id}`)",
                "",
                "> To avoid context overflow, open ONLY the target scene's `docs/scenes/<sceneId>/SCENE_CONTEXT.md` and `production-plan.md`.",
                "",
            ])
            if s_entries:
                lines.append("| Scene ID | Stage | Scene Path | Context | Neighbors |")
                lines.append("| --- | --- | --- | --- | --- |")
                for se in s_entries:
                    nbs = ", ".join(se.get("neighbors") or []) or "-"
                    lines.append(
                        f"| `{se.get('sceneId', '')}` | `{se.get('stage', '')}` | `{se.get('scenePath', '')}` | `{se.get('contextPath', '')}` | {nbs} |"
                    )
            else:
                lines.append("*(No scenes registered yet — run `BootstrapAiSandbox.InitSceneJson` to create one)*")
        except Exception:
            pass

    json_files: List[Path] = []
    for drel in ("Assets/Data", "Assets/_AI_Generated/Data"):
        dp = project_dir / drel
        if dp.is_dir():
            json_files.extend(sorted(dp.rglob("*.json")))
    lines.extend(["", "## 3. Shared Data Catalogs (`Assets/Data/` & `Assets/_AI_Generated/Data/`)", ""])
    if json_files:
        lines.append("| File | Summary |")
        lines.append("| --- | --- |")
        for jf in json_files:
            lines.append(f"| `{jf.relative_to(project_dir).as_posix()}` | {summarize_json_catalog(jf)} |")
    else:
        lines.append("*(No shared JSON catalogs found yet)*")

    if (project_dir / "artifacts" / "ai-asset-report.md").is_file():
        lines.extend(["", "- **Unified AI Asset Report:** `artifacts/ai-asset-report.md` · `artifacts/ai-asset-report.json`"])

    builders_dir = project_dir / "AgentBuilders"
    lines.extend(["", "## 4. Project-Specific Editor Builders (`AgentBuilders/` — 0 Domain Reload)", ""])
    if builders_dir.is_dir():
        bfiles = sorted(builders_dir.rglob("*.cs"))
        if bfiles:
            lines.append("| Builder Script | Role |")
            lines.append("| --- | --- |")
            for bf in bfiles:
                lines.append(f"| `{bf.relative_to(project_dir).as_posix()}` | {first_doc_line(bf)} |")
        else:
            lines.append("*(No `.cs` builders yet)*")
    else:
        lines.append("*(No `AgentBuilders/` directory yet)*")

    lines.extend([
        "",
        f"## 5. Clean Unity Project Tree (`Assets/` depth <= {max_depth}, `.meta` & `Library/` excluded)",
        "",
        "```text",
        f"{project_dir.name}/",
        "|-- Assets/",
    ])
    lines.extend(render_tree_lines(project_dir / "Assets", max_depth=max_depth, prefix="|   "))
    for extra in ("AgentBuilders", "docs", "artifacts"):
        ep = project_dir / extra
        if ep.is_dir():
            lines.append(f"|-- {extra}/")
            lines.extend(render_tree_lines(ep, max_depth=2, prefix="|   "))
    lines.extend([
        "```",
        "",
        "## 6. Fast Verification & Context Refresh Commands",
        "",
        "```bash",
        f'python -B "{cmd_kit_prefix}scripts/python/export_context_worktree.py" --project "{cmd_proj_arg}"',
        "",
        f'unity command script run --project-path "{cmd_proj_arg}" --caller plugin --skill u3d-qa-release -- \\',
        f'  --file "{cmd_kit_prefix}scripts/unity/Checks/VerifySceneGeometry.cs" --entry VerifySceneGeometry.RunJson',
        "",
        f'unity command script run --project-path "{cmd_proj_arg}" --caller plugin --skill u3d-qa-release -- \\',
        f'  --file "{cmd_kit_prefix}scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson',
        "```",
        "",
    ])

    out_path = project_dir / "docs" / "PROJECT_WORKTREE.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-ctx-export-") as tmp:
        tmp_p = Path(tmp)
        kit = tmp_p / "unity-agent-workflow"
        sk = kit / "skills" / "u3d-demo"
        sk.mkdir(parents=True)
        (sk / "SKILL.md").write_text('---\nname: u3d-demo\ndescription: "Demo skill."\n---\n# Demo\n', encoding="utf-8")
        (kit / "lessons").mkdir(parents=True)
        (kit / "lessons" / "README.md").write_text("# Lessons\n", encoding="utf-8")
        (kit / "scripts" / "unity" / "Checks").mkdir(parents=True)

        # Standalone EXTERNAL Unity project (NOT nested inside kit!)
        proj = tmp_p / "external_unity_game"
        (proj / "ProjectSettings").mkdir(parents=True)
        (proj / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.7.1f1\n", encoding="utf-8")
        (proj / "Packages").mkdir(parents=True)
        (proj / "Packages" / "manifest.json").write_text(
            json.dumps({"dependencies": {"com.unity.render-pipelines.universal": "17.7.0", "com.unity.pipeline": "1.2.0"}}),
            encoding="utf-8",
        )
        (proj / "Assets" / "Scenes" / "Regions").mkdir(parents=True)
        (proj / "Assets" / "Scenes" / "Regions" / "Main.unity").write_text("%YAML 1.1\n", encoding="utf-8")
        (proj / "Assets" / "Data" / "Layout").mkdir(parents=True)
        (proj / "Assets" / "Data" / "Layout" / "placement-catalog.json").write_text(
            json.dumps({"buildings": [{"id": "Hall"}], "trees": [{"id": "T1"}]}), encoding="utf-8"
        )
        (proj / "Assets" / "_AI_Generated" / "Prefabs").mkdir(parents=True)
        (proj / "Assets" / "_AI_Generated" / "Prefabs" / "Hall.prefab").write_text("prefab", encoding="utf-8")
        (proj / "Assets" / "_AI_Generated" / "Prefabs" / "Hall.prefab.meta").write_text("meta", encoding="utf-8")
        (proj / "AgentBuilders").mkdir(parents=True)
        (proj / "AgentBuilders" / "BuildHall.cs").write_text("/// Builds demo hall.\n", encoding="utf-8")

        kit_md = export_kit_snapshot(kit, tmp_p / "kit-snapshot.md")
        pr_md = export_project_worktree(kit, proj)
        kit_txt = kit_md.read_text(encoding="utf-8")
        pr_txt = pr_md.read_text(encoding="utf-8")

        assert "u3d-demo" in kit_txt and "lessons/README.md" in kit_txt
        assert "6000.7.1f1" in pr_txt and "1 buildings, 1 trees" in pr_txt
        assert "Hall.prefab" in pr_txt and "Hall.prefab.meta" not in pr_txt
        assert "scripts/unity/Checks/AuditMobileBudget.cs" in pr_txt
        # Guarantee zero machine-specific absolute paths in generated Markdown!
        assert not re.search(r"[A-Za-z]:[/\\]|/Users/|/home/|/tmp/", kit_txt), f"Absolute path leaked into kit snapshot:\n{kit_txt}"
        assert not re.search(r"[A-Za-z]:[/\\]|/Users/|/home/|/tmp/", pr_txt), f"Absolute path leaked into project worktree:\n{pr_txt}"
        assert tmp_p.as_posix() not in pr_txt and tmp_p.as_posix() not in kit_txt

        # Also test sample project nested inside kit with Multi-Scene SCENES_INDEX.json & Maps/ collapsing
        nested = kit / "samples" / "demo-sample"
        (nested / "Assets" / "_AI_Generated" / "Maps" / "ba-lang-huyen" / "Data").mkdir(parents=True)
        (nested / "Assets" / "_AI_Generated" / "Maps" / "ba-lang-huyen" / "Data" / "deep-secret.json").write_text("{}", encoding="utf-8")
        (nested / "docs" / "scenes" / "ba-lang-huyen").mkdir(parents=True)
        (nested / "docs" / "scenes" / "ba-lang-huyen" / "SCENE_CONTEXT.md").write_text("# Scene\n", encoding="utf-8")
        (nested / "docs" / "SCENES_INDEX.json").write_text(json.dumps({
            "schemaVersion": 1,
            "activeSceneId": "ba-lang-huyen",
            "scenes": [{
                "sceneId": "ba-lang-huyen",
                "stage": "HC-1_Pending",
                "scenePath": "Assets/_AI_Generated/Maps/ba-lang-huyen/Scenes/BaLangHuyen.unity",
                "contextPath": "docs/scenes/ba-lang-huyen/SCENE_CONTEXT.md",
                "neighbors": ["lam-an"],
            }],
        }), encoding="utf-8")
        nested_md = export_project_worktree(kit, nested)
        nested_txt = nested_md.read_text(encoding="utf-8")
        assert "`samples/demo-sample`" in nested_txt and "`../..`" in nested_txt
        assert "Registered Multi-Scene Index" in nested_txt and "`ba-lang-huyen`" in nested_txt
        assert "ba-lang-huyen/ (1 files)" in nested_txt and "deep-secret.json" not in nested_txt
        assert not re.search(r"[A-Za-z]:[/\\]|/Users/|/home/|/tmp/", nested_txt), f"Absolute path leaked:\n{nested_txt}"
    print("PASS export_context_worktree self-test")


def main() -> None:
    default_kit = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit-root", type=Path, default=default_kit, help="Portable workflow kit root directory")
    parser.add_argument("--project", action="append", default=[], help="Target Unity project path (absolute or relative to CWD)")
    parser.add_argument("--kit-snapshot", type=Path, default=None, help="Optional output path for portable kit inventory snapshot")
    parser.add_argument("--max-depth", type=int, default=3, help="Max Assets/ tree depth in PROJECT_WORKTREE.md (default 3)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    kit_root = args.kit_root.resolve()
    proj_written: List[str] = []
    for p in args.project:
        cand = Path(p).resolve()
        if not cand.is_dir() or not (cand / "Assets").is_dir():
            parser.error(f"Valid Unity project directory (with Assets/) not found: {cand}")
        proj_written.append(str(export_project_worktree(kit_root, cand, max_depth=args.max_depth)))

    kit_written = str(export_kit_snapshot(kit_root, args.kit_snapshot.resolve())) if args.kit_snapshot else None
    if not proj_written and not kit_written:
        parser.error("Provide --project <UnityProjectPath> (or --kit-snapshot <out.md>, or --self-test).")

    print(json.dumps({"kitSnapshot": kit_written, "projectSnapshots": proj_written}, indent=2))


if __name__ == "__main__":
    main()
