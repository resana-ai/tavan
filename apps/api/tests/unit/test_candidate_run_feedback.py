"""The player's run queue and published verdicts, using recorded outcomes only.

No compilers, user code, processes or privileged sandbox operations are invoked.
"""

import asyncio
from typing import Literal
from unittest.mock import AsyncMock, Mock

import pytest
from redis.asyncio import Redis

from tavan_api.services.sandbox import OffSandbox, RedisSandbox
from tavan_common.runs import (
    GROUP,
    RESULT_PREFIX,
    RESULT_TTL_SECONDS,
    STREAM,
    Case,
    Checker,
    Language,
    RunRequest,
    RunResult,
    Verdict,
)
from tavan_sandbox import executor, jail, worker
from tavan_sandbox.jail import Outcome, UidPool
from tavan_sandbox.judge import matches
from tavan_sandbox.settings import Settings


@pytest.mark.parametrize(
    ("kind", "got", "expected", "ok"),
    [
        ("exact", "line one \r\nline two\n\n", "line one\nline two", True),
        ("exact", "a b", "a\nb", False),
        ("tokens", " a   b\r\n c  ", "a b c", True),
        ("float", "total 1.0000003", "total 1", True),
        ("float", "total 1.001", "total 1", False),
        ("float", "total", "total 0", False),
        ("float", "total NaN", "total 2", False),
        ("float", "none", "3", False),
        ("sql_ordered", "city\nA\nB", "city\nB\nA", False),
        ("sql_unordered", "city\nA\nB", "city\nB\nA", True),
        ("sql_unordered", "city\nA\nB", "city\nA\nA\nB", False),
        ("sql_unordered", "name\nA", "city\nA", False),
    ],
)
def test_student_output_uses_the_question_checker(kind, got, expected, ok):
    assert matches(Checker(kind=kind), got, expected) is ok


@pytest.fixture
def runner(monkeypatch):
    recorded = Mock(spec=jail.run)
    monkeypatch.setattr(executor, "run", recorded)
    return recorded


def submission(
    mode: Literal["sample", "judge", "custom"] = "sample", language: Language = Language.PYTHON
) -> RunRequest:
    return RunRequest(
        run_id="r_totals",
        language=language,
        source="fixture",
        mode=mode,
        cases=[
            Case(id="one", input="4 5", expected="9", weight=3),
            Case(id="two", input="9 7", expected="16", weight=7),
        ],
    )


@pytest.mark.parametrize("mode", ["sample", "judge"])
def test_visible_examples_have_output_and_hidden_scores_keep_only_counts(runner, mode):
    runner.side_effect = [
        Outcome(stdout=b"9\n", cpu_ms=225, peak_kb=64),
        Outcome(stdout=b"15", stderr=b"diagnostic"),
    ]
    result = executor.execute(submission(mode), Settings(), Mock(spec=UidPool))
    assert result.status == "done"
    assert (result.verdict, result.passed_weight, result.total_weight) == (Verdict.WA, 3, 10)
    one, two = result.cases
    assert (one.time_ms, one.memory_kb) == (75, 64)
    assert [one.verdict, two.verdict] == [Verdict.AC, Verdict.WA]
    if mode == "sample":
        assert (two.stdout, two.expected, two.reason) == ("15", "16", "wrong_answer")
        assert two.stderr == "diagnostic"
    else:
        for case in (one, two):
            assert (case.stdout, case.stderr, case.expected, case.reason) == (
                None,
                None,
                None,
                None,
            )


@pytest.mark.parametrize(
    ("observed", "verdict", "reason"),
    [
        (Outcome(timed_out=True), Verdict.TLE, "timeout"),
        (Outcome(out_of_memory=True), Verdict.MLE, "memory"),
        (Outcome(output_limit=True), Verdict.RE, "output_limit"),
        (Outcome(exit_code=1), Verdict.RE, "exit:1"),
        (Outcome(exit_code=1, stderr=b"MemoryError"), Verdict.MLE, "memory"),
        (Outcome(signal=11), Verdict.RE, "signal:11"),
        (Outcome(signal=9, peak_kb=256 * 1024), Verdict.MLE, "memory"),
        (Outcome(stdout=b"7"), Verdict.AC, None),
    ],
)
def test_custom_input_shows_execution_feedback_without_matching_the_sample(
    runner, observed, verdict, reason
):
    runner.return_value = observed
    result = executor.execute(submission("custom"), Settings(), Mock(spec=UidPool))
    runner.assert_called_once()
    (case,) = result.cases
    assert (case.id, case.expected, case.verdict, case.reason) == ("custom", None, verdict, reason)


def test_compile_diagnostic_and_infrastructure_failure_are_distinct(runner):
    runner.side_effect = [
        Outcome(exit_code=1, stderr=b"missing newline"),
        Outcome(jail_error="unavailable"),
    ]
    request = submission(language=Language.CPP)
    error = executor.execute(request, Settings(), Mock(spec=UidPool))
    assert (error.status, error.verdict, error.compile_output) == (
        "done",
        Verdict.CE,
        "missing newline",
    )
    unavailable = executor.execute(request, Settings(), Mock(spec=UidPool))
    assert unavailable.status == "error" and unavailable.verdict is None
    assert not unavailable.cases


@pytest.mark.anyio
async def test_queue_round_trip_records_the_answer_before_acknowledging_it(runner):
    transport = AsyncMock(spec=Redis)
    transport.exists = AsyncMock(return_value=True)
    transport.xlen = AsyncMock(return_value=1)
    transport.xadd = AsyncMock()
    transport.get = AsyncMock(return_value=None)
    events = []

    async def record(key, value, *, ex):
        assert key == f"{RESULT_PREFIX}r_totals" and ex == RESULT_TTL_SECONDS
        transport.get.return_value = value
        events.append("stored")

    transport.set = AsyncMock(side_effect=record)
    transport.publish = AsyncMock(side_effect=lambda *_: events.append("announced"))
    transport.xack = AsyncMock(side_effect=lambda *_: events.append("received"))
    transport.xdel = AsyncMock(side_effect=lambda *_: events.append("removed"))
    producer = RedisSandbox(transport, 2)
    assert await producer.available()
    request = submission()
    await producer.submit(request)
    stream, fields = transport.xadd.await_args.args
    assert stream == STREAM and RunRequest.model_validate_json(fields["payload"]) == request
    assert await producer.result(request.run_id) is None
    runner.side_effect = [Outcome(stdout=b"9"), Outcome(stdout=b"16")]
    await worker.handle(transport, "1-0", fields, Settings(), Mock(spec=UidPool))
    result = await producer.wait(request.run_id, 1)
    assert result and result.passed_weight == 10
    assert events == ["stored", "announced", "received", "removed"]
    transport.xack.assert_awaited_once_with(STREAM, GROUP, "1-0")
    payload = transport.publish.await_args.args[1]
    assert RunResult.model_validate_json(payload) == result
    await producer.aclose()
    transport.aclose.assert_awaited_once()


@pytest.mark.anyio
async def test_queue_backpressure_and_offline_mode_do_not_supply_an_invented_result():
    transport = AsyncMock(spec=Redis)
    transport.exists = AsyncMock(side_effect=[False, True, ConnectionError()])
    transport.xlen = AsyncMock(side_effect=[0, 10])
    transport.get = AsyncMock(return_value=None)
    remote = RedisSandbox(transport, 10)
    assert not await remote.available()
    assert not await remote.available()
    assert not await remote.available()
    assert await remote.wait("absent", 0.01) is None
    offline = OffSandbox()
    assert not await offline.available()
    assert await offline.result("absent") is None
    assert await offline.wait("absent", 1) is None
    with pytest.raises(RuntimeError, match="sandbox is off"):
        await offline.submit(submission())
    await offline.aclose()


@pytest.mark.anyio
async def test_pending_entry_is_consumed_before_new_submissions(monkeypatch, runner):
    transport = AsyncMock(spec=Redis)
    stopped = asyncio.Event()

    def claim(*args, **kwargs):
        stopped.set()
        return ["0-0", [("7-1", {"payload": submission().model_dump_json()})]]

    for name in ("xgroup_create", "set", "xack", "xdel", "publish", "xreadgroup"):
        setattr(transport, name, AsyncMock())
    transport.xlen = AsyncMock(return_value=1)
    transport.xautoclaim = AsyncMock(side_effect=claim)
    monkeypatch.setattr(Redis, "from_url", Mock(return_value=transport))
    runner.side_effect = TimeoutError("temporary interruption")
    await worker.consume(Settings(redis_url="redis://127.0.0.1:1/0"), stopped)
    answer = RunResult.model_validate_json(transport.publish.await_args.args[1])
    assert answer.status == "error" and answer.error == "TimeoutError" and answer.verdict is None
    transport.xreadgroup.assert_not_awaited()
    transport.xack.assert_awaited_once_with(STREAM, GROUP, "7-1")
    transport.aclose.assert_awaited_once()
