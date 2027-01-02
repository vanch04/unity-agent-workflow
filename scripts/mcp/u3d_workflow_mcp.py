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
      * `app_start_runner`         : Launch unified Python `runner.py` (status/cli/watch/batch) or `intake_map_folder.py` (intake) detached with live log capture.
      * `app_stop_runner`          : Safely stop the Dashboard-launched live runner process tree by recorded PID.
"""
import argparse
import base64
import ctypes
import io
import json
import mimetypes
import os
import re
import signal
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
SERVER_VERSION = "6.0.0"
DEFAULT_MCP_PROTOCOL = "2025-06-18"
MAX_IMAGE_BYTES = 25 * 1024 * 1024  # 25 MiB hard raw file cap (large sheets auto-downscale for fast inline preview)
INLINE_DOWNSCALE_THRESHOLD = 450 * 1024
MAX_TEXT_CHARS = 64000
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_TEXT_EXTS = {".md", ".json", ".log", ".txt", ".html"}
ALLOWED_EDIT_EXTS = {".md", ".json", ".txt"}
MAX_EDIT_BYTES = 256 * 1024  # 256 KiB cap for inline Dashboard text/JSON edits
ALLOWED_RUNNER_MODES = ("status", "intake", "cli", "watch", "batch")
EDITABLE_STEP_FIELDS = {
    "role", "effort", "builderEffort", "resourceLock", "pool", "dependsOn",
    "taskFile", "taskPrompt", "mode", "model", "reusable", "pauseAfter", "qa",
    "status", "qaFailCount", "assetId", "assetSourceDir", "tags",
}
CLEARABLE_STEP_FIELDS = {"model", "effort", "mode", "pool", "taskPrompt", "assetId"}
ALLOWED_EFFORTS = {"none", "low", "medium", "high", "xhigh", "max"}
ALLOWED_STEP_MODES = {"accept-edits", "auto", "plan"}
DEFAULT_MODELS_CATALOG = [
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon", "desc": "Mặc định chuẩn kit (khuyên dùng)"},
    {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen", "desc": "Nhanh & tiết kiệm quota"},
    {"id": "gemini-helium", "label": "Gemini Helium", "desc": "Nhẹ, tác vụ phụ trợ"},
    {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon", "desc": "Dự phòng nâng cao"},
    {"id": "gemini-pro-orchestrator-neon", "label": "Orchestrator (Neon)", "desc": "Điều phối tối ưu Neon"},
    {"id": "claude-opus-5-5", "label": "Claude Opus 5.5", "desc": "Reasoning sâu (hỗ trợ effort)"},
    {"id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "desc": "Cân bằng tốc độ/chất lượng"},
]

# Quota cache (avoids spawning `agy usage --json` more than once per 60s)
_QUOTA_CACHE: Dict[str, Any] = {"ts": 0.0, "wall": 0.0, "updatedAt": "", "groups": None}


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
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(payload, encoding="utf-8")
    last_err: Optional[Exception] = None
    for attempt in range(12):
        try:
            tmp.replace(path)
            return
        except (PermissionError, OSError) as exc:
            last_err = exc
            time.sleep(0.05 * (attempt + 1))
    try:
        path.write_text(payload, encoding="utf-8")
    except Exception:
        if last_err is not None:
            raise last_err
        raise
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _pid_alive(pid: Optional[int]) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            k32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                code = ctypes.c_ulong(0)
                if k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return code.value == STILL_ACTIVE
                return False
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _terminate_pid_tree(pid: int) -> bool:
    if not _pid_alive(pid):
        return False
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True
        except Exception:
            return False
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def _read_tail(path: Path, max_lines: int = 80, max_bytes: int = 24000) -> Tuple[str, int, int]:
    """Read the last `max_lines` lines of a log file without loading multi-MB logs."""
    if not path.is_file():
        return "", 0, 0
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if size > max_bytes and len(lines) > 1:
            lines = lines[1:]  # drop partial first line
        tail = lines[-max_lines:]
        return "\n".join(tail), len(tail), size
    except OSError:
        return "", 0, 0


def _live_runner_paths(project_root: Path) -> Tuple[Path, Path]:
    d = project_root / "artifacts/dispatch"
    return d / "live-runner.pid.json", d / "live-runner.log"


def get_live_runner_status(
    project_root: Path,
    steps: Optional[List[Dict[str, Any]]] = None,
    pipeline_id: Optional[str] = None,
) -> Dict[str, Any]:
    pid_file, log_file = _live_runner_paths(project_root)
    meta = _load_json_safe(pid_file) if pid_file.is_file() else None
    pid = meta.get("pid") if isinstance(meta, dict) else None
    alive = _pid_alive(pid)
    started_epoch = meta.get("startedEpoch") if isinstance(meta, dict) else None
    elapsed = None
    if isinstance(started_epoch, (int, float)):
        if alive:
            elapsed = max(0.0, round(time.time() - float(started_epoch), 1))
        elif isinstance(meta, dict) and isinstance(meta.get("stoppedEpoch"), (int, float)):
            elapsed = max(0.0, round(float(meta["stoppedEpoch"]) - float(started_epoch), 1))
        elif log_file.is_file():
            elapsed = max(0.0, round(log_file.stat().st_mtime - float(started_epoch), 1))

    log_tail, line_count, size_bytes = _read_tail(log_file, max_lines=90)

    # Also detect active step stderr log (works even when CLI runner was started outside Dashboard)
    active_step_log = None
    active_step_id = None
    safe_pipe = re.sub(r"[^A-Za-z0-9_-]", "_", str(pipeline_id or "")) if pipeline_id else ""
    for s in steps or []:
        if s.get("status") == "running":
            active_step_id = s.get("stepId")
            safe_sid = re.sub(r"[^A-Za-z0-9_-]", "_", str(active_step_id or "step"))
            cand_dirs: List[Path] = []
            last_att = str(s.get("lastAttemptDir") or "").strip()
            if last_att:
                cand_dirs.append(project_root / last_att)
            if safe_pipe:
                s_scoped = project_root / "artifacts/dispatch/runs" / safe_pipe / safe_sid
                if s_scoped.is_dir():
                    atts = sorted(p for p in s_scoped.iterdir() if p.is_dir() and p.name.startswith("attempt-"))
                    if atts:
                        cand_dirs.append(atts[-1])
            s_flat = project_root / "artifacts/dispatch/runs" / safe_sid
            if s_flat.is_dir():
                atts = sorted(p for p in s_flat.iterdir() if p.is_dir() and p.name.startswith("attempt-"))
                if atts:
                    cand_dirs.append(atts[-1])
            for latest in cand_dirs:
                if not latest.is_dir():
                    continue
                for lname in ("qa.stderr.log", "builder.stderr.log"):
                    cand = latest / lname
                    if cand.is_file() and cand.stat().st_size > 0:
                        stail, slines, ssize = _read_tail(cand, max_lines=60)
                        active_step_log = {
                            "stepId": active_step_id,
                            "relPath": cand.relative_to(project_root).as_posix(),
                            "absUri": cand.resolve().as_uri(),
                            "lines": slines,
                            "sizeBytes": ssize,
                            "tail": stail,
                        }
                        break
                if active_step_log is not None:
                    break
            break

    return {
        "alive": alive,
        "pid": pid if isinstance(pid, int) else None,
        "mode": (meta or {}).get("mode") if isinstance(meta, dict) else None,
        "pipelinePath": (meta or {}).get("pipelinePath") if isinstance(meta, dict) else None,
        "startedAt": (meta or {}).get("startedAt") if isinstance(meta, dict) else None,
        "stoppedAt": (meta or {}).get("stoppedAt") if isinstance(meta, dict) else None,
        "elapsedSec": elapsed,
        "logRelPath": log_file.relative_to(project_root).as_posix() if log_file.is_file() else "artifacts/dispatch/live-runner.log",
        "logAbsUri": log_file.resolve().as_uri() if log_file.is_file() else None,
        "logLines": line_count,
        "logSizeBytes": size_bytes,
        "logTail": log_tail,
        "activeStepId": active_step_id,
        "activeStepLog": active_step_log,
    }


def start_live_runner(
    plugin_root: Path,
    project_root: Path,
    mode: str,
    pipeline_rel: Optional[str] = None,
    allow_all_tools: bool = False,
) -> Dict[str, Any]:
    mode = str(mode or "").strip().lower()
    if mode not in ALLOWED_RUNNER_MODES:
        raise ValueError(f"Unsupported runner mode '{mode}'. Allowed: {', '.join(ALLOWED_RUNNER_MODES)}")

    project_root = project_root.resolve()
    plugin_root = plugin_root.resolve()
    runner_py = (plugin_root / "scripts/orchestrator/runner.py").resolve()
    intake_py = (plugin_root / "scripts/python/intake_map_folder.py").resolve()
    if mode == "intake":
        if not intake_py.is_file():
            raise FileNotFoundError(f"intake_map_folder.py not found at {intake_py}")
    elif not runner_py.is_file():
        raise FileNotFoundError(f"runner.py not found at {runner_py}")

    cur = get_live_runner_status(project_root)
    if cur["alive"]:
        raise RuntimeError(f"A live runner is already running (PID {cur['pid']}, mode={cur['mode']}). Stop it first.")

    resolved_pipe_rel = None
    resolved_pipe_abs = None
    if pipeline_rel:
        pipe_abs = (project_root / pipeline_rel).resolve()
        if not _is_within(pipe_abs, project_root) or not pipe_abs.is_file():
            raise FileNotFoundError(f"Pipeline file not found within project: {pipeline_rel}")
        # Auto-resume paused_checkpoint -> queued when launching CLI/Watch so 1-click Resume works at 0 tokens
        if mode in ("cli", "watch"):
            pdoc = _load_json_safe(pipe_abs)
            if isinstance(pdoc, dict) and pdoc.get("status") == "paused_checkpoint":
                pdoc["status"] = "queued"
                pdoc.pop("pausedAtStep", None)
                _save_json_atomic(pipe_abs, pdoc)
        resolved_pipe_abs = pipe_abs
        resolved_pipe_rel = pipe_abs.relative_to(project_root).as_posix()
    elif mode in ("cli", "watch", "status"):
        fallback_p = (project_root / "artifacts/dispatch/pipeline.json").resolve()
        if fallback_p.is_file():
            resolved_pipe_abs = fallback_p
            resolved_pipe_rel = fallback_p.relative_to(project_root).as_posix()

    if mode == "intake":
        cmd = [sys.executable, "-B", str(intake_py), "--project-path", str(project_root)]
    else:
        py_mode = "cli" if mode == "watch" else mode
        cmd = [sys.executable, "-B", str(runner_py), "--project-path", str(project_root), "--mode", py_mode]
        if resolved_pipe_abs is not None:
            cmd.extend(["--pipeline", str(resolved_pipe_abs)])
        if allow_all_tools and mode in ("cli", "watch", "batch"):
            cmd.append("--allow-all-tools")

    pid_file, log_file = _live_runner_paths(project_root)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    started_at = _utc_now()
    started_epoch = time.time()

    with log_file.open("wb") as fh:
        banner = (
            f"[{started_at}] === U3D Live Runner START (mode={mode}, project={project_root.name}) ===\n"
            f"[{started_at}] CMD: {' '.join(cmd)}\n\n"
        ).encode("utf-8")
        fh.write(banner)
        fh.flush()

        child_env = os.environ.copy()
        child_env["U3D_DASHBOARD_MANAGED"] = "1"
        popen_kwargs: Dict[str, Any] = {
            "cwd": str(project_root),
            "env": child_env,
            "stdin": subprocess.DEVNULL,
            "stdout": fh,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd, **popen_kwargs)

    meta = {
        "pid": proc.pid,
        "mode": mode,
        "pipelinePath": resolved_pipe_rel,
        "allowAllTools": bool(allow_all_tools),
        "startedAt": started_at,
        "startedEpoch": started_epoch,
        "stoppedAt": None,
        "stoppedEpoch": None,
        "command": " ".join(cmd),
        "logPath": log_file.relative_to(project_root).as_posix(),
    }
    _save_json_atomic(pid_file, meta)
    return {
        "ok": True,
        "pid": proc.pid,
        "mode": mode,
        "startedAt": started_at,
        "logRelPath": meta["logPath"],
    }


def stop_live_runner(project_root: Path) -> Dict[str, Any]:
    project_root = project_root.resolve()
    pid_file, log_file = _live_runner_paths(project_root)
    meta = _load_json_safe(pid_file) if pid_file.is_file() else None
    if not isinstance(meta, dict) or not isinstance(meta.get("pid"), int):
        return {"ok": True, "stoppedPid": None, "wasAlive": False}

    pid = int(meta["pid"])
    was_alive = _terminate_pid_tree(pid)
    stopped_at = _utc_now()
    meta["stoppedAt"] = stopped_at
    meta["stoppedEpoch"] = time.time()
    _save_json_atomic(pid_file, meta)

    # Clean up any steps left stuck in 'running' so the DAG never shows ghost running nodes after Stop
    recovered_steps: List[str] = []
    pipe_cands: List[Path] = []
    if meta.get("pipelinePath"):
        pipe_cands.append((project_root / str(meta["pipelinePath"])).resolve())
    pipe_cands.append((project_root / "artifacts/dispatch/pipeline.json").resolve())
    pdir = project_root / "artifacts/dispatch/pipelines"
    if meta.get("mode") == "batch" and pdir.is_dir():
        pipe_cands.extend(sorted(pdir.glob("*.json")))
    seen_p = set()
    for pabs in pipe_cands:
        key = str(pabs).lower()
        if key in seen_p or not _is_within(pabs, project_root) or not pabs.is_file():
            continue
        seen_p.add(key)
        pdoc = _load_json_safe(pabs)
        if not isinstance(pdoc, dict):
            continue
        changed = False
        for s in pdoc.get("steps") or []:
            if isinstance(s, dict) and s.get("status") == "running":
                s["status"] = "queued"
                recovered_steps.append(str(s.get("stepId")))
                changed = True
        if pdoc.get("status") == "running":
            pdoc["status"] = "queued"
            changed = True
        if changed:
            _save_json_atomic(pabs, pdoc)

    # Also reset any in-flight map in batch-queue.json if stopped mid-batch
    qpath = (project_root / "artifacts/dispatch/batch-queue.json").resolve()
    if qpath.is_file():
        qdoc = _load_json_safe(qpath)
        if isinstance(qdoc, dict):
            qchanged = False
            for m in qdoc.get("maps") or []:
                if isinstance(m, dict) and m.get("status") in ("running", "planning"):
                    m["status"] = "queued"
                    qchanged = True
            if qdoc.get("status") == "running":
                qdoc["status"] = "queued"
                qchanged = True
            if qchanged:
                _save_json_atomic(qpath, qdoc)

    if log_file.parent.is_dir():
        try:
            with log_file.open("ab") as fh:
                rec_note = f", recovered_running={recovered_steps}" if recovered_steps else ""
                fh.write(f"\n[{stopped_at}] === U3D Live Runner STOPPED by Dashboard (PID {pid}, wasAlive={was_alive}{rec_note}) ===\n".encode("utf-8"))
        except OSError:
            pass
    return {"ok": True, "stoppedPid": pid, "wasAlive": was_alive, "stoppedAt": stopped_at, "recoveredSteps": recovered_steps}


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
    now = time.monotonic()
    wall_now = time.time()

    # Locate newest on-disk quota file in project (0ms read)
    proj_file_doc = None
    proj_file_rel = ""
    proj_file_mtime = 0.0
    for rel in ("artifacts/dispatch/quota/quota-after.json", "artifacts/dispatch/quota.json"):
        p = project_root / rel
        if p.is_file():
            doc = _load_json_safe(p)
            parsed = _parse_quota_groups(doc)
            if parsed:
                mtime_ep = p.stat().st_mtime
                if mtime_ep >= proj_file_mtime:
                    proj_file_doc = parsed
                    proj_file_rel = rel
                    proj_file_mtime = mtime_ep

    # 1. On normal 3s polls (not live_refresh): prefer whichever is NEWER between live cache & project file!
    #    This prevents stale quota-after.json from overwriting a fresh Live Quota click 3 seconds later.
    if not live_refresh:
        cache_groups = _QUOTA_CACHE.get("groups")
        cache_wall = float(_QUOTA_CACHE.get("wall") or 0.0)
        if cache_groups is not None and (cache_wall >= proj_file_mtime or proj_file_doc is None):
            if (now - float(_QUOTA_CACHE.get("ts") or 0.0)) < 300.0 or proj_file_doc is None:
                return {
                    "source": "agy-live-cache",
                    "updatedAt": str(_QUOTA_CACHE.get("updatedAt") or _utc_now()),
                    "buckets": cache_groups,
                }
        if proj_file_doc is not None:
            mtime_iso = datetime.fromtimestamp(proj_file_mtime, tz=timezone.utc).isoformat(timespec="seconds")
            return {"source": proj_file_rel, "updatedAt": mtime_iso, "buckets": proj_file_doc}

    # 2. Live refresh via `agy usage --json` (UTF-8 safe, hidden window on Windows, 16s timeout)
    agy = _resolve_agy_bin()
    live_err = ""
    if agy:
        try:
            run_kw: Dict[str, Any] = {
                "capture_output": True,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "timeout": 16,
            }
            if os.name == "nt":
                run_kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.run([agy, "usage", "--json"], **run_kw)
            raw_out = (proc.stdout or "").strip()
            if proc.returncode == 0 and raw_out:
                # Some CLI builds print status lines before JSON; extract first JSON object cleanly
                jstart = raw_out.find("{")
                if jstart >= 0:
                    raw_doc = json.loads(raw_out[jstart:])
                    parsed = _parse_quota_groups(raw_doc)
                    if parsed:
                        ts_iso = _utc_now()
                        _QUOTA_CACHE["ts"] = now
                        _QUOTA_CACHE["wall"] = wall_now
                        _QUOTA_CACHE["updatedAt"] = ts_iso
                        _QUOTA_CACHE["groups"] = parsed
                        # Also persist fresh snapshot to project's quota-after.json so disk & UI stay 100% synced
                        try:
                            q_out = project_root / "artifacts/dispatch/quota/quota-after.json"
                            if (project_root / "artifacts/dispatch").is_dir():
                                _save_json_atomic(q_out, raw_doc)
                        except OSError:
                            pass
                        return {"source": "agy-live", "updatedAt": ts_iso, "buckets": parsed}
                live_err = "agy usage --json returned unrecognized JSON payload."
            else:
                stderr_snip = (proc.stderr or "").strip().splitlines()
                live_err = f"agy usage exit={proc.returncode}" + (f": {stderr_snip[-1][:140]}" if stderr_snip else "")
        except subprocess.TimeoutExpired:
            live_err = "agy usage --json timeout (>16s) — hệ thống đang bận."
        except Exception as exc:
            live_err = str(exc)[:160]
    else:
        live_err = "Không tìm thấy lệnh 'agy' trên PATH hoặc %LOCALAPPDATA%\\agy\\bin\\agy.exe."

    # 3. Graceful fallback on live error: keep last good cache or project file, and attach `error` note
    if _QUOTA_CACHE.get("groups") is not None:
        return {
            "source": "agy-live-cache",
            "updatedAt": str(_QUOTA_CACHE.get("updatedAt") or _utc_now()),
            "buckets": _QUOTA_CACHE["groups"],
            "error": live_err,
        }
    if proj_file_doc is not None:
        mtime_iso = datetime.fromtimestamp(proj_file_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        return {"source": proj_file_rel, "updatedAt": mtime_iso, "buckets": proj_file_doc, "error": live_err}

    for rel in ("artifacts/dispatch/quota/quota-after.json", "artifacts/dispatch/quota.json"):
        doc = _load_json_safe(KIT_ROOT / rel)
        parsed = _parse_quota_groups(doc)
        if parsed:
            return {"source": f"kit/{rel}", "updatedAt": _utc_now(), "buckets": parsed, "error": live_err}

    return {"source": "unavailable", "updatedAt": _utc_now(), "buckets": [], "error": live_err}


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


def _read_step_attempts(project_root: Path, sdir: Path) -> List[Dict[str, Any]]:
    """Read all `attempt-XX` subdirectories inside one step runs folder (newest first)."""
    if not sdir.is_dir():
        return []
    attempts: List[Dict[str, Any]] = []
    for adir in sorted(p for p in sdir.iterdir() if p.is_dir() and re.fullmatch(r"attempt-\d+", p.name)):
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
                    st = f.stat()
                    ev_files.append({
                        "name": f.name,
                        "relPath": rel,
                        "isImage": f.suffix.lower() in ALLOWED_IMAGE_EXTS,
                        "sizeBytes": st.st_size,
                        "mtimeMs": int(st.st_mtime * 1000),
                        "tag": "EVIDENCE",
                    })

        sb_ref_dir = adir / "qa-sandbox/ref"
        ref_files: List[Dict[str, Any]] = []
        if sb_ref_dir.is_dir():
            for f in sorted(sb_ref_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in ALLOWED_IMAGE_EXTS:
                    rel = f.relative_to(project_root).as_posix()
                    low = f.name.lower()
                    tag = "TURNAROUND" if any(k in low for k in ("turnaround", "cutout", "atlas", "pbr", "plate", "clean")) else "REF"
                    st = f.stat()
                    ref_files.append({
                        "name": f.name,
                        "relPath": rel,
                        "isImage": True,
                        "sizeBytes": st.st_size,
                        "mtimeMs": int(st.st_mtime * 1000),
                        "tag": tag,
                    })

        usage = br.get("usage") if isinstance(br.get("usage"), dict) else {}
        b_stderr = adir / "builder.stderr.log"
        q_stderr = adir / "qa.stderr.log"
        attempts.append({
            "attempt": adir.name,
            "relDir": adir.relative_to(project_root).as_posix(),
            "runner": br.get("runner") or ("runner-v6" if br.get("conversation_id") else "unknown"),
            "builderStatus": bso.get("status") or br.get("status") or "-",
            "builderSummary": str(bso.get("summary") or "")[:320],
            "durationSec": br.get("duration_seconds"),
            "tokens": usage.get("total_tokens"),
            "qaModel": qr.get("qaModel") or ("precheck(0-token)" if (qso.get("metrics") or {}).get("precheckEngine") else ""),
            "qaVerdict": qso.get("verdict") or "-",
            "qaSummary": str(qso.get("summary") or "")[:400],
            "defects": qso.get("defects") if isinstance(qso.get("defects"), list) else [],
            "metrics": qso.get("metrics") if isinstance(qso.get("metrics"), dict) else {},
            "evidence": ev_files,
            "refImages": ref_files,
            "builderStderrPath": b_stderr.relative_to(project_root).as_posix() if b_stderr.is_file() and b_stderr.stat().st_size > 0 else None,
            "qaStderrPath": q_stderr.relative_to(project_root).as_posix() if q_stderr.is_file() and q_stderr.stat().st_size > 0 else None,
        })
    return list(reversed(attempts))


def _collect_runs(
    project_root: Path,
    pipeline_id: Optional[str] = None,
    steps: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Collect attempt history strictly isolated per `pipeline_id` (`runs/<pipelineId>/<stepId>/attempt-XX`),
    with safe backward-compatible fallback to legacy flat `runs/<stepId>/attempt-XX` ONLY when a step's
    persisted `lastAttemptDir`/`resultFile`/`qaReportFile` points there (so two maps sharing step IDs
    never cross-contaminate each other's run history).
    """
    runs_root = project_root / "artifacts/dispatch/runs"
    if not runs_root.is_dir():
        return {}
    out: Dict[str, List[Dict[str, Any]]] = {}
    safe_pipe = re.sub(r"[^A-Za-z0-9_-]", "_", str(pipeline_id or "")) if pipeline_id else ""

    if isinstance(steps, list) and steps:
        scoped_root = (runs_root / safe_pipe) if safe_pipe else None
        for s in steps:
            if not isinstance(s, dict):
                continue
            sid = str(s.get("stepId") or "").strip()
            if not sid:
                continue
            safe_sid = re.sub(r"[^A-Za-z0-9_-]", "_", sid)
            step_dir: Optional[Path] = None

            # 1. Preferred isolated per-pipeline runs dir: runs/<pipelineId>/<stepId>/
            if scoped_root is not None and (scoped_root / safe_sid).is_dir():
                step_dir = scoped_root / safe_sid
            else:
                # 2. Explicit pointer from pipeline step metadata (supports legacy flat runs for older maps like ngu-doc-v2)
                hint = str(s.get("lastAttemptDir") or s.get("resultFile") or s.get("qaReportFile") or "").strip().replace("\\", "/")
                if hint:
                    hp = (project_root / hint).resolve()
                    if _is_within(hp, runs_root.resolve()):
                        cand_parent = hp.parent if hp.is_file() or re.fullmatch(r"attempt-\d+", hp.name) else hp
                        if re.fullmatch(r"attempt-\d+", cand_parent.name):
                            cand_parent = cand_parent.parent
                        if cand_parent.is_dir():
                            step_dir = cand_parent
                elif (not safe_pipe or str(s.get("status") or "") not in ("", "queued", "pending", "blocked_by_dep")) and (runs_root / safe_sid).is_dir():
                    step_dir = runs_root / safe_sid

            if step_dir is not None:
                atts = _read_step_attempts(project_root, step_dir)
                if atts:
                    out[sid] = atts
        return out

    # Fallback when no pipeline steps list is given: collect scoped dir if present, else flat step dirs
    if safe_pipe and (runs_root / safe_pipe).is_dir():
        for sdir in sorted(p for p in (runs_root / safe_pipe).iterdir() if p.is_dir()):
            atts = _read_step_attempts(project_root, sdir)
            if atts:
                out[sdir.name] = atts
        return out

    for sdir in sorted(p for p in runs_root.iterdir() if p.is_dir()):
        atts = _read_step_attempts(project_root, sdir)
        if atts:
            out[sdir.name] = atts
    return out


def _collect_step_turnaround_images(
    project_root: Path,
    step: Dict[str, Any],
    runs_map: Dict[str, List[Dict[str, Any]]],
    limit: int = 16,
) -> List[Dict[str, Any]]:
    """Resolve related turnaround sheets, cutout/PBR plates, and ref images for a pipeline step."""
    found: List[Dict[str, Any]] = []
    seen_rel = set()
    seen_name = set()

    def _add_path(p: Path, forced_tag: Optional[str] = None) -> None:
        if len(found) >= limit:
            return
        try:
            rp = p.resolve()
        except OSError:
            return
        if not rp.is_file() or rp.suffix.lower() not in ALLOWED_IMAGE_EXTS or not _is_within(rp, project_root):
            return
        rel = rp.relative_to(project_root).as_posix()
        key_rel = rel.lower()
        key_name = rp.name.lower()
        if key_rel in seen_rel or key_name in seen_name:
            return
        seen_rel.add(key_rel)
        seen_name.add(key_name)
        low = rel.lower()
        tag = forced_tag or ("TURNAROUND" if any(k in low for k in ("turnaround", "raw-plate", "cutout", "atlas", "pbr", "clean")) else "REF")
        st = rp.stat()
        found.append({
            "name": rp.name,
            "relPath": rel,
            "isImage": True,
            "sizeBytes": st.st_size,
            "mtimeMs": int(st.st_mtime * 1000),
            "tag": tag,
        })

    qa_obj = step.get("qa") or {}
    ref_globs = qa_obj.get("refFiles") or qa_obj.get("refPaths") or []
    # Prioritize turnaround/raw-plate globs first so turnarounds show at the front of the gallery
    ordered_globs = sorted(
        [str(g).strip() for g in ref_globs if str(g).strip()],
        key=lambda g: (0 if any(k in g.lower() for k in ("turnaround", "raw-plate")) else 1, g),
    )
    for pat in ordered_globs:
        norm = pat.replace("\\", "/")
        if norm.startswith("/") or ".." in norm.split("/"):
            continue
        try:
            if any(ch in norm for ch in "*?["):
                for match in sorted(project_root.glob(norm)):
                    _add_path(match)
            else:
                _add_path(project_root / norm)
        except OSError:
            pass

    # Also infer turnaround folder from `qa.evidenceFiles` (`artifacts/qa-runs/<map>/<assetId>/...`
    # -> `artifacts/references/<map>/turnarounds/<assetId>/*`) so steps whose refFiles omit turnaround globs still show them.
    ev_globs = qa_obj.get("evidenceFiles") or qa_obj.get("evidencePaths") or []
    for evp in ev_globs:
        norm = str(evp or "").replace("\\", "/")
        parts = [p for p in norm.split("/") if p]
        if len(parts) >= 4 and parts[0].lower() == "artifacts" and parts[1].lower() == "qa-runs":
            ta_dir = project_root / "artifacts" / "references" / parts[2] / "turnarounds" / parts[3]
            if ta_dir.is_dir():
                try:
                    for f in sorted(ta_dir.iterdir()):
                        if f.is_file() and f.suffix.lower() in ALLOWED_IMAGE_EXTS:
                            _add_path(f, forced_tag="TURNAROUND")
                except OSError:
                    pass

    # Also pull any generated turnaround images from sibling `<stepId>__turnaround` runs
    sid = str(step.get("stepId") or "")
    ta_runs = runs_map.get(f"{sid}__turnaround") or []
    if ta_runs:
        for ev in ta_runs[0].get("evidence") or []:
            if ev.get("isImage") and ev.get("relPath"):
                _add_path(project_root / str(ev["relPath"]), forced_tag="TURNAROUND")

    # Sort TURNAROUND ahead of generic REF while preserving name order
    found.sort(key=lambda x: (0 if x.get("tag") == "TURNAROUND" else 1, x["name"].lower()))
    return found


def _load_roles_cfg() -> Dict[str, Any]:
    rcfg = _load_json_safe(KIT_ROOT / "scripts/orchestrator/config/roles.json")
    return rcfg if isinstance(rcfg, dict) else {}


def _resolve_roles_map() -> Dict[str, Any]:
    rcfg = _load_roles_cfg()
    return (rcfg.get("roles") or {}) if isinstance(rcfg.get("roles"), dict) else {}


def _build_editor_meta(roles_cfg: Dict[str, Any], pipe_doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    roles_raw = roles_cfg.get("roles") if isinstance(roles_cfg.get("roles"), dict) else {}
    critics_raw = roles_cfg.get("qaCritics") if isinstance(roles_cfg.get("qaCritics"), dict) else {}
    roles_meta: Dict[str, Any] = {}
    seen_models = {m["id"] for m in DEFAULT_MODELS_CATALOG}
    models_out = list(DEFAULT_MODELS_CATALOG)

    def _add_model(mid: Any) -> None:
        ms = str(mid or "").strip()
        if ms and ms not in seen_models:
            seen_models.add(ms)
            models_out.append({"id": ms, "label": ms, "desc": "Custom / pinned model"})

    for rname, rinfo in roles_raw.items():
        if not isinstance(rinfo, dict):
            continue
        _add_model(rinfo.get("model"))
        roles_meta[rname] = {
            "defaultModel": str(rinfo.get("model") or "gemini-4-neon"),
            "defaultEffort": str(rinfo.get("effort") or "high"),
            "retryEffort": str(rinfo.get("retryEffort") or roles_cfg.get("retryEffort") or "medium"),
            "defaultLock": str(rinfo.get("resourceLock") or "unity"),
            "pool": str(rinfo.get("pool") or ""),
            "pairedQa": str(rinfo.get("pairedQa") or "qa-level"),
        }

    critics_meta: Dict[str, Any] = {}
    for qname, qinfo in critics_raw.items():
        if not isinstance(qinfo, dict):
            continue
        _add_model(qinfo.get("model"))
        critics_meta[qname] = {
            "defaultModel": str(qinfo.get("model") or "gemini-4-neon"),
            "defaultEffort": str(qinfo.get("effort") or "medium"),
            "stage": str(qinfo.get("stage") or ""),
        }

    if isinstance(pipe_doc, dict):
        _add_model(pipe_doc.get("model"))
        _add_model(pipe_doc.get("qaModel"))
        for st in pipe_doc.get("steps") or []:
            if isinstance(st, dict):
                _add_model(st.get("model"))
                _add_model(st.get("builderModel"))
                qa = st.get("qa")
                if isinstance(qa, dict):
                    _add_model(qa.get("model"))

    return {
        "models": models_out,
        "efforts": ["xhigh", "high", "medium", "low", "max", "none"],
        "modes": ["accept-edits", "auto", "plan"],
        "locks": ["none", "unity"],
        "roles": roles_meta,
        "qaCritics": critics_meta,
    }


# =========================================================================
# Two-Layer Art Direction Catalog, Preview, Persistence & Scaffolding
# =========================================================================
def _clean_md_inline(text: str) -> str:
    s = re.sub(r"`([^`]+)`", r"\1", text or "")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _slugify_map_id(raw: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-")
    return s


def _parse_style_preset_md(path: Path, kind: str, kit_root: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = raw.splitlines()
    slug = path.stem
    canonical_id = slug.replace("-", "_")
    title = slug.replace("-", " ").title()
    summary = ""
    knobs: Dict[str, str] = {}

    for line in lines[:24]:
        st = line.strip()
        if st.startswith("# ") and title == slug.replace("-", " ").title():
            h1 = st[2:].strip()
            m_id = re.search(r"\(`([a-z0-9_]+)`\)", h1)
            if m_id:
                canonical_id = m_id.group(1)
                h1 = re.sub(r"\s*\(`[a-z0-9_]+`\)\s*$", "", h1).strip()
            h1 = re.sub(r"^(?:Visual Style Preset|Architectural Style Compendium)\s*[—–-]\s*", "", h1).strip()
            if h1:
                title = _clean_md_inline(h1)
        elif st.startswith(">") and not summary:
            bq = st.lstrip(">").strip()
            m_arch = re.search(r"architecturalStyles\.([a-z0-9_]+)", bq)
            if m_arch and kind == "arch":
                canonical_id = m_arch.group(1)
            # Keep concise human-readable summary
            bq_clean = _clean_md_inline(bq)
            bq_clean = re.sub(r"^Tier[- ]3\s+(?:Art Style|Style Playbook)\s*\([^)]*\)\.?\s*", "", bq_clean, flags=re.I)
            summary = bq_clean[:220]
        elif "`pbrMode`" in st and kind == "art":
            for km in re.finditer(r"`([A-Za-z0-9_]+)`:\s*`([^`]+)`", st):
                knobs[km.group(1)] = km.group(2)

    if not summary:
        for line in lines:
            st = line.strip()
            if st and not st.startswith("#") and not st.startswith("---") and not st.startswith("|"):
                summary = _clean_md_inline(st.lstrip("- ").strip())[:220]
                break

    rel = path.resolve().relative_to(kit_root.resolve()).as_posix()
    return {
        "id": canonical_id,
        "slug": slug,
        "kind": kind,
        "title": title,
        "summary": summary,
        "knobs": knobs,
        "relPath": rel,
        "sizeBytes": path.stat().st_size,
    }


def _scan_kit_style_presets(plugin_root: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    plugin_root = plugin_root.resolve()
    art_styles: List[Dict[str, Any]] = []
    arch_styles: List[Dict[str, Any]] = []

    art_dir = plugin_root / "presets/art-styles"
    if art_dir.is_dir():
        for md in sorted(art_dir.glob("*.md")):
            art_styles.append(_parse_style_preset_md(md, "art", plugin_root))

    arch_dir = plugin_root / "presets/arch-styles"
    if arch_dir.is_dir():
        for md in sorted(arch_dir.glob("*.md")):
            arch_styles.append(_parse_style_preset_md(md, "arch", plugin_root))

    mix_presets: List[Dict[str, Any]] = []
    router = _load_json_safe(plugin_root / "skills/skill-router.json")
    if isinstance(router, dict) and isinstance(router.get("visualStylePresets"), dict):
        for pname, pcfg in router["visualStylePresets"].items():
            if not isinstance(pcfg, dict):
                continue
            prim = pcfg.get("primary") or []
            secs = pcfg.get("secondary") or []
            if len(prim) == 2:
                parts = [f"{prim[0]} ({int(round(float(prim[1]) * 100))}%)"]
                for sec in secs:
                    if isinstance(sec, list) and len(sec) == 2:
                        parts.append(f"{sec[0]} ({int(round(float(sec[1]) * 100))}%)")
                mix_presets.append({
                    "id": str(pname),
                    "label": str(pname).replace("_", " ").title(),
                    "primaryArtStyle": str(prim[0]),
                    "primaryWeight": float(prim[1]),
                    "secondary": secs,
                    "summary": " + ".join(parts),
                })

    return art_styles, arch_styles, mix_presets


def _extract_art_direction_doc_meta(path: Path, project_root: Path, scope: str, map_id: Optional[str] = None) -> Dict[str, Any]:
    rel = path.resolve().relative_to(project_root.resolve()).as_posix()
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    title = path.name
    art_style = ""
    arch_style = ""
    mix_preset = ""
    biome = ""
    pbr_mode = ""

    for line in raw.splitlines()[:60]:
        st = line.strip()
        if st.startswith("# ") and title == path.name:
            title = _clean_md_inline(st[2:].strip())
        elif re.search(r"Primary Visual Style", st, re.I) and not art_style:
            m = re.search(r"`([a-z0-9_-]+)`", st)
            if m:
                art_style = m.group(1).replace("-", "_")
        elif re.search(r"Preset(?:\s*/\s*(?:Custom\s+)?Mix)?\s*:", st, re.I) and not mix_preset:
            m = re.search(r"`([a-z0-9_-]+)`", st)
            if m and not m.group(1).startswith("e.g."):
                mix_preset = m.group(1)
            if not art_style:
                m2 = re.search(r"\b(semi_realistic_pbr|handpainted_stylized|anime_cel_toon|lowpoly_flat_minimal|ink_wash_painterly)\b", st)
                if m2:
                    art_style = m2.group(1)
        elif re.search(r"(?:Architectural(?:\s*/\s*Cultural)?|Arch)\s+Style\s*:", st, re.I) and not arch_style:
            m = re.search(r"`([a-z0-9_-]+)`", st)
            if m and "|" not in m.group(1):
                arch_style = m.group(1).replace("-", "_")
        elif re.search(r"Environment Biome\s*:", st, re.I) and not biome:
            m = re.search(r"`([a-z0-9_-]+)`", st)
            if m and "|" not in m.group(1):
                biome = m.group(1)
        elif re.search(r"\|\s*`pbrMode`\s*\|", st) and not pbr_mode:
            m = re.search(r"\|\s*`pbrMode`\s*\|\s*`([^`|]+)`", st)
            if m:
                pbr_mode = m.group(1).strip()

    mtime_iso = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
    return {
        "exists": True,
        "scope": scope,
        "mapId": map_id or "",
        "relPath": rel,
        "absUri": path.resolve().as_uri(),
        "title": title,
        "artStyle": art_style,
        "archStyle": arch_style,
        "mixPreset": mix_preset,
        "biome": biome,
        "pbrMode": pbr_mode,
        "sizeBytes": path.stat().st_size,
        "updatedAt": mtime_iso,
    }


def _infer_active_map_id(
    project_root: Path,
    pipe_doc: Optional[Dict[str, Any]],
    pipe_rel: Optional[str],
    scenes_doc: Optional[Dict[str, Any]],
    known_maps: List[str],
    explicit_map_id: Optional[str] = None,
) -> str:
    if explicit_map_id and explicit_map_id.strip():
        return _slugify_map_id(explicit_map_id)
    if isinstance(pipe_doc, dict):
        ad = pipe_doc.get("artDirection")
        if isinstance(ad, dict) and ad.get("mapId"):
            return _slugify_map_id(str(ad["mapId"]))
        if pipe_doc.get("mapId"):
            return _slugify_map_id(str(pipe_doc["mapId"]))
        pid = str(pipe_doc.get("pipelineId") or "").strip().lower()
        if pid:
            clean_pid = re.sub(r"^plan-", "", pid)
            clean_pid = re.sub(r"-v\d+$", "", clean_pid)
            for km in known_maps:
                if km == clean_pid or clean_pid.startswith(km):
                    return km
    if pipe_rel:
        stem = Path(pipe_rel).name.lower()
        stem = re.sub(r"\.pipeline\.json$|\.json$", "", stem)
        stem = re.sub(r"^plan-", "", stem)
        stem = re.sub(r"-v\d+$", "", stem)
        for km in known_maps:
            if km == stem or stem.startswith(km):
                return km
    if isinstance(scenes_doc, dict) and scenes_doc.get("activeSceneId"):
        return _slugify_map_id(str(scenes_doc["activeSceneId"]))
    return known_maps[0] if known_maps else ""


def _resolve_style_choice(raw_val: str, catalog: List[Dict[str, Any]], label: str) -> Dict[str, Any]:
    key = (raw_val or "").strip().lower()
    norm = key.replace("-", "_")
    for item in catalog:
        if item["id"].lower() == norm or item["slug"].lower() == key or item["slug"].lower().replace("-", "_") == norm:
            return item
    valid_ids = ", ".join(x["id"] for x in catalog)
    raise ValueError(f"Unknown {label} '{raw_val}'. Available: {valid_ids}")


def list_art_direction_options(
    plugin_root: Path,
    project_root: Path,
    pipeline_rel: Optional[str] = None,
    map_id: Optional[str] = None,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    plugin_root = plugin_root.resolve()
    art_styles, arch_styles, mix_presets = _scan_kit_style_presets(plugin_root)

    # Detect Layer 2 project-wide and per-map art-direction.md files
    proj_ad_path = project_root / "docs/art-direction.md"
    project_doc = (
        _extract_art_direction_doc_meta(proj_ad_path, project_root, scope="project")
        if proj_ad_path.is_file()
        else {"exists": False, "scope": "project", "mapId": "", "relPath": "docs/art-direction.md", "title": "Project Default (chưa tạo)"}
    )

    map_docs: List[Dict[str, Any]] = []
    known_set = set()
    scenes_dir = project_root / "docs/scenes"
    if scenes_dir.is_dir():
        for sd in sorted(p for p in scenes_dir.iterdir() if p.is_dir()):
            known_set.add(sd.name)
            adp = sd / "art-direction.md"
            if adp.is_file():
                map_docs.append(_extract_art_direction_doc_meta(adp, project_root, scope="map", map_id=sd.name))

    scenes_doc = _load_json_safe(project_root / "docs/SCENES_INDEX.json")
    if isinstance(scenes_doc, dict):
        if scenes_doc.get("activeSceneId"):
            known_set.add(str(scenes_doc["activeSceneId"]))
        for sc in scenes_doc.get("scenes") or []:
            if isinstance(sc, dict) and sc.get("sceneId"):
                known_set.add(str(sc["sceneId"]))

    for sub in ("inbox", "artifacts/intake"):
        d = project_root / sub
        if d.is_dir():
            for p in d.iterdir():
                if p.is_dir() and not p.name.startswith("."):
                    known_set.add(p.name)

    bqueue = _load_json_safe(project_root / "artifacts/dispatch/batch-queue.json")
    if isinstance(bqueue, dict):
        for m in bqueue.get("maps") or []:
            if isinstance(m, dict) and m.get("mapId"):
                known_set.add(str(m["mapId"]))

    known_maps = sorted(known_set)

    # Resolve active pipeline
    pipe_path = (project_root / pipeline_rel) if pipeline_rel else (project_root / "artifacts/dispatch/pipeline.json")
    if not pipe_path.is_file():
        pdir = project_root / "artifacts/dispatch/pipelines"
        if pdir.is_dir():
            cands = sorted(pdir.glob("*.pipeline.json"))
            if cands:
                pipe_path = cands[0]
    pipe_doc = _load_json_safe(pipe_path) if pipe_path.is_file() else None
    pipe_rel_out = pipe_path.relative_to(project_root).as_posix() if pipe_path.is_file() and _is_within(pipe_path, project_root) else None

    active_map = _infer_active_map_id(project_root, pipe_doc, pipe_rel_out, scenes_doc, known_maps, explicit_map_id=map_id)
    if active_map and active_map not in known_maps:
        known_maps = sorted(known_set | {active_map})

    # Resolve current selection (Priority: pipeline.json -> intake-bundle.json -> active map doc -> project doc -> kit defaults)
    intake_path = (project_root / "artifacts/intake" / active_map / "intake-bundle.json") if active_map else None
    intake_doc = _load_json_safe(intake_path) if (intake_path and intake_path.is_file()) else None

    cur_art = ""
    cur_arch = ""
    cur_mix = ""
    cur_scope = ""
    cur_path = ""
    persisted_in: List[str] = []

    if isinstance(pipe_doc, dict):
        pad = pipe_doc.get("artDirection") if isinstance(pipe_doc.get("artDirection"), dict) else {}
        cur_art = str(pad.get("artStyle") or pipe_doc.get("artStyle") or "").strip()
        cur_arch = str(pad.get("archStyle") or pipe_doc.get("archStyle") or "").strip()
        cur_mix = str(pad.get("mixPreset") or pipe_doc.get("artStyleMix") or "").strip()
        cur_scope = str(pad.get("scope") or pipe_doc.get("artDirectionScope") or "").strip()
        cur_path = str(pad.get("artDirectionPath") or pipe_doc.get("artDirectionPath") or "").strip()
        if cur_art or cur_arch or cur_path:
            persisted_in.append(pipe_rel_out or "pipeline.json")

    if isinstance(intake_doc, dict):
        iad = intake_doc.get("artDirection") if isinstance(intake_doc.get("artDirection"), dict) else {}
        if not cur_art:
            cur_art = str(iad.get("artStyle") or intake_doc.get("artStyle") or "").strip()
        if not cur_arch:
            cur_arch = str(iad.get("archStyle") or intake_doc.get("archStyle") or "").strip()
        if not cur_mix:
            cur_mix = str(iad.get("mixPreset") or "").strip()
        if not cur_scope:
            cur_scope = str(iad.get("scope") or intake_doc.get("artDirectionScope") or "").strip()
        if not cur_path:
            cur_path = str(iad.get("artDirectionPath") or intake_doc.get("artDirectionPath") or "").strip()
        if iad or intake_doc.get("artStyle") or intake_doc.get("artDirectionPath"):
            persisted_in.append(intake_path.relative_to(project_root).as_posix())

    active_map_doc = next((d for d in map_docs if d["mapId"] == active_map), None)
    if not cur_scope:
        if active_map_doc:
            cur_scope = "map"
            cur_path = cur_path or active_map_doc["relPath"]
        elif project_doc.get("exists"):
            cur_scope = "project"
            cur_path = cur_path or "docs/art-direction.md"
        else:
            cur_scope = "map" if active_map else "project"
            cur_path = cur_path or (f"docs/scenes/{active_map}/art-direction.md" if active_map else "docs/art-direction.md")

    source_meta = active_map_doc if (cur_scope == "map" and active_map_doc) else (project_doc if project_doc.get("exists") else None)
    if source_meta:
        cur_art = cur_art or str(source_meta.get("artStyle") or "")
        cur_arch = cur_arch or str(source_meta.get("archStyle") or "")
        cur_mix = cur_mix or str(source_meta.get("mixPreset") or "")

    if not cur_art and art_styles:
        cur_art = art_styles[0]["id"]
    if not cur_arch and arch_styles:
        cur_arch = arch_styles[0]["id"]

    # Normalize IDs against catalog
    for item in art_styles:
        if item["slug"] == cur_art or item["id"] == cur_art.replace("-", "_"):
            cur_art = item["id"]
            break
    for item in arch_styles:
        if item["slug"] == cur_arch or item["id"] == cur_arch.replace("-", "_"):
            cur_arch = item["id"]
            break

    target_exists = bool(cur_path and (project_root / cur_path).is_file())
    return {
        "artStyles": art_styles,
        "archStyles": arch_styles,
        "styleMixPresets": mix_presets,
        "projectDoc": project_doc,
        "mapDocs": map_docs,
        "knownMaps": known_maps,
        "activeMapId": active_map,
        "pipelinePath": pipe_rel_out,
        "hasIntakeBundle": bool(intake_path and intake_path.is_file()),
        "intakeBundlePath": intake_path.relative_to(project_root).as_posix() if (intake_path and intake_path.is_file()) else (f"artifacts/intake/{active_map}/intake-bundle.json" if active_map else None),
        "currentSelection": {
            "artStyle": cur_art,
            "archStyle": cur_arch,
            "mixPreset": cur_mix,
            "scope": cur_scope,
            "artDirectionPath": cur_path,
            "targetExists": target_exists,
            "persistedIn": persisted_in,
        },
    }


def read_art_direction_doc(plugin_root: Path, project_root: Path, source: str, rel_path: str) -> Dict[str, Any]:
    src = (source or "project").strip().lower()
    rel_clean = (rel_path or "").strip().replace("\\", "/")
    if src == "kit":
        plugin_root = plugin_root.resolve()
        target = (plugin_root / rel_clean).resolve()
        if not _is_within(target, plugin_root):
            raise ValueError("Kit preset path escapes plugin root.")
        rel_norm = target.relative_to(plugin_root).as_posix()
        allowed = (
            rel_norm.startswith("presets/art-styles/")
            or rel_norm.startswith("presets/arch-styles/")
            or rel_norm == "docs/templates/art-direction.template.md"
        )
        if not allowed or not target.is_file() or target.suffix.lower() != ".md":
            raise FileNotFoundError(f"Kit style preset not found: {rel_path}")
        text = target.read_text(encoding="utf-8-sig", errors="replace")
        truncated = len(text) > MAX_TEXT_CHARS
        if truncated:
            text = text[:MAX_TEXT_CHARS] + "\n... [truncated]"
        return {
            "source": "kit",
            "relPath": rel_norm,
            "absUri": target.as_uri(),
            "editable": False,
            "editReason": "Kit Style Preset (read-only)",
            "truncated": truncated,
            "content": text,
        }
    if src == "project":
        res = read_safe_text_file(project_root, rel_clean)
        res["source"] = "project"
        return res
    raise ValueError("source must be 'kit' or 'project'.")


def _patch_art_direction_md_styles(doc_path: Path, art_item: Dict[str, Any], arch_item: Dict[str, Any], mix_preset: str) -> bool:
    """Safely update style lock lines inside an existing project/map art-direction.md."""
    if not doc_path.is_file():
        return False
    raw = doc_path.read_text(encoding="utf-8-sig", errors="replace")
    lines = raw.splitlines()
    changed = False
    has_primary = False
    has_arch = False
    for idx, line in enumerate(lines):
        if re.match(r"^\s*-\s*\*\*Primary Visual Style", line, re.I):
            m_w = re.search(r"weight\s*\*\*`([0-9.]+)`\*\*", line)
            w_str = m_w.group(1) if m_w else "0.60"
            new_line = f"- **Primary Visual Style (`50%–80%`):** `{art_item['id']}` — weight **`{w_str}`**"
            if new_line != line:
                lines[idx] = new_line
                changed = True
            has_primary = True
        elif re.match(r"^\s*-\s*\*\*(?:Architectural(?:\s*/\s*Cultural)?|Arch)\s+Style\s*:\*\*", line, re.I):
            new_line = f"- **Architectural / Cultural Style:** `{arch_item['id']}` (`{arch_item['relPath']}`)"
            if new_line != line:
                lines[idx] = new_line
                changed = True
            has_arch = True
        elif mix_preset and re.match(r"^\s*-\s*\*\*Preset(?:\s*/\s*(?:Custom\s+)?Mix)?\s*:\*\*", line, re.I):
            new_line = f"- **Preset / Custom Mix:** `{mix_preset}`"
            if new_line != line:
                lines[idx] = new_line
                changed = True
    if not has_primary or not has_arch:
        # Insert clean metadata block right under H1 if custom format lacked standard lines
        insert_at = 1
        while insert_at < len(lines) and (not lines[insert_at].strip() or lines[insert_at].strip().startswith(">")):
            insert_at += 1
        extra = []
        if not has_primary:
            extra.append(f"- **Primary Visual Style:** `{art_item['id']}` (`{art_item['relPath']}`)")
        if not has_arch:
            extra.append(f"- **Architectural / Cultural Style:** `{arch_item['id']}` (`{arch_item['relPath']}`)")
        lines[insert_at:insert_at] = [""] + extra + [""]
        changed = True
    if changed:
        tmp = doc_path.with_suffix(doc_path.suffix + f".{os.getpid()}.tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(doc_path)
    return changed


def apply_art_direction_selection(
    plugin_root: Path,
    project_root: Path,
    art_style: str,
    arch_style: str,
    scope: str = "project",
    art_direction_path: Optional[str] = None,
    map_id: Optional[str] = None,
    pipeline_rel: Optional[str] = None,
    mix_preset: Optional[str] = None,
    update_doc_header: bool = False,
) -> Dict[str, Any]:
    plugin_root = plugin_root.resolve()
    project_root = project_root.resolve()
    art_styles, arch_styles, _ = _scan_kit_style_presets(plugin_root)
    art_item = _resolve_style_choice(art_style, art_styles, "artStyle")
    arch_item = _resolve_style_choice(arch_style, arch_styles, "archStyle")

    sc = (scope or "project").strip().lower()
    if sc not in ("project", "map", "custom"):
        raise ValueError("scope must be 'project', 'map', or 'custom'.")

    safe_map = _slugify_map_id(map_id or "")
    if sc == "project":
        resolved_ad_rel = "docs/art-direction.md"
    elif sc == "map":
        if not safe_map:
            raise ValueError("map_id is required when scope='map'.")
        resolved_ad_rel = f"docs/scenes/{safe_map}/art-direction.md"
    else:
        raw_p = (art_direction_path or "").strip().replace("\\", "/")
        if not raw_p:
            raise ValueError("art_direction_path is required when scope='custom'.")
        target_p = (project_root / raw_p).resolve()
        if not _is_within(target_p, project_root) or not raw_p.lower().startswith("docs/") or target_p.suffix.lower() != ".md":
            raise ValueError("art_direction_path must be a .md file inside project docs/.")
        resolved_ad_rel = target_p.relative_to(project_root).as_posix()

    ad_payload = {
        "artStyle": art_item["id"],
        "artStyleFile": art_item["relPath"],
        "archStyle": arch_item["id"],
        "archStyleFile": arch_item["relPath"],
        "mixPreset": str(mix_preset or "").strip(),
        "scope": sc,
        "artDirectionPath": resolved_ad_rel,
        "mapId": safe_map,
        "updatedAt": _utc_now(),
    }

    updated_files: List[str] = []

    # 1. Persist to active pipeline.json (if present)
    pipe_path = (project_root / pipeline_rel).resolve() if pipeline_rel else (project_root / "artifacts/dispatch/pipeline.json").resolve()
    if _is_within(pipe_path, project_root) and pipe_path.is_file():
        pdoc = _load_json_safe(pipe_path)
        if isinstance(pdoc, dict):
            pdoc["artDirection"] = ad_payload
            pdoc["artStyle"] = art_item["id"]
            pdoc["archStyle"] = arch_item["id"]
            pdoc["artDirectionScope"] = sc
            pdoc["artDirectionPath"] = resolved_ad_rel
            _save_json_atomic(pipe_path, pdoc)
            updated_files.append(pipe_path.relative_to(project_root).as_posix())

    # 2. Persist to artifacts/intake/<mapId>/intake-bundle.json (if present)
    if safe_map:
        ib_path = (project_root / "artifacts/intake" / safe_map / "intake-bundle.json").resolve()
        if _is_within(ib_path, project_root) and ib_path.is_file():
            idoc = _load_json_safe(ib_path)
            if isinstance(idoc, dict):
                idoc["artDirection"] = ad_payload
                idoc["artStyle"] = art_item["id"]
                idoc["archStyle"] = arch_item["id"]
                idoc["artDirectionScope"] = sc
                idoc["artDirectionPath"] = resolved_ad_rel
                _save_json_atomic(ib_path, idoc)
                updated_files.append(ib_path.relative_to(project_root).as_posix())

    # 3. Optionally sync header lines in existing art-direction.md
    doc_updated = False
    if update_doc_header:
        doc_abs = (project_root / resolved_ad_rel).resolve()
        if _is_within(doc_abs, project_root) and doc_abs.is_file():
            doc_updated = _patch_art_direction_md_styles(doc_abs, art_item, arch_item, ad_payload["mixPreset"])
            if doc_updated:
                updated_files.append(resolved_ad_rel)

    return {
        "ok": True,
        "artDirection": ad_payload,
        "updatedFiles": updated_files,
        "docHeaderUpdated": doc_updated,
        "targetDocExists": (project_root / resolved_ad_rel).is_file(),
    }


def scaffold_map_art_direction(
    plugin_root: Path,
    project_root: Path,
    art_style: str,
    arch_style: str,
    scope: str = "map",
    map_id: Optional[str] = None,
    overwrite: bool = False,
    pipeline_rel: Optional[str] = None,
    mix_preset: Optional[str] = None,
    reference_doc_rel: Optional[str] = None,
) -> Dict[str, Any]:
    plugin_root = plugin_root.resolve()
    project_root = project_root.resolve()
    art_styles, arch_styles, mix_presets = _scan_kit_style_presets(plugin_root)
    art_item = _resolve_style_choice(art_style, art_styles, "artStyle")
    arch_item = _resolve_style_choice(arch_style, arch_styles, "archStyle")

    sc = (scope or "map").strip().lower()
    if sc not in ("map", "project"):
        raise ValueError("scaffold scope must be 'map' or 'project'.")
    safe_map = _slugify_map_id(map_id or "")
    if sc == "map" and not safe_map:
        raise ValueError("map_id is required to scaffold a per-map art-direction.md.")

    target_rel = f"docs/scenes/{safe_map}/art-direction.md" if sc == "map" else "docs/art-direction.md"
    target_abs = (project_root / target_rel).resolve()
    if not _is_within(target_abs, project_root):
        raise ValueError("Target art-direction.md escapes project root.")
    if target_abs.is_file() and not overwrite:
        raise FileExistsError(f"'{target_rel}' already exists. Pass overwrite=true to replace it.")

    # Option A: clone from an existing project/map art-direction.md if requested, then patch styles
    ref_rel = (reference_doc_rel or "").strip().replace("\\", "/")
    if ref_rel:
        ref_abs = (project_root / ref_rel).resolve()
        if not _is_within(ref_abs, project_root) or not ref_abs.is_file() or not ref_rel.lower().startswith("docs/"):
            raise FileNotFoundError(f"Reference art-direction.md not found: {ref_rel}")
        rendered = ref_abs.read_text(encoding="utf-8-sig", errors="replace")
        target_abs.parent.mkdir(parents=True, exist_ok=True)
        tmp = target_abs.with_suffix(target_abs.suffix + f".{os.getpid()}.tmp")
        tmp.write_text(rendered, encoding="utf-8")
        tmp.replace(target_abs)
        _patch_art_direction_md_styles(target_abs, art_item, arch_item, str(mix_preset or "").strip())
    else:
        tpl_path = plugin_root / "docs/templates/art-direction.template.md"
        if not tpl_path.is_file():
            raise FileNotFoundError(f"Missing template: {tpl_path}")
        tpl = tpl_path.read_text(encoding="utf-8-sig")

        mix_obj = next((m for m in mix_presets if m["id"] == (mix_preset or "").strip()), None)
        mix_label = mix_obj["id"] if mix_obj else f"custom_{art_item['id']}"
        prim_w = f"{mix_obj['primaryWeight']:.2f}" if mix_obj else "0.70"
        if mix_obj and mix_obj.get("secondary"):
            sec_str = ", ".join(f"`{s[0]}` (**`{float(s[1]):.2f}`**)" for s in mix_obj["secondary"] if isinstance(s, list) and len(s) == 2)
        else:
            sec_str = "`none` (**`0.00`**) *(optional 10%–30% infusion)*"

        knobs = art_item.get("knobs") or {}
        pbr_mode = knobs.get("pbrMode", "full_pbr")
        weathering = knobs.get("weathering", "0.35")
        normal_str = knobs.get("normalStrength", "3.0")
        delight = knobs.get("delight", "0.35")
        bevel = knobs.get("bevelFactor", "1.10")
        wrap = knobs.get("wrapLighting", "0.35")
        poly_f = knobs.get("polyBudgetFactor", "1.00")

        label_name = f"{safe_map} ({project_root.name})" if sc == "map" else project_root.name
        rendered = tpl
        rendered = rendered.replace("`<Project / Map Name>`", f"`{label_name}`")
        rendered = rendered.replace("`<e.g. wuxia_jx3d_signature>`", f"`{mix_label}`")
        rendered = rendered.replace("`<semi_realistic_pbr>` — weight **`0.55`**", f"`{art_item['id']}` — weight **`{prim_w}`**")
        rendered = rendered.replace("`<handpainted_stylized>` (**`0.30`**), `<ink_wash_painterly>` (**`0.15`**)", sec_str)
        rendered = rendered.replace(
            "`<east_asian_classical | wuxia_jiangnan_town | wuxia_frontier_desert | wuxia_nomad_tribal | european_medieval | modern_urban_scifi>`",
            f"`{arch_item['id']}` (`{arch_item['relPath']}` — {arch_item['title']})",
        )
        rendered = rendered.replace("`<full_pbr \\| painted_pbr \\| clean_toon \\| palette_lut>`", f"`{pbr_mode}`")
        rendered = rendered.replace("`<0.00–0.70>`", f"`{weathering}`")
        rendered = rendered.replace("`<0.0–5.5>`", f"`{normal_str}`")
        rendered = rendered.replace("`<0.15–0.50>`", f"`{delight}`")
        rendered = rendered.replace("`<1.0–1.5>`", f"`{bevel}`")
        rendered = rendered.replace("`<0.25–0.55>`", f"`{wrap}`")
        rendered = rendered.replace("`<0.35–1.00>`", f"`{poly_f}`")
        rendered = rendered.replace("<Primary>", art_item["id"])
        rendered = rendered.replace("<sceneId>", safe_map or "<sceneId>")
        rendered = rendered.replace(
            "<concise blended art-direction summary + realism bar matching attached project Style Anchor assets>",
            f"{art_item['title']} ({art_item['id']}) x {arch_item['title']} ({arch_item['id']}). {art_item['summary']}",
        )

        target_abs.parent.mkdir(parents=True, exist_ok=True)
        tmp = target_abs.with_suffix(target_abs.suffix + f".{os.getpid()}.tmp")
        tmp.write_text(rendered, encoding="utf-8")
        tmp.replace(target_abs)

    # Wire newly scaffolded doc into pipeline.json + intake-bundle.json
    applied = apply_art_direction_selection(
        plugin_root,
        project_root,
        art_style=art_item["id"],
        arch_style=arch_item["id"],
        scope=sc,
        art_direction_path=target_rel,
        map_id=safe_map,
        pipeline_rel=pipeline_rel,
        mix_preset=mix_preset,
        update_doc_header=False,
    )
    return {
        "ok": True,
        "createdRelPath": target_rel,
        "absUri": target_abs.as_uri(),
        "clonedFrom": ref_rel or None,
        "artDirection": applied["artDirection"],
        "updatedFiles": [target_rel] + [f for f in applied["updatedFiles"] if f != target_rel],
    }


def collect_project_state(
    project_root: Path,
    pipeline_rel: Optional[str] = None,
    refresh_quota: bool = False,
    base_roots: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    roles_cfg = _load_roles_cfg()
    roles_map = roles_cfg.get("roles") if isinstance(roles_cfg.get("roles"), dict) else {}
    critics_map = roles_cfg.get("qaCritics") if isinstance(roles_cfg.get("qaCritics"), dict) else {}

    pipe_path = (project_root / pipeline_rel) if pipeline_rel else None
    if pipe_path is None:
        # Prefer the active/most-recently-launched pipeline from live-runner.pid.json if valid!
        pid_file, _ = _live_runner_paths(project_root)
        lmeta = _load_json_safe(pid_file) if pid_file.is_file() else None
        lpipe = str((lmeta or {}).get("pipelinePath") or "").strip() if isinstance(lmeta, dict) else ""
        if lpipe and (project_root / lpipe).is_file() and _is_within((project_root / lpipe).resolve(), project_root):
            pipe_path = project_root / lpipe
        else:
            pipe_path = project_root / "artifacts/dispatch/pipeline.json"
    if not pipe_path.is_file():
        # Fall back to first pipeline under artifacts/dispatch/pipelines/ if present
        pdir = project_root / "artifacts/dispatch/pipelines"
        if pdir.is_dir():
            cands = sorted(pdir.glob("*.pipeline.json"))
            if cands:
                pipe_path = cands[0]

    pipe_doc = _load_json_safe(pipe_path)
    pipe_rel_out = pipe_path.relative_to(project_root).as_posix() if pipe_path.is_file() and _is_within(pipe_path, project_root) else None
    active_pipe_id = str((pipe_doc or {}).get("pipelineId") or "") if isinstance(pipe_doc, dict) else ""
    raw_pipe_steps = pipe_doc.get("steps") if isinstance(pipe_doc, dict) and isinstance(pipe_doc.get("steps"), list) else None
    runs_map = _collect_runs(project_root, pipeline_id=active_pipe_id, steps=raw_pipe_steps)

    # Enrich steps with resolved lock, effective dependsOn & related turnaround/ref images
    enriched_steps: List[Dict[str, Any]] = []
    if isinstance(pipe_doc, dict) and isinstance(pipe_doc.get("steps"), list):
        raw_steps = pipe_doc["steps"]
        any_explicit = any("dependsOn" in s and s.get("dependsOn") is not None for s in raw_steps)
        pipe_default_model = str(pipe_doc.get("model") or "gemini-4-neon")
        prev_sid = None
        for s in raw_steps:
            sid = str(s.get("stepId") or "")
            role = str(s.get("role") or "level-assembly")
            rmeta = roles_map.get(role) or {}
            rlock = str(s.get("resourceLock") or rmeta.get("resourceLock") or ("none" if role == "blender-asset" else "unity")).lower()
            qa_obj = s.get("qa") if isinstance(s.get("qa"), dict) else {}
            ev_list = qa_obj.get("evidenceFiles") or qa_obj.get("evidencePaths") or []
            if rlock == "none" and role == "blender-asset" and any("unity-study" in str(p).lower() or "study-lods" in str(p).lower() for p in ev_list):
                rlock = "unity"
            deps = [str(d) for d in (s.get("dependsOn") or [])] if any_explicit else ([prev_sid] if prev_sid else [])
            prev_sid = sid
            role_def_model = str(rmeta.get("model") or pipe_default_model or "gemini-4-neon")
            role_def_effort = str(rmeta.get("effort") or "high")
            qa_role = str(qa_obj.get("qaRole") or rmeta.get("pairedQa") or "qa-level")
            cmeta = critics_map.get(qa_role) or {}
            qa_def_model = str(cmeta.get("model") or pipe_doc.get("qaModel") or "gemini-4-neon")
            qa_def_effort = str(cmeta.get("effort") or "medium")

            step_cfg: Dict[str, Any] = {
                "stepId": sid,
                "role": role,
                "model": str(s.get("model") or ""),
                "effort": str(s.get("effort") or ""),
                "resourceLock": rlock,
                "dependsOn": deps,
            }
            for ck in ("pool", "mode", "assetId", "taskFile", "taskPrompt", "reusable", "pauseAfter", "qa", "status", "qaFailCount"):
                if ck in s and s[ck] is not None:
                    step_cfg[ck] = s[ck]

            explicit_model = str(s.get("model") or "").strip()
            explicit_effort = str(s.get("effort") or "").strip()
            enriched_steps.append({
                "stepId": sid,
                "role": role,
                "resourceLock": rlock,
                "pool": str(s.get("pool") or rmeta.get("pool") or ""),
                "dependsOn": deps,
                "status": str(s.get("status") or "queued"),
                "model": explicit_model,
                "effectiveModel": explicit_model or role_def_model,
                "roleDefaultModel": role_def_model,
                "effortOverride": explicit_effort,
                "roleDefaultEffort": role_def_effort,
                "effort": explicit_effort or str(s.get("builderEffort") or "") or role_def_effort,
                "builderModel": str(s.get("builderModel") or ""),
                "builderEffort": str(s.get("builderEffort") or ""),
                "qaRole": qa_role,
                "qaModelOverride": str(qa_obj.get("model") or "").strip(),
                "qaDefaultModel": qa_def_model,
                "qaEffortOverride": str(qa_obj.get("effort") or "").strip(),
                "qaDefaultEffort": qa_def_effort,
                "assetId": str(s.get("assetId") or ""),
                "taskFile": str(s.get("taskFile") or ""),
                "stepConfig": step_cfg,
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
                "pauseAfter": bool(s.get("pauseAfter", False)),
                "startedAt": s.get("startedAt") or s.get("updatedAt"),
                "turnaroundImages": _collect_step_turnaround_images(project_root, s, runs_map),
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
            "pausedAtStep": (pipe_doc or {}).get("pausedAtStep") if isinstance(pipe_doc, dict) else None,
            "runner": (pipe_doc or {}).get("runner") if isinstance(pipe_doc, dict) else None,
            "maxParallel": (pipe_doc or {}).get("maxParallel", 3) if isinstance(pipe_doc, dict) else 3,
            "maxBlenderParallel": (pipe_doc or {}).get("maxBlenderParallel", 2) if isinstance(pipe_doc, dict) else 2,
            "autoRetryOnQaFail": bool((pipe_doc or {}).get("autoRetryOnQaFail", False)) if isinstance(pipe_doc, dict) else False,
            "maxQaRetries": int((pipe_doc or {}).get("maxQaRetries", 2)) if isinstance(pipe_doc, dict) else 2,
            "imageGenMode": str((pipe_doc or {}).get("imageGenMode") or "orchestrator") if isinstance(pipe_doc, dict) else "orchestrator",
            "steps": enriched_steps,
        },
        "runs": runs_map,
        "batchQueue": batch_doc,
        "inboxMaps": inbox_maps,
        "scenesIndex": scenes_doc,
        "sharedAssetCount": len((shared_idx or {}).get("assets", [])) if isinstance(shared_idx, dict) else 0,
        "quota": _read_quota(project_root, live_refresh=refresh_quota),
        "contextFiles": context_files,
        "artDirection": list_art_direction_options(KIT_ROOT, project_root, pipeline_rel=pipe_rel_out),
        "editorMeta": _build_editor_meta(roles_cfg, pipe_doc if isinstance(pipe_doc, dict) else None),
        "liveRunner": get_live_runner_status(project_root, enriched_steps, pipeline_id=active_pipe_id),
    }


def read_evidence_image_data_uri(project_root: Path, rel_path: str, max_dim: Optional[int] = None) -> Dict[str, Any]:
    project_root = project_root.resolve()
    target = (project_root / rel_path).resolve()
    if not _is_within(target, project_root):
        raise ValueError("Path escapes project root.")
    if not target.is_file() or target.suffix.lower() not in ALLOWED_IMAGE_EXTS:
        raise FileNotFoundError(f"Allowed image not found: {rel_path}")
    size = target.stat().st_size
    if size > MAX_IMAGE_BYTES:
        raise ValueError(f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MiB limit ({size} bytes).")

    raw_bytes = target.read_bytes()
    mime = mimetypes.guess_type(target.name)[0] or "image/png"
    eff_max = int(max_dim) if isinstance(max_dim, (int, float)) and int(max_dim) > 0 else 0
    preview_bytes = raw_bytes
    downscaled = False

    # Optional Pillow fast preview downscale for large 3-10MB contact sheets (stays 100% stdlib-compatible if PIL absent)
    if eff_max > 0 or size > INLINE_DOWNSCALE_THRESHOLD:
        try:
            from PIL import Image  # type: ignore

            cap = eff_max if eff_max > 0 else 1920
            with Image.open(io.BytesIO(raw_bytes)) as im:
                w, h = im.size
                need_resize = max(w, h) > cap
                if need_resize or size > INLINE_DOWNSCALE_THRESHOLD:
                    if need_resize:
                        im.thumbnail((cap, cap), Image.Resampling.LANCZOS)
                    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                        rgba = im.convert("RGBA")
                        bg = Image.new("RGBA", rgba.size, (11, 15, 24, 255))
                        rgb = Image.alpha_composite(bg, rgba).convert("RGB")
                    else:
                        rgb = im.convert("RGB")
                    buf = io.BytesIO()
                    q = 82 if (eff_max and eff_max <= 720) else 88
                    rgb.save(buf, format="JPEG", quality=q, optimize=True)
                    cand = buf.getvalue()
                    if len(cand) < len(raw_bytes) or need_resize:
                        preview_bytes = cand
                        mime = "image/jpeg"
                        downscaled = True
        except Exception:
            pass

    b64 = base64.b64encode(preview_bytes).decode("ascii")
    return {
        "relPath": rel_path,
        "absUri": target.as_uri(),
        "mimeType": mime,
        "sizeBytes": size,
        "previewBytes": len(preview_bytes),
        "downscaled": downscaled,
        "dataUri": f"data:{mime};base64,{b64}",
    }


def _check_editable_path(project_root: Path, rel_path: str) -> Tuple[bool, str, Optional[Path]]:
    """Enforce read-only guardrails on QA Sandbox & original Unity folders while allowing safe workflow input edits."""
    project_root = project_root.resolve()
    target = (project_root / rel_path).resolve()
    if not _is_within(target, project_root):
        return False, "Path escapes project root.", None
    rel_norm = target.relative_to(project_root).as_posix()
    low = rel_norm.lower()
    if target.suffix.lower() not in ALLOWED_EDIT_EXTS:
        return False, f"Read-only file type ({target.suffix or 'none'}). Only .md/.json/.txt may be edited.", target
    # Hard red lines: Blind QA Sandbox, original Unity folders, UPM manifest, ProjectSettings, runtime logs/results
    if "/qa-sandbox/" in f"/{low}" or low.endswith("/qa-sandbox"):
        return False, "Locked Read-Only: 6-Layer Blind QA Sandbox evidence cannot be mutated.", target
    if low.startswith(("packages/", "projectsettings/")):
        return False, "Locked Read-Only: Packages/ and ProjectSettings/ cannot be hand-edited.", target
    for ro_prefix in (
        "assets/artresources/", "assets/art/", "assets/prefabs/",
        "assets/scenes/", "assets/terrain_data/", "assets/editor/",
    ):
        if low.startswith(ro_prefix):
            return False, "Locked Read-Only: original Unity source folder.", target
    fname = target.name.lower()
    if fname in ("builder-result.json", "live-runner.pid.json", "live-runner.log") or fname.endswith(".stderr.log"):
        return False, f"Locked Read-Only: generated runtime artifact ({target.name}).", target
    # Allowlist safe writable roots
    allowed_roots = ("artifacts/dispatch/", "docs/", "assets/_ai_generated/", "agentbuilders/", "inbox/")
    if not low.startswith(allowed_roots):
        return False, "Locked Read-Only: only artifacts/dispatch/, docs/, Assets/_AI_Generated/, AgentBuilders/, and inbox/ are editable.", target
    return True, "Editable", target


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
    editable, edit_reason, _ = _check_editable_path(project_root, rel_path)
    return {
        "relPath": rel_path,
        "absUri": target.as_uri(),
        "truncated": truncated,
        "editable": editable and not truncated,
        "editReason": "Truncated (>64KB)" if (editable and truncated) else edit_reason,
        "isJson": target.suffix.lower() == ".json",
        "content": text,
    }


def write_safe_text_file(project_root: Path, rel_path: str, content: str) -> Dict[str, Any]:
    editable, reason, target = _check_editable_path(project_root, rel_path)
    if not editable or target is None:
        raise PermissionError(reason)
    if not isinstance(content, str):
        raise ValueError("content must be a string.")
    encoded = content.encode("utf-8")
    if len(encoded) > MAX_EDIT_BYTES:
        raise ValueError(f"Content exceeds {MAX_EDIT_BYTES // 1024} KiB edit limit.")
    if target.suffix.lower() == ".json":
        try:
            json.loads(content)
        except ValueError as exc:
            raise ValueError(f"Invalid JSON syntax: {exc}") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + f".{os.getpid()}.tmp")
    tmp.write_bytes(encoded)
    tmp.replace(target)
    return {
        "ok": True,
        "relPath": target.relative_to(project_root.resolve()).as_posix(),
        "sizeBytes": len(encoded),
        "savedAt": _utc_now(),
    }


def update_step_config(
    project_root: Path,
    step_id: str,
    patch: Dict[str, Any],
    pipeline_rel: Optional[str] = None,
) -> Dict[str, Any]:
    if not isinstance(patch, dict):
        raise ValueError("patch must be a JSON object.")
    project_root = project_root.resolve()
    pipe_path = (project_root / (pipeline_rel or "artifacts/dispatch/pipeline.json")).resolve()
    if not _is_within(pipe_path, project_root) or not pipe_path.is_file():
        raise FileNotFoundError(f"Pipeline not found: {pipe_path}")
    doc = _load_json_safe(pipe_path)
    if not isinstance(doc, dict) or not isinstance(doc.get("steps"), list):
        raise ValueError("Invalid pipeline.json format.")
    target_step = None
    for s in doc["steps"]:
        if str(s.get("stepId")) == step_id:
            target_step = s
            break
    if target_step is None:
        raise ValueError(f"Step '{step_id}' not found in {pipe_path.name}.")

    updated_keys: List[str] = []
    for k, v in patch.items():
        if k == "stepId":
            continue
        if k not in EDITABLE_STEP_FIELDS:
            raise ValueError(f"Field '{k}' is not editable via Step Config.")
        if k in CLEARABLE_STEP_FIELDS and (v is None or (isinstance(v, str) and not v.strip())):
            target_step.pop(k, None)
            updated_keys.append(k)
            continue
        if k == "effort":
            ev = str(v).strip().lower()
            if ev not in ALLOWED_EFFORTS:
                raise ValueError(f"effort must be one of {', '.join(sorted(ALLOWED_EFFORTS))}.")
            v = ev
        if k == "mode":
            mv = str(v).strip().lower()
            if mv not in ALLOWED_STEP_MODES:
                raise ValueError(f"mode must be one of {', '.join(sorted(ALLOWED_STEP_MODES))}.")
            v = mv
        if k == "pauseAfter":
            v = bool(v)
        if k == "resourceLock" and str(v).lower() not in ("none", "unity"):
            raise ValueError("resourceLock must be 'none' or 'unity'.")
        if k == "dependsOn" and not isinstance(v, list):
            raise ValueError("dependsOn must be a list of stepId strings.")
        if k == "qa":
            if v is not None and not isinstance(v, dict):
                raise ValueError("qa must be an object or null.")
            if isinstance(v, dict):
                qa_clean = dict(v)
                for qk in ("model", "effort", "qaRole"):
                    if qk in qa_clean and (qa_clean[qk] is None or (isinstance(qa_clean[qk], str) and not qa_clean[qk].strip())):
                        qa_clean.pop(qk, None)
                if "effort" in qa_clean:
                    qe = str(qa_clean["effort"]).strip().lower()
                    if qe not in ALLOWED_EFFORTS:
                        raise ValueError(f"qa.effort must be one of {', '.join(sorted(ALLOWED_EFFORTS))}.")
                    qa_clean["effort"] = qe
                v = qa_clean
        target_step[k] = v
        updated_keys.append(k)

    # Fail-fast DAG validation if dependsOn was edited so cycles/unknown deps are impossible
    if "dependsOn" in updated_keys:
        orch_dir = str(KIT_ROOT / "scripts/orchestrator")
        if orch_dir not in sys.path:
            sys.path.insert(0, orch_dir)
        import dag  # noqa: E402
        ok, errs, _ = dag.validate_dag(doc["steps"])
        if not ok:
            raise ValueError("Invalid DAG after edit: " + "; ".join(errs))

    _save_json_atomic(pipe_path, doc)
    return {
        "ok": True,
        "stepId": step_id,
        "pipelinePath": pipe_path.relative_to(project_root).as_posix(),
        "updatedKeys": updated_keys,
        "savedAt": _utc_now(),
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
    doc.pop("pausedAtStep", None)
    _save_json_atomic(pipe_path, doc)
    return {
        "ok": True,
        "stepId": step_id,
        "previousStatus": old_status,
        "newStatus": "queued",
        "unblockedDependents": unblocked,
        "pipelineStatus": "queued",
    }


def resume_paused_pipeline(project_root: Path, pipeline_rel: Optional[str] = None) -> Dict[str, Any]:
    """Zero-token Resume: flip a paused_checkpoint (or paused_quota) pipeline back to queued without touching done steps."""
    project_root = project_root.resolve()
    pipe_path = (project_root / (pipeline_rel or "artifacts/dispatch/pipeline.json")).resolve()
    if not _is_within(pipe_path, project_root) or not pipe_path.is_file():
        raise FileNotFoundError(f"Pipeline not found: {pipe_path}")
    doc = _load_json_safe(pipe_path)
    if not isinstance(doc, dict) or not isinstance(doc.get("steps"), list):
        raise ValueError("Invalid pipeline.json format.")
    prev = str(doc.get("status") or "")
    paused_at = doc.get("pausedAtStep")
    requeued_quota: List[str] = []
    for s in doc["steps"]:
        if isinstance(s, dict) and s.get("status") == "paused_quota":
            s["status"] = "queued"
            requeued_quota.append(str(s.get("stepId")))
    remaining = [str(s.get("stepId")) for s in doc["steps"] if isinstance(s, dict) and s.get("status") in ("queued", "pending", None, "")]
    doc["status"] = "queued" if remaining else "done"
    doc.pop("pausedAtStep", None)
    _save_json_atomic(pipe_path, doc)
    return {
        "ok": True,
        "previousStatus": prev,
        "pausedAtStep": paused_at,
        "pipelineStatus": doc["status"],
        "remainingQueued": remaining,
        "requeuedQuotaSteps": requeued_quota,
        "pipelinePath": pipe_path.relative_to(project_root).as_posix(),
    }


def set_pipeline_image_gen_mode(project_root: Path, image_gen_mode: str, pipeline_rel: Optional[str] = None) -> Dict[str, Any]:
    mode = str(image_gen_mode or "").strip().lower()
    if mode not in ("orchestrator", "agent-turnaround"):
        raise ValueError("image_gen_mode must be 'orchestrator' or 'agent-turnaround'.")
    project_root = project_root.resolve()
    pipe_path = (project_root / (pipeline_rel or "artifacts/dispatch/pipeline.json")).resolve()
    if not _is_within(pipe_path, project_root) or not pipe_path.is_file():
        raise FileNotFoundError(f"Pipeline not found: {pipe_path}")
    doc = _load_json_safe(pipe_path)
    if not isinstance(doc, dict):
        raise ValueError("Invalid pipeline.json format.")
    prev = str(doc.get("imageGenMode") or "orchestrator")
    doc["imageGenMode"] = mode
    _save_json_atomic(pipe_path, doc)
    return {"ok": True, "previousMode": prev, "imageGenMode": mode, "pipelinePath": pipe_path.relative_to(project_root).as_posix()}


def requeue_batch_map(project_root: Path, map_id: str) -> Dict[str, Any]:
    """Reset one map (or '*' for all non-done maps) in batch-queue.json and its plan/map pipelines to queued."""
    project_root = project_root.resolve()
    qpath = (project_root / "artifacts/dispatch/batch-queue.json").resolve()
    if not _is_within(qpath, project_root) or not qpath.is_file():
        raise FileNotFoundError("batch-queue.json not found in project.")
    qdoc = _load_json_safe(qpath)
    if not isinstance(qdoc, dict) or not isinstance(qdoc.get("maps"), list):
        raise ValueError("Invalid batch-queue.json format.")

    requeued: List[str] = []
    pipelines_reset: List[str] = []
    for m in qdoc["maps"]:
        mid = str(m.get("mapId") or "")
        st = str(m.get("status") or "")
        if map_id == "*":
            if st == "done":
                continue
        elif mid != map_id:
            continue
        m["status"] = "queued"
        requeued.append(mid)

        # Also reset matching plan-<mid>.pipeline.json and <mid>.pipeline.json if present & not done
        for rel in (
            f"artifacts/dispatch/pipelines/plan-{mid}.pipeline.json",
            str(m.get("pipelinePath") or f"artifacts/dispatch/pipelines/{mid}.pipeline.json"),
        ):
            pabs = (project_root / rel).resolve()
            if _is_within(pabs, project_root) and pabs.is_file():
                pdoc = _load_json_safe(pabs)
                if isinstance(pdoc, dict) and pdoc.get("status") != "done":
                    pdoc["status"] = "queued"
                    for s in pdoc.get("steps") or []:
                        if s.get("status") != "done":
                            s["status"] = "queued"
                            s.pop("blockedBy", None)
                    _save_json_atomic(pabs, pdoc)
                    pipelines_reset.append(rel)

    if not requeued:
        raise ValueError(f"No matching non-done map found for '{map_id}'.")
    qdoc["status"] = "queued"
    _save_json_atomic(qpath, qdoc)
    return {
        "ok": True,
        "requeuedMaps": requeued,
        "pipelinesReset": pipelines_reset,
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
                        "max_dim": {"type": "integer", "description": "Optional max pixel dimension for fast thumbnail/lightbox preview."},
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
                        "max_dim": {"type": "integer", "description": "Optional max pixel dimension for fast thumbnail/lightbox preview."},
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
            {
                "name": "app_resume_pipeline",
                "title": "Resume Paused Pipeline",
                "description": "App-only tool: flip paused_checkpoint / paused_quota pipeline back to queued (0 tokens; keeps all done steps skipped).",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_start_runner",
                "title": "Start Live CLI Runner",
                "description": "App-only tool: start Python runner.py (status/cli/watch/batch) or intake_map_folder.py (intake) in background with live log capture.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "mode"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "mode": {"type": "string", "enum": list(ALLOWED_RUNNER_MODES)},
                        "pipeline_path": {"type": "string"},
                        "allow_all_tools": {"type": "boolean"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_stop_runner",
                "title": "Stop Live CLI Runner",
                "description": "App-only tool: stop the currently running Dashboard-launched CLI runner process tree.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path"],
                    "properties": {
                        "project_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_requeue_batch_map",
                "title": "Requeue Batch Map",
                "description": "App-only tool: reset a map (or '*' for all non-done maps) in batch-queue.json and its pipelines back to queued.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "map_id"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "map_id": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_set_image_gen_mode",
                "title": "Set Image Generation Mode",
                "description": "App-only tool: toggle pipeline imageGenMode between 'orchestrator' and 'agent-turnaround'.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "image_gen_mode"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "image_gen_mode": {"type": "string", "enum": ["orchestrator", "agent-turnaround"]},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_write_text_file",
                "title": "Write Editable Workflow File",
                "description": "App-only tool: atomically save edits to taskFile (.md), qa-report.json, docs/, or Assets/_AI_Generated/ Data JSON (blocks qa-sandbox & Unity source folders).",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "rel_path", "content"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "rel_path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_update_step_config",
                "title": "Update Pipeline Step Config",
                "description": "App-only tool: update editable fields of a step in pipeline.json (effort, resourceLock, dependsOn, taskFile, taskPrompt, qa) with DAG validation.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "step_id", "patch"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "step_id": {"type": "string"},
                        "patch": {"type": "object"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_list_art_direction_options",
                "title": "List Art Direction & Style Options",
                "description": "App-only tool: dynamically scan Kit art-styles/arch-styles presets and project/per-map art-direction.md files.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "map_id": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_read_art_direction_doc",
                "title": "Preview Style Preset or Art Direction Doc",
                "description": "App-only tool: read a Kit art-style/arch-style preset markdown or a project/per-map art-direction.md.",
                "inputSchema": {
                    "type": "object",
                    "required": ["source", "rel_path"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "source": {"type": "string", "enum": ["kit", "project"]},
                        "rel_path": {"type": "string"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_apply_art_direction_selection",
                "title": "Apply Art Direction Selection",
                "description": "App-only tool: persist selected artStyle, archStyle, scope, and artDirectionPath into pipeline.json and intake-bundle.json.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "art_style", "arch_style", "scope"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "map_id": {"type": "string"},
                        "art_style": {"type": "string"},
                        "arch_style": {"type": "string"},
                        "mix_preset": {"type": "string"},
                        "scope": {"type": "string", "enum": ["project", "map", "custom"]},
                        "art_direction_path": {"type": "string"},
                        "update_doc_header": {"type": "boolean"},
                    },
                },
                "_meta": {"ui": {"visibility": ["app"]}},
            },
            {
                "name": "app_scaffold_map_art_direction",
                "title": "Scaffold Project or Map Art Direction",
                "description": "App-only tool: scaffold docs/scenes/<mapId>/art-direction.md (or docs/art-direction.md) from template pre-filled with chosen artStyle + archStyle.",
                "inputSchema": {
                    "type": "object",
                    "required": ["project_path", "art_style", "arch_style"],
                    "properties": {
                        "project_path": {"type": "string"},
                        "pipeline_path": {"type": "string"},
                        "map_id": {"type": "string"},
                        "art_style": {"type": "string"},
                        "arch_style": {"type": "string"},
                        "mix_preset": {"type": "string"},
                        "scope": {"type": "string", "enum": ["map", "project"]},
                        "overwrite": {"type": "boolean"},
                        "reference_doc_rel": {"type": "string"},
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
            res = read_evidence_image_data_uri(proj, str(args.get("rel_path") or ""), max_dim=args.get("max_dim"))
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
        if name == "app_resume_pipeline":
            proj = self._pick_default_project(args.get("project_path"))
            res = resume_paused_pipeline(proj, args.get("pipeline_path"))
            return {
                "content": [{"type": "text", "text": f"Resumed pipeline ({res['previousStatus']} -> {res['pipelineStatus']})"}],
                "structuredContent": res,
            }
        if name == "app_start_runner":
            proj = self._pick_default_project(args.get("project_path"))
            res = start_live_runner(
                self.plugin_root,
                proj,
                str(args.get("mode") or ""),
                pipeline_rel=args.get("pipeline_path"),
                allow_all_tools=bool(args.get("allow_all_tools", False)),
            )
            return {
                "content": [{"type": "text", "text": f"Started live runner mode={res['mode']} (PID {res['pid']})"}],
                "structuredContent": res,
            }
        if name == "app_stop_runner":
            proj = self._pick_default_project(args.get("project_path"))
            res = stop_live_runner(proj)
            return {
                "content": [{"type": "text", "text": f"Stopped live runner PID={res['stoppedPid']} (wasAlive={res['wasAlive']})"}],
                "structuredContent": res,
            }
        if name == "app_requeue_batch_map":
            proj = self._pick_default_project(args.get("project_path"))
            res = requeue_batch_map(proj, str(args.get("map_id") or ""))
            return {
                "content": [{"type": "text", "text": f"Requeued batch maps: {', '.join(res['requeuedMaps'])}"}],
                "structuredContent": res,
            }
        if name == "app_set_image_gen_mode":
            proj = self._pick_default_project(args.get("project_path"))
            res = set_pipeline_image_gen_mode(proj, str(args.get("image_gen_mode") or ""), args.get("pipeline_path"))
            return {
                "content": [{"type": "text", "text": f"Set imageGenMode -> {res['imageGenMode']}"}],
                "structuredContent": res,
            }
        if name == "app_write_text_file":
            proj = self._pick_default_project(args.get("project_path"))
            res = write_safe_text_file(proj, str(args.get("rel_path") or ""), str(args.get("content") or ""))
            return {
                "content": [{"type": "text", "text": f"Saved {res['relPath']} ({res['sizeBytes']} bytes)"}],
                "structuredContent": res,
            }
        if name == "app_update_step_config":
            proj = self._pick_default_project(args.get("project_path"))
            res = update_step_config(proj, str(args.get("step_id") or ""), args.get("patch") or {}, args.get("pipeline_path"))
            return {
                "content": [{"type": "text", "text": f"Updated step '{res['stepId']}' ({', '.join(res['updatedKeys'])})"}],
                "structuredContent": res,
            }
        if name == "app_list_art_direction_options":
            proj = self._pick_default_project(args.get("project_path"))
            res = list_art_direction_options(
                self.plugin_root,
                proj,
                pipeline_rel=args.get("pipeline_path"),
                map_id=args.get("map_id"),
            )
            return {
                "content": [{"type": "text", "text": f"Found {len(res['artStyles'])} art styles, {len(res['archStyles'])} arch styles, {len(res['mapDocs'])} per-map art-direction docs."}],
                "structuredContent": res,
            }
        if name == "app_read_art_direction_doc":
            proj = self._pick_default_project(args.get("project_path"))
            res = read_art_direction_doc(self.plugin_root, proj, str(args.get("source") or "project"), str(args.get("rel_path") or ""))
            return {
                "content": [{"type": "text", "text": f"Loaded {res['source']}:{res['relPath']}"}],
                "structuredContent": res,
            }
        if name == "app_apply_art_direction_selection":
            proj = self._pick_default_project(args.get("project_path"))
            res = apply_art_direction_selection(
                self.plugin_root,
                proj,
                art_style=str(args.get("art_style") or ""),
                arch_style=str(args.get("arch_style") or ""),
                scope=str(args.get("scope") or "project"),
                art_direction_path=args.get("art_direction_path"),
                map_id=args.get("map_id"),
                pipeline_rel=args.get("pipeline_path"),
                mix_preset=args.get("mix_preset"),
                update_doc_header=bool(args.get("update_doc_header", False)),
            )
            return {
                "content": [{"type": "text", "text": f"Applied Art Direction ({res['artDirection']['artStyle']} x {res['artDirection']['archStyle']}, scope={res['artDirection']['scope']})"}],
                "structuredContent": res,
            }
        if name == "app_scaffold_map_art_direction":
            proj = self._pick_default_project(args.get("project_path"))
            res = scaffold_map_art_direction(
                self.plugin_root,
                proj,
                art_style=str(args.get("art_style") or ""),
                arch_style=str(args.get("arch_style") or ""),
                scope=str(args.get("scope") or "map"),
                map_id=args.get("map_id"),
                overwrite=bool(args.get("overwrite", False)),
                pipeline_rel=args.get("pipeline_path"),
                mix_preset=args.get("mix_preset"),
                reference_doc_rel=args.get("reference_doc_rel"),
            )
            return {
                "content": [{"type": "text", "text": f"Scaffolded {res['createdRelPath']}"}],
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

        # 7. Mode allowlist guard + Live runner start (0-token `-Mode status`) & log tail read
        r_bad_mode = srv.handle_request({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "app_start_runner", "arguments": {"project_path": str(proj), "mode": "cli; echo pwn"}}})
        assert "error" in r_bad_mode, "Invalid runner mode was not blocked!"
        r_start = srv.handle_request({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "app_start_runner", "arguments": {"project_path": str(proj), "mode": "status"}}})
        assert r_start["result"]["structuredContent"]["ok"] and isinstance(r_start["result"]["structuredContent"]["pid"], int), r_start
        # Wait briefly for `-Mode status` (0-token fast validation) to emit log lines
        for _ in range(30):
            st = get_live_runner_status(proj)
            if not st["alive"] and st["logLines"] >= 3:
                break
            time.sleep(0.2)
        st = get_live_runner_status(proj)
        assert "U3D Live Runner START" in st["logTail"], st

        # 8. Safe stop on finished/idle runner
        r_stop = srv.handle_request({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "app_stop_runner", "arguments": {"project_path": str(proj)}}})
        assert r_stop["result"]["structuredContent"]["ok"] is True

        # 9. Batch queue map requeue (map + plan pipeline)
        _save_json_atomic(proj / "artifacts/dispatch/batch-queue.json", {
            "version": "4.7", "status": "partial_needs_human",
            "maps": [{"mapId": "demo-map", "status": "needs_human", "pipelinePath": "artifacts/dispatch/pipelines/demo-map.pipeline.json"}],
        })
        _save_json_atomic(proj / "artifacts/dispatch/pipelines/plan-demo-map.pipeline.json", {
            "pipelineId": "plan-demo-map", "status": "blocked",
            "steps": [{"stepId": "plan-demo-map", "role": "map-director", "status": "blocked"}],
        })
        r_bm = srv.handle_request({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "app_requeue_batch_map", "arguments": {"project_path": str(proj), "map_id": "demo-map"}}})
        assert r_bm["result"]["structuredContent"]["requeuedMaps"] == ["demo-map"]
        assert _load_json_safe(proj / "artifacts/dispatch/pipelines/plan-demo-map.pipeline.json")["status"] == "queued"

        # 10. Safe inline editing: allow steps/*.md & qa-report.json, block invalid JSON, qa-sandbox, manifest.json & ArtResources
        r_wr_md = srv.handle_request({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "app_write_text_file", "arguments": {"project_path": str(proj), "rel_path": "artifacts/dispatch/steps/s2.md", "content": "# Updated Task\nKeep stairs intact.\n"}}})
        assert r_wr_md["result"]["structuredContent"]["ok"] is True
        r_bad_json = srv.handle_request({"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "app_write_text_file", "arguments": {"project_path": str(proj), "rel_path": "artifacts/dispatch/runs/s2/attempt-01/qa-report.json", "content": "{broken json"}}})
        assert "error" in r_bad_json, "Invalid JSON write was not blocked!"
        r_sb_blk = srv.handle_request({"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": "app_write_text_file", "arguments": {"project_path": str(proj), "rel_path": "artifacts/dispatch/runs/s2/attempt-01/qa-sandbox/evidence/geo.json", "content": "{}"}}})
        assert "error" in r_sb_blk, "qa-sandbox write was not blocked!"
        r_man_blk = srv.handle_request({"jsonrpc": "2.0", "id": 16, "method": "tools/call", "params": {"name": "app_write_text_file", "arguments": {"project_path": str(proj), "rel_path": "Packages/manifest.json", "content": "{}"}}})
        assert "error" in r_man_blk, "Packages/manifest.json write was not blocked!"

        # 11. Step Config update (model/effort override + clear to role default + qa.effort) + DAG cycle rejection
        assert "editorMeta" in sc and "assets" in sc["editorMeta"]["roles"]
        r_sc_ok = srv.handle_request({"jsonrpc": "2.0", "id": 17, "method": "tools/call", "params": {"name": "app_update_step_config", "arguments": {"project_path": str(proj), "step_id": "s2", "patch": {"model": "gemini-4-hydrogen", "effort": "xhigh", "taskPrompt": "Adjust roof slope", "qa": {"effort": "high"}}}}})
        assert r_sc_ok["result"]["structuredContent"]["ok"] is True
        reloaded2 = _load_json_safe(pipe_p)["steps"][1]
        assert reloaded2["effort"] == "xhigh" and reloaded2["model"] == "gemini-4-hydrogen" and reloaded2["qa"]["effort"] == "high"
        # Clearing model/effort back to "" removes override cleanly
        r_sc_clr = srv.handle_request({"jsonrpc": "2.0", "id": 19, "method": "tools/call", "params": {"name": "app_update_step_config", "arguments": {"project_path": str(proj), "step_id": "s2", "patch": {"model": "", "effort": ""}}}})
        assert r_sc_clr["result"]["structuredContent"]["ok"] is True
        reloaded3 = _load_json_safe(pipe_p)["steps"][1]
        assert "model" not in reloaded3 and "effort" not in reloaded3
        r_sc_cyc = srv.handle_request({"jsonrpc": "2.0", "id": 18, "method": "tools/call", "params": {"name": "app_update_step_config", "arguments": {"project_path": str(proj), "step_id": "s1", "patch": {"dependsOn": ["s3"]}}}})
        assert "error" in r_sc_cyc, "DAG cycle in app_update_step_config was not blocked!"

        # 12. Two-Layer Art Direction (dynamic Kit presets, preview, scaffold, persist to pipeline + intake-bundle, path guard)
        _save_json_atomic(proj / "artifacts/intake/demo/intake-bundle.json", {"version": "4.6", "mapId": "demo", "images": []})
        r_ad_list = srv.handle_request({"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "app_list_art_direction_options", "arguments": {"project_path": str(proj), "map_id": "demo"}}})
        ad_opts = r_ad_list["result"]["structuredContent"]
        assert len(ad_opts["artStyles"]) >= 5 and len(ad_opts["archStyles"]) >= 6, ad_opts
        assert ad_opts["activeMapId"] == "demo"
        r_ad_read = srv.handle_request({"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {"name": "app_read_art_direction_doc", "arguments": {"project_path": str(proj), "source": "kit", "rel_path": ad_opts["artStyles"][0]["relPath"]}}})
        assert r_ad_read["result"]["structuredContent"]["editable"] is False and len(r_ad_read["result"]["structuredContent"]["content"]) > 40
        r_ad_esc = srv.handle_request({"jsonrpc": "2.0", "id": 22, "method": "tools/call", "params": {"name": "app_read_art_direction_doc", "arguments": {"project_path": str(proj), "source": "kit", "rel_path": "../../plugin.json"}}})
        assert "error" in r_ad_esc, "Kit preset path escape was not blocked!"
        r_ad_scaf = srv.handle_request({"jsonrpc": "2.0", "id": 23, "method": "tools/call", "params": {"name": "app_scaffold_map_art_direction", "arguments": {"project_path": str(proj), "map_id": "demo", "art_style": "semi_realistic_pbr", "arch_style": "wuxia_nomad_tribal", "scope": "map", "mix_preset": "wuxia_jx3d_signature"}}})
        scaf_res = r_ad_scaf["result"]["structuredContent"]
        assert scaf_res["ok"] and scaf_res["createdRelPath"] == "docs/scenes/demo/art-direction.md"
        scaf_txt = (proj / "docs/scenes/demo/art-direction.md").read_text(encoding="utf-8")
        assert "`semi_realistic_pbr`" in scaf_txt and "`wuxia_nomad_tribal`" in scaf_txt
        assert _load_json_safe(pipe_p)["artDirection"]["archStyle"] == "wuxia_nomad_tribal"
        assert _load_json_safe(proj / "artifacts/intake/demo/intake-bundle.json")["artDirection"]["artDirectionPath"] == "docs/scenes/demo/art-direction.md"
        # Non-overwrite guard
        r_ad_dup = srv.handle_request({"jsonrpc": "2.0", "id": 24, "method": "tools/call", "params": {"name": "app_scaffold_map_art_direction", "arguments": {"project_path": str(proj), "map_id": "demo", "art_style": "anime_cel_toon", "arch_style": "european_medieval", "scope": "map", "overwrite": False}}})
        assert "error" in r_ad_dup, "Existing art-direction.md overwrite guard failed!"
        # Apply project-wide switch + header patch
        r_ad_apply = srv.handle_request({"jsonrpc": "2.0", "id": 25, "method": "tools/call", "params": {"name": "app_apply_art_direction_selection", "arguments": {"project_path": str(proj), "map_id": "demo", "art_style": "handpainted_stylized", "arch_style": "wuxia_jiangnan_town", "scope": "map", "update_doc_header": True}}})
        assert r_ad_apply["result"]["structuredContent"]["docHeaderUpdated"] is True
        scaf_txt2 = (proj / "docs/scenes/demo/art-direction.md").read_text(encoding="utf-8")
        assert "`handpainted_stylized`" in scaf_txt2 and "`wuxia_jiangnan_town`" in scaf_txt2

        # 13. Zero-token Step Breakpoint (`pauseAfter`) + `app_resume_pipeline`
        r_bp_set = srv.handle_request({"jsonrpc": "2.0", "id": 26, "method": "tools/call", "params": {"name": "app_update_step_config", "arguments": {"project_path": str(proj), "step_id": "s2", "patch": {"pauseAfter": True}}}})
        assert r_bp_set["result"]["structuredContent"]["ok"] is True
        assert _load_json_safe(pipe_p)["steps"][1]["pauseAfter"] is True
        p_paused = _load_json_safe(pipe_p)
        p_paused["status"] = "paused_checkpoint"
        p_paused["pausedAtStep"] = "s2"
        _save_json_atomic(pipe_p, p_paused)
        r_res_p = srv.handle_request({"jsonrpc": "2.0", "id": 27, "method": "tools/call", "params": {"name": "app_resume_pipeline", "arguments": {"project_path": str(proj)}}})
        assert r_res_p["result"]["structuredContent"]["pipelineStatus"] == "queued"
        assert _load_json_safe(pipe_p)["status"] == "queued" and "pausedAtStep" not in _load_json_safe(pipe_p)

        # 14. Multi-map per-pipeline run isolation: runs/<pipelineId>/<stepId>/attempt-01 never collides with legacy flat runs/<stepId>/
        pipe_b = proj / "artifacts/dispatch/pipelines/map-b.pipeline.json"
        _save_json_atomic(pipe_b, {
            "pipelineId": "map-b",
            "status": "done",
            "steps": [
                {"stepId": "s2", "role": "level-layout", "dependsOn": [], "status": "done", "qaVerdict": "PASS", "lastAttemptDir": "artifacts/dispatch/runs/map-b/s2/attempt-01"},
                {"stepId": "s3", "role": "level-assembly", "dependsOn": ["s2"], "status": "queued"},
            ],
        })
        (proj / "artifacts/dispatch/runs/map-b/s2/attempt-01").mkdir(parents=True)
        _save_json_atomic(proj / "artifacts/dispatch/runs/map-b/s2/attempt-01/qa-report.json", {"verdict": "PASS", "summary": "Map B clean", "defects": []})
        st_b = collect_project_state(proj, pipeline_rel="artifacts/dispatch/pipelines/map-b.pipeline.json")
        assert len(st_b["runs"].get("s2", [])) == 1 and st_b["runs"]["s2"][0]["qaVerdict"] == "PASS", st_b["runs"]
        assert "map-b/s2/attempt-01" in st_b["runs"]["s2"][0]["relDir"], st_b["runs"]
        # Queued step in map-c sharing stepId 's2' must NOT inherit legacy flat runs/s2/attempt-01
        pipe_c = proj / "artifacts/dispatch/pipelines/map-c.pipeline.json"
        _save_json_atomic(pipe_c, {"pipelineId": "map-c", "status": "queued", "steps": [{"stepId": "s2", "role": "level-layout", "status": "queued"}]})
        st_c = collect_project_state(proj, pipeline_rel="artifacts/dispatch/pipelines/map-c.pipeline.json")
        assert "s2" not in st_c["runs"], f"Map C queued step leaked legacy flat runs: {st_c['runs']}"

    print("PASS u3d_workflow_mcp self-test (14/14 JSON-RPC, live runner, per-pipeline run isolation, batch requeue, inline editor, 2-layer Art Direction, 0-token breakpoints & security checks)")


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
