"""
Unity Agent Workflow v4.1 — Native AGY UI `run_workflow` Stage + QA Pipeline Template.

Default in-UI orchestrator replacing the external PowerShell polling loop for day-to-day runs:
  - Runs directly via Antigravity UI `run_workflow(ScriptPath=..., Args=...)` (no external watcher).
  - Supports multi-step `pipeline` execution (`blender-asset` / `shader-lookdev` / `flora-terrain` / `level-assembly`).
  - Enforces strict JSON schemas on both Builder and QA Critic, plus `with_budget(...)` caps.
  - Automatically runs a fresh QA Critic per attempt (blind to Builder logs) and loops up to
    `maxQaRetries` before halting with `status: "needs_human"` for user escalation via `ask_question`.

Note:
  - For OS-level physical isolation (`%TEMP%` sandbox, `--sandbox`, `allow: []`), use
    `scripts/dispatch/watch_dispatch.ps1` instead (see `docs/AGY_DISPATCH_BRIDGE.md`).

Example Args:
  {
    "steps": [
      {
        "stepId": "shader-audit",
        "role": "shader-lookdev",
        "taskPrompt": "Run python -B scripts/python/lint_shaders.py packages/com.vanch.u3d-workflow.urp/Shaders and summarize.",
        "evidencePaths": ["packages/com.vanch.u3d-workflow.urp/Shaders"],
        "refPaths": [],
        "builderModel": "flash",
        "qaModel": "flash"
      }
    ],
    "maxQaRetries": 2,
    "maxTokens": 300000,
    "maxAgents": 8,
    "maxSeconds": 600
  }
"""
import json
from pathlib import Path

BUILDER_SCHEMA = {
    "type": "object",
    "required": ["stepId", "status", "summary", "filesChanged", "qaArtifacts", "blockers"],
    "properties": {
        "stepId": {"type": "string"},
        "status": {"type": "string", "enum": ["success", "partial", "blocked", "failed"]},
        "summary": {"type": "string"},
        "filesChanged": {"type": "array", "items": {"type": "string"}},
        "qaArtifacts": {"type": "array", "items": {"type": "string"}},
        "blockers": {"type": "array", "items": {"type": "string"}},
    },
}

QA_SCHEMA = {
    "type": "object",
    "required": ["stepId", "stage", "qaSkill", "verdict", "summary", "defects", "evidenceReviewed"],
    "properties": {
        "stepId": {"type": "string"},
        "stage": {"type": "string", "enum": ["blender-asset", "shader-lookdev", "flora-terrain", "level-assembly"]},
        "qaSkill": {"type": "string"},
        "verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
        "summary": {"type": "string"},
        "evidenceReviewed": {"type": "array", "items": {"type": "string"}},
        "defects": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "severity", "evidenceImage", "region", "observed", "expected", "fixHint"],
                "properties": {
                    "id": {"type": "string"},
                    "severity": {"type": "string", "enum": ["blocker", "major", "minor"]},
                    "evidenceImage": {"type": "string"},
                    "region": {"type": "string"},
                    "observed": {"type": "string"},
                    "expected": {"type": "string"},
                    "fixHint": {"type": "string"},
                },
            },
        },
    },
}


def _load_roles(kit_root: Path) -> dict:
    roles_path = kit_root / "scripts" / "dispatch" / "roles" / "roles.json"
    if roles_path.is_file():
        return json.loads(roles_path.read_text(encoding="utf-8-sig"))
    return {"roles": {}, "qaCritics": {}, "defaultMaxQaRetries": 2}


def _normalize_model_tier(name: str, default: str) -> str:
    allowed = {"inherit", "flash_lite", "flash", "pro"}
    return name if name in allowed else default


async def _run_pipeline(scope):
    ws = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
    kit_root = Path(args.get("kitRoot", str(ws)))
    roles_cfg = _load_roles(kit_root)
    roles_map = roles_cfg.get("roles", {})
    critics_map = roles_cfg.get("qaCritics", {})

    steps = args.get("steps") or []
    if not steps:
        raise ValueError("Provide a non-empty 'steps' list in Args.")

    max_retries = int(args.get("maxQaRetries", roles_cfg.get("defaultMaxQaRetries", 2)))
    step_reports = []
    final_status = "done"

    for step in steps:
        step_id = str(step["stepId"])
        role = str(step.get("role", "level-assembly"))
        role_meta = roles_map.get(role, {})
        qa_role = str(step.get("qaRole") or role_meta.get("pairedQa") or "qa-level")
        critic_meta = critics_map.get(qa_role, {})
        qa_skill_rel = str(critic_meta.get("skillFile", f"scripts/dispatch/qa-skills/{qa_role}.md"))
        stage_name = str(critic_meta.get("stage", role))

        builder_model = _normalize_model_tier(str(step.get("builderModel", "inherit")), "inherit")
        qa_model = _normalize_model_tier(str(step.get("qaModel", "flash")), "flash")
        allowed_skills = ", ".join(role_meta.get("skills", []))
        allowed_lessons = ", ".join(role_meta.get("lessons", []))

        task_body = str(step.get("taskPrompt", "")).strip()
        if not task_body and step.get("taskFile"):
            task_body = f"Execute the task specification in `{step['taskFile']}`."
        ref_paths = step.get("refPaths") or []
        evidence_paths = step.get("evidencePaths") or []
        static_only = bool(step.get("staticOnlyNote", False))

        phase(f"Step: {step_id} ({role})")
        prior_defects_text = ""
        passed = False
        attempt_history = []

        for attempt in range(1, max_retries + 1):
            fix_block = (
                f"\n\nPrior QA attempt returned FAIL. Fix these exact defects:\n{prior_defects_text}"
                if prior_defects_text
                else ""
            )
            b_prompt = (
                f"[Role: {role} | Allowed Skills: {allowed_skills} | Lessons: {allowed_lessons}]\n"
                f"StepId: {step_id} (attempt {attempt}/{max_retries})\n"
                f"Follow rules/AGENTS.md strictly (100% Blender-only for 3D meshes, zero C# mesh generation).\n\n"
                f"{task_body}{fix_block}\n\n"
                f"Return ONLY valid JSON via `finish` matching BUILDER_SCHEMA."
            )
            b_res = await agent(
                b_prompt,
                schema=BUILDER_SCHEMA,
                role=f"{role} ({step_id} #{attempt})",
                model=builder_model,
            )
            log(f"[{step_id} #{attempt}] Builder status={b_res['status']} | {b_res['summary']}")

            if b_res["status"] in ("blocked", "failed", "partial"):
                final_status = b_res["status"]
                attempt_history.append({"attempt": attempt, "builder": b_res, "qa": None})
                break

            ev_list = list(dict.fromkeys(evidence_paths + (b_res.get("qaArtifacts") or [])))
            extra_note = (
                "\nNote: Static-only check requested — do NOT fail solely for omitted PNG renders."
                if static_only
                else ""
            )
            q_prompt = (
                f"You are an independent QA critic ({qa_role}) for stepId '{step_id}' (stage: '{stage_name}').\n"
                f"Do NOT inspect source code, git logs, or builder docs — read ONLY:\n"
                f"1. `{qa_skill_rel}`\n"
                f"2. Reference files: {json.dumps(ref_paths)}\n"
                f"3. Evidence files/paths: {json.dumps(ev_list)}\n"
                f"4. Stage summary JSON:\n```json\n{json.dumps(b_res, indent=2, ensure_ascii=False)}\n```{extra_note}\n\n"
                f"Return strict PASS/FAIL JSON via `finish` matching QA_SCHEMA."
            )
            q_res = await agent(
                q_prompt,
                schema=QA_SCHEMA,
                role=f"{qa_role} ({step_id} #{attempt})",
                model=qa_model,
            )
            log(f"[{step_id} #{attempt}] QA verdict={q_res['verdict']} | {q_res['summary']}")
            attempt_history.append({"attempt": attempt, "builder": b_res, "qa": q_res})

            if q_res["verdict"] == "PASS":
                passed = True
                break
            prior_defects_text = json.dumps(q_res.get("defects", []), indent=2, ensure_ascii=False)

        step_reports.append({
            "stepId": step_id,
            "role": role,
            "qaRole": qa_role,
            "passed": passed,
            "attempts": attempt_history,
        })
        if not passed:
            if final_status == "done":
                final_status = "needs_human"
            log(f"[{step_id}] Halted with status={final_status}")
            break

    phase("Summary & Budget")
    usage = tokens_used(scope)
    output = {"status": final_status, "steps": step_reports, "tokensUsed": usage}
    log("Total workflow tokens:", json.dumps(usage))
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return output


max_tokens = int(args.get("maxTokens", 300_000))
max_agents = int(args.get("maxAgents", 8))
max_seconds = int(args.get("maxSeconds", 600))

try:
    result = await with_budget(_run_pipeline, max_tokens=max_tokens, max_agents=max_agents, max_seconds=max_seconds)
except BudgetExceeded as exc:
    log("STOPPED BY BUDGET:", str(exc))
    print(json.dumps({"status": "budget_exceeded", "error": str(exc)}, indent=2))
    raise
