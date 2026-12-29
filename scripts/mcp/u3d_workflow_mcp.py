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
      * `app_start_runner`         : Launch `run_pipeline.ps1` (status/intake/cli/watch/batch) detached with live log capture.
      * `app_stop_runner`          : Safely stop the Dashboard-launched live runner process tree by recorded PID.
"""
import argparse
import base64
import ctypes
import json
import mimetypes
import os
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
SERVER_VERSION = "4.7.1"
DEFAULT_MCP_PROTOCOL = "2025-06-18"
MAX_IMAGE_BYTES = 3 * 1024 * 1024  # 3 MiB safety cap for base64 transfer
MAX_TEXT_CHARS = 64000
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_TEXT_EXTS = {".md", ".json", ".log", ".txt", ".html"}
ALLOWED_RUNNER_MODES = ("status", "intake", "cli", "watch", "batch")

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


def get_live_runner_status(project_root: Path, steps: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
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
    for s in steps or []:
        if s.get("status") == "running":
            active_step_id = s.get("stepId")
            sdir = project_root / "artifacts/dispatch/runs" / str(active_step_id)
            if sdir.is_dir():
                att_dirs = sorted(p for p in sdir.iterdir() if p.is_dir())
                if att_dirs:
                    latest = att_dirs[-1]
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
    launcher = (plugin_root / "scripts/orchestrator/run_pipeline.ps1").resolve()
    if not launcher.is_file():
        raise FileNotFoundError(f"run_pipeline.ps1 not found at {launcher}")

    cur = get_live_runner_status(project_root)
    if cur["alive"]:
        raise RuntimeError(f"A live runner is already running (PID {cur['pid']}, mode={cur['mode']}). Stop it first.")

    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(launcher),
        "-Mode",
        mode,
        "-ProjectPath",
        str(project_root),
    ]
    resolved_pipe_rel = None
    if pipeline_rel:
        pipe_abs = (project_root / pipeline_rel).resolve()
        if not _is_within(pipe_abs, project_root) or not pipe_abs.is_file():
            raise FileNotFoundError(f"Pipeline file not found within project: {pipeline_rel}")
        cmd.extend(["-PipelinePath", str(pipe_abs)])
        resolved_pipe_rel = pipe_abs.relative_to(project_root).as_posix()
    if allow_all_tools and mode in ("cli", "watch", "batch"):
        cmd.append("-AllowAllTools")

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

        popen_kwargs: Dict[str, Any] = {
            "cwd": str(project_root),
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
                        ref_files.append({
                            "name": f.name,
                            "relPath": rel,
                            "isImage": True,
                            "sizeBytes": f.stat().st_size,
                            "tag": tag,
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
                "refImages": ref_files,
                "builderStderrPath": b_stderr.relative_to(project_root).as_posix() if b_stderr.is_file() and b_stderr.stat().st_size > 0 else None,
                "qaStderrPath": q_stderr.relative_to(project_root).as_posix() if q_stderr.is_file() and q_stderr.stat().st_size > 0 else None,
            })
        # Most recent attempt first for easy inspection
        out[sdir.name] = list(reversed(attempts))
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
        found.append({
            "name": rp.name,
            "relPath": rel,
            "isImage": True,
            "sizeBytes": rp.stat().st_size,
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
    runs_map = _collect_runs(project_root)

    # Enrich steps with resolved lock, effective dependsOn & related turnaround/ref images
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
        "liveRunner": get_live_runner_status(project_root, enriched_steps),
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
            {
                "name": "app_start_runner",
                "title": "Start Live CLI Runner",
                "description": "App-only tool: start run_pipeline.ps1 (status/intake/cli/watch/batch) in background with live log capture.",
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

    print("PASS u3d_workflow_mcp self-test (9/9 JSON-RPC, live runner, batch requeue & security checks)")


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
