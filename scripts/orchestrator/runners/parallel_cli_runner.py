#!/usr/bin/env python3
"""
Unity Agent Workflow v4.7 -- Hybrid Parallel CLI DAG Runner (`parallel_cli_runner.py`).

100% pure Python stdlib. Executes any v4.5/v4.7 `pipeline.json` in true parallel
work-stealing waves from the CLI & Dashboard (matching AGY UI `run_workflow` concurrency):
  - Shares `scripts/orchestrator/dag_scheduler.py` (`validate_dag`, `resolve_step_lock`,
    `run_dag_async`, `mark_blocked_dependents`) for 100% UI/CLI parity.
  - Enforces `maxParallel` (default 3), `maxBlenderParallel` (default 2), and
    single-process `unity` lock (auto-upgrading `blender-asset` steps with `unity-study*`
    evidence to `unity` lock).
  - Delegates each individual step to `runners/watch_dispatch.ps1 -Once` via an isolated
    single-step worker manifest (`runs/<stepId>/.worker-pipeline.json`), preserving 100%
    of Builder prompts, Unity preflight, Image Handshake, 0-token Pre-QA, 6-layer Blind
    QA Sandbox, and auto-retry with ZERO code duplication and ZERO file contention.
  - Updates the real `pipeline.json` atomically ONLY when a step actually acquires its
    execution slots (`status = "running"`) or finishes, so the Dashboard DAG lights up
    the exact active parallel branches in real time.
"""
import argparse
import asyncio
import copy
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

RUNNER_DIR = Path(__file__).resolve().parent
ORCH_ROOT = RUNNER_DIR.parent
KIT_ROOT = ORCH_ROOT.parent.parent
WATCHER_PS1 = RUNNER_DIR / "watch_dispatch.ps1"
ROLES_JSON = ORCH_ROOT / "config" / "roles.json"

if str(ORCH_ROOT) not in sys.path:
    sys.path.insert(0, str(ORCH_ROOT))

import dag_scheduler  # noqa: E402

STEP_MERGE_FIELDS = (
    "status",
    "startedAt",
    "finishedAt",
    "lastAttemptDir",
    "resultFile",
    "builderStatus",
    "builderModel",
    "builderEffort",
    "builderDurationSeconds",
    "builderError",
    "qaVerdict",
    "qaModel",
    "qaReportFile",
    "qaSandboxDir",
    "qaSummary",
    "qaFailCount",
    "qaNextAction",
    "blockedBy",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", raw or "step")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    last_err: Optional[Exception] = None
    for attempt in range(12):
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
            return
        except (PermissionError, OSError) as exc:
            last_err = exc
            time.sleep(0.04 * (attempt + 1))
    try:
        path.write_text(payload, encoding="utf-8")
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    if last_err is not None and not path.is_file():
        raise last_err


def _load_roles_cfg() -> Dict[str, Any]:
    if ROLES_JSON.is_file():
        try:
            doc = _load_json(ROLES_JSON)
            if isinstance(doc, dict):
                return doc
        except Exception:
            pass
    return {}


def _status_to_exit_code(status: str) -> int:
    if status == "done":
        return 0
    if status == "needs_human":
        return 4
    if status == "qa_failed":
        return 3
    if status == "blocked":
        return 2
    return 1


def _build_worker_manifest(pipe_doc: Dict[str, Any], step: Dict[str, Any], project_path: Path) -> Dict[str, Any]:
    """Create a self-contained single-step pipeline JSON for an isolated watch_dispatch.ps1 worker."""
    step_copy = copy.deepcopy(step)
    step_copy["status"] = "queued"
    step_copy["dependsOn"] = []
    step_copy.pop("blockedBy", None)

    worker: Dict[str, Any] = {
        "version": pipe_doc.get("version", "4.7"),
        "pipelineId": f"{pipe_doc.get('pipelineId', 'pipeline')}__{step_copy.get('stepId', 'step')}",
        "projectPath": str(pipe_doc.get("projectPath") or project_path),
        "status": "queued",
        "steps": [step_copy],
    }
    for key in ("maxQaRetries", "autoRetryOnQaFail", "model", "qaModel", "timeout", "extraAddDirs", "imageGenMode"):
        if key in pipe_doc and pipe_doc[key] is not None:
            worker[key] = copy.deepcopy(pipe_doc[key])
    return worker


async def _default_step_subprocess(
    project_path: Path,
    worker_manifest: Path,
    step_id: str,
    allow_all_tools: bool,
    clean_qa_sandbox: bool,
    active_procs: List[asyncio.subprocess.Process],
) -> Tuple[int, Dict[str, Any]]:
    cmd = [
        "powershell",
        "-NoLogo",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(WATCHER_PS1),
        "-ProjectPath",
        str(project_path),
        "-PipelinePath",
        str(worker_manifest),
        "-Once",
    ]
    if allow_all_tools:
        cmd.append("-AllowAllTools")
    if clean_qa_sandbox:
        cmd.append("-CleanQaSandbox")

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(project_path),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    active_procs.append(proc)
    try:
        assert proc.stdout is not None
        while True:
            raw_line = await proc.stdout.readline()
            if not raw_line:
                break
            text = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            if text:
                # Avoid printing redundant startup banner lines from every worker
                if text.startswith("====") or text.startswith(" Unity Agent Workflow") or text.startswith(" Kit Root") or text.startswith(" Project Path") or text.startswith(" agy CLI") or text.startswith(" Python CLI") or text.startswith(" Blender CLI") or text.startswith(" QA Runs Root") or text.startswith(" Watch Files") or text.startswith(" Press Ctrl+C"):
                    continue
                print(f"[{step_id}] {text}", flush=True)
        rc = await proc.wait()
    finally:
        if proc in active_procs:
            active_procs.remove(proc)

    result_step: Dict[str, Any] = {}
    if worker_manifest.is_file():
        try:
            wdoc = _load_json(worker_manifest)
            if isinstance(wdoc, dict) and isinstance(wdoc.get("steps"), list) and wdoc["steps"]:
                result_step = wdoc["steps"][0]
        except Exception as exc:
            result_step = {"status": "failed", "builderError": f"Failed to parse worker result: {exc}"}
    if not result_step.get("status") or result_step.get("status") in ("queued", "running"):
        result_step["status"] = "done" if rc == 0 else "failed"
    return rc, result_step


async def run_parallel_pipeline(
    project_path: Path,
    pipeline_path: Path,
    allow_all_tools: bool = False,
    clean_qa_sandbox: bool = False,
    max_parallel: Optional[int] = None,
    max_blender_parallel: Optional[int] = None,
    stagger_seconds: Optional[float] = None,
    step_runner: Optional[Callable[[Dict[str, Any], Path], Awaitable[Tuple[int, Dict[str, Any]]]]] = None,
) -> Tuple[int, Dict[str, Any]]:
    project_path = project_path.resolve()
    pipeline_path = pipeline_path.resolve()
    if not pipeline_path.is_file():
        raise FileNotFoundError(f"Pipeline file not found: {pipeline_path}")

    pipe_doc = _load_json(pipeline_path)
    if not isinstance(pipe_doc, dict) or not isinstance(pipe_doc.get("steps"), list):
        raise ValueError(f"Invalid pipeline JSON: {pipeline_path}")

    pipe_status = str(pipe_doc.get("status") or "")
    if pipe_status not in ("queued", "running", "pending"):
        print(f"[parallel-cli] Pipeline '{pipe_doc.get('pipelineId')}' status is '{pipe_status}' (not queued/running/pending) -> exiting.", flush=True)
        return 0, pipe_doc

    roles_cfg = _load_roles_cfg()
    roles_map = roles_cfg.get("roles") if isinstance(roles_cfg.get("roles"), dict) else {}

    eff_max_par = int(max_parallel if max_parallel is not None else pipe_doc.get("maxParallel", roles_cfg.get("defaultMaxParallel", 3)))
    eff_max_bl = int(max_blender_parallel if max_blender_parallel is not None else pipe_doc.get("maxBlenderParallel", roles_cfg.get("defaultMaxBlenderParallel", 2)))
    eff_stagger = float(stagger_seconds if stagger_seconds is not None else pipe_doc.get("staggerSeconds", roles_cfg.get("defaultStaggerSeconds", 3.0)))
    fail_policy = str(pipe_doc.get("failPolicy") or roles_cfg.get("defaultFailPolicy") or "cancel-dependents")

    # Recover any orphaned 'running' steps (and normalize 'pending' -> 'queued')
    recovered: List[str] = []
    for s in pipe_doc["steps"]:
        st = str(s.get("status") or "")
        if st == "running":
            s["status"] = "queued"
            recovered.append(str(s.get("stepId")))
        elif st in ("", "pending"):
            s["status"] = "queued"
    if recovered:
        print(f"[parallel-cli] Recovered stale 'running' step(s) -> queued: {', '.join(recovered)}", flush=True)

    ok, errs, deps = dag_scheduler.validate_dag(pipe_doc["steps"])
    if not ok:
        raise ValueError("Invalid DAG: " + "; ".join(errs))

    pipe_id = str(pipe_doc.get("pipelineId") or pipeline_path.stem)
    print(
        f"============================================================\n"
        f" Unity Agent Workflow v4.7 -- Hybrid Parallel CLI DAG Runner\n"
        f" Pipeline : {pipe_id} ({len(pipe_doc['steps'])} steps)\n"
        f" Project  : {project_path}\n"
        f" Pools    : maxParallel={eff_max_par}, maxBlenderParallel={eff_max_bl}, unityLock=1, stagger={eff_stagger}s\n"
        f"============================================================",
        flush=True,
    )

    # Maintain an authoritative persisted copy (`persisted_doc`) so queued overflow steps
    # waiting on semaphores stay `"queued"` on disk instead of flipping prematurely to `"running"`.
    persisted_doc = copy.deepcopy(pipe_doc)
    persisted_doc["status"] = "running"
    persisted_doc["runner"] = "cli-parallel-dag"
    persisted_doc["startedAt"] = _utc_now()
    _save_json_atomic(pipeline_path, persisted_doc)

    persisted_by_id: Dict[str, Dict[str, Any]] = {str(s["stepId"]): s for s in persisted_doc["steps"]}
    scheduler_steps = copy.deepcopy(pipe_doc["steps"])
    persist_lock = asyncio.Lock()
    stagger_lock = asyncio.Lock()
    last_launch_mono = [0.0]
    active_procs: List[asyncio.subprocess.Process] = []

    async def _persist_now() -> None:
        async with persist_lock:
            _save_json_atomic(pipeline_path, persisted_doc)

    async def _executor(step: Dict[str, Any], unity_lock: asyncio.Lock) -> str:
        sid = str(step["stepId"])
        rlock, pool = dag_scheduler.resolve_step_lock(step, roles_map)

        async def _run_body() -> str:
            # Stagger real process spawns right after acquiring slots (prevents API burst spikes)
            if eff_stagger > 0:
                async with stagger_lock:
                    now = time.monotonic()
                    if last_launch_mono[0] > 0:
                        wait = eff_stagger - (now - last_launch_mono[0])
                        if wait > 0:
                            await asyncio.sleep(wait)
                    last_launch_mono[0] = time.monotonic()

            # Mark ONLY actively executing step as 'running' in persisted pipeline.json
            pstep = persisted_by_id[sid]
            pstep["status"] = "running"
            pstep["startedAt"] = _utc_now()
            await _persist_now()
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [parallel-cli] START {sid} (role={step.get('role')}, pool={pool}, lock={rlock})", flush=True)

            runs_step_dir = project_path / "artifacts" / "dispatch" / "runs" / _safe_id(sid)
            runs_step_dir.mkdir(parents=True, exist_ok=True)
            worker_manifest = runs_step_dir / ".worker-pipeline.json"
            _save_json_atomic(worker_manifest, _build_worker_manifest(persisted_doc, pstep, project_path))

            if step_runner is not None:
                _, res_step = await step_runner(copy.deepcopy(pstep), worker_manifest)
            else:
                _, res_step = await _default_step_subprocess(
                    project_path,
                    worker_manifest,
                    sid,
                    allow_all_tools=allow_all_tools,
                    clean_qa_sandbox=clean_qa_sandbox,
                    active_procs=active_procs,
                )

            try:
                worker_manifest.unlink(missing_ok=True)
            except OSError:
                pass

            final_st = str(res_step.get("status") or "failed")
            for k in STEP_MERGE_FIELDS:
                if k in res_step and res_step[k] is not None:
                    pstep[k] = res_step[k]
            pstep["status"] = final_st
            if final_st != "done" and fail_policy == "cancel-dependents":
                dag_scheduler.mark_blocked_dependents(persisted_doc["steps"], deps, sid)
            await _persist_now()
            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] [parallel-cli] DONE  {sid} -> {final_st} "
                f"(qa={pstep.get('qaVerdict', '-')}, dur={pstep.get('builderDurationSeconds', '-')})",
                flush=True,
            )
            return final_st

        if rlock == "unity":
            async with unity_lock:
                return await _run_body()
        return await _run_body()

    try:
        overall, statuses = await dag_scheduler.run_dag_async(
            scheduler_steps,
            roles_map=roles_map,
            executor=_executor,
            max_parallel=eff_max_par,
            max_blender_parallel=eff_max_bl,
            stagger_seconds=0.0,  # handled inside _executor after semaphore acquire
            fail_policy=fail_policy,
        )
    except BaseException:
        # Cleanly terminate any in-flight child PowerShell workers on cancel/interrupt
        for p in list(active_procs):
            try:
                p.terminate()
            except Exception:
                pass
        raise

    # Sync any blocked_by_dep statuses from scheduler back to persisted_doc
    for s_sched in scheduler_steps:
        sid = str(s_sched["stepId"])
        if s_sched.get("status") == "blocked_by_dep" and persisted_by_id[sid].get("status") in ("queued", "pending"):
            persisted_by_id[sid]["status"] = "blocked_by_dep"
            if s_sched.get("blockedBy"):
                persisted_by_id[sid]["blockedBy"] = s_sched["blockedBy"]

    if any(v == "blocked" for v in statuses.values()) and overall == "failed":
        overall = "blocked"

    exit_code = _status_to_exit_code(overall)
    persisted_doc["status"] = overall
    persisted_doc["exitCode"] = exit_code
    persisted_doc["finishedAt"] = _utc_now()
    await _persist_now()

    print(f"[{datetime.now().strftime('%H:%M:%S')}] [parallel-cli] Finished pipeline {pipe_id} -> {overall} (exitCode={exit_code})", flush=True)
    return exit_code, persisted_doc


async def _self_test_async() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-parcli-test-") as tmp:
        proj = Path(tmp)
        pipe_p = proj / "artifacts/dispatch/pipeline.json"
        # 1 setup (done) -> 3 blender-asset (parallel, maxBlender=2) + 1 unity shader (parallel with blender) -> 1 assembly
        # Plus include a stale 'running' step to prove startup recovery!
        _save_json_atomic(pipe_p, {
            "version": "4.7",
            "pipelineId": "parcli-selftest",
            "status": "queued",
            "maxParallel": 3,
            "maxBlenderParallel": 2,
            "staggerSeconds": 0.0,
            "steps": [
                {"stepId": "s0-setup", "role": "scene-setup", "dependsOn": [], "status": "done", "qaVerdict": "PASS"},
                {"stepId": "s1-bl-a", "role": "blender-asset", "resourceLock": "none", "dependsOn": ["s0-setup"], "status": "running"},
                {"stepId": "s2-bl-b", "role": "blender-asset", "resourceLock": "none", "dependsOn": ["s0-setup"], "status": "queued"},
                {"stepId": "s3-bl-c", "role": "blender-asset", "resourceLock": "none", "dependsOn": ["s0-setup"], "status": "queued"},
                {"stepId": "s4-shader", "role": "shader-lookdev-birp", "resourceLock": "unity", "dependsOn": ["s0-setup"], "status": "queued"},
                {"stepId": "s5-assembly", "role": "level-assembly", "resourceLock": "unity", "dependsOn": ["s1-bl-a", "s2-bl-b", "s3-bl-c", "s4-shader"], "status": "queued"},
            ],
        })

        active_total = 0
        active_bl = 0
        active_unity = 0
        peak_total = 0
        peak_bl = 0
        peak_unity = 0
        saw_queued_overflow_on_disk = False

        async def mock_step_runner(step: Dict[str, Any], worker_manifest: Path) -> Tuple[int, Dict[str, Any]]:
            nonlocal active_total, active_bl, active_unity, peak_total, peak_bl, peak_unity, saw_queued_overflow_on_disk
            sid = step["stepId"]
            is_bl = step["role"] == "blender-asset"
            is_u = step.get("resourceLock") == "unity"
            active_total += 1
            if is_bl:
                active_bl += 1
            if is_u:
                active_unity += 1
            peak_total = max(peak_total, active_total)
            peak_bl = max(peak_bl, active_bl)
            peak_unity = max(peak_unity, active_unity)

            # Verify worker manifest is isolated single-step
            wdoc = _load_json(worker_manifest)
            assert len(wdoc["steps"]) == 1 and wdoc["steps"][0]["stepId"] == sid

            # While 2 blenders are running, verify the 3rd blender (s3-bl-c) is still 'queued' on disk (NOT falsely 'running')
            if active_bl == 2:
                disk_doc = _load_json(pipe_p)
                disk_map = {x["stepId"]: x["status"] for x in disk_doc["steps"]}
                if disk_map.get("s3-bl-c") == "queued":
                    saw_queued_overflow_on_disk = True

            await asyncio.sleep(0.18 if sid != "s2-bl-b" else 0.08)

            active_total -= 1
            if is_bl:
                active_bl -= 1
            if is_u:
                active_unity -= 1
            return 0, {"status": "done", "qaVerdict": "PASS", "builderDurationSeconds": 0.15}

        t0 = time.monotonic()
        rc, final_doc = await run_parallel_pipeline(proj, pipe_p, step_runner=mock_step_runner)
        elapsed = time.monotonic() - t0
        assert rc == 0 and final_doc["status"] == "done", (rc, final_doc["status"])
        assert peak_total == 3, f"Expected 3 parallel steps (2 blender + 1 unity), got peak_total={peak_total}"
        assert peak_bl == 2, f"Expected max 2 parallel blenders, got peak_bl={peak_bl}"
        assert peak_unity == 1, f"Expected max 1 unity lock, got peak_unity={peak_unity}"
        assert saw_queued_overflow_on_disk, "Overflow blender step was marked 'running' prematurely on disk!"
        assert elapsed < 0.72, f"Parallel execution too slow ({elapsed:.2f}s) -- did not run concurrently!"

        # Scenario 2: Failure isolation (cancel-dependents)
        pipe_fail = proj / "artifacts/dispatch/fail.pipeline.json"
        _save_json_atomic(pipe_fail, {
            "version": "4.7",
            "pipelineId": "parcli-fail-test",
            "status": "queued",
            "maxParallel": 3,
            "maxBlenderParallel": 2,
            "staggerSeconds": 0.0,
            "failPolicy": "cancel-dependents",
            "steps": [
                {"stepId": "a-fail", "role": "blender-asset", "resourceLock": "none", "dependsOn": [], "status": "queued"},
                {"stepId": "b-ok", "role": "blender-asset", "resourceLock": "none", "dependsOn": [], "status": "queued"},
                {"stepId": "c-dep-a", "role": "level-assembly", "resourceLock": "unity", "dependsOn": ["a-fail"], "status": "queued"},
            ],
        })

        async def mock_fail_runner(step: Dict[str, Any], _wm: Path) -> Tuple[int, Dict[str, Any]]:
            await asyncio.sleep(0.05)
            if step["stepId"] == "a-fail":
                return 3, {"status": "qa_failed", "qaVerdict": "FAIL", "qaSummary": "Bad UV"}
            return 0, {"status": "done", "qaVerdict": "PASS"}

        rc2, doc2 = await run_parallel_pipeline(proj, pipe_fail, step_runner=mock_fail_runner)
        st2 = {x["stepId"]: x["status"] for x in doc2["steps"]}
        assert rc2 == 3 and doc2["status"] == "qa_failed", (rc2, doc2["status"])
        assert st2 == {"a-fail": "qa_failed", "b-ok": "done", "c-dep-a": "blocked_by_dep"}, st2

    print(f"PASS parallel_cli_runner self-test (peak=3 [2 blender + 1 unity], disk-accurate queued overflow, stale recovery, fault isolation; {elapsed:.2f}s)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity Agent Workflow v4.7 Hybrid Parallel CLI DAG Runner")
    parser.add_argument("--project", type=Path, help="Unity project root")
    parser.add_argument("--pipeline", type=Path, help="Path to pipeline.json (defaults to <project>/artifacts/dispatch/pipeline.json)")
    parser.add_argument("--allow-all-tools", action="store_true")
    parser.add_argument("--clean-qa-sandbox", action="store_true")
    parser.add_argument("--max-parallel", type=int, default=None)
    parser.add_argument("--max-blender-parallel", type=int, default=None)
    parser.add_argument("--stagger", type=float, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        asyncio.run(_self_test_async())
        return
    if not args.project:
        parser.error("--project is required unless --self-test is set.")

    pipe = args.pipeline or (args.project / "artifacts/dispatch/pipeline.json")
    rc, _ = asyncio.run(
        run_parallel_pipeline(
            args.project,
            pipe,
            allow_all_tools=bool(args.allow_all_tools),
            clean_qa_sandbox=bool(args.clean_qa_sandbox),
            max_parallel=args.max_parallel,
            max_blender_parallel=args.max_blender_parallel,
            stagger_seconds=args.stagger,
        )
    )
    sys.exit(rc)


if __name__ == "__main__":
    main()
