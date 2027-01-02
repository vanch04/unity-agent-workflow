#!/usr/bin/env python3
"""
Unity Agent Workflow v6.0 -- Clean Async DAG Validator & Wave Scheduler (`dag.py`).

Pure Python stdlib. Supports:
  - Fail-fast cycle / missing-dep / duplicate stepId validation (0 tokens)
  - Parallel pools (`maxParallel`, `maxBlenderParallel`) + single-process `unity` lock
  - Zero-token `pauseAfter: true` Human Checkpoint breaks + clean resume
  - `cancel-dependents` and `halt-all` failure policies
  - Automatic sequential chaining when `dependsOn` is omitted
"""
import argparse
import asyncio
import json
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple

TERMINAL_FAIL_STATUSES = {
    "failed",
    "qa_failed",
    "needs_human",
    "blocked",
    "partial",
    "blocked_by_dep",
    "paused_quota",
}
VALID_FAIL_POLICIES = {"cancel-dependents", "halt-all"}


def resolve_step_lock(step: Dict[str, Any], roles_map: Dict[str, Any]) -> Tuple[str, str]:
    """Return (resourceLock, pool) for a step, inheriting defaults from roles.json."""
    role = str(step.get("role") or "assembly")
    rmeta = roles_map.get(role) or {}
    default_lock = "none" if role in ("assets", "blender-asset") else "unity"
    rlock = str(step.get("resourceLock") or rmeta.get("resourceLock") or default_lock).lower()
    default_pool = "blender" if rlock == "none" and role in ("assets", "blender-asset") else ("unity" if rlock == "unity" else "none")
    pool = str(step.get("pool") or rmeta.get("pool") or default_pool).lower()
    return rlock, pool


def build_effective_deps(steps: List[Dict[str, Any]]) -> Dict[str, List[str]]:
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
    Execute DAG waves asynchronously.
    `executor(step, unity_lock)` acquires `unity_lock` only during actual Unity Editor work
    (including the 3-second Unity Study Capture Hook after Blender exports!), releasing it before Blind QA.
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
        if not s.get("status") or s.get("status") == "pending":
            s["status"] = "queued"

    running_tasks: Dict[asyncio.Task, str] = {}
    halted = False
    paused_after_steps: List[str] = []
    launch_count = 0

    async def _run_one(step: Dict[str, Any]) -> Tuple[str, str]:
        sid = str(step["stepId"])
        _, pool = resolve_step_lock(step, roles_map)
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
            if str(s.get("status") or "queued") != "queued" or sid in active_ids:
                continue
            if all(str(by_id[d].get("status")) == "done" for d in deps.get(sid, [])):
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
            if final_st == "done":
                if bool(by_id[sid].get("pauseAfter", False)):
                    paused_after_steps.append(sid)
                    halted = True
            else:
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
    elif any(v == "paused_quota" for v in statuses.values()):
        overall = "paused_quota"
    elif any(v in TERMINAL_FAIL_STATUSES for v in statuses.values()):
        overall = "failed"
    elif paused_after_steps and any(v == "queued" for v in statuses.values()):
        overall = "paused_checkpoint"
    else:
        overall = "partial"
    return overall, statuses


async def _run_self_test_async() -> None:
    roles_map = {
        "assets": {"resourceLock": "none", "pool": "blender"},
        "lookdev": {"resourceLock": "unity", "pool": "unity"},
        "assembly": {"resourceLock": "unity", "pool": "unity"},
    }

    # 1. Parallel Blender + serialized 3s Unity Study hook inside executor
    unity_intervals: List[Tuple[float, float]] = []
    steps_p = [
        {"stepId": "a1", "role": "assets", "dependsOn": [], "status": "queued"},
        {"stepId": "a2", "role": "assets", "dependsOn": [], "status": "queued"},
    ]

    async def exec_hybrid(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        await asyncio.sleep(0.14)  # Parallel Blender work
        async with ulock:          # Serialized Unity Study Capture hook
            t_s = time.monotonic()
            await asyncio.sleep(0.05)
            unity_intervals.append((t_s, time.monotonic()))
        return "done"

    t0 = time.monotonic()
    ov, _ = await run_dag_async(steps_p, roles_map, exec_hybrid, max_parallel=3, max_blender_parallel=2)
    dt = time.monotonic() - t0
    unity_intervals.sort()
    assert ov == "done" and dt < 0.34, f"Parallel hybrid failed: ov={ov}, dt={dt:.3f}s"
    assert unity_intervals[0][1] <= unity_intervals[1][0] + 1e-4, f"Unity hook overlapped: {unity_intervals}"

    # 2. Cycle detection
    ok, errs, _ = validate_dag([
        {"stepId": "a", "dependsOn": ["b"]},
        {"stepId": "b", "dependsOn": ["a"]},
    ])
    assert not ok and any("cycle" in e.lower() for e in errs)

    # 3. cancel-dependents isolation
    steps_f = [
        {"stepId": "bad", "role": "assets", "dependsOn": [], "status": "queued"},
        {"stepId": "dep", "role": "assembly", "dependsOn": ["bad"], "status": "queued"},
        {"stepId": "ok", "role": "assets", "dependsOn": [], "status": "queued"},
    ]
    async def exec_fail(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        await asyncio.sleep(0.02)
        return "qa_failed" if step["stepId"] == "bad" else "done"
    _, st = await run_dag_async(steps_f, roles_map, exec_fail)
    assert st == {"bad": "qa_failed", "dep": "blocked_by_dep", "ok": "done"}, st

    # 4. pauseAfter checkpoint + clean resume
    steps_bp = [
        {"stepId": "s1", "role": "lookdev", "dependsOn": [], "status": "queued", "pauseAfter": True},
        {"stepId": "s2", "role": "assembly", "dependsOn": ["s1"], "status": "queued"},
    ]
    ran: List[str] = []
    async def exec_bp(step: Dict[str, Any], ulock: asyncio.Lock) -> str:
        ran.append(step["stepId"])
        return "done"
    ov1, st1 = await run_dag_async(steps_bp, roles_map, exec_bp)
    assert ov1 == "paused_checkpoint" and st1 == {"s1": "done", "s2": "queued"} and ran == ["s1"]
    ov2, st2 = await run_dag_async(steps_bp, roles_map, exec_bp)
    assert ov2 == "done" and st2 == {"s1": "done", "s2": "done"} and ran == ["s1", "s2"]

    print("PASS dag.py self-test (4/4 scenarios)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity Agent Workflow v6.0 DAG Validator & Scheduler")
    parser.add_argument("--validate", type=Path, help="Validate pipeline.json DAG")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        asyncio.run(_run_self_test_async())
        return
    if args.validate:
        doc = json.loads(args.validate.read_text(encoding="utf-8-sig"))
        ok, errs, deps = validate_dag(doc.get("steps") or [])
        print(json.dumps({"valid": ok, "errors": errs, "effectiveDeps": deps}, indent=2, ensure_ascii=False))
        sys.exit(0 if ok else 2)
    parser.print_help()


if __name__ == "__main__":
    main()
