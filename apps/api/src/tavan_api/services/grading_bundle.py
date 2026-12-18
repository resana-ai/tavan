"""Everything the grader needs about one attempt, decrypted: the answers, the keys, the rubric, the
human grades, the integrity decision and the signals. Served only to the grader (internal token);
it is the one place answer keys leave the API's data layer, and they never leave the cluster."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.models.attempts import Attempt, AttemptSignal, Response
from tavan_api.models.content import ItemReport, Test, TestVersion
from tavan_api.models.hiring import Assessment
from tavan_api.models.review import EssayGrade, IntegrityDecision, ReviewTask
from tavan_api.problems import not_found
from tavan_api.services import attempts as attempts_service
from tavan_api.services import plan as planner
from tavan_api.services.common import get, open_secret
from tavan_common import selection


async def build(session: AsyncSession, attempt_id: str) -> dict[str, Any]:
    attempt = await get(session, Attempt, attempt_id)
    items = await planner.items_of(session, attempt.plan)
    responses = {
        r.item_id: r
        for r in (
            await session.scalars(select(Response).where(Response.attempt_id == attempt.id))
        ).all()
    }
    reports = {
        (r.item_id, r.item_version)
        for r in (
            await session.scalars(select(ItemReport).where(ItemReport.status == "accepted"))
        ).all()
    }
    grades = (
        await session.scalars(
            select(EssayGrade)
            .where(EssayGrade.attempt_id == attempt.id)
            .order_by(EssayGrade.created_at)
        )
    ).all()
    decisions = (
        await session.scalars(
            select(IntegrityDecision)
            .where(IntegrityDecision.attempt_id == attempt.id)
            .order_by(IntegrityDecision.created_at)
        )
    ).all()
    signals = (
        await session.scalars(
            select(AttemptSignal)
            .where(AttemptSignal.attempt_id == attempt.id)
            .order_by(AttemptSignal.at)
        )
    ).all()
    test_block: dict[str, Any] | None = None
    if attempt.test_id:
        test = await session.get(Test, attempt.test_id)
        version = (
            await session.get(TestVersion, (attempt.test_id, attempt.test_version or 1))
            if test
            else None
        )
        if test and version:
            test_block = {
                "id": test.id,
                "level": test.level,
                "cut_score": version.cut_score,
                "levels": version.levels,
                "version": version.version,
                "calibrated_min_attempts": 200,
            }
    assessment_block: dict[str, Any] | None = None
    if attempt.assessment_id:
        assessment = await session.get(Assessment, attempt.assessment_id)
        if assessment is not None:
            assessment_block = {
                "id": assessment.id,
                "components": [
                    {
                        "id": c["id"],
                        "kind": c["kind"],
                        "weight": c.get("weight", 1.0),
                        "title": c.get("title"),
                    }
                    for c in assessment.components
                ],
            }
    section_by_id = {s["id"]: s for s in attempt.sections}
    out_items: list[dict[str, Any]] = []
    for entry in attempt.plan:
        item = items.get((entry["item_id"], int(entry["item_version"])))
        if item is None:
            continue
        values = selection.instantiate(item.params, int(entry["seed"]), item.id)
        key = (
            attempts_service.resolve_key(open_secret(item.tenant_id, item.answer_key_enc), values)
            if item.answer_key_enc
            else None
        )
        response = responses.get(item.id)
        section = section_by_id.get(entry["section"], {})
        out_items.append(
            {
                "item_id": item.id,
                "item_version": item.version,
                "section": entry["section"],
                "component": section.get("component"),
                "section_title": section.get("title"),
                "skill_id": section.get("skill_id"),
                "type": item.type,
                "points": item.points,
                "pool": item.pool,
                "status": item.status,
                "a": item.irt_a,
                "b": item.irt_b,
                "own": item.tenant_id != "library",
                "body_md": selection.fill(item.body_md, values) if item.type == "essay" else None,
                "rubric": item.rubric,
                "key": key,
                "options": [o["id"] for o in item.options],
                "response": (
                    {
                        "answer": response.answer,
                        "code": response.code,
                        "language": response.language,
                        "codes": response.codes,
                        "saved_at": response.saved_at,
                    }
                    if response
                    else None
                ),
                "excluded": (item.id, item.version) in reports,
            }
        )
    confirmed = (
        await session.scalars(
            select(ReviewTask.id).where(
                ReviewTask.attempt_id == attempt.id,
                ReviewTask.kind == "near_cut",
                ReviewTask.status == "done",
                ReviewTask.outcome == "confirmed",
            )
        )
    ).first()
    return {
        "near_cut_confirmed": confirmed is not None,
        "attempt": {
            "id": attempt.id,
            "tenant_id": attempt.tenant_id,
            "mode": attempt.mode,
            "status": attempt.status,
            "completion": attempt.completion,
            "assessment_id": attempt.assessment_id,
            "invitation_id": attempt.invitation_id,
            "external_ref": attempt.external_ref,
            "test_id": attempt.test_id,
            "test_version": attempt.test_version,
            "started_at": attempt.started_at,
            "submitted_at": attempt.submitted_at,
            "deadline_at": attempt.deadline_at,
            "extra_time_pct": attempt.extra_time_pct,
            "locale": attempt.locale,
            "ai_policy": attempt.summary.get("ai_policy", "not_allowed"),
        },
        "test": test_block,
        "assessment": assessment_block,
        "items": out_items,
        "sections": [
            {
                "id": s["id"],
                "title": s["title"],
                "component": s.get("component"),
                "skill_id": s.get("skill_id"),
            }
            for s in attempt.sections
        ],
        "essay_grades": [
            {
                "id": g.id,
                "item_id": g.item_id,
                "source": g.source,
                "total": g.total,
                "max_total": g.max_total,
                "reviewer_id": g.reviewer_id,
                "criteria": g.criteria,
                "at": g.created_at,
            }
            for g in grades
        ],
        "integrity_decisions": [
            {
                "decision": d.decision,
                "reviewer_id": d.reviewer_id,
                "final": d.final,
                "at": d.created_at,
            }
            for d in decisions
        ],
        "signals": [
            {"kind": s.kind, "value": s.value, "item_id": s.item_id, "at": s.at} for s in signals
        ],
    }


async def unscored(session: AsyncSession, *, older_than_s: int, limit: int) -> list[str]:
    """Submitted attempts the grader has not scored (a missed event): the grader's catch-up job."""
    from datetime import timedelta

    from tavan_api import clock
    from tavan_common.graderdb import Score

    cutoff = clock.now() - timedelta(seconds=older_than_s)
    scored = select(Score.attempt_id)
    rows = await session.scalars(
        select(Attempt.id)
        .where(
            Attempt.status == "submitted",
            Attempt.mode.in_(["employer", "badge_exam"]),
            Attempt.submitted_at <= cutoff,
            Attempt.id.not_in(scored),
        )
        .order_by(Attempt.submitted_at)
        .limit(limit)
    )
    return list(rows.all())


_ = not_found
