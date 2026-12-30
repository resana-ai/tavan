"""A candidate's response, the second reader and the exact scope of confirmation."""

from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.db import system_session
from tavan_api.errors import Problem
from tavan_api.jobs import registry
from tavan_api.models.attempts import Attempt, Response
from tavan_api.models.content import Item
from tavan_api.models.hiring import Assessment
from tavan_api.models.review import Appeal, EssayGrade, ReviewTask
from tavan_api.services import review
from tavan_api.services.common import LIBRARY
from tavan_common.graderdb import IntegrityReport

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def paper(now: datetime) -> Attempt:
    return Attempt(
        id="att_support",
        tenant_id="org_acme",
        mode="employer",
        user_id="usr_writer",
        candidate_ref="usr_writer",
        status="scored",
        started_at=now - timedelta(hours=1),
        submitted_at=now,
        last_activity_at=now,
        plan=[{"item_id": "essay", "item_version": 1}],
    )


async def task(
    db: AsyncSession, row: Attempt, kind: str, *, meta: dict[str, Any] | None = None
) -> ReviewTask:
    assert row.submitted_at is not None
    return await review.ensure_task(
        db,
        tenant_id=row.tenant_id,
        kind=kind,
        subject_id=row.id,
        attempt_id=row.id,
        due_at=row.submitted_at + timedelta(days=1),
        scope="org",
        meta=meta,
    )


@pytest.mark.parametrize("outcome", ["upheld", "overturned"])
async def test_the_writer_can_add_context_and_a_separate_reader_makes_the_final_decision(
    app, platform, frozen_clock, outcome
):
    text = "I used the example data in the question."
    async with system_session(app.state.sessionmaker) as db:
        a = paper(frozen_clock)
        db.add(a)
        await db.flush()
        with pytest.raises(Problem) as missing:
            await review.candidate_statement(db, a, text)
        assert missing.value.status == 404
        db.add(
            IntegrityReport(
                attempt_id=a.id,
                tenant_id=a.tenant_id,
                level="needs_review",
                reasons=["similarity"],
                computed_at=frozen_clock,
                similarity_matches=[{"item_id": "essay", "other_attempt_id": "att_prior"}],
            )
        )
        for owner, source in [(a.id, "weekday total"), ("att_prior", "weekly sum")]:
            db.add(
                Response(
                    tenant_id=a.tenant_id,
                    item_id="essay",
                    item_version=1,
                    attempt_id=owner,
                    code=source,
                    saved_at=frozen_clock,
                )
            )
        work = await task(db, a, "integrity")
        assert (await task(db, a, "integrity")).id == work.id
        statement = await review.candidate_statement(db, a, text)
        assert text not in statement.text_enc
        await db.flush()
        visible = await review.integrity_report(db, a)
        assert visible["candidate_statements"][0]["text"] == text
        assert visible["statement_open_until"] == frozen_clock + timedelta(hours=72)
        (match,) = visible["similarity_matches"]
        assert (match["code"], match["other_code"]) == ("weekday total", "weekly sum")
        assert "other_attempt_id" not in match
        assert not visible["decisions"]
        await review.claim(db, work, "first")
        await review.decide_integrity(
            db,
            platform,
            a,
            reviewer="first",
            decision="confirmed_violation",
            reason="Reviewed independently",
            scope="org",
        )
        assert work.status == "done"
        appeal = await review.open_appeal(
            db, a, kind="integrity", statement="Please check the question text.", settings=None
        )
        item = await db.scalar(select(ReviewTask).where(ReviewTask.subject_id == appeal.id))
        assert item and appeal.first_reviewer_id == "first"
        with pytest.raises(Problem) as blocked:
            await review.claim(db, item, "first")
        assert blocked.value.slug == "second-reviewer-required"
        assert item.status == "open" and item.assignee_id is None
        await review.claim(db, item, "second")
        with pytest.raises(Problem) as taken:
            await review.claim(db, item, "third")
        assert taken.value.status == 409
        with pytest.raises(Problem) as wrong:
            await review.release(db, item, "third")
        assert wrong.value.status == 409 and item.assignee_id == "second"
        await review.release(db, item, "second")
        assert item.status == "open" and item.assignee_id is None
        await review.claim(db, item, "third")

        async def resolve() -> Appeal:
            return await review.decide_appeal(
                db,
                platform,
                appeal,
                a,
                reviewer="third",
                outcome=outcome,
                reason="Compared both statements",
                scope="org",
            )

        await resolve()
        await db.flush()
        assert item.status == "done" and item.outcome == outcome
        assert appeal.decided_by == "third"
        with pytest.raises(Problem) as same:
            await resolve()
        assert same.value.status == 409
        with pytest.raises(Problem) as closed:
            await review.decide_integrity(
                db,
                platform,
                a,
                reviewer="first",
                decision="voided",
                reason="late change",
                scope="org",
            )
        assert closed.value.status == 409
        result = await review.integrity_report(db, a)
        (final,) = [d for d in result["decisions"] if d["final"]]
        assert final["decision"] == (
            "cleared" if outcome == "overturned" else "confirmed_violation"
        )
    assert [n.template for n in platform.notifications] == [
        "tavan.integrity_decision",
        "tavan.appeal_decision",
    ]
    assert all(n.recipient.user_id == "usr_writer" for n in platform.notifications)


async def test_confirming_a_threshold_leaves_the_named_essay_for_a_different_reader(
    app, platform, frozen_clock
):
    a = paper(frozen_clock)
    async with system_session(app.state.sessionmaker) as db:
        db.add(a)
        essay = await task(db, a, "essay_grade", meta={"item_id": "essay", "second_of": "reader"})
        cut = await task(db, a, "near_cut")
        with pytest.raises(Problem) as same:
            await review.claim(db, essay, "reader")
        assert same.value.slug == "second-reviewer-required"

        async def grade(item_id: str | None = None, confirm: bool = False):
            return await review.submit_grade(
                db,
                platform,
                a,
                reviewer="reader",
                item_id=item_id,
                criteria=[],
                reason=None,
                confirm=confirm,
                scope="org",
            )

        for item, code in [(None, 422), ("unknown", 404), ("essay", 422)]:
            with pytest.raises(Problem) as error:
                await grade(item)
            assert error.value.status == code
        summary = await grade(confirm=True)
        assert summary == {"attempt_id": a.id, "tasks_closed": 1}
        assert (cut.status, cut.outcome) == ("done", "confirmed")
        assert essay.status == "open" and not essay.outcome
        assert review.sla_for(a, None, frozen_clock) == frozen_clock + timedelta(days=6)
        a.mode = "badge_exam"
        assert review.sla_for(a, None, frozen_clock) == frozen_clock + timedelta(hours=72)


def test_an_automatic_hint_never_becomes_a_final_essay_grade():
    def grade(source: str, total: int) -> EssayGrade:
        return EssayGrade(
            tenant_id="org_acme",
            attempt_id="att_support",
            item_id="essay",
            source=source,
            total=total,
            max_total=10,
        )

    grades = [grade("ai_suggested", 10)]
    assert review.effective_essay(grades) is None
    grades.append(grade("human", 4))
    assert review.effective_essay(grades) == (4, 10)
    grades.extend([grade("human", 5), grade("second", 7)])
    assert review.effective_essay(grades) == (6, 10)
    grades.append(grade("third", 8))
    assert review.effective_essay(grades) == (8, 10)


async def test_rotation_queues_only_overexposed_active_library_questions_once(
    app, platform, frozen_clock
):
    maker = app.state.sessionmaker
    async with system_session(maker) as db:
        for key, owner, status, seen in [
            ("due", LIBRARY, "active", 10),
            ("available", LIBRARY, "active", 9),
            ("old", LIBRARY, "retired", 14),
            ("local", "org_acme", "active", 12),
        ]:
            db.add(
                Item(
                    id=key,
                    tenant_id=owner,
                    type="short",
                    body_md="What is a join?",
                    pool="library" if owner == LIBRARY else "org",
                    status=status,
                    exposure_count=seen,
                    exposure_cap=10,
                )
            )
        for index, minutes in enumerate((None, -1, 30, 31)):
            settings = (
                {}
                if minutes is None
                else {"group_start_at": (frozen_clock + timedelta(minutes=minutes)).isoformat()}
            )
            db.add(
                Assessment(
                    id=f"asm_{index}",
                    tenant_id="org_acme",
                    title="Data review",
                    status="active",
                    settings=settings,
                )
            )
    assert await registry.warm_cache(maker, platform) == {"warmed": 1}
    for _ in range(2):
        assert await registry.leak_watch(maker, platform) == {"flagged": 1}
    async with system_session(maker) as db:
        (row,) = list(await db.scalars(select(ReviewTask)))
        assert (row.subject_id, row.scope, row.status) == ("due:1", "ops", "open")
        assert row.meta == {"reason": "exposure_cap", "item_id": "due"}
        assert row.due_at == frozen_clock + timedelta(days=7)
