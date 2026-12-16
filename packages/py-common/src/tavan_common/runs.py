"""The code-run protocol shared by ``tavan-api`` (queue producer) and ``tavan-sandbox`` (consumer).

A *run* is one execution request. ``mode`` decides what the answer may contain:

- ``custom`` and ``sample`` runs show the candidate everything (their own stdin, stdout, stderr and
  the expected output of the visible sample tests).
- ``judge`` runs execute hidden tests; the answer carries **verdicts, time and memory only**. The
  hidden input, expected output and the program's own output never leave the sandbox, so a
  candidate cannot read the tests out of an error message (spec §4 "tavan-sandbox").
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

STREAM = "tavan:runs"
GROUP = "sandbox"
RESULT_PREFIX = "tavan:run:"
RESULT_TTL_SECONDS = 3600


class Verdict(StrEnum):
    AC = "AC"  # accepted
    WA = "WA"  # wrong answer
    TLE = "TLE"  # time limit exceeded
    MLE = "MLE"  # memory limit exceeded
    RE = "RE"  # runtime error (also: output limit, killed by signal)
    CE = "CE"  # compile error


class Language(StrEnum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    GO = "go"
    PHP = "php"
    CPP = "cpp"
    SQL = "sql"


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_ms: int = Field(default=2000, ge=100, le=10_000)  # per test case (CPU time)
    memory_mb: int = Field(default=256, ge=16, le=512)
    output_bytes: int = Field(default=64 * 1024, ge=1024, le=64 * 1024)
    wall_ms: int = Field(default=10_000, ge=500, le=10_000)  # whole run, compile included


class Checker(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["exact", "tokens", "float", "sql_ordered", "sql_unordered"] = "exact"
    tolerance: float = Field(default=1e-6, ge=0, le=1.0)  # for ``float``


class Case(BaseModel):
    """One test. ``input`` is stdin (or, for SQL, ignored); ``expected`` is the reference output."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)
    input: str = Field(default="", max_length=200_000)
    expected: str | None = Field(default=None, max_length=200_000)
    weight: int = Field(default=1, ge=0, le=1000)


class SqlSetup(BaseModel):
    """A fresh, read-only sample database for every execution (spec §3 "SQL")."""

    model_config = ConfigDict(extra="forbid")

    schema_sql: str = Field(max_length=200_000)  # CREATE TABLE … and INSERT …, run before the query


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(max_length=60)
    attempt_id: str | None = Field(default=None, max_length=60)
    language: Language
    source: str = Field(max_length=100_000)
    mode: Literal["custom", "sample", "judge"]
    cases: list[Case] = Field(default_factory=list, max_length=200)
    checker: Checker = Field(default_factory=Checker)
    limits: Limits = Field(default_factory=Limits)
    sql: SqlSetup | None = None


class CaseResult(BaseModel):
    id: str
    verdict: Verdict
    time_ms: int = 0
    memory_kb: int = 0
    weight: int = 1
    # only for custom/sample runs; always None for judge runs
    stdout: str | None = None
    stderr: str | None = None
    expected: str | None = None
    reason: str | None = None  # "timeout", "memory", "output_limit", "signal:11", "exit:1" …


class RunResult(BaseModel):
    run_id: str
    status: Literal["done", "error"] = "done"
    mode: Literal["custom", "sample", "judge"]
    verdict: Verdict | None = None  # the worst case verdict, or CE
    compile_output: str | None = None  # the candidate's own compiler messages (CE)
    cases: list[CaseResult] = Field(default_factory=list)
    passed_weight: int = 0
    total_weight: int = 0
    wall_ms: int = 0
    error: str | None = None  # infrastructure problem; never the candidate's fault


def worst(verdicts: list[Verdict]) -> Verdict | None:
    """The one verdict a whole run reports: CE, then TLE/MLE/RE, then WA, else AC."""
    if not verdicts:
        return None
    order = [Verdict.CE, Verdict.MLE, Verdict.TLE, Verdict.RE, Verdict.WA, Verdict.AC]
    return next((v for v in order if v in verdicts), Verdict.AC)
