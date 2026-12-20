"""Compile (when the language needs it), run each case in its own jail and turn what happened into
verdicts. The candidate's compiler messages may be shown to them; the content of hidden tests and
the program's output on them never is (spec §4)."""

import re
import time
from pathlib import Path

from tavan_common.runs import (
    Case,
    CaseResult,
    Language,
    RunRequest,
    RunResult,
    Verdict,
    worst,
)
from tavan_sandbox import judge
from tavan_sandbox.jail import Execution, Outcome, UidPool, run
from tavan_sandbox.languages import Toolchain, toolchains
from tavan_sandbox.settings import Settings

SIGKILL, SIGXCPU = 9, 24
OOM_HINTS = re.compile(
    r"bad_alloc|MemoryError|OutOfMemoryError|Cannot allocate memory|ENOMEM|heap out of memory|Allowed memory size",
    re.I,
)
STARTUP_MS = {
    Language.JAVA: 1500,
    Language.JAVASCRIPT: 300,
    Language.TYPESCRIPT: 400,
    Language.PYTHON: 150,
    Language.PHP: 150,
    Language.SQL: 200,
    Language.GO: 100,
    Language.CPP: 0,
}
SQL_RUNNER = Path(__file__).with_name("sqlrunner.py").read_bytes()
JOB_BUDGET_MS = 30_000  # all executions of one judge run together


def _text(raw: bytes, limit: int) -> str:
    return raw[:limit].decode("utf-8", errors="replace")


def _clean(output: str) -> str:
    """No host paths in what the candidate sees."""
    return re.sub(r"/(?:work|tmp)/", "", output)[:8000]


def _argv(tool: Toolchain, memory_mb: int, src: str) -> list[str]:
    return [a.format(mem=memory_mb, src=src) for a in tool.run]


def _classify(
    outcome: Outcome, request: RunRequest, tool: Toolchain, startup_ms: int
) -> tuple[Verdict, str | None]:
    """Verdict of the *execution* (before the output is compared)."""
    limit_ms = request.limits.time_ms
    stderr = outcome.stderr.decode(errors="replace")
    cpu = max(0, outcome.cpu_ms - startup_ms)
    if outcome.out_of_memory:
        return Verdict.MLE, "memory"
    if outcome.output_limit:
        return Verdict.RE, "output_limit"
    if outcome.timed_out or cpu > limit_ms or outcome.signal == SIGXCPU:
        return Verdict.TLE, "timeout"
    if outcome.signal is not None:
        if OOM_HINTS.search(stderr) or (
            outcome.signal == SIGKILL and outcome.peak_kb >= request.limits.memory_mb * 900
        ):
            return Verdict.MLE, "memory"
        return Verdict.RE, f"signal:{outcome.signal}"
    if outcome.exit_code not in (0, None):
        if "interrupted" in stderr and tool.language is Language.SQL:
            return Verdict.TLE, "timeout"  # the query ran past the VM-step budget
        if OOM_HINTS.search(stderr):
            return Verdict.MLE, "memory"
        return Verdict.RE, f"exit:{outcome.exit_code}"
    return Verdict.AC, None


def execute(request: RunRequest, settings: Settings, uids: UidPool) -> RunResult:
    started = time.monotonic()
    tool = toolchains()[request.language]
    result = RunResult(run_id=request.run_id, mode=request.mode)
    limits = request.limits
    wall_ms = min(limits.wall_ms, settings.wall_ms)
    as_mb = limits.memory_mb * tool.as_factor if tool.as_factor else 0
    out_cap = min(limits.output_bytes, settings.output_bytes)
    files: dict[str, bytes] = {tool.filename: request.source.encode()}
    env = dict(tool.env)
    run_files = dict(files)
    if request.language is Language.SQL:
        if request.sql is None:
            result.status, result.error = "error", "a SQL question needs its sample database"
            return result
        run_files = {
            "query.sql": request.source.encode(),
            "schema.sql": request.sql.schema_sql.encode(),
            "runner.py": SQL_RUNNER,
        }
    if tool.compile is not None:
        argv = [a.format(src=tool.filename) for a in tool.compile]
        outcome = run(
            Execution(
                argv,
                files=files,
                env=env,
                cpu_ms=wall_ms,
                wall_ms=wall_ms,
                memory_mb=tool.compile_mem_mb,
                output_bytes=64 * 1024,
                go_cache=request.language is Language.GO,
                collect=("main", "*.class"),
                nproc=256,
                fsize_mb=32,
            ),
            settings,
            uids,
        )
        if outcome.jail_error:
            result.status, result.error = "error", "jail"
            return result
        if outcome.exit_code != 0 or outcome.timed_out:
            result.verdict = Verdict.CE
            result.compile_output = (
                _clean(_text(outcome.stdout + outcome.stderr, 8000)) or "compile error"
            )
            result.wall_ms = int((time.monotonic() - started) * 1000)
            return result
        run_files = {tool.filename: files[tool.filename], **outcome.artifacts}
        env = (
            {k: v for k, v in env.items() if not k.startswith("GO")}
            if request.language is Language.GO
            else env
        )
    if request.mode == "custom":
        cases = [
            Case(id="custom", input=request.cases[0].input if request.cases else "", expected=None)
        ]
    else:
        cases = request.cases or [Case(id="empty", input="", expected=None)]
    show = request.mode != "judge"
    verdicts: list[Verdict] = []
    for case in cases:
        if (time.monotonic() - started) * 1000 > JOB_BUDGET_MS:
            result.cases.append(
                CaseResult(id=case.id, verdict=Verdict.TLE, weight=case.weight, reason="job_budget")
            )
            verdicts.append(Verdict.TLE)
            continue
        if request.language is Language.SQL:
            argv = [a.format(src="runner.py", mem=limits.memory_mb) for a in tool.run]
        else:
            argv = _argv(tool, limits.memory_mb, tool.filename)
        startup = STARTUP_MS.get(request.language, 0)
        outcome = run(
            Execution(
                argv,
                stdin=case.input.encode(),
                files=run_files,
                env=env if request.language is not Language.GO else {},
                cpu_ms=limits.time_ms + startup,
                wall_ms=min(wall_ms, limits.time_ms * 3 + 1500 + startup),
                memory_mb=limits.memory_mb,
                as_mb=as_mb,
                output_bytes=out_cap,
            ),
            settings,
            uids,
        )
        if outcome.jail_error:
            result.status, result.error = "error", "jail"
            return result
        verdict, reason = _classify(outcome, request, tool, startup)
        stdout = _text(outcome.stdout, out_cap)
        if (
            verdict is Verdict.AC
            and request.mode != "custom"
            and (case.expected is None or not judge.matches(request.checker, stdout, case.expected))
        ):
            verdict, reason = Verdict.WA, "wrong_answer"
        verdicts.append(verdict)
        item = CaseResult(
            id=case.id,
            verdict=verdict,
            time_ms=max(0, outcome.cpu_ms - startup),
            memory_kb=outcome.peak_kb,
            weight=case.weight,
            reason=reason
            if show
            else (reason if reason in {"timeout", "memory", "output_limit"} else None),
        )
        if show:
            item.stdout = stdout
            item.stderr = _clean(_text(outcome.stderr, 8000))
            item.expected = case.expected
        result.cases.append(item)
    result.verdict = worst(verdicts)
    result.total_weight = sum(c.weight for c in result.cases)
    result.passed_weight = sum(c.weight for c in result.cases if c.verdict is Verdict.AC)
    result.wall_ms = int((time.monotonic() - started) * 1000)
    return result
