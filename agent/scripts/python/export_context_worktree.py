#!/usr/bin/env python3
"""
Export deterministic Workspace & Unity Project Context + Worktree Snapshots for AI Sessions.

Generates two compact, zero-noise Markdown snapshots so every new AI session immediately knows
the exact canonical folder structure, Git worktree/branch state, registered skills, shared scripts,
Unity version, key packages, scenes, catalogs, and Assets/ vs Assets/_AI_Generated/ layout without
wasting turns rediscovering the repository:
  1. Root Hub Snapshot:       docs/WORKSPACE_WORKTREE.md
  2. Per-Project Snapshot(s): projects/<name>/docs/PROJECT_WORKTREE.md

Zero external pip dependencies (pure Python stdlib).

Usage:
    # Export root workspace + all Unity projects discovered under projects/
    python -B agent/scripts/python/export_context_worktree.py --all-projects

    # Export root workspace + one specific Unity project
    python -B agent/scripts/python/export_context_worktree.py --project projects/jx3d_test

    # Run built-in self-test
    python -B agent/scripts/python/export_context_worktree.py --self-test
"""
import argparse
import datetime
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

IGNORED_DIRS = {
    ".git", "__pycache__", "node_modules",
    "Library", "Temp", "Logs", "obj", "Build", "Builds", "UserSettings", ".vs", ".idea",
}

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

    # Show directories first, then files (compact summary if too many files in one leaf folder)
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
                if x.is_file() and x.suffix.lower() not in hide_extensions and not (set(x.parts) & excl)
            )
            if depth + 1 >= max_depth:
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
    out: List[Tuple[str, str]] = []
    for k in KEY_UNITY_PACKAGES:
        if k in deps:
            out.append((k, str(deps[k])))
    return out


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


def discover_unity_projects(root: Path) -> List[Path]:
    pdir = root / "projects"
    if not pdir.is_dir():
        return []
    found: List[Path] = []
    for child in sorted(pdir.iterdir(), key=lambda x: x.name.lower()):
        if child.is_dir() and (child / "Assets").is_dir() and (child / "ProjectSettings").is_dir():
            found.append(child)
    return found


def export_workspace_worktree(root: Path, projects: Sequence[Path], out_path: Path) -> Path:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git = collect_git_info(root)

    lines: List[str] = [
        "# Workspace Context & Worktree Snapshot (`unity-agent-workflow`)",
        "",
        "> Auto-generated by `agent/scripts/python/export_context_worktree.py`. Do not hand-edit — re-run the script after structural changes or before session handoff so future AI sessions immediately inherit accurate paths and Git worktree state.",
        "",
        "## 1. Environment & Git Worktree",
        "",
        f"- **Generated:** `{now}`",
        f"- **Workspace Root:** `{root.as_posix()}`",
    ]
    if git.get("isGitRepo"):
        sc = git["statusCounts"]
        lines.extend([
            f"- **Git Branch:** `{git['branch']}`",
            f"- **HEAD Commit:** `{git['head']}`",
            f"- **Working Tree Delta:** `{sc['modified']} modified`, `{sc['added']} added`, `{sc['deleted']} deleted`, `{sc['untracked']} untracked`",
            "- **Active Git Worktrees:**",
        ])
        for wt in git["worktrees"]:
            lines.append(f"  - `{wt}`")
    else:
        lines.append("- **Git Status:** Not a Git repository")

    # Skills registry
    skills_dir = root / "agent" / "skills"
    lines.extend([
        "",
        "## 2. Shared Skills (`agent/skills/`, auto-discovered via `.agents/skills.json`)",
        "",
        "| Skill | Purpose | Entry File |",
        "| --- | --- | --- |",
    ])
    if skills_dir.is_dir():
        for folder in sorted(skills_dir.iterdir(), key=lambda x: x.name.lower()):
            sfile = folder / "SKILL.md"
            if folder.is_dir() and sfile.is_file():
                sname, sdesc = parse_skill_frontmatter(sfile)
                rel = sfile.relative_to(root).as_posix()
                short = sdesc[:140] + ("..." if len(sdesc) > 140 else "")
                lines.append(f"| `{sname}` | {short} | `{rel}` |")

    # Shared Scripts
    lines.extend([
        "",
        "## 3. Shared Agent Scripts (`agent/scripts/` — invoke directly, NEVER copy to sub-projects)",
        "",
        "| Script | Role |",
        "| --- | --- |",
    ])
    py_dir = root / "agent" / "scripts" / "python"
    if py_dir.is_dir():
        for f in sorted(py_dir.glob("*.py")):
            rel = f.relative_to(root).as_posix()
            lines.append(f"| `{rel}` | {first_doc_line(f)} |")
    u_dir = root / "agent" / "scripts" / "unity"
    if u_dir.is_dir():
        for f in sorted(u_dir.rglob("*.cs")):
            rel = f.relative_to(root).as_posix()
            lines.append(f"| `{rel}` | {first_doc_line(f)} |")

    # Projects Index
    lines.extend([
        "",
        "## 4. Unity Application Projects (`projects/`)",
        "",
        "| Project | Unity Version | AI Zone | Active Scenes | Context & Worktree |",
        "| --- | --- | --- | --- | --- |",
    ])
    if projects:
        for proj in projects:
            rel_p = proj.relative_to(root).as_posix()
            uver = detect_unity_version(proj)
            ai_zone = "`Assets/_AI_Generated/`" if (proj / "Assets" / "_AI_Generated").is_dir() else "(not initialized)"
            scenes = sorted(
                s.relative_to(proj).as_posix()
                for s in (proj / "Assets").rglob("*.unity")
                if "Legacy" not in s.parts
            )
            sc_str = ", ".join(f"`{s}`" for s in scenes[:4]) + (f" (+{len(scenes)-4})" if len(scenes) > 4 else "")
            if not sc_str:
                sc_str = "(none)"
            lines.append(
                f"| `{rel_p}` | `{uver}` | {ai_zone} | {sc_str} | "
                f"`{rel_p}/docs/PROJECT_CONTEXT.md` · `{rel_p}/docs/PROJECT_WORKTREE.md` · `{rel_p}/artifacts/game-progress.md` |"
            )
    else:
        lines.append("| *(none discovered)* | - | - | - | - |")

    # Canonical Root Tree (excluding deep project internals)
    lines.extend([
        "",
        "## 5. Canonical Root Hub Tree (`docs/`, `agent/`, `references/`, `projects/`)",
        "",
        "```text",
        f"{root.name}/",
    ])
    for folder_name, depth in (("docs", 3), ("agent", 3), ("references", 1), ("projects", 1)):
        sub = root / folder_name
        if sub.is_dir():
            lines.append(f"|-- {folder_name}/")
            lines.extend(render_tree_lines(sub, max_depth=depth, prefix="|   "))
    for fname in ("AGENTS.md", "README.md", ".agents/skills.json"):
        if (root / fname).is_file():
            lines.append(f"|-- {fname}")
    lines.extend([
        "```",
        "",
        "## 6. Mandatory AI Session Refresh Command",
        "",
        "```bash",
        "python -B agent/scripts/python/export_context_worktree.py --all-projects",
        "```",
        "",
    ])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def export_project_worktree(root: Path, project_dir: Path, max_depth: int = 3) -> Path:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git = collect_git_info(root)
    rel_proj = project_dir.relative_to(root).as_posix() if project_dir.is_relative_to(root) else project_dir.as_posix()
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

    lines: List[str] = [
        f"# Project Context & Worktree Snapshot — `{project_dir.name}`",
        "",
        "> Auto-generated by `agent/scripts/python/export_context_worktree.py`. Read this alongside `docs/PROJECT_CONTEXT.md` and `artifacts/game-progress.md` at the start of every AI session; re-run after structural/scene changes or before handoff.",
        "",
        "## 1. Environment & Worktree Identity",
        "",
        f"- **Generated:** `{now}`",
        f"- **Project Path:** `{project_dir.as_posix()}` (`{rel_proj}`)",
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
        f"- **Region Scenes (`Assets/Scenes/Regions/`):** " + (", ".join(f"`{s}`" for s in region_scenes) or "*(none)*"),
        f"- **Study / Gate Scenes (`Assets/Scenes/Studies/`):** " + (", ".join(f"`{s}`" for s in study_scenes) or "*(none)*"),
        f"- **Legacy / Archived Scenes (`Assets/Scenes/Legacy/`):** " + (", ".join(f"`{s}`" for s in legacy_scenes) or "*(none)*"),
    ])
    if other_scenes:
        lines.append("- **Other Scenes:** " + ", ".join(f"`{s}`" for s in other_scenes))
    if build_scenes:
        lines.append("- **EditorBuildSettings Scenes:** " + ", ".join(f"`{s}`" for s in build_scenes))

    # Data Catalogs
    data_dir = project_dir / "Assets" / "Data"
    lines.extend([
        "",
        "## 3. Data Catalogs (`Assets/Data/`)",
        "",
    ])
    if data_dir.is_dir():
        json_files = sorted(data_dir.rglob("*.json"))
        if json_files:
            lines.append("| File | Summary |")
            lines.append("| --- | --- |")
            for jf in json_files:
                lines.append(f"| `{jf.relative_to(project_dir).as_posix()}` | {summarize_json_catalog(jf)} |")
        else:
            lines.append("*(No JSON catalogs found in `Assets/Data/`)*")
    else:
        lines.append("*(No `Assets/Data/` directory yet)*")

    # Project Builders
    builders_dir = project_dir / "AgentBuilders"
    lines.extend([
        "",
        "## 4. Project-Specific Editor Builders (`AgentBuilders/` — 0 Domain Reload)",
        "",
    ])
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

    # Clean Unity Assets/ Tree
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
        f"# Refresh workspace & project worktree context",
        f"python -B agent/scripts/python/export_context_worktree.py --project \"{rel_proj}\"",
        "",
        "# Run shared root Mobile Budget Audit (never copy Checks/ into sub-project)",
        f"unity command script run --project-path \"{project_dir}\" --caller plugin --skill u3d-qa-release -- \\",
        f"  --file \"{(root / 'agent/scripts/unity/Checks/AuditMobileBudget.cs')}\" --entry AuditMobileBudget.RunJson",
        "```",
        "",
    ])

    out_path = project_dir / "docs" / "PROJECT_WORKTREE.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-ctx-export-") as tmp:
        root = Path(tmp) / "unity-agent-workflow"
        (root / "docs" / "templates").mkdir(parents=True)
        (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
        (root / "README.md").write_text("# Readme\n", encoding="utf-8")
        (root / ".agents").mkdir(parents=True)
        (root / ".agents" / "skills.json").write_text('{"entries":[{"path":"agent/skills"}]}\n', encoding="utf-8")

        sk = root / "agent" / "skills" / "u3d-demo"
        sk.mkdir(parents=True)
        (sk / "SKILL.md").write_text('---\nname: u3d-demo\ndescription: "Demo skill."\n---\n# Demo\n', encoding="utf-8")
        (root / "agent" / "scripts" / "python").mkdir(parents=True)
        (root / "agent" / "scripts" / "python" / "tool.py").write_text('"""Demo python tool."""\n', encoding="utf-8")
        (root / "agent" / "scripts" / "unity" / "Checks").mkdir(parents=True)
        (root / "agent" / "scripts" / "unity" / "Checks" / "Audit.cs").write_text("/// Demo check.\n", encoding="utf-8")

        proj = root / "projects" / "demo_game"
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

        found = discover_unity_projects(root)
        assert len(found) == 1 and found[0].name == "demo_game"

        ws_md = export_workspace_worktree(root, found, root / "docs" / "WORKSPACE_WORKTREE.md")
        pr_md = export_project_worktree(root, proj)
        ws_txt = ws_md.read_text(encoding="utf-8")
        pr_txt = pr_md.read_text(encoding="utf-8")

        assert "u3d-demo" in ws_txt and "demo_game" in ws_txt and "6000.7.1f1" in ws_txt
        assert "Assets/_AI_Generated/" in ws_txt
        assert "6000.7.1f1" in pr_txt and "1 buildings, 1 trees" in pr_txt
        assert "Hall.prefab" in pr_txt and "Hall.prefab.meta" not in pr_txt
    print("PASS export_context_worktree self-test")


def main() -> None:
    default_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=default_root, help="Workspace root directory")
    parser.add_argument("--project", action="append", default=[], help="Unity project path (relative to root or absolute)")
    parser.add_argument("--all-projects", action="store_true", help="Discover and export every Unity project under projects/")
    parser.add_argument("--out-workspace", type=Path, default=None, help="Output path for root workspace snapshot")
    parser.add_argument("--max-depth", type=int, default=3, help="Max Assets/ tree depth in PROJECT_WORKTREE.md (default 3)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    root = args.root.resolve()
    discovered = discover_unity_projects(root)
    targets: List[Path] = []
    if args.all_projects:
        targets = discovered
    else:
        for p in args.project:
            cand = Path(p)
            if not cand.is_absolute():
                cand = (root / cand).resolve()
            if not cand.is_dir():
                parser.error(f"Project directory not found: {cand}")
            targets.append(cand)

    ws_out = args.out_workspace or (root / "docs" / "WORKSPACE_WORKTREE.md")
    ws_written = export_workspace_worktree(root, discovered, ws_out)
    proj_written = [export_project_worktree(root, proj, max_depth=args.max_depth) for proj in targets]

    print(json.dumps({
        "workspaceSnapshot": str(ws_written),
        "projectSnapshots": [str(p) for p in proj_written],
        "discoveredProjects": [p.name for p in discovered],
    }, indent=2))


if __name__ == "__main__":
    main()
