"""Reading results: the candidate's own, the employer's table and report, comparisons, statistics.

Scores are written by tavan-grader into ``tavan_grader.scores``; this module only reads them. What
an employer may see is decided here: the whole report for their own questions, only the section
performance for library questions (the bank stays safe), never an answer of someone else's
candidate and nothing at all once the candidate withdrew or revoked the consent.
"""

import csv
import io
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.domain.display import TEHRAN
from tavan_api.errors import Problem
from tavan_api.listing import count, fold
from tavan_api.models.attempts import Attempt, Response
from tavan_api.models.content import Item, TestVersion
from tavan_api.models.hiring import Assessment, Invitation, OrgSettings
from tavan_api.models.review import IntegrityDecision
from tavan_api.problems import not_found
from tavan_api.schemas.common import Out  # noqa: F401
from tavan_api.services.common import system_scope
from tavan_api.services.cut import cut_basis
from tavan_common import scoring
from tavan_common.graderdb import IntegrityReport, Score
from tavan_common.jalali import to_jalali
from tavan_common.persian import to_persian_digits

STATUS_FA = {
    "clear": "پاک",
    "needs_review": "در حال بازبینی",
    "cleared": "پاک (پس از بازبینی)",
    "confirmed_violation": "تخلف تأیید شد",
    "voided": "باطل‌شده به خطای توان",
}
LEVEL_FA = {"basic": "پایه", "intermediate": "متوسط", "advanced": "پیشرفته"}
PROVISIONAL_FA = "نتیجه‌ی موقت — در انتظار بازبینی"


async def integrity_level_of(session: AsyncSession, attempt_id: str, score: Score | None) -> str:
    """The automatic level, replaced by the human decision once there is one."""
    decision = (
        await session.scalars(
            select(IntegrityDecision)
            .where(IntegrityDecision.attempt_id == attempt_id)
            .order_by(IntegrityDecision.created_at.desc())
        )
    ).first()
    if decision is not None:
        return decision.decision
    if score is not None:
        return score.integrity_level
    report = await session.get(IntegrityReport, attempt_id)
    return report.level if report else "clear"


async def candidate_result(session: AsyncSession, attempt: Attempt) -> Any:
    from tavan_api.api.v1.attempts import ResultOut

    if attempt.mode == "practice":
        practice = attempt.summary.get("practice")
        if practice is None:
            return ResultOut(
                status=attempt.status, official=False, message="تمرین هنوز تمام نشده است."
            )
        return ResultOut(
            status="scored",
            official=False,
            scaled=practice["scaled"],
            sections=[{"id": k, "scaled": round(v, 1)} for k, v in practice["sections"].items()],
            practice=practice,
            message="تمرین رسمی نیست و روی نشان اثری ندارد.",
        )
    if attempt.status in {"in_progress", "paused"}:
        return ResultOut(status=attempt.status, message="آزمون هنوز تمام نشده است.")
    if attempt.status == "voided":
        return ResultOut(
            status="voided", message="این تلاش به‌خاطر خطای توان باطل شد؛ آزمون مجدد رایگان دارید."
        )
    score = await session.get(Score, attempt.id)
    if score is None:
        return ResultOut(
            status="submitted",
            message="پاسخ‌های شما دریافت شد؛ نتیجه کمتر از یک دقیقه‌ی دیگر آماده می‌شود.",
        )
    level = await integrity_level_of(session, attempt.id, score)
    feedback = "level_and_sections"
    if attempt.mode == "employer":
        settings = await session.get(OrgSettings, attempt.tenant_id)
        feedback = settings.candidate_feedback if settings else feedback
    provisional = score.status == "provisional" or score.human_review_pending
    if provisional:
        return ResultOut(
            status="provisional",
            provisional=True,
            message=PROVISIONAL_FA,
            human_review_pending=True,
            integrity_level=level,
        )
    basis: dict[str, Any] = {}
    if attempt.mode == "badge_exam" and attempt.test_id:
        async with system_scope(session):  # the library's row, whoever sat the exam
            basis = cut_basis(
                await session.get(TestVersion, (attempt.test_id, attempt.test_version or 1))
            )
    return ResultOut(
        **basis,
        status="scored",
        scaled=score.scaled if feedback != "level_only" else None,
        interval=list(scoring.interval(score.scaled, score.sem))
        if feedback != "level_only"
        else None,
        level=score.level,
        passed=score.passed if attempt.mode == "badge_exam" else None,
        sections=score.sections if feedback != "level_only" else [],
        calibrated=score.calibrated,
        integrity_level=level,
        human_review_pending=False,
    )


def fa_date(at: datetime | None) -> dict[str, str | None]:
    """Jalali and Gregorian side by side (exports and reports)."""
    if at is None:
        return {"jalali": None, "gregorian": None}
    local = at.astimezone(TEHRAN)
    j = to_jalali(local.date())
    return {
        "jalali": to_persian_digits(f"{j.year}/{j.month:02d}/{j.day:02d} {local:%H:%M}"),
        "gregorian": f"{local:%Y-%m-%d %H:%M}",
    }


async def visible_invitation(session: AsyncSession, attempt: Attempt) -> Invitation | None:
    """The invitation behind an employer attempt, but only while the candidate's consent stands."""
    if attempt.invitation_id is None:
        return None
    invitation = await session.get(Invitation, attempt.invitation_id)
    if invitation is None or invitation.status == "withdrawn" or invitation.consent_at is None:
        return None
    return invitation


def _marked(sections: list[dict[str, Any]]) -> bool:
    """False while every part waits for a person or the judge: then there is no number, not a 0."""
    return not sections or any(s.get("scaled") is not None for s in sections)


async def result_row(
    session: AsyncSession,
    attempt: Attempt,
    score: Score | None,
    invitation: Invitation | None,
    expectations: dict[str, float | None],
) -> dict[str, Any]:
    from tavan_api.services.invitations import contact_of

    level = await integrity_level_of(session, attempt.id, score)
    shown = {
        "clear": "clear",
        "cleared": "clear",
        "needs_review": "in_review",
        "confirmed_violation": "violation_confirmed",
        "voided": "voided",
    }.get(level, level)
    sections = score.sections if score else []
    marked = _marked(sections)
    marks = [
        {
            **s,
            "below_expectation": (
                expectations.get(str(s.get("component"))) is not None
                and s.get("scaled") is not None  # nothing of it is marked yet
                and float(s["scaled"]) < float(expectations[str(s.get("component"))] or 0)
            ),
        }
        for s in sections
    ]
    return {
        "attempt_id": attempt.id,
        "invitation_id": attempt.invitation_id,
        "external_ref": attempt.external_ref,
        "candidate": contact_of(invitation).get("name") if invitation else None,
        "status": attempt.status,
        "scaled": score.scaled if score and marked else None,
        "interval": list(scoring.interval(score.scaled, score.sem)) if score and marked else None,
        "code_pending": bool(score and "judge" in score.pending_reasons),
        "calibrated": score.calibrated if score else None,
        "sections": marks,
        "integrity": shown,
        "integrity_label": STATUS_FA.get(level, level),
        "human_review_pending": bool(score and score.human_review_pending),
        "provisional": bool(score and score.status == "provisional"),
        "time_spent_s": int(
            ((attempt.submitted_at or clock.now()) - attempt.started_at).total_seconds()
        )
        if attempt.started_at
        else None,
        "extra_time": "زمان طبق تنظیم دسترس‌پذیری" if attempt.extra_time_pct else None,
        "completed_at": attempt.submitted_at,
        "revision": score.revision if score else None,
    }


async def results_table(
    session: AsyncSession,
    assessment: Assessment,
    *,
    sort: str,
    status: str | None,
    limit: int,
    cursor: str | None,
    q: str | None = None,
) -> tuple[list[dict[str, Any]], str | None, int]:
    """Ranked results of one assessment; offset cursor over a stable order (1000 candidates < 800 ms)."""
    expectations = {c["id"]: c.get("expectation") for c in assessment.components}
    stmt = (
        select(Attempt, Score)
        .outerjoin(Score, Score.attempt_id == Attempt.id)
        .outerjoin(Invitation, Invitation.id == Attempt.invitation_id)
        .where(
            Attempt.assessment_id == assessment.id,
            Attempt.mode == "employer",
            # withdrawn or consent revoked: the organisation sees nothing, not even a number
            or_(
                Attempt.invitation_id.is_(None),
                and_(Invitation.status != "withdrawn", Invitation.consent_at.is_not(None)),
            ),
        )
    )
    if status:
        stmt = stmt.where(Attempt.status == status)
    if q and q.strip():
        stmt = stmt.where(Attempt.id.in_(await _named(session, stmt, q)))
    total = await count(session, stmt.with_only_columns(Attempt.id))
    order: tuple[Any, ...] = {
        "score": (Score.scaled.desc().nulls_last(), Attempt.id),
        "time": (Attempt.submitted_at.desc().nulls_last(), Attempt.id),
        "recent": (Attempt.started_at.desc(), Attempt.id),
    }.get(sort, (Score.scaled.desc().nulls_last(), Attempt.id))
    offset = _offset(cursor)
    rows = (await session.execute(stmt.order_by(*order).offset(offset).limit(limit + 1))).all()
    out = []
    for attempt, score in rows[:limit]:
        invitation = await visible_invitation(session, attempt)
        if attempt.invitation_id and invitation is None:
            continue
        out.append(await result_row(session, attempt, score, invitation, expectations))
    nxt = str(offset + limit) if len(rows) > limit else None
    return out, nxt, total


async def _named(session: AsyncSession, stmt: Any, q: str) -> list[str]:
    """Attempts whose candidate or reference has every word of ``q``. Names are encrypted, so the
    database cannot search them: those of this one assessment are read and compared here."""
    from tavan_api.services.invitations import contact_of

    words = [w for w in map(fold, q.split()) if w]
    people = await session.execute(
        stmt.with_only_columns(Attempt.id, Attempt.external_ref, Invitation)
    )
    found = []
    for attempt_id, reference, invitation in people:
        name = contact_of(invitation).get("name") if invitation else None
        text = fold(f"{name or ''}|{reference or ''}")
        if all(word in text for word in words):
            found.append(attempt_id)
    return found


def _offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(cursor))
    except ValueError as exc:
        raise Problem(400, "invalid-cursor", "Invalid cursor") from exc


async def report(
    session: AsyncSession, attempt: Attempt, *, with_code: bool = False
) -> dict[str, Any]:
    """The employer's report of one candidate: sections with level meaning, answers only for the
    organisation's own questions, integrity status (evidence only after a confirmed violation)."""
    invitation = await visible_invitation(session, attempt)
    if attempt.invitation_id and invitation is None:
        raise Problem(
            403, "results-not-shared", "The candidate did not share, or withdrew, the result"
        )
    score = await session.get(Score, attempt.id)
    assessment = (
        await session.get(Assessment, attempt.assessment_id) if attempt.assessment_id else None
    )
    expectations = {
        c["id"]: c.get("expectation") for c in (assessment.components if assessment else [])
    }
    row = await result_row(session, attempt, score, invitation, expectations)
    level = await integrity_level_of(session, attempt.id, score)
    own_items: list[dict[str, Any]] = []
    if score is not None:
        responses = {
            r.item_id: r
            for r in (
                await session.scalars(select(Response).where(Response.attempt_id == attempt.id))
            ).all()
        }
        for mark in score.items:
            item = await session.get(Item, (mark["item_id"], int(mark["item_version"])))
            if item is None or item.tenant_id != attempt.tenant_id:
                continue  # library questions: section performance only (spec §3)
            response = responses.get(item.id)
            entry = {
                "item_id": item.id,
                "type": item.type,
                "body_md": item.body_md,
                "points": item.points,
                "correct": None if mark.get("waiting") else mark.get("correct"),
                "excluded": mark.get("excluded", False),
            }
            if response is not None:
                entry["answer"] = response.answer
                if with_code or item.type in {"code", "sql"}:
                    entry["code"], entry["language"] = response.code, response.language
            own_items.append(entry)
    evidence = None
    if level == "confirmed_violation":
        ir = await session.get(IntegrityReport, attempt.id)
        evidence = {
            "signals": ir.signals if ir else [],
            "similarity_matches": [
                {"item_id": m.get("item_id"), "similarity": m.get("similarity")}
                for m in (ir.similarity_matches if ir else [])
                if m.get("own_scope")
            ],
        }
    return {
        **row,
        "own_questions": own_items,
        "evidence": evidence,
        "dates": fa_date(attempt.submitted_at),
        "assessment_id": attempt.assessment_id,
        "assessment_title": assessment.title if assessment else None,
        "level": score.level if score else None,
    }


async def comparison(
    session: AsyncSession, assessment: Assessment, attempt_ids: list[str]
) -> dict[str, Any]:
    if not 2 <= len(attempt_ids) <= 5:
        raise Problem(422, "validation-error", "Compare between 2 and 5 attempts")
    expectations = {c["id"]: c.get("expectation") for c in assessment.components}
    rows = []
    for attempt_id in attempt_ids:
        attempt = await session.get(Attempt, attempt_id)
        if attempt is None or attempt.assessment_id != assessment.id:
            raise not_found("attempt")
        invitation = await visible_invitation(session, attempt)
        if attempt.invitation_id and invitation is None:
            continue
        rows.append(
            await result_row(
                session, attempt, await session.get(Score, attempt.id), invitation, expectations
            )
        )
    return {
        "assessment_id": assessment.id,
        "columns": [{"id": c["id"], "title": c.get("title")} for c in assessment.components],
        "rows": rows,
    }


async def stats(session: AsyncSession, assessment: Assessment) -> dict[str, Any]:
    started = int(
        await session.scalar(
            select(func.count())
            .select_from(Invitation)
            .where(Invitation.assessment_id == assessment.id, Invitation.started_at.is_not(None))
        )
        or 0
    )
    invited = int(
        await session.scalar(
            select(func.count())
            .select_from(Invitation)
            .where(Invitation.assessment_id == assessment.id)
        )
        or 0
    )
    completed = int(
        await session.scalar(
            select(func.count())
            .select_from(Attempt)
            .where(
                Attempt.assessment_id == assessment.id,
                Attempt.mode == "employer",
                Attempt.status.in_(["submitted", "scored", "scored_provisional"]),
            )
        )
        or 0
    )
    scores = [
        float(scaled)
        for scaled, sections in (
            await session.execute(
                select(Score.scaled, Score.sections).where(Score.assessment_id == assessment.id)
            )
        ).all()
        if _marked(sections)
    ]
    times = [
        int((a.submitted_at - a.started_at).total_seconds())
        for a in (
            await session.scalars(
                select(Attempt).where(
                    Attempt.assessment_id == assessment.id,
                    Attempt.mode == "employer",
                    Attempt.submitted_at.is_not(None),
                )
            )
        ).all()
        if a.submitted_at is not None
    ]
    buckets = [0] * 10
    for value in scores:
        buckets[min(int(value // 10), 9)] += 1
    reported = int(
        await session.scalar(
            select(func.count()).select_from(Attempt).where(Attempt.assessment_id == assessment.id)
        )
        or 0
    )
    return {
        "invited": invited,
        "started": started,
        "completed": completed,
        "start_rate": round(started / invited, 3) if invited else None,
        "completion_rate": round(completed / started, 3) if started else None,
        "avg_time_s": int(sum(times) / len(times)) if times else None,
        "score_distribution": buckets,
        "attempts": reported,
    }


def to_csv(rows: list[dict[str, Any]], assessment: Assessment) -> bytes:
    """CSV with Jalali and Gregorian dates; candidates who withdrew are not in ``rows`` at all."""
    out = io.StringIO()
    out.write("﻿")
    writer = csv.writer(out)
    columns = [c["id"] for c in assessment.components]
    writer.writerow(
        [
            "attempt_id",
            "external_ref",
            "candidate",
            "status",
            "scaled",
            "low",
            "high",
            "integrity",
            "completed_jalali",
            "completed_gregorian",
            *columns,
        ]
    )
    for row in rows:
        lo, hi = row["interval"] or [None, None]
        by_component = {str(s.get("component")): s.get("scaled") for s in row["sections"]}
        dates = fa_date(row["completed_at"])
        writer.writerow(
            [
                row["attempt_id"],
                row["external_ref"] or "",
                row["candidate"] or "",
                row["status"],
                row["scaled"],
                lo,
                hi,
                row["integrity"],
                dates["jalali"],
                dates["gregorian"],
                *[by_component.get(c, "") for c in columns],
            ]
        )
    return out.getvalue().encode()


async def level_title(
    session: AsyncSession, test_id: str, version: int, scaled: float
) -> str | None:
    tv = await session.get(TestVersion, (test_id, version))
    return scoring.level_for(scaled, tv.levels) if tv else None
