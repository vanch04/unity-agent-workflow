#!/usr/bin/env python3
"""
Unity Agent Workflow v6.0 -- Unified Pure-Python DAG Orchestrator (`runner.py`).

Replaces `watch_dispatch.ps1` (1,790 lines), `parallel_cli_runner.py`, `batch_runner.py`,
and `u3d_stage_qa_workflow.py` with ONE clean, pure-stdlib Python engine:
  - Async Hybrid Parallel DAG (`dag.py`): parallel Blender/Image workers + serialized Unity lock
  - Direct `agy` CLI invocation (zero PowerShell wrapper, UTF-8 safe, `--resume` on QA retry)
  - Automatic 3-second Unity Study Capture Hook (`AssetStudyTools.ImportAndCaptureUnityStudyJson`)
    so EVERY asset's Blind QA grades real Unity renders (NEVER Blender Cycles!)
  - Lean 0-token hard technical pre-check (`precheck.py`) + Isolated Blind QA Sandbox (`qa-skills/`)
  - Hard retry cap (`maxQaRetries = 2`), 429 quota pause, `pauseAfter` Human Checkpoints
  - Live Dashboard sync (`live-runner.pid.json`, `live-runner.log`, atomic `pipeline.json` writes)
"""
import argparse
import asyncio
import copy
import glob
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

ORCH_DIR = Path(__file__).resolve().parent
KIT_ROOT = ORCH_DIR.parent.parent
ROLES_JSON = ORCH_DIR / "config" / "roles.json"
RESULT_SCHEMA = ORCH_DIR / "schemas" / "result-schema.json"
QA_SCHEMA = ORCH_DIR / "schemas" / "qa-report-schema.json"
BUILDER_SETTINGS = ORCH_DIR / "config" / "builder-settings.json"
STUDY_TOOLS_CS = KIT_ROOT / "scripts" / "unity" / "Tools" / "AssetStudyTools.cs"

if str(ORCH_DIR) not in sys.path:
    sys.path.insert(0, str(ORCH_DIR))

import dag  # noqa: E402
import precheck  # noqa: E402

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_AUDIT_NAMES = {
    "asset-audit.json",
    "lookdev-integrity.json",
    "geo.json",
    "budget.json",
    "playmode-snapshot.json",
    "ai-asset-report.md",
    "asset-library-summary.json",
    "calibration.json",
}
ALLOWED_AUDIT_SUFFIXES = ("-audit.json", "-report.json", "-snapshot.json", "-budget.json")
QUOTA_RE = re.compile(
    r"(RESOURCE_EXHAUSTED|Individual quota reached|quota exceeded|MODEL_CAPACITY_EXHAUSTED|\b429\b.*quota|quota.*\b429\b)",
    re.IGNORECASE,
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
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    last_err: Optional[Exception] = None
    for i in range(10):
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
            return
        except (PermissionError, OSError) as exc:
            last_err = exc
            time.sleep(0.04 * (i + 1))
    try:
        path.write_text(payload, encoding="utf-8")
    finally:
        tmp.unlink(missing_ok=True)
    if last_err and not path.is_file():
        raise last_err


def _status_to_exit(status: str) -> int:
    return {
        "done": 0,
        "blocked": 2,
        "qa_failed": 3,
        "needs_human": 4,
        "paused_quota": 5,
        "paused_checkpoint": 6,
    }.get(status, 1)


def _resolve_exe(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        for ext in (".cmd", ".exe", ".bat"):
            f = shutil.which(name + ext)
            if f:
                return f
    return None


def _compute_blender_threads(max_blender_parallel: int) -> int:
    cores = os.cpu_count() or 4
    return max(2, cores // max(1, int(max_blender_parallel)))


def _next_attempt_dir(runs_root: Path, pipe_id: str, step_id: str) -> Tuple[int, Path]:
    step_dir = runs_root / _safe_id(pipe_id) / _safe_id(step_id)
    step_dir.mkdir(parents=True, exist_ok=True)
    max_num = 0
    for d in step_dir.iterdir():
        if d.is_dir():
            m = re.match(r"^attempt-(\d+)$", d.name)
            if m:
                max_num = max(max_num, int(m.group(1)))
    nxt = max_num + 1
    out = step_dir / f"attempt-{nxt:02d}"
    out.mkdir(parents=True, exist_ok=True)
    return nxt, out


async def _run_proc(
    cmd: List[str],
    cwd: Path,
    env: Optional[Dict[str, str]] = None,
    timeout_s: Optional[float] = None,
) -> Tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        return 124, "", f"Process timed out after {timeout_s}s."
    return (
        int(proc.returncode or 0),
        out_b.decode("utf-8", errors="replace"),
        err_b.decode("utf-8", errors="replace"),
    )


async def _unity_preflight(project_path: Path, unity_exe: Optional[str]) -> Tuple[bool, str]:
    if not unity_exe or not (project_path / "ProjectSettings" / "ProjectVersion.txt").is_file():
        return True, ""
    rc, out, _ = await _run_proc(
        [unity_exe, "command", "editor", "status", "--project-path", str(project_path), "--format", "json"],
        cwd=project_path,
        timeout_s=20,
    )
    if rc == 0 and "blocked_by_dialog" in out:
        return False, "Unity Editor is blocked by a modal dialog. Dismiss it in Unity before retrying."
    if rc == 0:
        await _run_proc(
            [unity_exe, "command", "editor", "set_auto_tick", "--project-path", str(project_path), "--enabled", "true"],
            cwd=project_path,
            timeout_s=15,
        )
    return True, ""


def _stage_blind_qa_sandbox(
    project_path: Path,
    sandbox_dir: Path,
    ref_patterns: List[str],
    ev_patterns: List[str],
) -> Tuple[int, int]:
    if sandbox_dir.exists():
        shutil.rmtree(sandbox_dir, ignore_errors=True)
    ref_dir = sandbox_dir / "ref"
    ev_dir = sandbox_dir / "evidence"
    ref_dir.mkdir(parents=True, exist_ok=True)
    ev_dir.mkdir(parents=True, exist_ok=True)

    # Boundary stopper AGENTS.md: prevents Blind QA critic from reading project code or builder logs
    (sandbox_dir / "AGENTS.md").write_text(
        "# ISOLATED BLIND QA SANDBOX (READ-ONLY)\n"
        "- Inspect ONLY `./ref/*` and `./evidence/*` inside this directory.\n"
        "- NEVER read parent directories, Unity scripts, `SCENE_CONTEXT.md`, or builder logs.\n"
        "- Grade strictly against the provided QA rubric and output valid JSON matching the schema.\n",
        encoding="utf-8",
    )

    def _copy_items(patterns: List[str], dest: Path, allow_audits: bool) -> int:
        count = 0
        seen = set()
        for pat in patterns:
            if not pat:
                continue
            full_pat = str(Path(pat) if Path(pat).is_absolute() else (project_path / pat))
            for match in sorted(glob.glob(full_pat)):
                p = Path(match)
                if not p.is_file():
                    continue
                low = p.name.lower()
                ext = p.suffix.lower()
                ok = ext in IMAGE_EXTS or (
                    allow_audits
                    and (low in ALLOWED_AUDIT_NAMES or any(low.endswith(s) for s in ALLOWED_AUDIT_SUFFIXES))
                )
                if not ok:
                    continue
                target_name = p.name
                if target_name.lower() in seen:
                    target_name = f"{_safe_id(p.parent.name)}__{p.name}"
                seen.add(target_name.lower())
                shutil.copy2(p, dest / target_name)
                count += 1
        return count

    return _copy_items(ref_patterns, ref_dir, False), _copy_items(ev_patterns, ev_dir, True)


def _build_builder_prompt(
    project_path: Path,
    step: Dict[str, Any],
    role_meta: Dict[str, Any],
    retry_feedback: Optional[Dict[str, Any]] = None,
) -> str:
    sid = str(step.get("stepId") or "step")
    role = str(step.get("role") or "assembly")
    skills = role_meta.get("skills") or []
    skill_paths = [f"{KIT_ROOT.as_posix()}/skills/{s}/SKILL.md" for s in skills]
    task_file = str(step.get("taskFile") or "")
    task_inline = str(step.get("taskPrompt") or "")

    lines = [
        f"You are executing Unity 6 Workflow Kit v6.0 step `{sid}` (role=`{role}`).",
        f"Target Unity Project: `{project_path.as_posix()}`",
        f"Kit Root: `{KIT_ROOT.as_posix()}`",
    ]
    if skill_paths:
        lines.append("Read your role skill first: " + ", ".join(f"`{p}`" for p in skill_paths))
    if task_file:
        lines.append(f"Task specification file: `{task_file}` (read and execute completely).")
    if task_inline:
        lines.append("Additional instructions:\n" + task_inline)
    if retry_feedback:
        lines.append("\nPREVIOUS BLIND QA FAILED — FIX EVERY DEFECT BELOW:")
        lines.append(json.dumps(retry_feedback.get("defects") or [], indent=2, ensure_ascii=False))
    lines.append(
        "\nHard rules: Never mutate `Assets/ArtResources/` or original artist files; "
        "return strict JSON matching the result schema with all captured Unity evidence paths in `qaArtifacts`."
    )
    return "\n".join(lines)


def _extract_payload(raw_stdout: str) -> Tuple[Optional[Dict[str, Any]], str]:
    if not raw_stdout.strip():
        return None, ""
    try:
        doc = json.loads(raw_stdout)
        if not isinstance(doc, dict):
            return None, ""
        cid = str(doc.get("conversation_id") or "")
        payload = doc.get("structured_output") if isinstance(doc.get("structured_output"), dict) else doc
        return payload, cid
    except Exception:
        return None, ""


async def _default_run_unity_study_hook(
    project_path: Path,
    unity_exe: Optional[str],
    study_specs: List[Dict[str, Any]],
    scene_path: str,
    att_dir: Path,
    emit: Callable[[str], None],
) -> Tuple[bool, str, List[str]]:
    """3-Second Unity Study Capture Hook: captures real Unity renders before Blind QA."""
    if not unity_exe:
        return False, "unity CLI not found on PATH for Unity Study Hook.", []
    if not STUDY_TOOLS_CS.is_file():
        return False, f"AssetStudyTools.cs not found at {STUDY_TOOLS_CS}", []

    emitted_files: List[str] = []
    for idx, raw_spec in enumerate(study_specs):
        spec = dict(raw_spec)
        if scene_path and not spec.get("mapScenePath"):
            spec["mapScenePath"] = scene_path
        spec_file = att_dir / f"unity-study-spec-{idx:02d}.json"
        _save_json_atomic(spec_file, spec)
        arg_json = json.dumps([spec_file.as_posix()], ensure_ascii=False)
        emit(f"  [unity-study-hook] Capturing real Unity render for {spec.get('prefabPath')} ...")
        rc, out, err = await _run_proc(
            [
                unity_exe, "command", "script", "run",
                "--project-path", str(project_path),
                "--file", str(STUDY_TOOLS_CS),
                "--entry", "AssetStudyTools.ImportAndCaptureUnityStudyJson",
                "--args", arg_json,
            ],
            cwd=project_path,
            timeout_s=90,
        )
        if rc != 0:
            return False, f"Unity Study Hook failed (rc={rc}): {(err or out).strip()[:400]}", emitted_files
        out_dir = str(spec.get("outDir") or "artifacts/qa-runs/unity-study").rstrip("/\\")
        for fname in ("unity-hero-3q.png", "unity-turnaround.png", "unity-lods.png", "asset-audit.json"):
            rel = f"{out_dir}/{fname}"
            if (project_path / rel).is_file():
                emitted_files.append(rel)
    return True, "", emitted_files


async def _default_invoke_agy(
    agy_exe: str,
    cwd: Path,
    prompt: str,
    model: str,
    mode: str,
    effort: str,
    schema_path: Path,
    add_dirs: List[Path],
    allow_all_tools: bool,
    resume_id: str = "",
    extra_env: Optional[Dict[str, str]] = None,
    timeout_s: Optional[float] = None,
) -> Tuple[int, str, str]:
    cmd = [agy_exe]
    if resume_id:
        cmd += ["--resume", resume_id]
    cmd += [
        "-p", prompt,
        "--mode", mode,
        "--model", model,
        "--output-format", "json",
        "--json-schema", str(schema_path),
    ]
    if effort and not re.search(r"-(none|low|medium|high|xhigh|max)$", model):
        cmd += ["--effort", effort]
    for d in add_dirs:
        if d.is_dir():
            cmd += ["--add-dir", str(d)]
    if allow_all_tools and mode != "plan":
        cmd.append("--dangerously-skip-permissions")
    elif mode != "plan" and BUILDER_SETTINGS.is_file():
        cmd += ["--settings", str(BUILDER_SETTINGS)]

    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    return await _run_proc(cmd, cwd=cwd, env=env, timeout_s=timeout_s)


async def run_pipeline(
    project_path: Path,
    pipeline_path: Path,
    allow_all_tools: bool = False,
    max_parallel: Optional[int] = None,
    max_blender_parallel: Optional[int] = None,
    stagger_seconds: Optional[float] = None,
    builder_fn: Optional[Callable[..., Awaitable[Tuple[int, str, str]]]] = None,
    qa_fn: Optional[Callable[..., Awaitable[Tuple[int, str, str]]]] = None,
    study_hook_fn: Optional[Callable[..., Awaitable[Tuple[bool, str, List[str]]]]] = None,
) -> Tuple[int, Dict[str, Any]]:
    project_path = project_path.resolve()
    pipeline_path = pipeline_path.resolve()
    pipe_doc = _load_json(pipeline_path)
    if not isinstance(pipe_doc, dict) or not isinstance(pipe_doc.get("steps"), list):
        raise ValueError(f"Invalid pipeline JSON: {pipeline_path}")

    if str(pipe_doc.get("status") or "") not in ("queued", "running", "pending", "paused_checkpoint", ""):
        return 0, pipe_doc

    roles_cfg = _load_json(ROLES_JSON) if ROLES_JSON.is_file() else {}
    roles_map = roles_cfg.get("roles") or {}
    critics_map = roles_cfg.get("qaCritics") or {}

    eff_par = int(max_parallel if max_parallel is not None else pipe_doc.get("maxParallel", roles_cfg.get("defaultMaxParallel", 3)))
    eff_bl = int(max_blender_parallel if max_blender_parallel is not None else pipe_doc.get("maxBlenderParallel", roles_cfg.get("defaultMaxBlenderParallel", 2)))
    eff_stag = float(stagger_seconds if stagger_seconds is not None else pipe_doc.get("staggerSeconds", roles_cfg.get("defaultStaggerSeconds", 2.0)))
    fail_policy = str(pipe_doc.get("failPolicy") or roles_cfg.get("defaultFailPolicy") or "cancel-dependents")
    max_retries = int(pipe_doc.get("maxQaRetries", roles_cfg.get("defaultMaxQaRetries", 2)))
    auto_retry = bool(pipe_doc.get("autoRetryOnQaFail", True))
    scene_path = str(pipe_doc.get("scenePath") or "")
    pipe_id = str(pipe_doc.get("pipelineId") or pipeline_path.stem)

    for s in pipe_doc["steps"]:
        if s.get("status") in ("running", "pending", "", None):
            s["status"] = "queued"

    ok, errs, _ = dag.validate_dag(pipe_doc["steps"])
    if not ok:
        raise ValueError("Invalid DAG: " + "; ".join(errs))

    agy_exe = _resolve_exe("agy") if (builder_fn is None or qa_fn is None) else "mock-agy"
    unity_exe = _resolve_exe("unity") if study_hook_fn is None else "mock-unity"
    if not agy_exe:
        raise RuntimeError("`agy` CLI not found on PATH.")

    runs_root = project_path / "artifacts" / "dispatch" / "runs"
    bl_threads = _compute_blender_threads(eff_bl)
    state_lock = asyncio.Lock()

    # Live Dashboard log & PID synchronization (when not already wrapped by Dashboard)
    manage_live = (builder_fn is None) and (os.environ.get("U3D_DASHBOARD_MANAGED") != "1")
    live_pid = project_path / "artifacts" / "dispatch" / "live-runner.pid.json"
    live_log = project_path / "artifacts" / "dispatch" / "live-runner.log"
    live_fh = None
    live_meta: Optional[Dict[str, Any]] = None
    if manage_live:
        try:
            rel_pipe = pipeline_path.relative_to(project_path).as_posix()
        except ValueError:
            rel_pipe = pipeline_path.as_posix()
        live_meta = {
            "pid": os.getpid(),
            "mode": "cli",
            "source": "runner-v6",
            "pipelinePath": rel_pipe,
            "allowAllTools": bool(allow_all_tools),
            "startedAt": _utc_now(),
            "startedEpoch": time.time(),
            "stoppedAt": None,
            "stoppedEpoch": None,
            "logPath": "artifacts/dispatch/live-runner.log",
        }
        _save_json_atomic(live_pid, live_meta)
        live_log.parent.mkdir(parents=True, exist_ok=True)
        live_fh = live_log.open("w", encoding="utf-8", errors="replace")

    def emit(msg: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        if live_fh:
            try:
                live_fh.write(line + "\n")
                live_fh.flush()
            except Exception:
                pass

    async def save_pipe() -> None:
        async with state_lock:
            pipe_doc["updatedAt"] = _utc_now()
            _save_json_atomic(pipeline_path, pipe_doc)

    pipe_doc["status"] = "running"
    pipe_doc.setdefault("startedAt", _utc_now())
    await save_pipe()
    emit(f"=== U3D Kit v6.0 Runner START (pipeline={pipe_id}, maxParallel={eff_par}, maxBlender={eff_bl}, threads={bl_threads}) ===")

    async def execute_step(step: Dict[str, Any], unity_lock: asyncio.Lock) -> str:
        sid = str(step["stepId"])
        role = str(step.get("role") or "assembly")
        rmeta = roles_map.get(role) or {}
        rlock, pool = dag.resolve_step_lock(step, roles_map)
        model = str(step.get("model") or pipe_doc.get("model") or rmeta.get("model") or "gemini-4-neon")
        effort = str(step.get("effort") or rmeta.get("effort") or "high")
        mode = str(step.get("mode") or rmeta.get("mode") or "accept-edits")
        qa_key = rmeta.get("pairedQa")
        critic_meta = critics_map.get(qa_key) if qa_key else None
        qa_cfg = step.get("qa") if isinstance(step.get("qa"), dict) else {}
        static_only = bool(qa_cfg.get("staticOnly", False))

        step["startedAt"] = _utc_now()
        step["builderModel"] = model
        step["builderEffort"] = effort
        await save_pipe()

        resume_cid = ""
        last_qa_report: Optional[Dict[str, Any]] = None
        qa_fails = int(step.get("qaFailCount") or 0)
        attempts_allowed = (1 + max_retries) if auto_retry else 1

        for attempt_idx in range(attempts_allowed):
            att_num, att_dir = _next_attempt_dir(runs_root, pipe_id, sid)
            try:
                step["lastAttemptDir"] = att_dir.relative_to(project_path).as_posix()
            except ValueError:
                step["lastAttemptDir"] = att_dir.as_posix()

            eff_now = str(rmeta.get("retryEffort") or roles_cfg.get("retryEffort") or effort) if attempt_idx > 0 else effort
            prompt = _build_builder_prompt(project_path, step, rmeta, last_qa_report)
            (att_dir / "builder-prompt.md").write_text(prompt, encoding="utf-8")

            emit(f"[{sid}] Attempt {att_num:02d} | role={role} lock={rlock} model={model} effort={eff_now}")
            t0 = time.monotonic()

            async def _run_builder_inner() -> Tuple[int, str, str]:
                if rlock == "unity" and study_hook_fn is None:
                    ok_pre, msg_pre = await _unity_preflight(project_path, unity_exe)
                    if not ok_pre:
                        return 4, "", msg_pre
                extra_env = {"U3D_BLENDER_THREADS": str(bl_threads)} if pool == "blender" else None
                if builder_fn is not None:
                    return await builder_fn(step, att_dir, attempt_idx, prompt, resume_cid)
                return await _default_invoke_agy(
                    agy_exe, project_path, prompt, model, mode, eff_now,
                    RESULT_SCHEMA, [KIT_ROOT], allow_all_tools, resume_id=resume_cid, extra_env=extra_env,
                )

            if rlock == "unity":
                async with unity_lock:
                    rc, out, err = await _run_builder_inner()
            else:
                rc, out, err = await _run_builder_inner()

            dur = round(time.monotonic() - t0, 2)
            step["builderDurationSeconds"] = dur
            (att_dir / "builder-result.json").write_text(out, encoding="utf-8")
            if err:
                (att_dir / "builder.stderr.log").write_text(err, encoding="utf-8")

            if rc == 4:
                step["builderError"] = err
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "needs_human"

            if rc != 0:
                if QUOTA_RE.search(out + "\n" + err):
                    step["builderError"] = "429 quota reached"
                    emit(f"[{sid}] PAUSED_QUOTA (429)")
                    await save_pipe()
                    return "paused_quota"
                step["builderError"] = (err or out).strip()[:500]
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "failed"

            payload, cid = _extract_payload(out)
            if cid:
                resume_cid = cid
            b_status = str((payload or {}).get("status") or "success").lower()
            step["builderStatus"] = b_status
            if b_status in ("blocked", "failed", "partial"):
                step["builderError"] = str((payload or {}).get("summary") or f"Builder returned {b_status}")
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "blocked" if b_status == "blocked" else "failed"

            # 3-Second Unity Study Capture Hook (guarantees Unity renders before Blind QA!)
            raw_study = step.get("unityStudy")
            study_specs: List[Dict[str, Any]] = []
            if isinstance(raw_study, dict):
                study_specs = [raw_study]
            elif isinstance(raw_study, list):
                study_specs = [x for x in raw_study if isinstance(x, dict)]

            hook_files: List[str] = []
            if study_specs:
                async with unity_lock:
                    if study_hook_fn is not None:
                        h_ok, h_err, hook_files = await study_hook_fn(step, study_specs, att_dir)
                    else:
                        h_ok, h_err, hook_files = await _default_run_unity_study_hook(
                            project_path, unity_exe, study_specs, scene_path, att_dir, emit
                        )
                if not h_ok:
                    step["builderError"] = h_err
                    step["finishedAt"] = _utc_now()
                    await save_pipe()
                    return "failed"

            # If role has no paired QA critic (e.g. director), complete immediately
            if not critic_meta and not qa_cfg:
                step["qaVerdict"] = "SKIPPED"
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "done"

            # Stage isolated Blind QA Sandbox (strictly Unity renders + refs + hard audit JSONs!)
            ev_list = list(qa_cfg.get("evidenceFiles") or []) + hook_files
            for art in ((payload or {}).get("qaArtifacts") or []):
                if isinstance(art, str) and art not in ev_list:
                    ev_list.append(art)
            ref_list = list(qa_cfg.get("refFiles") or [])

            sandbox_dir = att_dir / "qa-sandbox"
            ref_cnt, ev_cnt = _stage_blind_qa_sandbox(project_path, sandbox_dir, ref_list, ev_list)
            qa_stage = str((critic_meta or {}).get("stage") or role)
            qa_skill_name = str(qa_key or "qa-world")
            qa_report_path = att_dir / "qa-report.json"

            # Step A: Lean 0-token hard technical precheck
            pre_rc, pre_rep = precheck.run_precheck(qa_stage, sid, sandbox_dir, qa_skill_name, static_only=static_only)
            if pre_rc == precheck.EXIT_STATIC_PASS:
                _save_json_atomic(qa_report_path, pre_rep)
                step["qaVerdict"] = "PASS"
                step["qaSummary"] = pre_rep["summary"]
                step["finishedAt"] = _utc_now()
                await save_pipe()
                emit(f"[{sid}] PASS (0-token static check)")
                return "done"

            if pre_rc == precheck.EXIT_PRECHECK_FAIL:
                _save_json_atomic(qa_report_path, pre_rep)
                qa_fails += 1
                step["qaFailCount"] = qa_fails
                step["qaVerdict"] = "FAIL"
                step["qaSummary"] = pre_rep["summary"]
                last_qa_report = pre_rep
                emit(f"[{sid}] PRECHECK FAIL (0-token): {pre_rep['summary']}")
                await save_pipe()
                if attempt_idx + 1 < attempts_allowed:
                    continue
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "qa_failed"

            # Step B: Isolated Unity-Render Blind QA Critic
            rubric_rel = str((critic_meta or {}).get("skillFile") or "scripts/orchestrator/qa-skills/qa-world.md")
            rubric_text = (KIT_ROOT / rubric_rel).read_text(encoding="utf-8") if (KIT_ROOT / rubric_rel).is_file() else ""
            qa_model = str(pipe_doc.get("qaModel") or (critic_meta or {}).get("model") or "gemini-4-neon")
            qa_effort = str((critic_meta or {}).get("effort") or "medium")
            qa_prompt = (
                f"{rubric_text}\n\n"
                f"StepId: `{sid}` | Stage: `{qa_stage}` | QA Skill: `{qa_skill_name}`\n"
                f"Staged files: {ref_cnt} ref image(s) in `./ref/`, {ev_cnt} Unity evidence file(s) in `./evidence/`.\n"
                "Read EVERY image in `./ref/` and `./evidence/` and return strict JSON matching the BlindQaCriticReport schema."
            )
            emit(f"[{sid}] Blind QA ({qa_skill_name}) on {ev_cnt} Unity evidence file(s) ...")
            if qa_fn is not None:
                q_rc, q_out, q_err = await qa_fn(step, sandbox_dir, qa_stage, qa_skill_name, attempt_idx)
            else:
                q_rc, q_out, q_err = await _default_invoke_agy(
                    agy_exe, sandbox_dir, qa_prompt, qa_model, "plan", qa_effort,
                    QA_SCHEMA, [], False,
                )

            if q_rc != 0 and QUOTA_RE.search(q_out + "\n" + q_err):
                step["builderError"] = "429 quota reached during Blind QA"
                await save_pipe()
                return "paused_quota"

            q_payload, _ = _extract_payload(q_out)
            if not q_payload or q_rc != 0:
                q_payload = {
                    "stepId": sid, "stage": qa_stage, "qaSkill": qa_skill_name,
                    "verdict": "FAIL", "summary": f"Blind QA failed to produce valid report (rc={q_rc}).",
                    "evidenceReviewed": [], "defects": [],
                }
            _save_json_atomic(qa_report_path, q_payload)
            try:
                step["qaReportFile"] = qa_report_path.relative_to(project_path).as_posix()
            except ValueError:
                step["qaReportFile"] = qa_report_path.as_posix()
            step["qaModel"] = qa_model
            verdict = str(q_payload.get("verdict") or "FAIL").upper()
            step["qaVerdict"] = verdict
            step["qaSummary"] = str(q_payload.get("summary") or "")

            if verdict == "PASS":
                step["finishedAt"] = _utc_now()
                await save_pipe()
                emit(f"[{sid}] BLIND QA PASS ({dur}s)")
                return "done"

            qa_fails += 1
            step["qaFailCount"] = qa_fails
            last_qa_report = q_payload
            emit(f"[{sid}] BLIND QA FAIL (#{qa_fails}/{attempts_allowed}): {step['qaSummary'][:160]}")
            await save_pipe()
            if attempt_idx + 1 >= attempts_allowed:
                step["finishedAt"] = _utc_now()
                await save_pipe()
                return "qa_failed"

        return "qa_failed"

    try:
        overall, _ = await dag.run_dag_async(
            pipe_doc["steps"], roles_map, execute_step,
            max_parallel=eff_par, max_blender_parallel=eff_bl,
            stagger_seconds=eff_stag, fail_policy=fail_policy,
        )
        pipe_doc["status"] = overall
        if overall in ("done", "failed", "qa_failed"):
            pipe_doc["finishedAt"] = _utc_now()
        await save_pipe()
        emit(f"=== U3D Kit v6.0 Runner END -> status={overall} ===")
        return _status_to_exit(overall), pipe_doc
    finally:
        if live_fh:
            try:
                live_fh.close()
            except Exception:
                pass
        if manage_live and live_meta is not None:
            live_meta["stoppedAt"] = _utc_now()
            live_meta["stoppedEpoch"] = time.time()
            try:
                _save_json_atomic(live_pid, live_meta)
            except Exception:
                pass


def _print_status(pipeline_path: Path) -> int:
    doc = _load_json(pipeline_path)
    print(f"Pipeline: {doc.get('pipelineId')} | status={doc.get('status')} | steps={len(doc.get('steps') or [])}")
    for s in (doc.get("steps") or []):
        print(f"  - {s.get('stepId'):34s} role={str(s.get('role')):10s} status={str(s.get('status')):16s} qa={s.get('qaVerdict') or '-'}")
    return 0


async def _run_batch(project_path: Path, queue_path: Path, allow_all_tools: bool) -> int:
    qdoc = _load_json(queue_path)
    items = qdoc.get("pipelines") or qdoc.get("items") or []
    last_rc = 0
    for entry in items:
        rel = entry if isinstance(entry, str) else entry.get("pipelinePath")
        if not rel:
            continue
        p = Path(rel) if Path(rel).is_absolute() else (project_path / rel)
        if not p.is_file():
            continue
        rc, _ = await run_pipeline(project_path, p, allow_all_tools=allow_all_tools)
        last_rc = rc
        if rc not in (0, 6):
            break
    return last_rc


async def _self_test_async() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        (proj / "artifacts/references/demo").mkdir(parents=True)
        png = precheck._make_png_stub(1280, 720)
        (proj / "artifacts/references/demo/01-overview.png").write_bytes(png)

        pipe_path = proj / "artifacts/dispatch/pipelines/demo.pipeline.json"
        pipe_doc = {
            "version": "6.0",
            "pipelineId": "demo-v6",
            "status": "queued",
            "maxParallel": 3,
            "maxBlenderParallel": 2,
            "staggerSeconds": 0,
            "maxQaRetries": 1,
            "autoRetryOnQaFail": True,
            "steps": [
                {
                    "stepId": "s1-lookdev",
                    "role": "lookdev",
                    "dependsOn": [],
                    "pauseAfter": True,
                    "status": "queued",
                    "qa": {
                        "refFiles": ["artifacts/references/demo/01-overview.png"],
                        "evidenceFiles": ["artifacts/qa-runs/demo/lookdev/unity-slice.png", "artifacts/qa-runs/demo/lookdev/lookdev-integrity.json"],
                    },
                },
                {
                    "stepId": "s2-arch",
                    "role": "assets",
                    "dependsOn": ["s1-lookdev"],
                    "resourceLock": "none",
                    "pool": "blender",
                    "status": "queued",
                    "unityStudy": {
                        "prefabPath": "Assets/_AI_Generated/Maps/demo/Prefabs/PF_Hall.prefab",
                        "outDir": "artifacts/qa-runs/demo/arch",
                    },
                    "qa": {
                        "refFiles": ["artifacts/references/demo/01-overview.png"],
                        "evidenceFiles": [],
                    },
                },
                {
                    "stepId": "s3-handoff",
                    "role": "qa",
                    "dependsOn": ["s2-arch"],
                    "status": "queued",
                    "qa": {"staticOnly": True, "evidenceFiles": ["artifacts/qa-runs/demo/handoff/playmode-snapshot.json"]},
                },
            ],
        }
        _save_json_atomic(pipe_path, pipe_doc)

        qa_calls: Dict[str, int] = {}
        hook_ran: List[str] = []

        async def mock_builder(step: Dict[str, Any], att_dir: Path, attempt_idx: int, prompt: str, resume_cid: str) -> Tuple[int, str, str]:
            sid = step["stepId"]
            if sid == "s1-lookdev":
                d = proj / "artifacts/qa-runs/demo/lookdev"
                d.mkdir(parents=True, exist_ok=True)
                (d / "unity-slice.png").write_bytes(png)
                (d / "lookdev-integrity.json").write_text(json.dumps({
                    "passed": True, "recalculatedNormalMapMeshes": [], "cascade0RangeMeters": 28.0, "issues": []
                }), encoding="utf-8")
            elif sid == "s3-handoff":
                d = proj / "artifacts/qa-runs/demo/handoff"
                d.mkdir(parents=True, exist_ok=True)
                (d / "playmode-snapshot.json").write_text(json.dumps({"consoleErrors": 0, "compilationFailed": False}), encoding="utf-8")
            return 0, json.dumps({"conversation_id": f"cid-{sid}", "structured_output": {"status": "success", "qaArtifacts": []}}), ""

        async def mock_study_hook(step: Dict[str, Any], specs: List[Dict[str, Any]], att_dir: Path) -> Tuple[bool, str, List[str]]:
            hook_ran.append(step["stepId"])
            d = proj / specs[0]["outDir"]
            d.mkdir(parents=True, exist_ok=True)
            (d / "unity-hero-3q.png").write_bytes(png)
            (d / "asset-audit.json").write_text(json.dumps({"passed": True, "errors": []}), encoding="utf-8")
            return True, "", [f"{specs[0]['outDir']}/unity-hero-3q.png", f"{specs[0]['outDir']}/asset-audit.json"]

        async def mock_qa(step: Dict[str, Any], sandbox_dir: Path, stage: str, skill: str, attempt_idx: int) -> Tuple[int, str, str]:
            sid = step["stepId"]
            qa_calls[sid] = qa_calls.get(sid, 0) + 1
            # Force s2-arch to FAIL on first QA attempt and PASS on retry (tests retry loop + Unity Study Hook!)
            verdict = "FAIL" if (sid == "s2-arch" and attempt_idx == 0) else "PASS"
            rep = {
                "stepId": sid, "stage": stage, "qaSkill": skill, "verdict": verdict,
                "summary": f"Mock {verdict}", "evidenceReviewed": [], "defects": [] if verdict == "PASS" else [{
                    "id": "MOCK-01", "severity": "blocker", "evidenceImage": "unity-hero-3q.png",
                    "region": "roof", "observed": "test", "expected": "test", "fixHint": "fix",
                }],
            }
            return 0, json.dumps({"structured_output": rep}), ""

        # Run 1: stops cleanly at s1-lookdev pauseAfter checkpoint (rc=6)
        rc1, doc1 = await run_pipeline(proj, pipe_path, builder_fn=mock_builder, qa_fn=mock_qa, study_hook_fn=mock_study_hook)
        assert rc1 == 6 and doc1["status"] == "paused_checkpoint", (rc1, doc1["status"])

        # Run 2: resumes cleanly, runs s2-arch (Unity Study Hook + 1 QA retry -> PASS) + s3-handoff (0-token static) -> done (rc=0)
        rc2, doc2 = await run_pipeline(proj, pipe_path, builder_fn=mock_builder, qa_fn=mock_qa, study_hook_fn=mock_study_hook)
        assert rc2 == 0 and doc2["status"] == "done", (rc2, doc2["status"])
        assert hook_ran == ["s2-arch", "s2-arch"], hook_ran
        assert qa_calls == {"s1-lookdev": 1, "s2-arch": 2}, qa_calls

    print("PASS runner.py self-test (Unity Study Hook + Precheck + Blind QA retry + pauseAfter checkpoint + 0-token static handoff)")


def main() -> None:
    p = argparse.ArgumentParser(description="Unity Agent Workflow v6.0 Unified Python Orchestrator")
    p.add_argument("--project-path", type=Path, help="Target Unity project root")
    p.add_argument("--pipeline", type=Path, help="Path to pipeline.json")
    p.add_argument("--queue", type=Path, help="Path to batch-queue.json (for --mode batch)")
    p.add_argument("--mode", choices=("cli", "batch", "status"), default="cli")
    p.add_argument("--allow-all-tools", action="store_true")
    p.add_argument("--max-parallel", type=int)
    p.add_argument("--max-blender-parallel", type=int)
    p.add_argument("--stagger-seconds", type=float)
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()

    if args.self_test:
        asyncio.run(_self_test_async())
        return
    if not args.project_path:
        p.error("--project-path is required.")
    if args.mode == "status":
        if not args.pipeline:
            p.error("--pipeline is required for --mode status.")
        sys.exit(_print_status(args.pipeline))
    if args.mode == "batch":
        q = args.queue or (args.project_path / "artifacts/dispatch/batch-queue.json")
        sys.exit(asyncio.run(_run_batch(args.project_path, q, args.allow_all_tools)))
    if not args.pipeline:
        p.error("--pipeline is required for --mode cli.")
    rc, _ = asyncio.run(run_pipeline(
        args.project_path, args.pipeline,
        allow_all_tools=args.allow_all_tools,
        max_parallel=args.max_parallel,
        max_blender_parallel=args.max_blender_parallel,
        stagger_seconds=args.stagger_seconds,
    ))
    sys.exit(rc)


if __name__ == "__main__":
    main()
