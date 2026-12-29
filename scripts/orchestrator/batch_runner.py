#!/usr/bin/env python3
"""
Unity Agent Workflow v4.7 -- Multi-Map Batch Queue & Overnight Safety Runner (`batch_runner.py`).

Orchestrates multiple maps from `<project>/inbox/<mapId>/` and `<project>/artifacts/dispatch/batch-queue.json`:
  1. Auto-Intake: Scans `<project>/inbox/*` via `intake_map_folder.py` so dropped folders join the queue.
  2. Quota Circuit Breaker: Checks `agy usage --json` before each map/phase; pauses cleanly (`paused_quota`)
     if remaining weekly quota drops below `minWeeklyQuotaPct` (default: 10).
  3. Two Checkpoint Modes:
     - `supervised`       : Plans via `map-director`, then stops at `awaiting_hc0` (or runs pipeline with human checkpoints).
     - `unattended-batch` : Plans via `map-director`, executes `<mapId>.pipeline.json` via `watch_dispatch.ps1 -Once`,
                            auto-registers `reusable: true` Blender assets into `Assets/_AI_Generated/Shared/`.
  4. Per-Map Fault Isolation: If Map N fails (`qa_failed`/`needs_human`/`failed`), freezes ONLY Map N,
     emits `<project>/artifacts/qa-runs/<mapId>/review-summary.html`, and automatically advances to Map N+1.
"""
import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
KIT_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(KIT_ROOT / "scripts" / "python"))
sys.path.insert(0, str(SCRIPT_DIR))

import dag_scheduler  # type: ignore  # noqa: E402
import intake_map_folder  # type: ignore  # noqa: E402
import register_shared_asset  # type: ignore  # noqa: E402


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _save_json_atomic(path: Path, data: Any) -> None:
    import time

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
    # Fallback for transient Windows reader locks (e.g. MCP Dashboard / AV polling)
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


def resolve_agy_executable(agy_bin: Optional[str] = None) -> Optional[str]:
    """Locate `agy` binary via explicit arg, AGY_BIN env, PATH, or Windows %LOCALAPPDATA%\\agy\\bin\\agy.exe."""
    candidates = [agy_bin, os.environ.get("AGY_BIN"), shutil.which("agy")]
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(str(Path(local_app) / "agy" / "bin" / "agy.exe"))
    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(Path(cand).resolve())
    return None


def parse_weekly_quota_pct(data: Dict[str, Any]) -> Optional[float]:
    """Parse remaining Gemini weekly quota percentage (0..100) from real `agy usage --json` or flat schemas."""
    if not isinstance(data, dict):
        return None
    # 1. Real `agy usage --json` schema: command.data.groups[].buckets[]
    cmd_obj = data.get("command")
    cmd_data = cmd_obj.get("data") if isinstance(cmd_obj, dict) else None
    groups = cmd_data.get("groups") if isinstance(cmd_data, dict) else None
    if isinstance(groups, list):
        fallback_weekly: Optional[float] = None
        for grp in groups:
            if not isinstance(grp, dict):
                continue
            gname = str(grp.get("name") or "").lower()
            is_gemini = "gemini" in gname
            for b in grp.get("buckets") or []:
                if not isinstance(b, dict):
                    continue
                bid = str(b.get("id") or "").lower()
                bwin = str(b.get("window") or "").lower()
                frac = b.get("remaining_fraction")
                if not isinstance(frac, (int, float)):
                    continue
                pct = max(0.0, min(100.0, float(frac) * 100.0))
                if bid == "gemini-weekly" or (is_gemini and bwin == "weekly"):
                    return round(pct, 2)
                if bwin == "weekly" and fallback_weekly is None:
                    fallback_weekly = round(pct, 2)
        if fallback_weekly is not None:
            return fallback_weekly

    # 2. Flat/legacy fallback schemas
    for key in ("weeklyRemainingPct", "weekly_remaining_pct", "remainingWeeklyPct"):
        if key in data and isinstance(data[key], (int, float)):
            return float(data[key])
    weekly = data.get("weekly") if isinstance(data.get("weekly"), dict) else None
    if weekly:
        for key in ("remainingPct", "remaining_pct"):
            if key in weekly and isinstance(weekly[key], (int, float)):
                return float(weekly[key])
        used = weekly.get("usedPct", weekly.get("used_pct"))
        if isinstance(used, (int, float)):
            return max(0.0, 100.0 - float(used))
    return None


def check_weekly_quota_pct(agy_bin: Optional[str] = None) -> Optional[float]:
    """Query `agy usage --json` and return remaining weekly quota percentage (0..100), or None if unavailable."""
    exe = resolve_agy_executable(agy_bin)
    if not exe:
        return None
    try:
        proc = subprocess.run([exe, "usage", "--json"], capture_output=True, text=True, timeout=15)
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        return parse_weekly_quota_pct(json.loads(proc.stdout))
    except Exception:
        return None


def generate_review_summary_html(project_path: Path, map_id: str, pipe_doc: Dict[str, Any]) -> Path:
    """Emit `<project>/artifacts/qa-runs/<mapId>/review-summary.html` for a halted/failed map."""
    out_path = project_path / "artifacts" / "qa-runs" / map_id / "review-summary.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows: List[str] = []
    for s in pipe_doc.get("steps") or []:
        sid = html.escape(str(s.get("stepId", "")))
        role = html.escape(str(s.get("role", "")))
        st = html.escape(str(s.get("status", "queued")))
        qa = html.escape(str(s.get("qaVerdict", "-")))
        summary = html.escape(str(s.get("qaSummary") or s.get("builderError") or ""))
        color = "#1f7a3e" if st == "done" else ("#b42318" if st in ("qa_failed", "failed", "needs_human") else "#8a5a00")
        rows.append(
            f"<tr><td><code>{sid}</code></td><td>{role}</td>"
            f"<td style='color:{color};font-weight:600'>{st}</td><td>{qa}</td><td>{summary}</td></tr>"
        )
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Review Summary — {html.escape(map_id)}</title>
<style>body{{font-family:Segoe UI,system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#111}}
table{{width:100%;border-collapse:collapse;margin-top:12px}}th,td{{border:1px solid #ddd;padding:8px 10px;text-align:left;font-size:14px}}
th{{background:#f4f6f8}}</style></head><body>
<h1>Map Batch Review Summary: {html.escape(map_id)}</h1>
<p><strong>Pipeline:</strong> {html.escape(str(pipe_doc.get('pipelineId', map_id)))} |
<strong>Status:</strong> {html.escape(str(pipe_doc.get('status', 'unknown')))} |
<strong>Generated:</strong> {_utc_now()}</p>
<table><thead><tr><th>Step ID</th><th>Role</th><th>Status</th><th>QA</th><th>Summary / Error</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></body></html>
"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def _auto_register_reusable_assets(project_path: Path, map_id: str, pipe_doc: Dict[str, Any]) -> int:
    count = 0
    for s in pipe_doc.get("steps") or []:
        if s.get("status") != "done" or not s.get("reusable"):
            continue
        asset_id = str(s.get("assetId") or s.get("stepId") or "").strip()
        src_rel = str(s.get("assetSourceDir") or f"Assets/_AI_Generated/Maps/{map_id}/UniqueAssets/{asset_id}")
        src_abs = project_path / src_rel
        if src_abs.is_dir():
            tags = s.get("tags") if isinstance(s.get("tags"), list) else [str(s.get("role", "asset"))]
            register_shared_asset.register_shared_asset(
                project_path, asset_id, src_abs, map_id, [str(t) for t in tags]
            )
            count += 1
    return count


def _default_cli_pipeline_executor(project_path: Path, pipeline_path: Path, allow_all_tools: bool) -> Tuple[int, Dict[str, Any]]:
    par_runner = KIT_ROOT / "scripts" / "orchestrator" / "runners" / "parallel_cli_runner.py"
    if par_runner.is_file():
        cmd = [
            sys.executable, "-B", str(par_runner),
            "--project", str(project_path),
            "--pipeline", str(pipeline_path),
        ]
        if allow_all_tools:
            cmd.append("--allow-all-tools")
    else:
        watcher = KIT_ROOT / "scripts" / "orchestrator" / "runners" / "watch_dispatch.ps1"
        cmd = [
            "powershell", "-NoLogo", "-ExecutionPolicy", "Bypass",
            "-File", str(watcher),
            "-ProjectPath", str(project_path),
            "-PipelinePath", str(pipeline_path),
            "-Once",
        ]
        if allow_all_tools:
            cmd.append("-AllowAllTools")
    proc = subprocess.run(cmd)
    doc = json.loads(pipeline_path.read_text(encoding="utf-8-sig")) if pipeline_path.is_file() else {"status": "failed"}
    return proc.returncode, doc


def run_batch_queue(
    project_path: Path,
    queue_path: Optional[Path] = None,
    allow_all_tools: bool = False,
    quota_checker: Optional[Callable[[], Optional[float]]] = None,
    pipeline_executor: Optional[Callable[[Path, Path, bool], Tuple[int, Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    project_path = project_path.resolve()
    qpath = queue_path or (project_path / "artifacts" / "dispatch" / "batch-queue.json")
    if qpath.is_file():
        qdoc = json.loads(qpath.read_text(encoding="utf-8-sig"))
    else:
        qdoc = {
            "version": "4.7",
            "mode": "supervised",
            "minWeeklyQuotaPct": 10,
            "autoIntakeInbox": True,
            "maps": [],
        }

    # 1. Auto-Intake any new map folders in `<project>/inbox/`
    if qdoc.get("autoIntakeInbox", True):
        inbox_root = project_path / "inbox"
        if inbox_root.is_dir():
            existing_ids = {m.get("mapId") for m in qdoc.get("maps", [])}
            for child in sorted(inbox_root.iterdir()):
                if not child.is_dir() or child.name.startswith("."):
                    continue
                slug = intake_map_folder._slugify(child.name)
                if slug not in existing_ids:
                    try:
                        res = intake_map_folder.intake_map_folder(project_path, child, update_queue=False)
                        qdoc.setdefault("maps", []).append({
                            "mapId": res["mapId"],
                            "status": "queued",
                            "intakeBundle": res["bundlePath"],
                            "planTaskFile": res["planTaskPath"],
                            "pipelinePath": f"artifacts/dispatch/pipelines/{res['mapId']}.pipeline.json",
                            "addedAt": _utc_now(),
                        })
                        existing_ids.add(res["mapId"])
                    except ValueError:
                        pass
            _save_json_atomic(qpath, qdoc)

    mode = str(qdoc.get("mode") or "supervised")
    min_quota = float(qdoc.get("minWeeklyQuotaPct", 10))
    q_fn = quota_checker or check_weekly_quota_pct
    exec_fn = pipeline_executor or _default_cli_pipeline_executor

    qdoc["status"] = "running"
    qdoc["lastRunAt"] = _utc_now()
    _save_json_atomic(qpath, qdoc)

    paused_quota = False
    for m in qdoc.get("maps", []):
        st = str(m.get("status") or "queued")
        if st in ("done", "needs_human", "awaiting_hc0"):
            continue

        # 2. Quota Circuit Breaker before starting a map
        rem_pct = q_fn()
        if rem_pct is not None and rem_pct < min_quota:
            m["status"] = "paused_quota"
            m["quotaRemainingPct"] = rem_pct
            paused_quota = True
            _save_json_atomic(qpath, qdoc)
            break

        map_id = str(m["mapId"])
        pipe_rel = str(m.get("pipelinePath") or f"artifacts/dispatch/pipelines/{map_id}.pipeline.json")
        pipe_abs = project_path / pipe_rel

        # 3. Auto-Planning via `map-director` if pipeline.json does not exist yet
        if not pipe_abs.is_file():
            plan_pipe_abs = project_path / "artifacts" / "dispatch" / "pipelines" / f"plan-{map_id}.pipeline.json"
            plan_doc = {
                "version": "4.7",
                "pipelineId": f"plan-{map_id}",
                "projectPath": str(project_path),
                "status": "queued",
                "maxQaRetries": 2,
                "steps": [
                    {
                        "stepId": f"plan-{map_id}",
                        "role": "map-director",
                        "resourceLock": "none",
                        "dependsOn": [],
                        "taskFile": m.get("planTaskFile") or f"artifacts/dispatch/steps/plan-{map_id}.md",
                        "status": "queued",
                        "qa": {
                            "qaRole": "qa-setup",
                            "refFiles": [],
                            "evidenceFiles": [f"artifacts/qa-runs/{map_id}/setup-audit.json"],
                            "staticOnlyNote": True,
                        },
                    }
                ],
            }
            _save_json_atomic(plan_pipe_abs, plan_doc)
            m["status"] = "planning"
            _save_json_atomic(qpath, qdoc)
            _, plan_res = exec_fn(project_path, plan_pipe_abs, allow_all_tools)
            if plan_res.get("status") != "done" or not pipe_abs.is_file():
                m["status"] = "needs_human"
                m["reviewSummary"] = generate_review_summary_html(project_path, map_id, plan_res).relative_to(project_path).as_posix()
                _save_json_atomic(qpath, qdoc)
                continue
            # Validate generated DAG (0-token fail-fast before supervised HC-0 or unattended execution)
            try:
                gen_pipe = json.loads(pipe_abs.read_text(encoding="utf-8-sig"))
                dag_ok, dag_errs, _ = dag_scheduler.validate_dag(gen_pipe.get("steps") or [])
            except Exception as exc:
                dag_ok, dag_errs = False, [f"Invalid JSON in {pipe_rel}: {exc}"]
            if not dag_ok:
                m["status"] = "needs_human"
                m["lastPipelineStatus"] = "invalid_dag"
                m["reviewSummary"] = generate_review_summary_html(
                    project_path,
                    map_id,
                    {"pipelineId": map_id, "status": "invalid_dag", "steps": [{"stepId": f"plan-{map_id}", "role": "map-director", "status": "failed", "qaVerdict": "FAIL", "builderError": "; ".join(dag_errs)}]},
                ).relative_to(project_path).as_posix()
                _save_json_atomic(qpath, qdoc)
                continue
            if mode == "supervised":
                m["status"] = "awaiting_hc0"
                _save_json_atomic(qpath, qdoc)
                continue

        # 4. Execute map pipeline (with fault isolation)
        m["status"] = "running"
        m["startedAt"] = _utc_now()
        _save_json_atomic(qpath, qdoc)

        _, pipe_res = exec_fn(project_path, pipe_abs, allow_all_tools)
        final_st = str(pipe_res.get("status") or "failed")
        if final_st == "done":
            m["status"] = "done"
            m["sharedAssetsRegistered"] = _auto_register_reusable_assets(project_path, map_id, pipe_res)
        else:
            m["status"] = "needs_human"
            m["lastPipelineStatus"] = final_st
            m["reviewSummary"] = generate_review_summary_html(project_path, map_id, pipe_res).relative_to(project_path).as_posix()
        m["finishedAt"] = _utc_now()
        _save_json_atomic(qpath, qdoc)

    map_statuses = [m.get("status") for m in qdoc.get("maps", [])]
    if paused_quota:
        qdoc["status"] = "paused_quota"
    elif map_statuses and all(s == "done" for s in map_statuses):
        qdoc["status"] = "done"
    elif any(s == "awaiting_hc0" for s in map_statuses):
        qdoc["status"] = "awaiting_hc0"
    elif any(s == "needs_human" for s in map_statuses):
        qdoc["status"] = "partial_needs_human"
    else:
        qdoc["status"] = "idle"
    qdoc["finishedAt"] = _utc_now()
    _save_json_atomic(qpath, qdoc)
    return qdoc


def self_test() -> None:
    import struct
    with tempfile.TemporaryDirectory(prefix="u3d-batch-test-") as tmp:
        proj = Path(tmp)
        png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1024, 1024) + b"\x00" * 16

        # Drop 2 maps into inbox/
        for mid in ("map-alpha", "map-beta"):
            d = proj / "inbox" / mid
            d.mkdir(parents=True)
            (d / "01-overview.png").write_bytes(png)
            # Pre-create pipelines so we test fault isolation + shared asset registration directly
            p = proj / "artifacts" / "dispatch" / "pipelines" / f"{mid}.pipeline.json"
            _save_json_atomic(p, {
                "version": "4.7",
                "pipelineId": mid,
                "status": "queued",
                "steps": [
                    {
                        "stepId": f"hero-{mid}",
                        "role": "blender-asset",
                        "dependsOn": [],
                        "reusable": True,
                        "assetId": f"PF_{mid}",
                        "status": "queued",
                    }
                ],
            })
        # Create reusable asset output for map-beta
        src_b = proj / "Assets/_AI_Generated/Maps/map-beta/UniqueAssets/PF_map-beta"
        src_b.mkdir(parents=True)
        (src_b / "PF_map-beta.fbx").write_bytes(b"FBX")

        # Test 1: Quota Circuit Breaker pauses cleanly when remaining < 10%
        q1 = run_batch_queue(proj, quota_checker=lambda: 5.0)
        assert q1["status"] == "paused_quota" and q1["maps"][0]["status"] == "paused_quota", q1

        # Reset queue for Test 2: Map-alpha fails -> review-summary.html emitted -> Map-beta STILL runs & finishes done!
        qpath = proj / "artifacts/dispatch/batch-queue.json"
        qdoc = json.loads(qpath.read_text(encoding="utf-8"))
        qdoc["mode"] = "unattended-batch"
        for m in qdoc["maps"]:
            m["status"] = "queued"
        _save_json_atomic(qpath, qdoc)

        def mock_exec(p_root: Path, pipe_p: Path, _allow: bool) -> Tuple[int, Dict[str, Any]]:
            doc = json.loads(pipe_p.read_text(encoding="utf-8"))
            if doc["pipelineId"] == "map-alpha":
                doc["status"] = "qa_failed"
                doc["steps"][0]["status"] = "qa_failed"
                doc["steps"][0]["qaVerdict"] = "FAIL"
                doc["steps"][0]["qaSummary"] = "Mock visual defect"
                return 3, doc
            doc["status"] = "done"
            doc["steps"][0]["status"] = "done"
            doc["steps"][0]["qaVerdict"] = "PASS"
            return 0, doc

        q2 = run_batch_queue(proj, quota_checker=lambda: 82.0, pipeline_executor=mock_exec)
        by_id = {m["mapId"]: m for m in q2["maps"]}
        assert by_id["map-alpha"]["status"] == "needs_human", by_id
        assert (proj / by_id["map-alpha"]["reviewSummary"]).is_file(), by_id
        assert by_id["map-beta"]["status"] == "done" and by_id["map-beta"]["sharedAssetsRegistered"] == 1, by_id
        assert (proj / "Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json").is_file()

        # Test 3: Real `agy usage --json` schema parsing
        real_usage = {
            "command": {
                "name": "usage",
                "data": {
                    "groups": [
                        {"name": "Gemini Models", "buckets": [{"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.425}, {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0.80}]},
                        {"name": "Claude and GPT models", "buckets": [{"id": "3p-weekly", "window": "weekly", "remaining_fraction": 1.0}]},
                    ]
                },
            }
        }
        assert parse_weekly_quota_pct(real_usage) == 42.5, parse_weekly_quota_pct(real_usage)

    print("PASS batch_runner self-test (auto-intake + quota-breaker + real-usage-parse + fault-isolation + shared-register)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity Agent Workflow v4.7 Multi-Map Batch Queue Runner")
    parser.add_argument("--project", type=Path, help="Unity project root")
    parser.add_argument("--queue", type=Path, help="Optional path to batch-queue.json")
    parser.add_argument("--allow-all-tools", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.project:
        parser.error("--project is required unless --self-test is set.")
    out = run_batch_queue(args.project, args.queue, allow_all_tools=bool(args.allow_all_tools))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
