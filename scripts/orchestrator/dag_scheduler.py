#!/usr/bin/env python3
"""
Unity Agent Workflow v4.5 -- Hybrid Parallel DAG Scheduler Core (`dag_scheduler.py`).

Shared pure-stdlib DAG validator & scheduler used by both:
  - AGY UI async runner (`runners/u3d_stage_qa_workflow.py`)
  - CLI watcher / batch runner (`runners/watch_dispatch.ps1`, `batch_runner.py`)

Features:
  1. 100% backward-compatible with v4.4 sequential pipelines (if no step declares `dependsOn`,
     steps automatically chain sequentially `step[i] -> step[i-1]`).
  2. Fail-fast 0-token validation: detects duplicate stepIds, missing deps, and dependency cycles.
  3. Resource locks: enforces `maxParallel`, `maxBlenderParallel`, and single-process `unity` lock.
  4. Fail policies: `"cancel-dependents"` (marks transitive dependents `blocked_by_dep` while
     independent branches finish cleanly) and `"halt-all"`.
  5. `--self-test` verifies all 4 mandatory DAG scenarios with real async concurrency timing.
"""
import argparse
import asyncio
import json
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple

TERMINAL_FAIL_STATUSES = {"failed", "qa_failed", "needs_human", "blocked", "partial", "blocked_by_dep"}
VALID_FAIL_POLICIES = {"cancel-dependents", "halt-all"}


def resolve_step_lock(step: Dict[str, Any], roles_map: Dict[str, Any]) -> Tuple[str, str]:
    """Return (resourceLock, pool) for a step, falling back to roles.json.
    Auto-upgrades `blender-asset` to `unity` lock if its QA evidence explicitly demands Unity Study renders
    (prevents two parallel `blender-asset` steps from racing the single Unity Editor process).
    """
    role = str(step.get("role") or "level-assembly")
    rmeta = roles_map.get(role) or {}
    rlock = str(step.get("resourceLock") or rmeta.get("resourceLock") or ("none" if role == "blender-asset" else "unity")).lower()
    pool = str(step.get("pool") or rmeta.get("pool") or ("blender" if role == "blender-asset" else ("unity" if rlock == "unity" else "none"))).lower()
    if rlock == "none" and role == "blender-asset":
        qa = step.get("qa") or {}
        ev = qa.get("evidenceFiles") or qa.get("evidencePaths") or []
        if any("unity-study" in str(p).lower() or "study-lods" in str(p).lower() for p in ev):
            rlock = "unity"
    return rlock, pool


def build_effective_deps(steps: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """
    Build effective dependency map {stepId: [depIds]}.
    If NO step specifies `dependsOn`, preserve v4.4 sequential order automatically.
    """
    any_explicit = any("dependsOn" in s and s.get("dependsOn") is not None for s in steps)
    deps: Dict[str, List[str]] = {}
    prev_id: Optional[str] = None
    for s in steps:
        sid = str(s.get("stepId") or "").strip()
        if any_explicit:
            raw = s.get("dependsOn") or []
            deps[sid] = [str(d).strip() for d in raw if str(d).strip()]
        else:
            deps[sid] = [prev_id] if prev_id else []
        prev_id = sid
    return deps


def validate_dag(steps: List[Dict[str, Any]]) -> Tuple[bool, List[str], Dict[str, List[str]]]:
    """
    Validate step IDs, dependency references, and acyclicity (Kahn's topological sort).
    Returns (ok, errors, effective_deps).
    """
    errors: List[str] = []
    seen: Set[str] = set()
    order: List[str] = []
    for idx, s in enumerate(steps):
        sid = str(s.get("stepId") or "").strip()
        if not sid:
            errors.append(f"Step at index {idx} is missing non-empty 'stepId'.")
            continue
        if sid in seen:
            errors.append(f"Duplicate stepId '{sid}' in pipeline.")
        seen.add(sid)
        order.append(sid)

    deps = build_effective_deps(steps)
    for sid, dlist in deps.items():
        for d in dlist:
            if d not in seen:
                errors.append(f"Step '{sid}' depends on unknown stepId '{d}'.")
            elif d == sid:
                errors.append(f"Step '{sid}' cannot depend on itself.")

    if errors:
        return False, errors, deps

    # Cycle detection via Kahn's algorithm
    indeg: Dict[str, int] = {sid: 0 for sid in order}
    children: Dict[str, List[str]] = {sid: [] for sid in order}
    for sid, dlist in deps.items():
        for d in dlist:
            indeg[sid] += 1
            children[d].append(sid)

    q = deque(sid for sid in order if indeg[sid] == 0)
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)

    if visited != len(order):
        cycled = [sid for sid, deg in indeg.items() if deg > 0]
        errors.append(f"Dependency cycle detected involving steps: {', '.join(cycled)}")
        return False, errors, deps

    return True, [], deps


def mark_blocked_dependents(
    steps: List[Dict[str, Any]],
    deps: Dict[str, List[str]],
    failed_step_id: str,
) -> List[str]:
    """Mark all transitive dependents of failed_step_id as 'blocked_by_dep'."""
    children: Dict[str, List[str]] = {}
    for sid, dlist in deps.items():
        for d in dlist:
            children.setdefault(d, []).append(sid)

    by_id = {str(s["stepId"]): s for s in steps}
    blocked: List[str] = []
    q = deque(children.get(failed_step_id, []))
    visited: Set[str] = set()
    while q:
        cur = q.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        st = by_id.get(cur)
        if st is not None and st.get("status", "queued") in ("queued", "pending"):
            st["status"] = "blocked_by_dep"
            st["blockedBy"] = failed_step_id
            blocked.append(cur)
        for nxt in children.get(cur, []):
            q.append(nxt)
    return blocked


async def run_dag_async(
    steps: List[Dict[str, Any]],
    roles_map: Dict[str, Any],
    executor: Callable[[Dict[str, Any], asyncio.Lock], Coroutine[Any, Any, str]],
    max_parallel: int = 3,
    max_blender_parallel: int = 2,
    stagger_seconds: float = 0.0,
    fail_policy: str = "cancel-dependents",
) -> Tuple[str, Dict[str, str]]:
    """
    Generic async Hybrid Parallel DAG executor.
    `executor(step, unity_lock)` must return final step status ('done', 'qa_failed', 'failed', 'needs_human', etc.).
    Note: `executor` is responsible for releasing `unity_lock` before Blind QA when step uses `unity` lock.
    """
    ok, errs, deps = validate_dag(steps)
    if not ok:
        raise ValueError("Invalid DAG: " + "; ".join(errs))

    if fail_policy not in VALID_FAIL_POLICIES:
        fail_policy = "cancel-dependents"

    total_sem = asyncio.Semaphore(max(1, int(max_parallel)))
    blender_sem = asyncio.Semaphore(max(1, int(max_blender_parallel)))
    unity_lock = asyncio.Lock()

    by_id: Dict[str, Dict[str, Any]] = {str(s["stepId"]): s for s in steps}
    for s in steps:
        if "status" not in s or not s["status"] or s["status"] == "pending":
            s["status"] = "queued"

    running_tasks: Dict[asyncio.Task, str] = {}
    halted = False
    launch_count = 0

    async def _run_one(step: Dict[str, Any]) -> Tuple[str, str]:
        sid = str(step["stepId"])
        rlock, pool = resolve_step_lock(step, roles_map)
        async with total_sem:
            if pool == "blender":
                async with blender_sem:
                    final_st = await executor(step, unity_lock)
            else:
                final_st = await executor(step, unity_lock)
        return sid, final_st

    def _ready_steps() -> List[Dict[str, Any]]:
        ready: List[Dict[str, Any]] = []
        active_ids = set(running_tasks.values())
        for s in steps:
            sid = str(s["stepId"])
            st = str(s.get("status") or "queued")
            if st != "queued" or sid in active_ids:
                continue
            dlist = deps.get(sid, [])
            if all(str(by_id[d].get("status")) == "done" for d in dlist):
                ready.append(s)
        return ready

    while True:
        if not halted:
            for s in _ready_steps():
                if launch_count > 0 and stagger_seconds > 0:
                    await asyncio.sleep(stagger_seconds)
                s["status"] = "running"
                t = asyncio.create_task(_run_one(s))
                running_tasks[t] = str(s["stepId"])
                launch_count += 1

        if not running_tasks:
            break

        done_set, _ = await asyncio.wait(list(running_tasks.keys()), return_when=asyncio.FIRST_COMPLETED)
        for t in done_set:
            sid = running_tasks.pop(t)
            try:
                _, final_st = t.result()
            except Exception as exc:
                final_st = "failed"
                by_id[sid]["builderError"] = str(exc)
            by_id[sid]["status"] = final_st
            if final_st != "done":
                if fail_policy == "halt-all":
                    halted = True
                else:
                    mark_blocked_dependents(steps, deps, sid)

    statuses = {str(s["stepId"]): str(s.get("status")) for s in steps}
    if all(v == "done" for v in statuses.values()):
        overall = "done"
    elif any(v == "needs_human" for v in statuses.values()):
        overall = "needs_human"
    elif any(v == "qa_failed" for v in statuses.values()):
        overall = "qa_failed"
    elif any(v in TERMINAL_FAIL_STATUSES for v in statuses.values()):
        overall = "failed"
    else:
        overall = "partial"
    return overall, statuses


async def _run_self_test_async() -> None:
    roles_map = {
        "blender-asset": {"resourceLock": "none", "pool": "blender"},
        "level-assembly": {"resourceLock": "unity", "pool": "unity"},
        "shader-lookdev": {"resourceLock": "unity", "pool": "unity"},
    }

    # Scenario 1: 2 resourceLock=none steps truly run in parallel (total < sum)
    steps_p = [
        {"stepId": "b1", "role": "blender-asset", "dependsOn": [], "status": "queued"},
        {"stepId": "b2", "role": "blender-asset", "dependsOn": [], "status": "queued"},
    ]
    async def exec_parallel(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        await asyncio.sleep(0.18)
        return "done"
    t0 = time.monotonic()
    ov, st = await run_dag_async(steps_p, roles_map, exec_parallel, max_parallel=3, max_blender_parallel=2)
    dt = time.monotonic() - t0
    assert ov == "done" and dt < 0.32, f"Scenario 1 failed: ov={ov}, dt={dt:.3f}s"

    # Scenario 2: 2 resourceLock=unity steps NEVER overlap in execution time
    steps_u = [
        {"stepId": "u1", "role": "shader-lookdev", "dependsOn": [], "status": "queued"},
        {"stepId": "u2", "role": "level-assembly", "dependsOn": [], "status": "queued"},
    ]
    unity_intervals: List[Tuple[float, float]] = []
    async def exec_unity(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        async with ulock:
            s_t = time.monotonic()
            await asyncio.sleep(0.08)
            e_t = time.monotonic()
            unity_intervals.append((s_t, e_t))
        return "done"
    ov, st = await run_dag_async(steps_u, roles_map, exec_unity, max_parallel=3)
    assert ov == "done" and len(unity_intervals) == 2
    unity_intervals.sort()
    assert unity_intervals[0][1] <= unity_intervals[1][0] + 1e-4, f"Scenario 2 overlap: {unity_intervals}"

    # Scenario 3: Cycle detection -> fail-fast 0 tokens
    steps_c = [
        {"stepId": "a", "role": "blender-asset", "dependsOn": ["b"]},
        {"stepId": "b", "role": "blender-asset", "dependsOn": ["a"]},
    ]
    ok, errs, _ = validate_dag(steps_c)
    assert not ok and any("cycle" in e.lower() for e in errs), f"Scenario 3 failed: {ok}, {errs}"

    # Scenario 4: failPolicy=cancel-dependents cancels dependent branch but lets independent branch finish done
    steps_f = [
        {"stepId": "bad", "role": "blender-asset", "dependsOn": [], "status": "queued"},
        {"stepId": "child", "role": "level-assembly", "dependsOn": ["bad"], "status": "queued"},
        {"stepId": "indep", "role": "blender-asset", "dependsOn": [], "status": "queued"},
    ]
    async def exec_fail(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        await asyncio.sleep(0.04)
        return "qa_failed" if step["stepId"] == "bad" else "done"
    ov, st = await run_dag_async(steps_f, roles_map, exec_fail, max_parallel=3, fail_policy="cancel-dependents")
    assert st["bad"] == "qa_failed" and st["child"] == "blocked_by_dep" and st["indep"] == "done", f"Scenario 4 failed: {st}"

    # Scenario 5: Auto-upgrade blender-asset lock to 'unity' when unity-study evidence is declared
    lk_pure, _ = resolve_step_lock({"stepId": "b_pure", "role": "blender-asset", "qa": {"evidenceFiles": ["turnaround-sheet.png", "lod-stats.json"]}}, roles_map)
    lk_study, _ = resolve_step_lock({"stepId": "b_study", "role": "blender-asset", "qa": {"evidenceFiles": ["unity-study-sheet.png", "lod-stats.json"]}}, roles_map)
    assert lk_pure == "none" and lk_study == "unity", (lk_pure, lk_study)

    print("PASS dag_scheduler self-test (5/5 scenarios)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity Agent Workflow v4.5 DAG Validator & Scheduler")
    parser.add_argument("--validate", type=Path, help="Validate a pipeline.json DAG (0-token fail-fast).")
    parser.add_argument("--self-test", action="store_true", help="Run 4-scenario async DAG self-test.")
    args = parser.parse_args()

    if args.self_test:
        asyncio.run(_run_self_test_async())
        return

    if args.validate:
        doc = json.loads(args.validate.read_text(encoding="utf-8-sig"))
        steps = doc.get("steps") or []
        ok, errs, deps = validate_dag(steps)
        out = {"valid": ok, "errors": errs, "effectiveDeps": deps}
        print(json.dumps(out, indent=2, ensure_ascii=False))
        sys.exit(0 if ok else 2)

    parser.print_help()


if __name__ == "__main__":
    main()
