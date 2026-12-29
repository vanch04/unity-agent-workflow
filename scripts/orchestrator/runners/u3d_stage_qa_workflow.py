"""
Unity Agent Workflow v4.4 -- Unified AGY UI `run_workflow` Runner (100% Shared with CLI `watch_dispatch.ps1`).

Reads and writes the EXACT same workflow contract as `scripts/orchestrator/runners/watch_dispatch.ps1`:
  - Spec & State : `<project>/artifacts/dispatch/pipeline.json` (pass via `Args={"pipelinePath": "..."}`)
  - Role Defaults: `scripts/orchestrator/config/roles.json` (100% gemini-4-neon / UI pro)
  - Tool Registry: `scripts/tool-registry.json` (auto-injects only active role's verified reusable tools)
  - Pre-QA Gate  : `scripts/orchestrator/qa_precheck.py` (0-token deterministic gate before AI Blind QA)
  - Schemas      : `scripts/orchestrator/schemas/result-schema.json` & `qa-report-schema.json`
  - QA Checklists: `scripts/orchestrator/qa-skills/qa-*.md`
  - Run History  : `<project>/artifacts/dispatch/runs/<stepId>/attempt-XX/{builder-result.json,qa-report.json,qa-sandbox/}`

6-Layer Blind QA Isolation (In-Project Persistent Sandbox):
  1. Stages every QA attempt into `runs/<stepId>/attempt-XX/qa-sandbox/` (persisted for easy inspection).
  2. Writes `AGENTS.md` + `.qa-sandbox-boundary` inside `qa-sandbox/` to stop upward config discovery.
  3. Whitelist-only staging into `ref/` (images) & `evidence/` (images + approved quantitative audit JSON/MD).
  4. Never passes Builder `b_res` summary or logs into the Blind QA prompt.
  5. Marks all staged files inside `qa-sandbox/` Read-Only before invoking Blind QA.
  6. Supports both `taskFile` (verified on disk) and `taskPrompt`, plus `qa.staticOnlyNote`.

Usage in AGY UI:
  run_workflow(
      ScriptPath="<kit>/scripts/orchestrator/runners/u3d_stage_qa_workflow.py",
      Args={"pipelinePath": "artifacts/dispatch/pipeline.json"},
      Description="Run shared v4.4 Unity pipeline"
  )
"""
import asyncio
import glob
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_AUDIT_NAMES = {
    "lod-stats.json",
    "shader-audit.json",
    "grass-report.json",
    "budget.json",
    "playmode-snapshot.json",
    "ai-asset-report.md",
    "asset-library-summary.json",
    "calibration.json",
    "camera-calibration.json",
    "placement-catalog.json",
    "geo.json",
}
ALLOWED_AUDIT_SUFFIXES = ("-stats.json", "-audit.json", "-report.json", "-snapshot.json", "-metrics.json", "-calibration.json", "-budget.json")
BLOCKED_SANDBOX_NAMES = re.compile(
    r"^(AGENTS|SCENE_CONTEXT|PROJECT_CONTEXT|production-plan|task|task-prompt|result|builder-result|qa-report|pipeline|ai-asset-report|asset-library-catalog|ref-catalog)\.(md|json)$",
    re.IGNORECASE,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save_json_atomic(path: Path, data: dict) -> None:
    import time

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(payload, encoding="utf-8")
    last_err = None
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


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", raw or "step")


def _next_attempt_dir(runs_root: Path, step_id: str) -> tuple[int, Path]:
    step_dir = runs_root / _safe_id(step_id)
    step_dir.mkdir(parents=True, exist_ok=True)
    max_num = 0
    for child in step_dir.iterdir():
        if child.is_dir():
            m = re.fullmatch(r"attempt-(\d+)", child.name)
            if m:
                max_num = max(max_num, int(m.group(1)))
    num = max_num + 1
    attempt_dir = step_dir / f"attempt-{num:02d}"
    attempt_dir.mkdir(parents=True, exist_ok=True)
    return num, attempt_dir


def _is_whitelisted_sandbox_file(path: Path, allow_audit_docs: bool) -> bool:
    name = path.name
    low_name = name.lower()
    ext = path.suffix.lower()
    if ext in ALLOWED_IMAGE_EXTS:
        return True
    if not allow_audit_docs:
        return False
    if low_name == "ai-asset-report.md":
        return True
    if BLOCKED_SANDBOX_NAMES.match(name):
        return False
    if low_name in ALLOWED_AUDIT_NAMES or low_name.endswith(ALLOWED_AUDIT_SUFFIXES):
        return True
    return False


def _stage_sandbox_items(base_dir: Path, patterns: list, dest_dir: Path, allow_audit_docs: bool) -> list[str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    staged: list[str] = []
    seen: set[str] = set()
    for raw in patterns or []:
        s = str(raw or "").strip()
        if not s:
            continue
        p = Path(s)
        pattern_str = str(p) if p.is_absolute() else str(base_dir / p)
        matches = [Path(m) for m in sorted(glob.glob(pattern_str, recursive=True))]
        for f in matches:
            if not f.is_file() or not _is_whitelisted_sandbox_file(f, allow_audit_docs):
                continue
            target_name = f.name
            key = target_name.lower()
            if key in seen:
                parent_tag = _safe_id(f.parent.name)
                target_name = f"{parent_tag}__{f.name}"
                key = target_name.lower()
                if key in seen:
                    target_name = f"{len(staged) + 1:02d}__{f.name}"
                    key = target_name.lower()
            seen.add(key)
            dst = dest_dir / target_name
            shutil.copy2(f, dst)
            staged.append(target_name)
    return staged


def _lock_sandbox_readonly(sandbox_dir: Path) -> None:
    for item in sandbox_dir.rglob("*"):
        if item.is_file():
            try:
                os.chmod(item, stat.S_IREAD)
            except OSError:
                pass


def _build_in_project_qa_sandbox(
    attempt_dir: Path,
    exec_project: Path,
    qa_skill_abs: Path,
    ref_patterns: list,
    ev_patterns: list,
) -> tuple[Path, list[str], list[str]]:
    sandbox_dir = attempt_dir / "qa-sandbox"
    ref_dir = sandbox_dir / "ref"
    ev_dir = sandbox_dir / "evidence"
    ref_dir.mkdir(parents=True, exist_ok=True)
    ev_dir.mkdir(parents=True, exist_ok=True)

    # Layer 3: Boundary Stopper (anti-upward config discovery)
    (sandbox_dir / ".qa-sandbox-boundary").write_text("BLIND_QA_ISOLATED_SANDBOX\n", encoding="utf-8")
    (sandbox_dir / "AGENTS.md").write_text(
        "# Blind QA Sandbox Boundary\n"
        "You are an isolated Blind QA Critic. Read ONLY `qa-skill.md`, `ref/*`, and `evidence/*` inside this folder.\n"
        "Do NOT inspect parent directories, source code, git history, docs, or builder logs.\n",
        encoding="utf-8",
    )
    shutil.copy2(qa_skill_abs, sandbox_dir / "qa-skill.md")

    # Layer 4: Whitelist-only staging
    staged_refs = _stage_sandbox_items(exec_project, ref_patterns, ref_dir, allow_audit_docs=False)
    staged_evs = _stage_sandbox_items(exec_project, ev_patterns, ev_dir, allow_audit_docs=True)

    # Layer 6: Lock staged files read-only
    _lock_sandbox_readonly(sandbox_dir)
    return sandbox_dir, staged_refs, staged_evs


def _load_fallback_builder_schema() -> dict:
    return {
        "type": "object",
        "required": ["taskId", "status", "summary", "filesChanged", "commandsRun", "qaChecks", "qaArtifacts", "blockers", "nextRecommendedStep"],
        "additionalProperties": False,
        "properties": {
            "taskId": {"type": "string"},
            "status": {"type": "string", "enum": ["success", "partial", "blocked", "failed"]},
            "summary": {"type": "string"},
            "filesChanged": {"type": "array", "items": {"type": "string"}},
            "commandsRun": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["command", "exitCode"],
                    "additionalProperties": False,
                    "properties": {
                        "command": {"type": "string"},
                        "exitCode": {"type": "integer"},
                        "note": {"type": "string"},
                    },
                },
            },
            "qaChecks": {"type": "object", "additionalProperties": True},
            "qaArtifacts": {"type": "array", "items": {"type": "string"}},
            "blockers": {"type": "array", "items": {"type": "string"}},
            "nextRecommendedStep": {"type": "string"},
        },
    }


def _map_cli_model_to_ui_tier(cli_model: str, explicit_tier: str = "", default_tier: str = "pro") -> str:
    allowed = {"inherit", "flash_lite", "flash", "pro"}
    if explicit_tier in allowed:
        return explicit_tier
    if cli_model in allowed:
        return cli_model
    low = (cli_model or "").lower()
    if "flash_lite" in low:
        return "flash_lite"
    if "flash" in low or "hydrogen" in low:
        return "flash"
    if "neon" in low or "opus" in low:
        return "pro"
    return default_tier


def _format_role_tools_block(registry: dict, role: str) -> str:
    tools = registry.get("tools") if isinstance(registry, dict) else None
    if not role or not isinstance(tools, list):
        return ""
    lines = []
    for t in tools:
        if not isinstance(t, dict):
            continue
        if role in (t.get("roles") or []):
            outs = ",".join(t.get("outputs") or [])
            lines.append(
                f"- {t.get('id')}: {t.get('path')} [entry: {t.get('entry')}] "
                f"(args: {t.get('argsSummary')}; out: {outs})"
            )
    if not lines:
        return ""
    return (
        f"\nVerified Reusable Tools for role '{role}' "
        "(Call these verified tools via JSON/CLI; do NOT rewrite equivalent boilerplate scripts. "
        "Consolidate multi-view QA renders into 2x1/2x2/3x2 contact sheets via build_contact_sheet.py "
        "or CaptureMultiViewPanelJson before staging):\n"
        + "\n".join(lines)
        + "\n"
    )


def _unity_editor_preflight(exec_project: Path) -> tuple[bool, str]:
    """Check running Unity Editor for modal dialog blocks and enable background auto-tick."""
    unity_bin = shutil.which("unity")
    if not unity_bin or not (exec_project / "ProjectSettings" / "ProjectVersion.txt").is_file():
        return True, ""
    try:
        st = subprocess.run(
            [unity_bin, "command", "editor", "status", "--project-path", str(exec_project), "--format", "json"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if st.returncode == 0 and st.stdout:
            if '"blocked_by_dialog"' in st.stdout:
                msg = f"Unity Editor at '{exec_project}' is blocked by a modal dialog. Dismiss it in Unity before retrying."
                try:
                    doc = json.loads(st.stdout)
                    dlg = doc.get("dialog") or (doc.get("data") or {}).get("dialog")
                    if isinstance(dlg, dict):
                        msg = f"Unity Editor blocked by modal dialog ('{dlg.get('title', '')}'): {dlg.get('message', '')}."
                except Exception:
                    pass
                return False, msg
            subprocess.run(
                [unity_bin, "command", "editor", "set_auto_tick", "--project-path", str(exec_project), "--enabled", "true"],
                capture_output=True,
                text=True,
                timeout=8,
            )
            return True, "auto_tick=true"
    except Exception:
        pass
    return True, ""


def _run_deterministic_precheck(
    precheck_script: Path,
    stage: str,
    step_id: str,
    qa_role: str,
    sandbox_dir: Path,
    out_report: Path,
    static_only: bool,
) -> tuple[int, dict | None]:
    if not precheck_script.is_file():
        return 10, None
    cmd = [
        sys.executable,
        "-B",
        str(precheck_script),
        "--stage",
        stage,
        "--step-id",
        step_id,
        "--qa-role",
        qa_role,
        "--sandbox-dir",
        str(sandbox_dir),
        "--out-report",
        str(out_report),
    ]
    if static_only:
        cmd.append("--static-only")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode in (0, 2):
        if out_report.is_file():
            try:
                return proc.returncode, _load_json(out_report)
            except Exception:
                pass
        if proc.stdout.strip():
            try:
                return proc.returncode, json.loads(proc.stdout)
            except Exception:
                pass
    return proc.returncode, None


async def _run_shared_pipeline(scope):
    ws = Path(WORKSPACES[0]).resolve() if WORKSPACES else Path.cwd().resolve()
    kit_root = Path(args.get("kitRoot", str(ws))).resolve()
    orch_root = kit_root / "scripts" / "orchestrator"

    roles_path = orch_root / "config" / "roles.json"
    roles_cfg = _load_json(roles_path) if roles_path.is_file() else {"roles": {}, "qaCritics": {}, "defaultMaxQaRetries": 2}
    roles_map = roles_cfg.get("roles", {})
    critics_map = roles_cfg.get("qaCritics", {})

    tool_registry_path = kit_root / "scripts" / "tool-registry.json"
    tool_registry = _load_json(tool_registry_path) if tool_registry_path.is_file() else {}
    qa_precheck_path = orch_root / "qa_precheck.py"

    # Load exact shared JSON schemas from disk (Single Source of Truth with watch_dispatch.ps1!)
    result_schema_path = orch_root / "schemas" / "result-schema.json"
    qa_schema_path = orch_root / "schemas" / "qa-report-schema.json"
    builder_schema = _load_json(result_schema_path) if result_schema_path.is_file() else _load_fallback_builder_schema()
    if not qa_schema_path.is_file():
        raise FileNotFoundError(f"Missing shared QA schema: {qa_schema_path}")
    qa_schema = _load_json(qa_schema_path)

    pipeline_path_arg = args.get("pipelinePath")
    write_state = bool(args.get("writeState", bool(pipeline_path_arg)))
    pipeline_path = None
    dispatch_dir = None
    pipe_doc = None

    if pipeline_path_arg:
        raw_p = Path(str(pipeline_path_arg))
        pipeline_path = raw_p.resolve() if raw_p.is_absolute() else (ws / raw_p).resolve()
        if not pipeline_path.is_file():
            raise FileNotFoundError(f"Shared pipeline.json not found: {pipeline_path}")
        pipe_doc = _load_json(pipeline_path)
        dispatch_dir = pipeline_path.parent
        project_root_str = str(pipe_doc.get("projectPath") or "").strip()
        exec_project = Path(project_root_str).resolve() if project_root_str else dispatch_dir.parent.parent
        steps = pipe_doc.get("steps") or []
        max_retries = int(args.get("maxQaRetries", pipe_doc.get("maxQaRetries", roles_cfg.get("defaultMaxQaRetries", 2))))
    else:
        pipe_doc = {"pipelineId": args.get("pipelineId", "adhoc-ui-run"), "status": "queued", "steps": args.get("steps") or []}
        exec_project = ws
        dispatch_dir = ws / "artifacts" / "dispatch"
        steps = pipe_doc["steps"]
        max_retries = int(args.get("maxQaRetries", roles_cfg.get("defaultMaxQaRetries", 2)))

    runs_root = dispatch_dir / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)

    if not steps:
        raise ValueError("No steps found. Provide Args={'pipelinePath': '...'} or Args={'steps': [...]}.")

    if write_state and pipeline_path is not None:
        pipe_doc["status"] = "running"
        pipe_doc["runner"] = "agy-ui-run_workflow"
        pipe_doc["startedAt"] = _utc_now()
        _save_json_atomic(pipeline_path, pipe_doc)

    # v4.5 Hybrid Parallel DAG setup (100% backward-compatible with v4.4 sequential pipelines)
    sys.path.insert(0, str(orch_root))
    import dag_scheduler  # type: ignore

    dag_ok, dag_errs, _ = dag_scheduler.validate_dag(steps)
    if not dag_ok:
        raise ValueError("Invalid pipeline DAG (0-token fail-fast): " + "; ".join(dag_errs))

    max_parallel = int(pipe_doc.get("maxParallel") or roles_cfg.get("defaultMaxParallel") or 3)
    max_blender_parallel = int(pipe_doc.get("maxBlenderParallel") or roles_cfg.get("defaultMaxBlenderParallel") or 2)
    stagger_seconds = float(pipe_doc.get("staggerSeconds") if pipe_doc.get("staggerSeconds") is not None else (roles_cfg.get("defaultStaggerSeconds") or 3))
    fail_policy = str(pipe_doc.get("failPolicy") or roles_cfg.get("defaultFailPolicy") or "cancel-dependents")
    auto_retry_on_qa_fail = bool(pipe_doc.get("autoRetryOnQaFail", True))
    state_lock = asyncio.Lock()
    summary_steps = []
    for s in steps:
        if s.get("status") == "done":
            sid = str(s["stepId"])
            log(f"[{sid}] Already done -- skipping (cross-mode resume).")
            summary_steps.append({"stepId": sid, "status": "done", "skipped": True})

    async def _save_state() -> None:
        if write_state and pipeline_path is not None:
            async with state_lock:
                _save_json_atomic(pipeline_path, pipe_doc)

    async def _execute_dag_step(step: dict, unity_lock: asyncio.Lock) -> str:
        step_id = str(step["stepId"])
        role = str(step.get("role", "level-assembly"))
        role_meta = roles_map.get(role, {})
        rlock, _pool = dag_scheduler.resolve_step_lock(step, roles_map)
        qa_spec = step.get("qa") or {}
        qa_role = str(qa_spec.get("qaRole") or role_meta.get("pairedQa") or "qa-level")
        critic_meta = critics_map.get(qa_role, {})
        qa_skill_rel = str(critic_meta.get("skillFile", f"scripts/orchestrator/qa-skills/{qa_role}.md"))
        qa_skill_abs = kit_root / qa_skill_rel
        stage_name = str(critic_meta.get("stage", role))

        builder_model = _map_cli_model_to_ui_tier(
            str(step.get("model") or role_meta.get("model") or "gemini-4-neon"),
            str(step.get("builderModel") or ""),
            "pro",
        )
        qa_model = _map_cli_model_to_ui_tier(
            str(qa_spec.get("model") or critic_meta.get("model") or "gemini-4-neon"),
            str(qa_spec.get("qaModel") or step.get("qaModel") or ""),
            "pro",
        )

        allowed_skills = ", ".join(role_meta.get("skills", []))
        unity_plugin_skills = ", ".join(role_meta.get("unityPluginSkills", []))
        allowed_lessons = ", ".join(role_meta.get("lessons", []))

        task_body = str(step.get("taskPrompt") or "").strip()
        task_file_rel = str(step.get("taskFile") or "").strip()
        if not task_body and task_file_rel:
            tf_path = Path(task_file_rel)
            tf_abs = tf_path if tf_path.is_absolute() else (exec_project / tf_path)
            if not tf_abs.is_file() and pipeline_path is not None:
                alt_abs = pipeline_path.parent.parent.parent / tf_path
                if alt_abs.is_file():
                    tf_abs = alt_abs
            if not tf_abs.is_file():
                raise FileNotFoundError(f"Step '{step_id}' taskFile not found: {tf_abs}")
            task_body = f"Execute the dispatched task in '{task_file_rel}' (taskId: {step_id})."
        if not task_body:
            raise ValueError(f"Step '{step_id}' requires 'taskFile' or 'taskPrompt'.")

        ref_files = qa_spec.get("refFiles") or qa_spec.get("refPaths") or []
        ev_files = qa_spec.get("evidenceFiles") or qa_spec.get("evidencePaths") or []
        static_only = bool(qa_spec.get("staticOnlyNote", False))

        phase(f"Step: {step_id} ({role} | lock={rlock})")
        step["status"] = "running"
        step["startedAt"] = _utc_now()
        await _save_state()

        prior_defects_text = ""
        step_passed = False
        builder_halt_status = ""
        fail_count = int(step.get("qaFailCount") or 0)
        if step.get("qa") is not None and auto_retry_on_qa_fail:
            attempts_remaining = max(1, max_retries - fail_count)
        else:
            attempts_remaining = 1

        for _attempt_idx in range(attempts_remaining):
            attempt_num, attempt_dir = _next_attempt_dir(runs_root, step_id)
            attempt_rel = f"artifacts/dispatch/runs/{_safe_id(step_id)}/attempt-{attempt_num:02d}"

            fix_block = (
                f"\n\nPrior QA attempt returned FAIL. Fix these exact defects:\n{prior_defects_text}"
                if prior_defects_text
                else ""
            )
            tools_block = _format_role_tools_block(tool_registry, role)
            unity_skill_seg = (
                f" | Official Unity Plugin Skills (via using-unity/unity-pipeline): {unity_plugin_skills}"
                if unity_plugin_skills
                else ""
            )
            b_prompt = (
                f"[Role: {role} | Kit Skills: {allowed_skills}{unity_skill_seg} | Lessons: {allowed_lessons}]\n"
                f"Project Root: {exec_project.as_posix()}\n"
                f"Follow rules/AGENTS.md strictly (Blender-only for all 3D mesh generation, zero C# procedural meshes; "
                f"load ONLY the allowed kit skills, official Unity plugin skills, and lessons).\n"
                f"{tools_block}\n"
                f"{task_body}{fix_block}\n\n"
                f"Run all required checks and return ONLY valid JSON via `finish` matching the schema (taskId: '{step_id}')."
            )
            # Acquire unity_lock for BOTH Unity Editor preflight & Unity Builder execution; release BEFORE Blind QA!
            if rlock == "unity":
                async with unity_lock:
                    editor_ok, preflight_note = _unity_editor_preflight(exec_project)
                    if not editor_ok:
                        log(f"[{step_id} #{attempt_num:02d}] BLOCKED by Unity Editor preflight: {preflight_note}")
                        builder_halt_status = "blocked"
                        step["status"] = "blocked"
                        step["builderError"] = preflight_note
                        step["finishedAt"] = _utc_now()
                        await _save_state()
                        break
                    b_res = await agent(
                        b_prompt,
                        schema=builder_schema,
                        role=f"{role} ({step_id} #{attempt_num:02d})",
                        model=builder_model,
                    )
            else:
                b_res = await agent(
                    b_prompt,
                    schema=builder_schema,
                    role=f"{role} ({step_id} #{attempt_num:02d})",
                    model=builder_model,
                )
            log(f"[{step_id} #{attempt_num:02d}] Builder status={b_res['status']} | {b_res['summary']}")

            if write_state:
                res_path = attempt_dir / "builder-result.json"
                _save_json_atomic(res_path, {"status": "SUCCESS", "runner": "agy-ui-run_workflow", "attempt": attempt_num, "structured_output": b_res})
                step["resultFile"] = f"{attempt_rel}/builder-result.json"
            step["builderStatus"] = b_res["status"]
            step["builderModel"] = builder_model
            step["lastAttemptDir"] = attempt_rel

            if b_res["status"] in ("blocked", "failed", "partial"):
                builder_halt_status = b_res["status"]
                step["status"] = b_res["status"]
                step["builderError"] = "; ".join(b_res.get("blockers") or []) or b_res["summary"]
                step["finishedAt"] = _utc_now()
                await _save_state()
                break

            if step.get("qa") is None:
                step_passed = True
                break

            if not qa_skill_abs.is_file():
                raise FileNotFoundError(f"Missing QA skill file: {qa_skill_abs}")

            merged_ev = list(dict.fromkeys(list(ev_files) + list(b_res.get("qaArtifacts") or [])))
            sandbox_dir, staged_refs, staged_evs = _build_in_project_qa_sandbox(
                attempt_dir, exec_project, qa_skill_abs, ref_files, merged_ev
            )
            step["qaSandboxDir"] = f"{attempt_rel}/qa-sandbox"

            qa_used_model = qa_model
            if not staged_evs:
                qa_used_model = "qa_precheck(0-token)"
                q_res = {
                    "stepId": step_id,
                    "stage": stage_name,
                    "qaSkill": qa_role,
                    "verdict": "FAIL",
                    "summary": "No whitelisted evidence files found to stage into Blind QA Sandbox.",
                    "evidenceReviewed": [],
                    "defects": [
                        {
                            "id": "QA-MISSING-EVIDENCE",
                            "severity": "blocker",
                            "evidenceImage": "none",
                            "region": "qa-sandbox/evidence",
                            "observed": "0 whitelisted evidence files matched qa.evidenceFiles / qaArtifacts.",
                            "expected": "All required renders and quantitative audit JSONs present.",
                            "fixHint": "Ensure Builder writes required QA PNGs and allowed audit JSONs to the declared evidence paths.",
                        }
                    ],
                }
            else:
                # Deterministic 0-Token Pre-QA Gate (exit 0 = static PASS, exit 2 = FAIL, exit 10 = proceed to AI)
                pre_rc, pre_res = _run_deterministic_precheck(
                    qa_precheck_path,
                    stage_name,
                    step_id,
                    qa_role,
                    sandbox_dir,
                    attempt_dir / "qa-precheck-report.json",
                    static_only,
                )
                if pre_rc in (0, 2) and isinstance(pre_res, dict):
                    q_res = pre_res
                    qa_used_model = "qa_precheck(0-token)"
                    log(f"[{step_id} #{attempt_num:02d}] Pre-QA 0-token gate verdict={q_res['verdict']} (AI Blind QA skipped)")
                else:
                    if pre_rc == 10:
                        log(f"[{step_id} #{attempt_num:02d}] Pre-QA deterministic checks PASSED -> forwarding to Blind QA AI")
                    extra_note = (
                        "\nNote: Static-only check requested -- do NOT fail solely for omitted PNG renders."
                        if static_only
                        else ""
                    )
                    # Layer 5: ZERO Builder summary/logs leaked into Blind QA prompt!
                    q_prompt = (
                        f"You are an independent Blind QA Critic ({qa_role}) for stepId '{step_id}' (stage: '{stage_name}').\n"
                        f"Your isolated read-only sandbox directory is: `{sandbox_dir.as_posix()}`\n"
                        f"Read ONLY files inside that sandbox:\n"
                        f"1. `{sandbox_dir.as_posix()}/qa-skill.md`\n"
                        f"2. Reference files in `ref/` ({len(staged_refs)} files): {json.dumps(staged_refs)}\n"
                        f"3. Evidence files in `evidence/` ({len(staged_evs)} files): {json.dumps(staged_evs)}\n"
                        f"STRICT ISOLATION: Do NOT read parent folders, source code, git logs, docs, or builder outputs.{extra_note}\n\n"
                        f"Return strict PASS/FAIL JSON via `finish` matching the schema."
                    )
                    q_res = await agent(
                        q_prompt,
                        schema=qa_schema,
                        role=f"{qa_role} ({step_id} #{attempt_num:02d})",
                        model=qa_model,
                    )

            log(f"[{step_id} #{attempt_num:02d}] QA verdict={q_res['verdict']} | {q_res['summary']}")

            if write_state:
                qa_out = attempt_dir / "qa-report.json"
                _save_json_atomic(qa_out, {"status": "SUCCESS", "runner": "agy-ui-run_workflow", "attempt": attempt_num, "qaModel": qa_used_model, "structured_output": q_res})
                step["qaReportFile"] = f"{attempt_rel}/qa-report.json"
            step["qaVerdict"] = q_res["verdict"]
            step["qaModel"] = qa_used_model
            step["qaSummary"] = q_res["summary"]

            if q_res["verdict"] == "PASS":
                step_passed = True
                break

            fail_count += 1
            step["qaFailCount"] = fail_count
            prior_defects_text = json.dumps(q_res.get("defects", []), indent=2, ensure_ascii=False)
            await _save_state()

        if step_passed:
            step["status"] = "done"
            step["finishedAt"] = _utc_now()
            await _save_state()
            summary_steps.append({"stepId": step_id, "status": "done", "qaVerdict": step.get("qaVerdict"), "lastAttemptDir": step.get("lastAttemptDir")})
            return "done"

        final_fail = builder_halt_status or ("needs_human" if fail_count >= max_retries else "qa_failed")
        step["status"] = final_fail
        step["finishedAt"] = _utc_now()
        await _save_state()
        summary_steps.append({"stepId": step_id, "status": final_fail, "qaFailCount": fail_count, "lastAttemptDir": step.get("lastAttemptDir")})
        return final_fail

    overall_status, _step_statuses = await dag_scheduler.run_dag_async(
        steps,
        roles_map,
        _execute_dag_step,
        max_parallel=max_parallel,
        max_blender_parallel=max_blender_parallel,
        stagger_seconds=stagger_seconds,
        fail_policy=fail_policy,
    )

    phase("Summary & Budget")
    usage = tokens_used(scope)
    if write_state and pipeline_path is not None:
        pipe_doc["status"] = overall_status
        pipe_doc["finishedAt"] = _utc_now()
        pipe_doc["exitCode"] = 0 if overall_status == "done" else (4 if overall_status == "needs_human" else 3)
        await _save_state()

    output = {
        "pipelineId": pipe_doc.get("pipelineId"),
        "pipelinePath": pipeline_path.as_posix() if pipeline_path else None,
        "status": overall_status,
        "steps": summary_steps,
        "tokensUsed": usage,
    }
    log("Total workflow tokens:", json.dumps(usage))
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return output


max_tokens = int(args.get("maxTokens", 1_200_000))
max_agents = int(args.get("maxAgents", 12))
max_seconds = int(args.get("maxSeconds", 2400))

try:
    result = await with_budget(_run_shared_pipeline, max_tokens=max_tokens, max_agents=max_agents, max_seconds=max_seconds)
except BudgetExceeded as exc:
    log("STOPPED BY BUDGET:", str(exc))
    print(json.dumps({"status": "budget_exceeded", "error": str(exc)}, indent=2))
    raise
