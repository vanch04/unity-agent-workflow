#!/usr/bin/env python3
"""Antigravity PreToolUse safety guard for Unity 6 Agent Workflow Kit (100% stdlib).

Enforces core red lines from rules/AGENTS.md before tool execution:
  1. DENY direct write/edit to Packages/manifest.json, Packages/packages-lock.json,
     or ProjectSettings/ProjectSettings.asset.
  2. DENY direct write/edit/delete/move inside read-only Unity source folders
     (Assets/ArtResources/, Assets/Art/, Assets/Prefabs/, Assets/Scenes/,
     Assets/Terrain_Data/, Assets/Editor/).
  3. DENY `unity ... console clear` (track console cursor incrementally instead).
  4. ASK (Human Gate) before `git push`.

Contract (Antigravity hooks.json PreToolUse):
  - Reads camelCase JSON payload from stdin.
  - Emits strict camelCase JSON on stdout: {"decision": "allow"|"deny"|"ask", "reason": "..."}.
  - Always exits 0 (including on deny/ask) so Antigravity honors the decision.
"""
import argparse
import json
import re
import sys

WRITE_TOOLS = {
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "delete_file",
}
COMMAND_TOOLS = {"run_command"}

PATH_ARG_KEYS = ("path", "targetfile", "target_file", "filepath", "file_path", "destination")
CMD_ARG_KEYS = ("commandline", "command_line", "command", "cmd")

PROTECTED_UNITY_FILES_RE = re.compile(
    r"(?:^|/)(?:packages/(?:manifest|packages-lock)\.json|projectsettings/projectsettings\.asset)$",
    re.I,
)
READONLY_UNITY_ASSETS_RE = re.compile(
    r"(?:^|/)assets/(?:artresources|art|prefabs|scenes|terrain_data|editor)(?:/|$)",
    re.I,
)
NON_UNITY_PREFIX_RE = re.compile(
    r"(?:^|/)(?:agentbuilders|artifacts|docs|skills|lessons)/(?:.*/)?assets/",
    re.I,
)

CONSOLE_CLEAR_RE = re.compile(
    r"(?:^|[;&|(\n])\s*(?:&\s*)?(?:[\"']?[^\s\"'|&;]*[/\\])?unity(?:\.exe)?[\"']?\s+[^\r\n;&|]*\bconsole\s+clear\b",
    re.I,
)
DESTRUCTIVE_CMD_RE = re.compile(
    r"(?:^|[;&|(\n])\s*(?:&\s*)?(?:remove-item|move-item|rename-item|clear-content|rm|mv|del|erase|rmdir|rd|ren|ri|mi|rni)(?:\.exe)?(?:\s|$)",
    re.I,
)
WRITE_CMD_RE = re.compile(
    r"(?:^|[;&|(\n])\s*(?:&\s*)?(?:set-content|add-content|out-file|sc|ac|tee)(?:\.exe)?(?:\s|$)",
    re.I,
)
REDIR_TARGET_RE = re.compile(r">{1,2}\s*(?:[\"']([^\"']+)[\"']|([^\s\"'|&;]+))")
PROTECTED_TOKEN_RE = re.compile(
    r"(?:^|[\s\"'=,(])([^\s\"'|&;()]*?(?:packages[/\\](?:manifest|packages-lock)\.json|projectsettings[/\\]projectsettings\.asset|assets[/\\](?:artresources|art|prefabs|scenes|terrain_data|editor)(?:[/\\][^\s\"'|&;()]*)?))",
    re.I,
)
GIT_PUSH_RE = re.compile(
    r"(?:^|[;&|(\n])\s*(?:&\s*)?git(?:\.exe)?\s+(?:-[^\s]+\s+)*push(?:\s|$)",
    re.I,
)


def normalize_path(raw: str) -> str:
    text = str(raw or "").strip().strip("\"'").replace("\\", "/")
    text = re.sub(r"/+", "/", text)
    return text


def classify_protected_path(raw: str):
    """Return (rule_id, reason) if raw path targets a protected Unity file or folder, else None."""
    norm = normalize_path(raw)
    if not norm:
        return None
    if PROTECTED_UNITY_FILES_RE.search(norm):
        low = norm.lower()
        if "manifest.json" in low or "packages-lock.json" in low:
            return (
                "PROTECTED_UPM_MANIFEST",
                f"Blocked by Unity Workflow guard: never hand-edit '{raw}'. Use 'unity command package add|remove --confirm true --wait true' or Unity Package Manager UI.",
            )
        return (
            "PROTECTED_PROJECT_SETTINGS",
            f"Blocked by Unity Workflow guard: never hand-edit '{raw}'. Update project settings through Unity Editor or 'unity command' APIs.",
        )
    if READONLY_UNITY_ASSETS_RE.search(norm) and not NON_UNITY_PREFIX_RE.search(norm):
        return (
            "READONLY_SOURCE_FOLDER",
            f"Blocked by Unity Workflow guard: '{raw}' is inside a read-only Unity source folder (Assets/ArtResources, Art, Prefabs, Scenes, Terrain_Data, Editor). Write AI assets under Assets/_AI_Generated/ or project builders under AgentBuilders/.",
        )
    return None


def strip_quoted_literals(cmd: str) -> str:
    """Replace single- and double-quoted string literals with empty quotes so regexes ignore prose inside strings."""
    out = []
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if ch in ("'", '"'):
            quote = ch
            out.append(quote)
            i += 1
            while i < n:
                if cmd[i] == "\\" and quote == '"' and i + 1 < n:
                    i += 2
                    continue
                if cmd[i] == quote:
                    out.append(quote)
                    i += 1
                    break
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def split_command_segments(cmd: str):
    """Split shell command into rough pipeline/statement segments while preserving quoted strings."""
    segs = []
    buf = []
    quote = None
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 1
                buf.append(cmd[i])
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "|", "\n", "\r") or (ch == "&" and i + 1 < n and cmd[i + 1] == "&"):
            seg = "".join(buf).strip()
            if seg:
                segs.append(seg)
            buf = []
            if ch == "&":
                i += 2
            else:
                i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        segs.append(tail)
    return segs


def _extract_ci_values(mapping: dict, target_keys: tuple):
    found = []
    if not isinstance(mapping, dict):
        return found
    lower_map = {str(k).lower(): v for k, v in mapping.items()}
    for k in target_keys:
        if k in lower_map and isinstance(lower_map[k], str) and lower_map[k].strip():
            found.append(lower_map[k])
    return found


def evaluate_command(cmd: str) -> dict:
    if not cmd or not cmd.strip():
        return {"decision": "allow"}

    if CONSOLE_CLEAR_RE.search(cmd):
        return {
            "decision": "deny",
            "reason": "Blocked by Unity Workflow guard: never call 'unity command console clear'. Track errors incrementally with 'unity command console status' and 'console get --since <cursor>'.",
        }

    for seg in split_command_segments(cmd):
        # 1. Shell redirection targets (`>` or `>>`) writing directly to protected paths.
        for m in REDIR_TARGET_RE.finditer(seg):
            target = m.group(1) or m.group(2) or ""
            hit = classify_protected_path(target)
            if hit:
                return {"decision": "deny", "reason": hit[1]}

        # 2. Destructive file commands (rm/mv/del/Remove-Item/Move-Item/Rename-Item) or direct writers (Set-Content/Out-File).
        if DESTRUCTIVE_CMD_RE.search(seg) or WRITE_CMD_RE.search(seg):
            for m in PROTECTED_TOKEN_RE.finditer(seg):
                hit = classify_protected_path(m.group(1))
                if hit:
                    return {"decision": "deny", "reason": hit[1]}

    stripped = strip_quoted_literals(cmd)
    if GIT_PUSH_RE.search(stripped):
        return {
            "decision": "ask",
            "reason": "Unity Workflow Human Gate: pushing branches ('git push') requires explicit user approval.",
        }

    return {"decision": "allow"}


def evaluate_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"decision": "allow"}
    tool_call = payload.get("toolCall") or {}
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    tool_name = str(tool_call.get("name") or "").strip().lower()
    args = tool_call.get("args") or {}

    if tool_name in WRITE_TOOLS:
        for p in _extract_ci_values(args, PATH_ARG_KEYS):
            hit = classify_protected_path(p)
            if hit:
                return {"decision": "deny", "reason": hit[1]}
        return {"decision": "allow"}

    if tool_name in COMMAND_TOOLS:
        for cmd in _extract_ci_values(args, CMD_ARG_KEYS):
            res = evaluate_command(cmd)
            if res.get("decision") != "allow":
                return res
        return {"decision": "allow"}

    return {"decision": "allow"}


def self_test():
    cases = [
        # Protected Unity manifest & settings (write/edit -> deny)
        ("write_file", {"Path": "C:/Work/MyGame/Packages/manifest.json"}, "deny"),
        ("edit_file", {"Path": "MyUrpGame/Packages/packages-lock.json"}, "deny"),
        ("replace_file_content", {"TargetFile": r"C:\Game\ProjectSettings\ProjectSettings.asset"}, "deny"),
        # Read-only artist source folders (write/edit -> deny)
        ("write_file", {"Path": r"C:\Game\Assets\ArtResources\Models\Tree.mat"}, "deny"),
        ("edit_file", {"Path": "Assets/Art/Textures/wall.png.meta"}, "deny"),
        ("write_file", {"Path": "MyBirpGame/Assets/Prefabs/House.prefab"}, "deny"),
        ("edit_file", {"Path": "Assets/Scenes/Main.unity"}, "deny"),
        ("write_file", {"Path": "Assets/Terrain_Data/MainTerrain.asset"}, "deny"),
        ("write_file", {"Path": "Assets/Editor/MyBuilder.cs"}, "deny"),
        # Allowed AI sandbox, out-of-Assets builders, kit packages & assets
        ("write_file", {"Path": "Assets/_AI_Generated/Maps/BaLang/Data/slots.json"}, "allow"),
        ("edit_file", {"Path": "Assets/_AI_Generated/Shared/Materials/MAT_Test.mat"}, "allow"),
        ("write_file", {"Path": "AgentBuilders/assets/ngu-doc/ImportXaDien.cs"}, "allow"),
        ("write_file", {"Path": "AgentBuilders/assets/editor/Helper.cs"}, "allow"),
        ("write_file", {"Path": "artifacts/references/assets/art/ref.png"}, "allow"),
        ("write_file", {"Path": "packages/com.vanch.u3d-workflow.urp/Shaders/Test.shader"}, "allow"),
        ("write_file", {"Path": "assets/logo.svg"}, "allow"),
        ("edit_file", {"Path": "docs/templates/manifest.json"}, "allow"),
        # Shell command guards
        ("run_command", {"CommandLine": "unity command console clear --project-path MyUrpGame"}, "deny"),
        ("run_command", {"CommandLine": "unity command console status --project-path MyUrpGame"}, "allow"),
        ("run_command", {"CommandLine": "unity command console get --since 42 --level error"}, "allow"),
        ("run_command", {"CommandLine": "Get-Content Packages/manifest.json"}, "allow"),
        ("run_command", {"CommandLine": "Set-Content Packages/manifest.json '{}'"}, "deny"),
        ("run_command", {"CommandLine": "echo '{}' > ProjectSettings/ProjectSettings.asset"}, "deny"),
        ("run_command", {"CommandLine": "Get-Content Assets/ArtResources/a.txt > artifacts/out.txt"}, "allow"),
        ("run_command", {"CommandLine": "Remove-Item Assets/ArtResources/Tree.fbx"}, "deny"),
        ("run_command", {"CommandLine": "Move-Item Assets/Prefabs/A.prefab Assets/_AI_Generated/"}, "deny"),
        ("run_command", {"CommandLine": "rm -rf Assets/Art/Textures"}, "deny"),
        ("run_command", {"CommandLine": "Copy-Item Assets/ArtResources/Tree.fbx artifacts/tmp/Tree.fbx"}, "allow"),
        ("run_command", {"CommandLine": "unity command script run --file scripts/unity/Checks/IndexAssetLibrary.cs --args '[\"Assets/ArtResources\"]'"}, "allow"),
        # Human Gate: git push -> ask; quoted text inside commit message -> allow
        ("run_command", {"CommandLine": "git push origin main"}, "ask"),
        ("run_command", {"CommandLine": "git status; git push -u origin feature/x"}, "ask"),
        ("run_command", {"CommandLine": 'git commit -m "add git push pretool guard"'}, "allow"),
        ("run_command", {"CommandLine": "git status; git diff --stat"}, "allow"),
    ]
    for idx, (tool_name, args, expected) in enumerate(cases, 1):
        res = evaluate_payload({"toolCall": {"id": f"t{idx}", "name": tool_name, "args": args}})
        got = res.get("decision")
        assert got == expected, f"Case #{idx} ({tool_name} {args}): expected {expected!r}, got {res!r}"
        if expected in ("deny", "ask"):
            assert isinstance(res.get("reason"), str) and len(res["reason"]) > 10, f"Case #{idx} missing reason: {res!r}"
    print(f"PASS u3d_pretool_guard self-test ({len(cases)} cases)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit tests and exit.")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return

    raw = sys.stdin.read()
    if not raw.strip():
        print(json.dumps({"decision": "allow"}))
        return
    try:
        payload = json.loads(raw)
    except ValueError:
        print(json.dumps({"decision": "allow"}))
        return

    result = evaluate_payload(payload)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
