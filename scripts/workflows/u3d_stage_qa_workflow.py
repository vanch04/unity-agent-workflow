"""
Unity Agent Workflow v4.2 — Unified AGY UI `run_workflow` Runner (100% Shared with CLI `watch_dispatch.ps1`).

Reads and writes the EXACT same workflow contract as `scripts/dispatch/watch_dispatch.ps1`:
  - Spec & State : `<project>/artifacts/dispatch/pipeline.json` (pass via `Args={"pipelinePath": "..."}`)
  - Role Defaults: `scripts/dispatch/roles/roles.json`
  - Schemas      : `artifacts/dispatch/result-schema.json` & `scripts/dispatch/qa-report-schema.json`
  - QA Checklists: `scripts/dispatch/qa-skills/qa-*.md`
  - Outputs      : `result-<stepId>.json` & `qa-report-<stepId>.json` next to `pipeline.json`

Cross-Mode Resume Guarantee:
  - Steps with `status == "done"` are skipped automatically.
  - You can start a pipeline in CLI (`watch_dispatch.ps1`), resume in AGY UI (`run_workflow`),
    or vice versa — zero duplicated definitions or state drift.

Usage in AGY UI:
  run_workflow(
      ScriptPath="<kit>/scripts/workflows/u3d_stage_qa_workflow.py",
      Args={"pipelinePath": "artifacts/dispatch/pipeline.json"},
      Description="Run shared v4.2 Unity pipeline"
  )

Also supports inline `Args={"steps": [...]}` for quick ad-hoc runs without writing `pipeline.json`.
"""
import json
from datetime import datetime, timezone
from pathlib import Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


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


def _map_cli_model_to_ui_tier(cli_model: str, explicit_tier: str = "", default_tier: str = "inherit") -> str:
    allowed = {"inherit", "flash_lite", "flash", "pro"}
    if explicit_tier in allowed:
        return explicit_tier
    if cli_model in allowed:
        return cli_model
    low = (cli_model or "").lower()
    if "flash_lite" in low:
        return "flash_lite"
    if "flash" in low or "carbon-low" in low or "carbon-medium" in low or "hydrogen" in low:
        return "flash"
    if "neon" in low or "carbon-high" in low or "opus" in low:
        return "pro"
    return default_tier


async def _run_shared_pipeline(scope):
    ws = Path(WORKSPACES[0]).resolve() if WORKSPACES else Path.cwd().resolve()
    kit_root = Path(args.get("kitRoot", str(ws))).resolve()

    roles_path = kit_root / "scripts" / "dispatch" / "roles" / "roles.json"
    roles_cfg = _load_json(roles_path) if roles_path.is_file() else {"roles": {}, "qaCritics": {}, "defaultMaxQaRetries": 2}
    roles_map = roles_cfg.get("roles", {})
    critics_map = roles_cfg.get("qaCritics", {})

    # Load exact shared JSON schemas from disk (Single Source of Truth with watch_dispatch.ps1!)
    result_schema_path = kit_root / "artifacts" / "dispatch" / "result-schema.json"
    qa_schema_path = kit_root / "scripts" / "dispatch" / "qa-report-schema.json"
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
        steps = pipe_doc["steps"]
        max_retries = int(args.get("maxQaRetries", roles_cfg.get("defaultMaxQaRetries", 2)))

    if not steps:
        raise ValueError("No steps found. Provide Args={'pipelinePath': '...'} or Args={'steps': [...]}.")

    if write_state and pipeline_path is not None:
        pipe_doc["status"] = "running"
        pipe_doc["runner"] = "agy-ui-run_workflow"
        pipe_doc["startedAt"] = _utc_now()
        _save_json_atomic(pipeline_path, pipe_doc)

    overall_status = "done"
    summary_steps = []

    for step in steps:
        step_id = str(step["stepId"])
        if step.get("status") == "done":
            log(f"[{step_id}] Already done — skipping (cross-mode resume).")
            summary_steps.append({"stepId": step_id, "status": "done", "skipped": True})
            continue

        role = str(step.get("role", "level-assembly"))
        role_meta = roles_map.get(role, {})
        qa_spec = step.get("qa") or {}
        qa_role = str(qa_spec.get("qaRole") or role_meta.get("pairedQa") or "qa-level")
        critic_meta = critics_map.get(qa_role, {})
        qa_skill_rel = str(critic_meta.get("skillFile", f"scripts/dispatch/qa-skills/{qa_role}.md"))
        stage_name = str(critic_meta.get("stage", role))

        builder_model = _map_cli_model_to_ui_tier(
            str(step.get("model") or role_meta.get("model") or ""),
            str(step.get("builderModel") or ""),
            "inherit",
        )
        qa_model = _map_cli_model_to_ui_tier(
            str(qa_spec.get("model") or critic_meta.get("model") or ""),
            str(qa_spec.get("qaModel") or step.get("qaModel") or ""),
            "flash",
        )

        allowed_skills = ", ".join(role_meta.get("skills", []))
        allowed_lessons = ", ".join(role_meta.get("lessons", []))

        task_body = str(step.get("taskPrompt") or "").strip()
        task_file_rel = str(step.get("taskFile") or "").strip()
        if not task_body and task_file_rel:
            task_body = f"Execute the dispatched task in '{task_file_rel}' (taskId: {step_id})."
        if not task_body:
            raise ValueError(f"Step '{step_id}' requires 'taskFile' or 'taskPrompt'.")

        ref_files = qa_spec.get("refFiles") or qa_spec.get("refPaths") or []
        ev_files = qa_spec.get("evidenceFiles") or qa_spec.get("evidencePaths") or []
        static_only = bool(qa_spec.get("staticOnlyNote", False))

        phase(f"Step: {step_id} ({role})")
        if write_state and pipeline_path is not None:
            step["status"] = "running"
            step["startedAt"] = _utc_now()
            _save_json_atomic(pipeline_path, pipe_doc)

        prior_defects_text = ""
        step_passed = False
        fail_count = int(step.get("qaFailCount") or 0)
        attempts_remaining = max(1, max_retries - fail_count) if step.get("qa") is not None else 1

        for attempt_idx in range(attempts_remaining):
            fix_block = (
                f"\n\nPrior QA attempt returned FAIL. Fix these exact defects:\n{prior_defects_text}"
                if prior_defects_text
                else ""
            )
            b_prompt = (
                f"[Role: {role} | Allowed Skills: {allowed_skills} | Lessons: {allowed_lessons}]\n"
                f"Project Root: {exec_project.as_posix()}\n"
                f"Follow rules/AGENTS.md strictly (Blender-only for all 3D mesh generation, zero C# procedural meshes; "
                f"load ONLY the allowed role/task skills and lessons).\n\n"
                f"{task_body}{fix_block}\n\n"
                f"Run all required checks and return ONLY valid JSON via `finish` matching the schema (taskId: '{step_id}')."
            )
            b_res = await agent(
                b_prompt,
                schema=builder_schema,
                role=f"{role} ({step_id})",
                model=builder_model,
            )
            log(f"[{step_id}] Builder status={b_res['status']} | {b_res['summary']}")

            if write_state and dispatch_dir is not None:
                res_path = dispatch_dir / f"result-{step_id}.json"
                _save_json_atomic(res_path, {"status": "SUCCESS", "runner": "agy-ui-run_workflow", "structured_output": b_res})
                step["resultFile"] = f"artifacts/dispatch/result-{step_id}.json"
            step["builderStatus"] = b_res["status"]
            step["builderModel"] = builder_model

            if b_res["status"] in ("blocked", "failed", "partial"):
                overall_status = b_res["status"]
                step["status"] = b_res["status"]
                step["builderError"] = "; ".join(b_res.get("blockers") or []) or b_res["summary"]
                step["finishedAt"] = _utc_now()
                if write_state and pipeline_path is not None:
                    _save_json_atomic(pipeline_path, pipe_doc)
                break

            if step.get("qa") is None:
                step_passed = True
                break

            merged_ev = list(dict.fromkeys(list(ev_files) + list(b_res.get("qaArtifacts") or [])))
            extra_note = (
                "\nNote: Static-only check requested — do NOT fail solely for omitted PNG renders."
                if static_only
                else ""
            )
            q_prompt = (
                f"You are an independent QA critic ({qa_role}) for stepId '{step_id}' (stage: '{stage_name}').\n"
                f"Do NOT inspect source code, git logs, or builder docs — judge strictly ONLY from:\n"
                f"1. `{qa_skill_rel}`\n"
                f"2. Reference files: {json.dumps(ref_files)}\n"
                f"3. Evidence files/paths: {json.dumps(merged_ev)}\n"
                f"4. Stage audit JSON:\n```json\n{json.dumps(b_res, indent=2, ensure_ascii=False)}\n```{extra_note}\n\n"
                f"Return strict PASS/FAIL JSON via `finish` matching the schema."
            )
            q_res = await agent(
                q_prompt,
                schema=qa_schema,
                role=f"{qa_role} ({step_id})",
                model=qa_model,
            )
            log(f"[{step_id}] QA verdict={q_res['verdict']} | {q_res['summary']}")

            if write_state and dispatch_dir is not None:
                qa_out = dispatch_dir / f"qa-report-{step_id}.json"
                _save_json_atomic(qa_out, {"status": "SUCCESS", "runner": "agy-ui-run_workflow", "structured_output": q_res})
                step["qaReportFile"] = f"artifacts/dispatch/qa-report-{step_id}.json"
            step["qaVerdict"] = q_res["verdict"]
            step["qaModel"] = qa_model
            step["qaSummary"] = q_res["summary"]

            if q_res["verdict"] == "PASS":
                step_passed = True
                break

            fail_count += 1
            step["qaFailCount"] = fail_count
            prior_defects_text = json.dumps(q_res.get("defects", []), indent=2, ensure_ascii=False)
            if write_state and pipeline_path is not None:
                _save_json_atomic(pipeline_path, pipe_doc)

        if step_passed:
            step["status"] = "done"
            step["finishedAt"] = _utc_now()
            if write_state and pipeline_path is not None:
                _save_json_atomic(pipeline_path, pipe_doc)
            summary_steps.append({"stepId": step_id, "status": "done", "qaVerdict": step.get("qaVerdict")})
        else:
            if overall_status == "done":
                overall_status = "needs_human" if fail_count >= max_retries else "qa_failed"
                step["status"] = overall_status
                step["finishedAt"] = _utc_now()
                if write_state and pipeline_path is not None:
                    _save_json_atomic(pipeline_path, pipe_doc)
            summary_steps.append({"stepId": step_id, "status": step.get("status"), "qaFailCount": fail_count})
            break

    phase("Summary & Budget")
    usage = tokens_used(scope)
    if write_state and pipeline_path is not None:
        pipe_doc["status"] = overall_status
        pipe_doc["finishedAt"] = _utc_now()
        pipe_doc["exitCode"] = 0 if overall_status == "done" else (4 if overall_status == "needs_human" else 3)
        _save_json_atomic(pipeline_path, pipe_doc)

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


max_tokens = int(args.get("maxTokens", 300_000))
max_agents = int(args.get("maxAgents", 8))
max_seconds = int(args.get("maxSeconds", 600))

try:
    result = await with_budget(_run_shared_pipeline, max_tokens=max_tokens, max_agents=max_agents, max_seconds=max_seconds)
except BudgetExceeded as exc:
    log("STOPPED BY BUDGET:", str(exc))
    print(json.dumps({"status": "budget_exceeded", "error": str(exc)}, indent=2))
    raise
