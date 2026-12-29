#!/usr/bin/env python3
"""
Unity 6 Agent Workflow Kit v4.7 -- 100% Pure-Python Stdlib MCP App Server (`u3d_workflow_mcp.py`).

Zero Node, zero npm, zero third-party pip packages.
Implements MCP over newline-delimited JSON-RPC 2.0 (stdio) + SEP-1865 MCP Apps UI resource:
  - Resource: `ui://u3d-workflow/dashboard.html` (`text/html;profile=mcp-app`)
  - Model + Entrypoint Tool: `open_u3d_dashboard` (entry points: `aux_pane` + `global`)
  - App-Only Tools (hidden from model, 0 AI tokens while polling CLI progress):
      * `app_poll_state`           : Read live `pipeline.json`, `batch-queue.json`, `SCENES_INDEX.json`,
                                     `runs/<stepId>/attempt-XX/*`, and `quota-after.json` (or cached `agy usage`).
      * `app_read_evidence_image`  : Return base64 data URI for a whitelisted QA screenshot inside the project.
      * `app_read_text_file`       : Read `SCENE_CONTEXT.md`, `production-plan.md`, `ai-asset-report.md`, or `*.stderr.log`.
      * `app_requeue_step`         : Atomically reset a failed/blocked step + pipeline back to `queued`.
      * `app_discover_projects`    : List detected Unity/kit projects with dispatch artifacts for quick switching.
"""
import argparse
import base64
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
KIT_ROOT = SCRIPT_DIR.parent.parent
APP_URI = "ui://u3d-workflow/dashboard.html"
SERVER_NAME = "unity-agent-workflow-dashboard"
SERVER_VERSION = "4.7.0"
DEFAULT_MCP_PROTOCOL = "2025-06-18"
MAX_IMAGE_BYTES = 3 * 1024 * 1024  # 3 MiB safety cap for base64 transfer
MAX_TEXT_CHARS = 64000
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_TEXT_EXTS = {".md", ".json", ".log", ".txt", ".html"}

# Quota cache (avoids spawning `agy usage --json` more than once per 60s)
_QUOTA_CACHE: Dict[str, Any] = {"ts": 0.0, "groups": None}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json_safe(path: Path) -> Optional[Any]:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _resolve_agy_bin() -> Optional[str]:
    for cand in (
        os.environ.get("AGY_BIN"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe") if os.environ.get("LOCALAPPDATA") else None,
    ):
        if cand and Path(cand).is_file():
            return str(Path(cand).resolve())
    import shutil
    found = shutil.which("agy")
    return found


def _parse_quota_groups(doc: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(doc, dict):
        return []
    cmd = doc.get("command")
    data = cmd.get("data") if isinstance(cmd, dict) else None
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        return []
    out: List[Dict[str, Any]] = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        gname = str(g.get("name") or "Model Group")
        for b in g.get("buckets") or []:
            if not isinstance(b, dict):
                continue
            frac = b.get("remaining_fraction")
            if not isinstance(frac, (int, float)):
                continue
            out.append({
                "group": gname,
                "id": str(b.get("id") or ""),
                "name": str(b.get("name") or b.get("window") or ""),
                "window": str(b.get("window") or ""),
                "remainingPct": round(max(0.0, min(100.0, float(frac) * 100.0)), 2),
                "resetTime": str(b.get("reset_time") or ""),
            })
    return out


def _read_quota(project_root: Path, live_refresh: bool = False) -> Dict[str, Any]:
    # 1. Prefer project's own quota-after.json / quota.json for 0ms reads
    for rel in ("artifacts/dispatch/quota/quota-after.json", "artifacts/dispatch/quota.json"):
        doc = _load_json_safe(project_root / rel)
        parsed = _parse_quota_groups(doc)
        if parsed and not live_refresh:
            mtime = datetime.fromtimestamp((project_root / rel).stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
            return {"source": rel, "updatedAt": mtime, "buckets": parsed}

    # 2. Live refresh via `agy usage --json` (cached 60s)
    now = time.monotonic()
    if _QUOTA_CACHE["groups"] is not None and (now - float(_QUOTA_CACHE["ts"])) < 60.0 and not live_refresh:
        return {"source": "agy-cache", "updatedAt": _utc_now(), "buckets": _QUOTA_CACHE["groups"]}

    agy = _resolve_agy_bin()
    if agy:
        try:
            proc = subprocess.run([agy, "usage", "--json"], capture_output=True, text=True, timeout=8)
            if proc.returncode == 0 and proc.stdout.strip():
                parsed = _parse_quota_groups(json.loads(proc.stdout))
                if parsed:
                    _QUOTA_CACHE["ts"] = now
                    _QUOTA_CACHE["groups"] = parsed
                    return {"source": "agy-live", "updatedAt": _utc_now(), "buckets": parsed}
        except Exception:
            pass

    # Fallback to kit's quota snapshot if available
    for rel in ("artifacts/dispatch/quota/quota-after.json", "artifacts/dispatch/quota.json"):
        doc = _load_json_safe(KIT_ROOT / rel)
        parsed = _parse_quota_groups(doc)
        if parsed:
            return {"source": f"kit/{rel}", "updatedAt": _utc_now(), "buckets": parsed}

    return {"source": "unavailable", "updatedAt": _utc_now(), "buckets": []}


def discover_projects(base_roots: List[Path], extra_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find Unity projects or kit workspaces containing `artifacts/dispatch/` or `docs/SCENES_INDEX.json`."""
    candidates: List[Path] = []
    seen = set()

    def _add(p: Path) -> None:
        try:
            rp = p.resolve()
        except OSError:
            return
        if not rp.is_dir():
            return
        key = str(rp).lower()
        if key in seen:
            return
        has_dispatch = (rp / "artifacts/dispatch/pipeline.json").is_file() or (rp / "artifacts/dispatch/batch-queue.json").is_file()
        has_scenes = (rp / "docs/SCENES_INDEX.json").is_file()
        has_unity = (rp / "Assets").is_dir() and (rp / "ProjectSettings").is_dir()
        if has_dispatch or has_scenes or has_unity:
            seen.add(key)
            candidates.append(rp)

    if extra_path:
        _add(Path(extra_path))
    for root in base_roots:
        _add(root)
        # Check sibling `samples/*` or direct child folders (1-2 levels)
        parent = root.parent
        for probe in (parent / "samples", parent, root / "samples"):
            if probe.is_dir():
                try:
                    for child in sorted(probe.iterdir()):
                        if child.is_dir() and not child.name.startswith("."):
                            _add(child)
                except OSError:
                    pass

    results: List[Dict[str, Any]] = []
    for p in candidates:
        pipe = _load_json_safe(p / "artifacts/dispatch/pipeline.json")
        bqueue = _load_json_safe(p / "artifacts/dispatch/batch-queue.json")
        scenes = _load_json_safe(p / "docs/SCENES_INDEX.json")
        results.append({
            "path": p.as_posix(),
            "name": p.name,
            "isUnityProject": (p / "Assets").is_dir() and (p / "ProjectSettings").is_dir(),
            "hasPipeline": isinstance(pipe, dict),
            "pipelineId": (pipe or {}).get("pipelineId") if isinstance(pipe, dict) else None,
            "pipelineStatus": (pipe or {}).get("status") if isinstance(pipe, dict) else None,
            "hasBatchQueue": isinstance(bqueue, dict),
            "activeSceneId": (scenes or {}).get("activeSceneId") if isinstance(scenes, dict) else None,
        })
    # Sort Unity projects with pipelines first
    results.sort(key=lambda x: (not x["hasPipeline"], not x["isUnityProject"], x["name"].lower()))
    return results


def _collect_runs(project_root: Path) -> Dict[str, List[Dict[str, Any]]]:
    runs_root = project_root / "artifacts/dispatch/runs"
    if not runs_root.is_dir():
        return {}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for sdir in sorted(p for p in runs_root.iterdir() if p.is_dir()):
        attempts: List[Dict[str, Any]] = []
        for adir in sorted(p for p in sdir.iterdir() if p.is_dir()):
            br = _load_json_safe(adir / "builder-result.json") or {}
            qr = _load_json_safe(adir / "qa-report.json") or {}
            bso = br.get("structured_output") if isinstance(br.get("structured_output"), dict) else (br if isinstance(br, dict) else {})
            qso = qr.get("structured_output") if isinstance(qr.get("structured_output"), dict) else (qr if isinstance(qr, dict) else {})

            sb_ev_dir = adir / "qa-sandbox/evidence"
            ev_files: List[Dict[str, Any]] = []
            if sb_ev_dir.is_dir():
                for f in sorted(sb_ev_dir.iterdir()):
                    if f.is_file():
                        rel = f.relative_to(project_root).as_posix()
                        ev_files.append({
                            "name": f.name,
                            "relPath": rel,
                            "isImage": f.suffix.lower() in ALLOWED_IMAGE_EXTS,
                            "sizeBytes": f.stat().st_size,
                        })

            usage = br.get("usage") if isinstance(br.get("usage"), dict) else {}
            b_stderr = adir / "builder.stderr.log"
            q_stderr = adir / "qa.stderr.log"
            attempts.append({
                "attempt": adir.name,
                "relDir": adir.relative_to(project_root).as_posix(),
                "runner": br.get("runner") or ("cli-watch_dispatch" if br.get("conversation_id") else "unknown"),
                "builderStatus": bso.get("status") or br.get("status") or "-",
                "builderSummary": str(bso.get("summary") or "")[:320],
                "durationSec": br.get("duration_seconds"),
                "tokens": usage.get("total_tokens"),
                "qaModel": qr.get("qaModel") or ("qa_precheck(0-token)" if (qso.get("metrics") or {}).get("precheck") else ""),
                "qaVerdict": qso.get("verdict") or "-",
                "qaSummary": str(qso.get("summary") or "")[:400],
                "defects": qso.get("defects") if isinstance(qso.get("defects"), list) else [],
                "metrics": qso.get("metrics") if isinstance(qso.get("metrics"), dict) else {},
                "evidence": ev_files,
                "builderStderrPath": b_stderr.relative_to(project_root).as_posix() if b_stderr.is_file() and b_stderr.stat().st_size > 0 else None,
                "qaStderrPath": q_stderr.relative_to(project_root).as_posix() if q_stderr.is_file() and q_stderr.stat().st_size > 0 else None,
            })
        # Most recent attempt first for easy inspection
        out[sdir.name] = list(reversed(attempts))
    return out


def _resolve_roles_map() -> Dict[str, Any]:
    rcfg = _load_json_safe(KIT_ROOT / "scripts/orchestrator/config/roles.json")
    return (rcfg.get("roles") or {}) if isinstance(rcfg, dict) else {}


def collect_project_state(
    project_root: Path,
    pipeline_rel: Optional[str] = None,
    refresh_quota: bool = False,
    base_roots: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    roles_map = _resolve_roles_map()

    pipe_path = (project_root / pipeline_rel) if pipeline_rel else (project_root / "artifacts/dispatch/pipeline.json")
    if not pipe_path.is_file():
        # Fall back to first pipeline under artifacts/dispatch/pipelines/ if present
        pdir = project_root / "artifacts/dispatch/pipelines"
        if pdir.is_dir():
            cands = sorted(pdir.glob("*.pipeline.json"))
            if cands:
                pipe_path = cands[0]

    pipe_doc = _load_json_safe(pipe_path)
    pipe_rel_out = pipe_path.relative_to(project_root).as_posix() if pipe_path.is_file() and _is_within(pipe_path, project_root) else None

    # Enrich steps with resolved lock & effective dependsOn
    enriched_steps: List[Dict[str, Any]] = []
    if isinstance(pipe_doc, dict) and isinstance(pipe_doc.get("steps"), list):
        raw_steps = pipe_doc["steps"]
        any_explicit = any("dependsOn" in s and s.get("dependsOn") is not None for s in raw_steps)
        prev_sid = None
        for s in raw_steps:
            sid = str(s.get("stepId") or "")
            role = str(s.get("role") or "level-assembly")
            rmeta = roles_map.get(role) or {}
            rlock = str(s.get("resourceLock") or rmeta.get("resourceLock") or ("none" if role == "blender-asset" else "unity")).lower()
            qa_obj = s.get("qa") or {}
            ev_list = qa_obj.get("evidenceFiles") or qa_obj.get("evidencePaths") or []
            if rlock == "none" and role == "blender-asset" and any("unity-study" in str(p).lower() or "study-lods" in str(p).lower() for p in ev_list):
                rlock = "unity"
            deps = [str(d) for d in (s.get("dependsOn") or [])] if any_explicit else ([prev_sid] if prev_sid else [])
            prev_sid = sid
            enriched_steps.append({
                "stepId": sid,
                "role": role,
                "resourceLock": rlock,
                "dependsOn": deps,
                "status": str(s.get("status") or "queued"),
                "effort": str(s.get("builderEffort") or s.get("effort") or rmeta.get("effort") or "high"),
                "qaVerdict": str(s.get("qaVerdict") or "-"),
                "qaModel": str(s.get("qaModel") or "-"),
                "qaSummary": str(s.get("qaSummary") or ""),
                "qaFailCount": int(s.get("qaFailCount") or 0),
                "builderDurationSeconds": s.get("builderDurationSeconds"),
                "lastAttemptDir": s.get("lastAttemptDir"),
                "qaReportFile": s.get("qaReportFile"),
                "builderError": s.get("builderError"),
                "blockedBy": s.get("blockedBy"),
                "reusable": bool(s.get("reusable", False)),
            })

    batch_doc = _load_json_safe(project_root / "artifacts/dispatch/batch-queue.json")
    scenes_doc = _load_json_safe(project_root / "docs/SCENES_INDEX.json")
    shared_idx = _load_json_safe(project_root / "Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json")

    inbox_maps: List[str] = []
    inbox_dir = project_root / "inbox"
    if inbox_dir.is_dir():
        inbox_maps = sorted(p.name for p in inbox_dir.iterdir() if p.is_dir() and not p.name.startswith("."))

    # List available pipelines under artifacts/dispatch/
    avail_pipelines: List[str] = []
    if (project_root / "artifacts/dispatch/pipeline.json").is_file():
        avail_pipelines.append("artifacts/dispatch/pipeline.json")
    if (project_root / "artifacts/dispatch/pipelines").is_dir():
        for pf in sorted((project_root / "artifacts/dispatch/pipelines").glob("*.json")):
            avail_pipelines.append(pf.relative_to(project_root).as_posix())
    if (project_root / "docs/templates/pipeline.template.json").is_file():
        avail_pipelines.append("docs/templates/pipeline.template.json")

    # Quick context files present
    context_files: List[Dict[str, str]] = []
    active_scene = (scenes_doc or {}).get("activeSceneId") if isinstance(scenes_doc, dict) else None
    probe_docs = [
        ("HANDOFF", "artifacts/handoff.md"),
        ("AI Asset Report", "artifacts/ai-asset-report.md"),
        ("Project Context", "docs/PROJECT_CONTEXT.md"),
        ("Art Direction", "docs/art-direction.md"),
    ]
    if active_scene:
        probe_docs.insert(0, (f"Scene Context ({active_scene})", f"docs/scenes/{active_scene}/SCENE_CONTEXT.md"))
        probe_docs.insert(1, (f"Production Plan ({active_scene})", f"docs/scenes/{active_scene}/production-plan.md"))
    for label, rel in probe_docs:
        if (project_root / rel).is_file():
            context_files.append({"label": label, "relPath": rel, "absUri": (project_root / rel).resolve().as_uri()})

    unity_ver = None
    pv_file = project_root / "ProjectSettings/ProjectVersion.txt"
    if pv_file.is_file():
        for line in pv_file.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("m_EditorVersion:"):
                unity_ver = line.split(":", 1)[1].strip()
                break

    return {
        "serverVersion": SERVER_VERSION,
        "polledAt": _utc_now(),
        "projectPath": project_root.as_posix(),
        "projectName": project_root.name,
        "unityVersion": unity_ver,
        "discoveredProjects": discover_projects(base_roots or [Path.cwd(), KIT_ROOT], str(project_root)),
        "availablePipelines": avail_pipelines,
        "pipelinePath": pipe_rel_out,
        "pipeline": {
            "pipelineId": (pipe_doc or {}).get("pipelineId") if isinstance(pipe_doc, dict) else None,
            "status": (pipe_doc or {}).get("status") if isinstance(pipe_doc, dict) else "none",
            "runner": (pipe_doc or {}).get("runner") if isinstance(pipe_doc, dict) else None,
            "maxParallel": (pipe_doc or {}).get("maxParallel", 3) if isinstance(pipe_doc, dict) else 3,
            "maxBlenderParallel": (pipe_doc or {}).get("maxBlenderParallel", 2) if isinstance(pipe_doc, dict) else 2,
            "autoRetryOnQaFail": bool((pipe_doc or {}).get("autoRetryOnQaFail", False)) if isinstance(pipe_doc, dict) else False,
            "maxQaRetries": int((pipe_doc or {}).get("maxQaRetries", 2)) if isinstance(pipe_doc, dict) else 2,
            "steps": enriched_steps,
        },
        "runs": _collect_runs(project_root),
        "batchQueue": batch_doc,
        "inboxMaps": inbox_maps,
        "scenesIndex": scenes_doc,
        "sharedAssetCount": len((shared_idx or {}).get("assets", [])) if isinstance(shared_idx, dict) else 0,
        "quota": _read_quota(project_root, live_refresh=refresh_quota),
        "contextFiles": context_files,
    }


def read_evidence_image_data_uri(project_root: Path, rel_path: str) -> Dict[str, Any]:
    project_root = project_root.resolve()
    target = (project_root / rel_path).resolve()
    if not _is_within(target, project_root):
        raise ValueError("Path escapes project root.")
    if not target.is_file() or target.suffix.lower() not in ALLOWED_IMAGE_EXTS:
        raise FileNotFoundError(f"Allowed image not found: {rel_path}")
    size = target.stat().st_size
    if size > MAX_IMAGE_BYTES:
        raise ValueError(f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MiB inline limit ({size} bytes).")
    mime = mimetypes.guess_type(target.name)[0] or "image/png"
    b64 = base64.b64encode(target.read_bytes()).decode("ascii")
    return {
        "relPath": rel_path,
        "absUri": target.as_uri(),
        "mimeType": mime,
        "sizeBytes": size,
        "dataUri": f"data:{mime};base64,{b64}",
    }


def read_safe_text_file(project_root: Path, rel_path: str) -> Dict[str, Any]:
    project_root = project_root.resolve()
    target = (project_root / rel_path).resolve()
    if not _is_within(target, project_root):
        raise ValueError("Path escapes project root.")
    if not target.is_file() or target.suffix.lower() not in ALLOWED_TEXT_EXTS:
        raise FileNotFoundError(f"Allowed text file not found: {rel_path}")
    text = target.read_text(encoding="utf-8-sig", errors="replace")
    truncated = len(text) > MAX_TEXT_CHARS
    if truncated:
        text = text[:MAX_TEXT_CHARS] + "\n... [truncated]"
    return {
        "relPath": rel_path,
        "absUri": target.as_uri(),
        "truncated": truncated,
        "content": text,
    }


def requeue_pipeline_step(project_root: Path, step_id: str, pipeline_rel: Optional[str] = None) -> Dict[str, Any]:
    project_root = project_root.resolve()
    pipe_path = (project_root / (pipeline_rel or "artifacts/dispatch/pipeline.json")).resolve()
    if not _is_within(pipe_path, project_root) or not pipe_path.is_file():
        raise FileNotFoundError(f"Pipeline not found: {pipe_path}")
    doc = _load_json_safe(pipe_path)
    if not isinstance(doc, dict) or not isinstance(doc.get("steps"), list):
        raise ValueError("Invalid pipeline.json format.")
    found = None
    for s in doc["steps"]:
        if str(s.get("stepId")) == step_id:
            found = s
            break
    if found is None:
        raise ValueError(f"Step '{step_id}' not found in {pipe_path.name}.")
    old_status = str(found.get("status") or "queued")
    found["status"] = "queued"
    found.pop("blockedBy", None)
    # Also unblock any transitive dependents marked blocked_by_dep
    unblocked: List[str] = []
    for s in doc["steps"]:
        if s.get("status") == "blocked_by_dep":
            s["status"] = "queued"
            s.pop("blockedBy", None)
            unblocked.append(str(s.get("stepId")))
    doc["status"] = "queued"
    _save_json_atomic(pipe_path, doc)
    return {
        "ok": True,
        "stepId": step_id,
        "previousStatus": old_status,
        "newStatus": "queued",
        "unblockedDependents": unblocked,
        "pipelineStatus": "queued",
    }


class U3dWorkflowMcpServer:
    """Pure-stdlib MCP stdio JSON-RPC 2.0 server hosting the U3D Workflow MCP App."""

    def __init__(self, plugin_root: Path, html_path: Optional[Path] = None, default_project: Optional[Path] = None) -> None:
        self.plugin_root = plugin_root.resolve()
        self.html_path = (html_path or (self.plugin_root / "scripts/mcp/dashboard_app.html")).resolve()
        self.default_project = default_project.resolve() if default_project else None

    def _pick_default_project(self, requested: Optional[str] = None) -> Path:
        if requested and Path(requested).is_dir():
            return Path(requested).resolve()
        if self.default_project and self.default_project.is_dir():
            return self.default_project
        cwd = Path.cwd().resolve()
        if (cwd / "artifacts/dispatch/pipeline.json").is_file() or (cwd / "artifacts/dispatch/batch-queue.json").is_file():
            return cwd
        # Prefer discovered project with active pipeline if cwd has none
        projs = discover_projects([cwd, self.plugin_root])
        for p in projs:
            if p["hasPipeline"]:
                return Path(p["path"])
        return cwd

    def _load_dashboard_html(self) -> str:
        env_override = os.environ.get("U3D_DASHBOARD_HTML")
        p = Path(env_override).resolve() if env_override and Path(env_override).is_file() else self.html_path
        if not p.is_file():
            raise FileNotFoundError(f"Dashboard HTML not found: {p}")
        return p.read_text(encoding="utf-8")

    def tool_definitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": "open_u3d_dashboard",
                "title": "U3D Workflow Dashboard",
                "description": "Open the interactive Unity 6 Agent Workflow live CLI/UI DAG, QA Inspector, Batch Queue & Quota dashboard (0-token polling, Python stdlib).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_path": {"type": "string", "description": "Optional Unity project root path (auto-detected if omitted)."},
                        "pipeline_path": {"type": "string", "description": "Optional relative pipeline JSON path inside project."},
                    },
                },
                "_meta": {
                    "ui": {"resourceUri": APP_URI},
                    "com.google.antigravity/ui": {
                        "entrypoints": [
                            {"type": "aux_pane", "title": "U3D Workflow"},
                            {"type": "global", "title": "U3D Workflow"},
                        ]
                    },
                },
            },
            {
                "name": "app_poll_state",
                "title": "Poll Workflow State",
                "description": "App-only tool: live-read pipeline.json, runs/, batch-queue.json, SCENES_INDEX.json, and quota.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "refresh_quota": {"type": "boolean"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_read_evidence_image",
                "title": "Read QA Evidence Image",
                "description": "App-only tool: load a whitelisted PNG/JPG/WebP screenshot as a base64 data URI.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "rel_path"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "rel_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_read_text_file",
                "title": "Read Context or Log File",
                "description": "App-only tool: read SCENE_CONTEXT.md, production-plan.md, ai-asset-report.md, or stderr logs.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "rel_path"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "rel_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_requeue_step",
                "title": "Requeue Pipeline Step",
                "description": "App-only tool: reset a failed/blocked step and pipeline status back to queued.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "step_id"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "step_id": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
        ]

    def resource_definitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "uri": APP_URI,
                "name": "U3D Workflow Dashboard App",
                "description": "Self-contained pure-HTML/JS interactive dashboard for Unity 6 Agent Workflow v4.7.",
                "mimeType": "text/html;profile=mcp-app",
                "_meta": {"ui": {"prefersBorder": False}},
            }
        ]

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        args = arguments if isinstance(arguments, dict) else {}
        if name in ("open_u3d_dashboard", "app_poll_state"):
            proj = self._pick_default_project(args.get("project_path"))
            state = collect_project_state(
                proj,
                pipeline_rel=args.get("pipeline_path"),
                refresh_quota=bool(args.get("refresh_quota", False)),
                base_roots=[Path.cwd(), self.plugin_root],
            )
            pipe = state["pipeline"]
            done_cnt = sum(1 for s in pipe["steps"] if s["status"] == "done")
            summary = (
                f"U3D Workflow Dashboard opened for '{state['projectName']}' "
                f"(pipeline={pipe['pipelineId'] or 'none'}, status={pipe['status']}, "
                f"steps={done_cnt}/{len(pipe['steps'])} done)."
            )
            return {
                "content": [{"type": "text", "text": summary}],
                "structuredContent": state,
            }
        if name == "app_read_evidence_image":
            proj = self._pick_default_project(args.get("project_path"))
            res = read_evidence_image_data_uri(proj, str(args.get("rel_path") or ""))
            return {
                "content": [{"type": "text", "text": f"Loaded {res['relPath']} ({res['sizeBytes']} bytes)"}],
                "structuredContent": res,
            }
        if name == "app_read_text_file":
            proj = self._pick_default_project(args.get("project_path"))
            res = read_safe_text_file(proj, str(args.get("rel_path") or ""))
            return {
                "content": [{"type": "text", "text": f"Loaded {res['relPath']}"}],
                "structuredContent": res,
            }
        if name == "app_requeue_step":
            proj = self._pick_default_project(args.get("project_path"))
            res = requeue_pipeline_step(proj, str(args.get("step_id") or ""), args.get("pipeline_path"))
            return {
                "content": [{"type": "text", "text": f"Requeued step '{res['stepId']}' -> queued"}],
                "structuredContent": res,
            }
        raise KeyError(f"Unknown tool: {name}")

    def handle_request(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id -> no response
        if req_id is None:
            return None

        try:
            if method == "initialize":
                client_ver = str(params.get("protocolVersion") or DEFAULT_MCP_PROTOCOL)
                result = {
                    "protocolVersion": client_ver,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.tool_definitions()}
            elif method == "tools/call":
                tname = str(params.get("name") or "")
                targs = params.get("arguments") or {}
                result = self.call_tool(tname, targs)
            elif method == "resources/list":
                result = {"resources": self.resource_definitions()}
            elif method == "resources/read":
                uri = str(params.get("uri") or "")
                if uri != APP_URI:
                    raise FileNotFoundError(f"Unknown resource URI: {uri}")
                html_text = self._load_dashboard_html()
                result = {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": "text/html;profile=mcp-app",
                            "text": html_text,
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                }
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }

    def serve_stdio(self) -> None:
        # Ensure UTF-8 newline-delimited JSON on Windows stdio
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
            except ValueError as exc:
                sys.stderr.write(f"[{SERVER_NAME}] invalid JSON: {exc}\n")
                sys.stderr.flush()
                continue
            resp = self.handle_request(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-mcp-test-") as tmp:
        proj = Path(tmp)
        (proj / "Assets").mkdir()
        (proj / "ProjectSettings").mkdir()
        (proj / "ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: 6000.7.1f1\n", encoding="utf-8")
        (proj / "docs/scenes/demo").mkdir(parents=True)
        (proj / "docs/scenes/demo/SCENE_CONTEXT.md").write_text("# Demo Scene Context\n", encoding="utf-8")
        (proj / "docs/SCENES_INDEX.json").write_text(json.dumps({"activeSceneId": "demo", "scenes": [{"sceneId": "demo"}]}), encoding="utf-8")
        pipe_p = proj / "artifacts/dispatch/pipeline.json"
        _save_json_atomic(pipe_p, {
            "pipelineId": "mcp-selftest",
            "status": "qa_failed",
            "steps": [
                {"stepId": "s1", "role": "scene-setup", "dependsOn": [], "status": "done", "qaVerdict": "PASS"},
                {"stepId": "s2", "role": "level-layout", "dependsOn": ["s1"], "status": "qa_failed", "qaVerdict": "FAIL"},
                {"stepId": "s3", "role": "level-assembly", "dependsOn": ["s2"], "status": "blocked_by_dep"},
            ],
        })
        ev_dir = proj / "artifacts/dispatch/runs/s2/attempt-01/qa-sandbox/evidence"
        ev_dir.mkdir(parents=True)
        (ev_dir / "check.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
        _save_json_atomic(proj / "artifacts/dispatch/runs/s2/attempt-01/qa-report.json", {
            "verdict": "FAIL",
            "summary": "Missing calibration.json",
            "defects": [{"id": "PRE-01", "severity": "blocker", "region": "evidence", "evidenceImage": "none", "observed": "missing", "expected": "present", "fixHint": "stage it"}],
        })

        srv = U3dWorkflowMcpServer(KIT_ROOT, default_project=proj)

        # 1. MCP Initialize + Ping
        r_init = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        assert r_init and r_init["result"]["capabilities"]["resources"] is not None, r_init
        r_ping = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert r_ping and r_ping["result"] == {}, r_ping

        # 2. Tools & UI resource metadata
        r_tools = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tools = {t["name"]: t for t in r_tools["result"]["tools"]}
        assert tools["open_u3d_dashboard"]["_meta"]["ui"]["resourceUri"] == APP_URI
        assert tools["app_poll_state"]["_meta"]["ui"]["visibility"] == ["app"]

        # 3. Resource read (only when dashboard_app.html exists on disk)
        if srv.html_path.is_file():
            r_res = srv.handle_request({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": APP_URI}})
            c0 = r_res["result"]["contents"][0]
            assert c0["mimeType"] == "text/html;profile=mcp-app" and "ui/initialize" in c0["text"]

        # 4. Call open_u3d_dashboard with empty {} (entrypoint launch contract)
        r_open = srv.handle_request({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_u3d_dashboard", "arguments": {}}})
        sc = r_open["result"]["structuredContent"]
        assert sc["pipeline"]["pipelineId"] == "mcp-selftest" and len(sc["pipeline"]["steps"]) == 3
        assert sc["runs"]["s2"][0]["qaVerdict"] == "FAIL"

        # 5. Image & text reading + path traversal block
        r_img = srv.handle_request({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "app_read_evidence_image", "arguments": {"project_path": str(proj), "rel_path": "artifacts/dispatch/runs/s2/attempt-01/qa-sandbox/evidence/check.png"}}})
        assert r_img["result"]["structuredContent"]["dataUri"].startswith("data:image/png;base64,")
        r_esc = srv.handle_request({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "app_read_text_file", "arguments": {"project_path": str(proj), "rel_path": "../../etc/passwd"}}})
        assert "error" in r_esc, "Path traversal was not blocked!"

        # 6. Requeue step + unblock dependents
        r_req = srv.handle_request({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "app_requeue_step", "arguments": {"project_path": str(proj), "step_id": "s2"}}})
        assert r_req["result"]["structuredContent"]["unblockedDependents"] == ["s3"]
        reloaded = _load_json_safe(pipe_p)
        assert reloaded["status"] == "queued" and reloaded["steps"][1]["status"] == "queued" and reloaded["steps"][2]["status"] == "queued"

    print("PASS u3d_workflow_mcp self-test (6/6 JSON-RPC & security checks)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity 6 Agent Workflow Pure-Python MCP App Server")
    parser.add_argument("--plugin-root", type=Path, default=KIT_ROOT)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--html", type=Path, default=None)
    parser.add_argument("--project", type=Path, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    srv = U3dWorkflowMcpServer(args.plugin_root, html_path=args.html, default_project=args.project)
    srv.serve_stdio()


if __name__ == "__main__":
    main()
