"""Real API and grader on the same disposable DB, with recorded runner verdicts only."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from tavan_api import clock
from tavan_api.models.attempts import Attempt, Run
from tavan_common.cloudevents import dumps, make_event
from tavan_common.graderdb import (
    Fingerprint,
    GraderOutbox,
    GradingNote,
    IntegrityReport,
    Score,
    ScoreRevision,
)
from tavan_grader.db import system_session
from tavan_grader.evidence import RETENTION_DAYS
from tavan_grader.jobs import batch_similarity, retention
from tavan_grader.relay import relay_once
from tests.integration.conftest import bearer, ok
from tests.integration.test_code_off import draft
from tests.integration.test_employer_flow import invite, start_as_candidate

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_player_recovers_time_then_sweep_grades_the_saved_answer_without_exposing_hidden_inputs(
    client, anon, as_user, grading, sandbox
):
    assessment = await draft(client, as_user)
    path = "/v1/assessments/" + assessment["id"]
    await ok(await client.post(path + "/publish"))
    links = await invite(client, assessment["id"], [{"email": "participant@example.invalid"}])
    started = await start_as_candidate(anon, links["items"][0]["link"])
    attempt = started["attempt"]["id"]
    page = "/v1/attempts/" + attempt
    headers = bearer(started["token"])
    (word,) = (await ok(await anon.get(page + "/sections/0", headers=headers)))["items"]
    marked = page + "/marks/" + word["id"]
    assert (await anon.put(marked, headers=headers)).status_code == 204
    assert (await ok(await anon.get(page, headers=headers)))["marked"] == [word["id"]]
    assert (await anon.delete(marked, headers=headers)).status_code == 204
    assert not (await ok(await anon.get(page, headers=headers)))["marked"]
    assert (await anon.put(page + "/marks/missing", headers=headers)).status_code == 404
    answer = page + "/responses/" + word["id"]
    await ok(
        await anon.put(
            answer, headers={**headers, "If-Match": '"0"'}, json={"answer": {"text": "آلفا"}}
        )
    )
    assert (await anon.post(page + "/sections/8/close", headers=headers)).status_code == 404
    for _ in range(2):
        assert (await anon.post(page + "/sections/0/close", headers=headers)).status_code == 204
    assert (
        await anon.put(
            answer, headers={**headers, "If-Match": '"1"'}, json={"answer": {"text": "late"}}
        )
    ).status_code == 409
    (code,) = (await ok(await anon.get(page + "/sections/1", headers=headers)))["items"]
    sample = {"item_id": code["id"], "source": "recorded work", "language": "python"}

    async def run(**change: str):
        return await anon.post(page + "/runs", headers=headers, json={**sample, **change})

    assert (await run(item_id="missing")).status_code == 404
    assert (await run(item_id=word["id"])).status_code == 404
    assert (await run(language="java")).status_code == 422
    assert not sandbox.requests
    sandbox.up = False
    down = await run()
    assert down.status_code == 503 and down.json()["code"] == "sandbox_unavailable"
    clock.travel(timedelta(seconds=6))
    sandbox.up = True
    beat = await ok(await anon.post(page + "/heartbeat", headers=headers))
    assert beat["sandbox_available"]
    async with system_session(grading.sessionmaker) as db:
        row = await db.get(Attempt, attempt)
        assert row is not None
        assert row.sandbox_pause_s == 6 and row.sandbox_down_since is None
        assert row.run_count == 0
    first = await ok(await run(), 202)
    custom = await ok(await run(stdin="2 3"), 202)
    assert [r.mode for r in sandbox.requests] == ["sample", "custom"]
    assert sandbox.requests[1].cases[0].input == "2 3"

    async def poll(key: str):
        return await anon.get(page + "/runs/" + key, headers=headers)

    display = await ok(await poll(first["id"]))
    assert display["verdict"] == "AC" and display["cases"][0]["stdout"].strip() == "3"
    assert await ok(await poll(first["id"])) == display
    await ok(
        await anon.put(
            page + "/responses/" + code["id"],
            headers={**headers, "If-Match": '"0"'},
            json={"code": sample["source"], "language": sample["language"]},
        )
    )
    await ok(await anon.post(page + "/submit", headers=headers))
    assert await grading.sweep() == 0
    clock.travel(timedelta(seconds=grading.settings.sweep_seconds + 1))
    sandbox.up = False
    assert await grading.sweep() == 1
    (provisional,) = (await ok(await client.get(path + "/results")))["items"]
    assert (
        provisional["code_pending"] and provisional["provisional"] and provisional["scaled"] == 100
    )
    assert await grading.sweep() == 0
    async with system_session(grading.sessionmaker) as db:
        score = await db.get(Score, attempt)
        assert score is not None
        assert "judge" in score.pending_reasons
        score.scored_at = datetime.now(UTC) - timedelta(
            seconds=grading.settings.judge_retry_seconds + 1
        )
    sandbox.up = True
    assert await grading.sweep() == 1
    assert await grading.sweep() == 0
    (final,) = (await ok(await client.get(path + "/results")))["items"]
    assert not final["code_pending"] and not final["provisional"] and final["scaled"] == 100
    async with system_session(grading.sessionmaker) as db:
        (private,) = list(await db.scalars(select(Run).where(Run.kind == "hidden")))
        assert private.output is None and private.verdict == "AC"
    assert (await poll(private.id)).status_code == 404
    async with asyncio.timeout(4):
        stream = await anon.get(page + "/stream", headers=headers)
    assert stream.headers["Cache-Control"] == "no-store"
    assert stream.text.count("event: run") == 2 and stream.text.count("event: ended") == 1
    assert private.id not in stream.text and "4 5" not in stream.text
    events = [
        json.loads(block.split("data: ")[1])
        for block in stream.text.split("\n\n")
        if block.startswith("event: run")
    ]
    assert {e["id"] for e in events} == {first["id"], custom["id"]}


async def test_expired_evidence_waits_for_appeal_then_erasure_touches_one_submission_once(grading):
    now = datetime.now(UTC)
    async with system_session(grading.sessionmaker) as db:
        for key in ("older", "appealed", "today"):
            age = 0 if key == "today" else RETENTION_DAYS + 1
            db.add(
                IntegrityReport(
                    attempt_id=key,
                    tenant_id="org_acme",
                    signals=[{"kind": "blur"}],
                    similarity_matches=[{"match": 0.7}],
                    computed_at=now - timedelta(days=age),
                )
            )
            db.add(Score(attempt_id=key, tenant_id="org_acme", mode="employer"))
            db.add(
                ScoreRevision(
                    attempt_id=key, revision=1, tenant_id="org_acme", snapshot={"scaled": 83}
                )
            )
            db.add(
                Fingerprint(
                    attempt_id=key,
                    item_id="total",
                    tenant_id="org_acme",
                    scope="asm_1",
                    language="python",
                    hashes=[10, 20],
                )
            )
            await grading.evidence.put(f"integrity/{key}.json", {"signals": ["blur"]})
    assert await retention.run(grading.sessionmaker, grading.evidence, {"appealed"}) == 1
    assert set(grading.evidence.objects) == {"integrity/appealed.json", "integrity/today.json"}
    async with system_session(grading.sessionmaker) as db:
        expired = await db.get(IntegrityReport, "older")
        assert expired is not None
        assert not expired.signals and not expired.similarity_matches
        held = await db.get(IntegrityReport, "appealed")
        assert held is not None and held.signals
        assert await db.get(Score, "older") is not None
    assert not await grading.handle(
        dumps(
            make_event(
                type="tavan.invitation.status_changed", source="api", subject="inv_a", data={}
            )
        )
    )
    event = dumps(
        make_event(
            type="tavan.attempt.erased",
            source="api",
            subject="appealed",
            tenant_id="org_acme",
            data={"attempt_id": "appealed"},
        )
    )
    assert await grading.handle(event)
    assert not await grading.handle(event)
    assert set(grading.evidence.objects) == {"integrity/today.json"}
    async with system_session(grading.sessionmaker) as db:
        for column in (
            Score.attempt_id,
            ScoreRevision.attempt_id,
            Fingerprint.attempt_id,
            IntegrityReport.attempt_id,
        ):
            assert set(await db.scalars(select(column))) == {"older", "today"}


async def test_similarity_revisits_only_new_comparisons_without_reopening_review(
    grading, monkeypatch
):
    compared = []

    async def regrade(sessionmaker, api, ai, evidence, settings, attempt_id):
        compared.append(attempt_id)

    monkeypatch.setattr(batch_similarity, "grade_attempt", regrade)

    async def compare() -> int:
        return await batch_similarity.run(
            grading.sessionmaker, grading.api, grading.ai, grading.evidence, grading.settings
        )

    async with system_session(grading.sessionmaker) as db:
        for key, task, scope in [
            ("a", "total", "asm_1"),
            ("a", "average", "asm_1"),
            ("b", "total", "asm_1"),
            ("c", "total", "asm_2"),
            ("c", "__wrong__", "asm_2"),
        ]:
            db.add(
                Fingerprint(
                    attempt_id=key,
                    item_id=task,
                    tenant_id="org_acme",
                    scope=scope,
                    language="python",
                    hashes=[1, 2],
                )
            )
        db.add(IntegrityReport(attempt_id="b", tenant_id="org_acme", level="needs_review"))
    assert await compare() == 1
    assert compared == ["a"]
    assert await compare() == 0
    async with system_session(grading.sessionmaker) as db:
        assert list(await db.scalars(select(GradingNote.note))) == ["batch:asm_1:3"]
        db.add(
            Fingerprint(
                attempt_id="d",
                item_id="total",
                tenant_id="org_acme",
                scope="asm_2",
                language="python",
                hashes=[1, 2],
            )
        )
    compared.clear()
    assert await compare() == 2 and set(compared) == {"c", "d"}
    assert await compare() == 0


async def test_lost_acknowledgement_replays_the_same_result_before_the_next_one(
    grading, frozen_clock
):
    async with system_session(grading.sessionmaker) as db:
        for key in ("a", "b"):
            event = make_event(
                type="tavan.attempt.scored",
                source="grader",
                subject=key,
                tenant_id="org_acme",
                data={"attempt_id": key, "status": "final"},
            )
            db.add(
                GraderOutbox(
                    id=key,
                    topic="tavan.attempt",
                    key=key,
                    payload=dumps(event),
                    created_at=frozen_clock,
                )
            )
    inbox = AsyncMock()
    inbox.send_and_wait.side_effect = [TimeoutError("No receipt"), None, None]
    with pytest.raises(TimeoutError):
        await relay_once(grading.sessionmaker, inbox)
    async with system_session(grading.sessionmaker) as db:
        assert list(await db.scalars(select(GraderOutbox.published_at))) == [None, None]
    assert await relay_once(grading.sessionmaker, inbox, batch=1) == 1
    assert await relay_once(grading.sessionmaker, inbox) == 1
    assert await relay_once(grading.sessionmaker, inbox) == 0
    first, retried, second = inbox.send_and_wait.await_args_list
    assert first == retried
    for sent, key in [(first, "a"), (second, "b")]:
        assert sent.args == ("tavan.attempt",)
        assert sent.kwargs["headers"] == [("content-type", b"application/cloudevents+json")]
        assert sent.kwargs["key"] == key.encode()
        assert json.loads(sent.kwargs["value"])["data"] == {"attempt_id": key, "status": "final"}
