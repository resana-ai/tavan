"""Code runs for the candidate (sample tests, own input) and the hidden-test judging for the grader.

A candidate's run sees verdicts, output and the visible tests. A judge run sees only verdicts, time
and memory: the hidden input, the expected output and the program's output stay in the sandbox.
"""

import hashlib
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.errors import CommittedProblem, Problem
from tavan_api.ids import new_id
from tavan_api.models.attempts import Attempt, Response, Run
from tavan_api.models.content import CodingTask, Item
from tavan_api.platform import Platform
from tavan_api.problems import not_found
from tavan_api.services import attempts as attempts_service
from tavan_api.services import coding
from tavan_api.services.common import open_secret
from tavan_api.services.sandbox import Sandbox
from tavan_common.runs import Case, Checker, Language, Limits, RunRequest, RunResult, SqlSetup

CODE_TYPES = {"code", "sql"}


def _limits(task: CodingTask) -> Limits:
    raw = task.limits or {}
    return Limits(time_ms=int(raw.get("time_ms", 2000)), memory_mb=int(raw.get("memory_mb", 256)))


def _checker(task: CodingTask, item_type: str) -> Checker:
    raw = task.checker or {}
    kind = raw.get("kind") or ("sql_unordered" if item_type == "sql" else "exact")
    return Checker(kind=kind, tolerance=float(raw.get("tolerance", 1e-6)))


async def _task(session: AsyncSession, item_id: str, version: int) -> tuple[Item, CodingTask]:
    item = await session.get(Item, (item_id, version))
    task = await session.get(CodingTask, (item_id, version))
    if item is None or task is None or item.type not in CODE_TYPES:
        raise not_found("coding question")
    return item, task


def public_view(run: Run) -> dict[str, Any]:
    """What the candidate sees of a run (hidden-test runs never reach this)."""
    return {
        "id": run.id,
        "item_id": run.item_id,
        "kind": run.kind,
        "language": run.language,
        "status": run.status,
        "verdict": run.verdict,
        "cases": (run.output or {}).get("cases", []),
        "compile_output": (run.output or {}).get("compile_output"),
        "cpu_ms": run.cpu_ms,
        "mem_kb": run.mem_kb,
        "created_at": run.created_at,
    }


async def start(
    session: AsyncSession,
    platform: Platform,
    sandbox: Sandbox,
    attempt: Attempt,
    *,
    item_id: str,
    language: str,
    source: str,
    stdin: str | None,
    device: str | None,
) -> Run:
    """Queue a sample run (or a custom-input run when ``stdin`` is given)."""
    await attempts_service.ensure_open(session, platform, attempt, device=device)
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    item, task = await _task(session, item_id, int(entry["item_version"]))
    if language not in {lang.value for lang in Language} or language not in task.languages:
        raise Problem(
            422,
            "language-not-allowed",
            "This language is not allowed for this question",
            language=language,
            allowed=task.languages,
        )
    if attempt.run_count >= attempts_service.RUN_LIMIT:
        raise Problem(
            429, "run-limit-exceeded", "The run limit was reached", limit=attempts_service.RUN_LIMIT
        )
    if coding.switched_off():
        raise Problem(503, "code-runs-off", "Sample runs are not switched on; the time goes on")
    if not await sandbox.available():
        if attempt.sandbox_down_since is None:
            attempt.sandbox_down_since = clock.now()  # the coding timer stands still from now
        raise CommittedProblem(
            503,
            "sandbox-unavailable",
            "Running code is temporarily unavailable; your timer is paused",
            retry_after=10,
        )
    if item.type == "sql" and not task.sql_schema:
        raise Problem(409, "no-sample-tests", "This question has no runnable samples")
    mode = "custom" if stdin is not None else "sample"
    cases = (
        [Case(id="custom", input=stdin or "")]
        if mode == "custom"
        else [
            Case(id=str(t.get("id", i)), input=t.get("input", ""), expected=t.get("expected"))
            for i, t in enumerate(task.sample_tests)
        ]
    )
    if mode == "sample" and not cases:
        raise Problem(409, "no-sample-tests", "This question has no runnable samples")
    run = Run(
        id=new_id("run"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        item_id=item_id,
        item_version=item.version,
        kind=mode,
        language=language,
        source_hash=hashlib.sha256(source.encode()).hexdigest(),
        status="queued",
    )
    attempt.run_count += 1
    session.add(run)
    await session.flush()
    request = RunRequest(
        run_id=run.id,
        attempt_id=attempt.id,
        language=Language(language),
        source=source,
        mode=mode,
        cases=cases,
        checker=_checker(task, item.type),
        limits=_limits(task),
        sql=SqlSetup(schema_sql=task.sql_schema or "") if item.type == "sql" else None,
    )
    await sandbox.submit(request)
    return run


async def settle(session: AsyncSession, sandbox: Sandbox, run: Run) -> Run:
    """Copy the sandbox's answer into the row (the first reader does it; later ones just read)."""
    if run.status != "queued":
        return run
    result = await sandbox.result(run.id)
    if result is None:
        return run
    absorb(run, result)
    return run


def absorb(run: Run, result: RunResult) -> None:
    run.status = "done" if result.status == "done" else "error"
    run.verdict = result.verdict.value if result.verdict else None
    run.cpu_ms = max((c.time_ms for c in result.cases), default=0)
    run.mem_kb = max((c.memory_kb for c in result.cases), default=0)
    run.passed_weight, run.total_weight = result.passed_weight, result.total_weight
    run.verdicts = [
        {
            "id": c.id,
            "verdict": c.verdict.value,
            "time_ms": c.time_ms,
            "memory_kb": c.memory_kb,
            "weight": c.weight,
        }
        for c in result.cases
    ]
    run.finished_at = clock.now()
    if run.kind != "hidden":
        run.output = {
            "cases": [c.model_dump(mode="json", exclude_none=True) for c in result.cases],
            "compile_output": result.compile_output,
        }


async def get(session: AsyncSession, sandbox: Sandbox, attempt: Attempt, run_id: str) -> Run:
    run = await session.get(Run, run_id)
    if run is None or run.attempt_id != attempt.id or run.kind == "hidden":
        raise not_found("run")
    return await settle(session, sandbox, run)


async def judge(
    session: AsyncSession, sandbox: Sandbox, attempt: Attempt, item_id: str, *, wait: float
) -> dict[str, Any]:
    """Run the hidden tests of one question against the code the candidate submitted; verdicts only."""
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    item, task = await _task(session, item_id, int(entry["item_version"]))
    response = await session.get(Response, (attempt.id, item_id))
    language = (response.language if response else None) or ""
    source = (
        ((response.codes or {}).get(language) if response else None)
        or (response.code if response else None)
        or ""
    )
    if not source.strip() or language not in task.languages:
        return {
            "item_id": item_id,
            "verdict": None,
            "language": language or None,
            "empty": True,
            "cases": [],
            "passed_weight": 0,
            "total_weight": 0,
        }
    hidden = open_secret(item.tenant_id, task.hidden_tests_enc) or []
    if not await sandbox.available():
        raise Problem(
            503, "sandbox-unavailable", "Running code is temporarily unavailable", retry_after=30
        )
    cases = [
        Case(
            id=f"h{i}",
            input=t.get("input", ""),
            expected=t.get("expected"),
            weight=int(t.get("weight", 1)),
        )
        for i, t in enumerate(hidden)
    ]
    run = Run(
        id=new_id("run"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        item_id=item_id,
        item_version=item.version,
        kind="hidden",
        language=language,
        source_hash=hashlib.sha256(source.encode()).hexdigest(),
        status="queued",
    )
    session.add(run)
    await session.flush()
    await sandbox.submit(
        RunRequest(
            run_id=run.id,
            attempt_id=attempt.id,
            language=Language(language),
            source=source,
            mode="judge",
            cases=cases,
            checker=_checker(task, item.type),
            limits=_limits(task),
            sql=SqlSetup(schema_sql=task.sql_schema or "") if item.type == "sql" else None,
        )
    )
    result = await sandbox.wait(run.id, wait)
    if result is None:
        raise Problem(503, "sandbox-unavailable", "The judge has not answered yet", retry_after=15)
    absorb(run, result)
    return {
        "item_id": item_id,
        "language": language,
        "verdict": run.verdict,
        "cases": run.verdicts,
        "passed_weight": run.passed_weight,
        "total_weight": run.total_weight,
        "similarity_threshold": task.similarity_threshold,
    }


def finished_before(run: Run, at: datetime) -> bool:
    return run.finished_at is not None and run.finished_at <= at


async def runs_of(session: AsyncSession, attempt_id: str, *, hidden: bool = False) -> list[Run]:
    stmt = select(Run).where(Run.attempt_id == attempt_id)
    stmt = stmt.where(Run.kind == "hidden") if hidden else stmt.where(Run.kind != "hidden")
    return list((await session.scalars(stmt.order_by(Run.created_at))).all())
