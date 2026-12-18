"""Human review: the queue, essay grades (with a second reader on a tenth of them), integrity
decisions, the candidate's statement and the appeal that another reviewer decides (spec §3).

Nothing in this module lets a signal change a score: only a person's recorded decision does, and
every decision carries a reason and the decider, and goes to Core's tamper-evident audit log.
"""

import hashlib
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.models.attempts import Attempt, Response
from tavan_api.models.badges import Badge
from tavan_api.models.content import Item
from tavan_api.models.hiring import OrgSettings
from tavan_api.models.review import (
    Appeal,
    CandidateStatement,
    EssayGrade,
    IntegrityDecision,
    ReviewTask,
)
from tavan_api.platform import Platform
from tavan_api.platform.models import Notification, Recipient
from tavan_api.problems import not_found
from tavan_api.services.common import cipher, get
from tavan_common.graderdb import IntegrityReport

STATEMENT_WINDOW = timedelta(hours=72)
APPEAL_WINDOW = timedelta(days=14)
APPEAL_SLA = timedelta(days=7)
BADGE_SLA = timedelta(hours=72)
DISAGREEMENT = 2.0  # rubric points between two readers before a third decides


def second_reader_needed(attempt_id: str, item_id: str) -> bool:
    """A stable 10 % of essay answers are read by a second reviewer (spec §3 "نمره‌دهی دوگانه")."""
    digest = hashlib.sha256(f"{attempt_id}:{item_id}".encode()).digest()
    return digest[0] % 10 == 0


def sla_for(attempt: Attempt, settings: OrgSettings | None, now: datetime) -> datetime:
    if attempt.mode == "badge_exam":
        return now + BADGE_SLA
    days = settings.essay_review_sla_days if settings else 5
    due = now
    added = 0
    while (
        added < days
    ):  # working days: Saturday to Wednesday plus Thursday half-day ignored; Friday off
        due += timedelta(days=1)
        if due.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Tehran")).weekday() != 4:
            added += 1
    return due


def task_view(task: ReviewTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "kind": task.kind,
        "subject_id": task.subject_id,
        "attempt_id": task.attempt_id,
        "assignee_id": task.assignee_id,
        "due_at": task.due_at,
        "status": task.status,
        "outcome": task.outcome,
        "scope": task.scope,
        "meta": task.meta,
        "created_at": task.created_at,
    }


async def ensure_task(
    session: AsyncSession,
    *,
    tenant_id: str,
    kind: str,
    subject_id: str,
    attempt_id: str | None,
    due_at: datetime,
    scope: str,
    meta: dict[str, Any] | None = None,
) -> ReviewTask:
    existing = (
        await session.scalars(
            select(ReviewTask).where(
                ReviewTask.kind == kind,
                ReviewTask.subject_id == subject_id,
                ReviewTask.status.in_(["open", "claimed", "escalated"]),
            )
        )
    ).first()
    if existing is not None:
        return existing
    task = ReviewTask(
        id=new_id("rvt"),
        tenant_id=tenant_id,
        kind=kind,
        subject_id=subject_id,
        attempt_id=attempt_id,
        due_at=due_at,
        scope=scope,
        meta=meta or {},
    )
    session.add(task)
    await session.flush()
    return task


async def claim(session: AsyncSession, task: ReviewTask, reviewer: str) -> ReviewTask:
    if task.status not in {"open", "escalated"}:
        raise Problem(
            409,
            "invalid-transition",
            "The task is already taken or done",
            current=task.status,
            target="claimed",
        )
    if task.kind == "appeal":
        appeal = await session.get(Appeal, task.subject_id)
        if appeal is not None and appeal.first_reviewer_id == reviewer:
            raise Problem(
                403, "second-reviewer-required", "A different reviewer must decide the appeal"
            )
    if task.kind == "essay_grade" and task.meta.get("second_of") == reviewer:
        raise Problem(403, "second-reviewer-required", "A different reviewer must read this answer")
    task.status, task.assignee_id = "claimed", reviewer
    return task


async def release(session: AsyncSession, task: ReviewTask, reviewer: str) -> ReviewTask:
    if task.status != "claimed" or task.assignee_id != reviewer:
        raise Problem(
            409,
            "invalid-transition",
            "Only the reviewer who took the task can release it",
            current=task.status,
            target="open",
        )
    task.status, task.assignee_id = "open", None
    return task


def effective_essay(grades: list[EssayGrade]) -> tuple[float, float] | None:
    """(points, max) the score uses: a third reader's word, else the mean of two, else the one."""
    humans = [g for g in grades if g.source in {"human", "second", "third"}]
    if not humans:
        return None
    third = [g for g in humans if g.source == "third"]
    if third:
        return third[-1].total, third[-1].max_total
    first = [g for g in humans if g.source == "human"]
    second = [g for g in humans if g.source == "second"]
    if first and second:
        return (first[-1].total + second[-1].total) / 2, first[-1].max_total
    return humans[-1].total, humans[-1].max_total


async def submit_grade(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    *,
    reviewer: str,
    item_id: str | None,
    criteria: list[dict[str, Any]],
    reason: str | None,
    confirm: bool,
    scope: str,
) -> dict[str, Any]:
    """Record a human grade (or just confirm the automatic score), and ask the grader to score again."""
    now = clock.now()
    result: dict[str, Any] = {"attempt_id": attempt.id, "tasks_closed": 0}
    if item_id is None:
        if not confirm:
            raise Problem(
                422, "validation-error", "Give an item_id and criteria, or confirm the score"
            )
        tasks = (
            await session.scalars(
                select(ReviewTask).where(
                    ReviewTask.attempt_id == attempt.id,
                    ReviewTask.kind.in_(["essay_grade", "near_cut"]),
                    ReviewTask.status.in_(["open", "claimed"]),
                )
            )
        ).all()
        for task in tasks:
            if task.kind == "near_cut" or not task.meta.get("item_id"):
                task.status, task.outcome, task.done_at = "done", "confirmed", now
                result["tasks_closed"] += 1
        emit(
            session,
            type="tavan.grading.requested",
            subject=attempt.id,
            tenant_id=attempt.tenant_id,
            data={"attempt_id": attempt.id, "reason": "human_confirmed"},
            private=True,
        )
        audit(
            session,
            tenant_id=attempt.tenant_id if scope == "org" else None,
            actor=reviewer,
            action="grade.confirmed",
            target=attempt.id,
            details={},
        )
        return result
    item = None
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    item = await session.get(Item, (item_id, int(entry["item_version"])))
    if item is None or item.type != "essay" or not item.rubric:
        raise Problem(422, "validation-error", "This question has no rubric")
    spec = {c["id"]: c for c in item.rubric.get("criteria", [])}
    total = 0.0
    for criterion in criteria:
        row = spec.get(criterion["id"])
        if row is None or not 0 <= float(criterion["score"]) <= float(row["max"]):
            raise Problem(
                422,
                "validation-error",
                "A criterion score is outside its range",
                criterion=criterion["id"],
            )
        total += float(criterion["score"])
    max_total = sum(float(c["max"]) for c in spec.values())
    existing = (
        await session.scalars(
            select(EssayGrade)
            .where(EssayGrade.attempt_id == attempt.id, EssayGrade.item_id == item_id)
            .order_by(EssayGrade.created_at)
        )
    ).all()
    human = [g for g in existing if g.source in {"human", "second", "third"}]
    mine = [g for g in human if g.reviewer_id == reviewer]
    if human and not reason:
        raise Problem(422, "validation-error", "A correction needs a reason")
    needs_second = second_reader_needed(attempt.id, item_id)
    if not human:
        source = "human"
    elif (
        len([g for g in human if g.source == "human"])
        and not any(g.source == "second" for g in human)
        and not mine
        and needs_second
    ):
        source = "second"
    elif (
        any(g.source == "second" for g in human)
        and not any(g.source == "third" for g in human)
        and abs(
            next(g.total for g in human if g.source == "human")
            - next(g.total for g in human if g.source == "second")
        )
        > DISAGREEMENT
        and not mine
    ):
        source = "third"
    else:
        source = "human"  # a correction by the same or another reviewer: the later word replaces
    previous = human[-1] if human else None
    grade = EssayGrade(
        id=new_id("gr"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        item_id=item_id,
        source=source,
        criteria=criteria,
        total=total,
        max_total=max_total,
        reviewer_id=reviewer,
        reason=reason,
        supersedes=previous.id if previous and source == "human" and previous.reviewer_id else None,
    )
    session.add(grade)
    await session.flush()
    grades = [*existing, grade]
    # tasks: close this reader's, open a second reader's, then a third on disagreement
    for task in (
        await session.scalars(
            select(ReviewTask).where(
                ReviewTask.attempt_id == attempt.id,
                ReviewTask.kind == "essay_grade",
                ReviewTask.status.in_(["open", "claimed"]),
            )
        )
    ).all():
        if task.meta.get("item_id") in {item_id, None} and (
            task.meta.get("stage", "first")
            == {"human": "first", "second": "second", "third": "third"}[source]
            or source == "human"
        ):
            task.status, task.outcome, task.done_at = "done", source, now
            result["tasks_closed"] += 1
    if source == "human" and not previous and needs_second:
        await ensure_task(
            session,
            tenant_id=attempt.tenant_id,
            kind="essay_grade",
            subject_id=f"{attempt.id}:{item_id}:2",
            attempt_id=attempt.id,
            due_at=now + timedelta(days=3),
            scope="org" if attempt.mode == "employer" else "ops",
            meta={"item_id": item_id, "stage": "second", "second_of": reviewer},
        )
    if source == "second":
        first = next(g for g in grades if g.source == "human")
        if abs(first.total - grade.total) > DISAGREEMENT:
            await ensure_task(
                session,
                tenant_id=attempt.tenant_id,
                kind="essay_grade",
                subject_id=f"{attempt.id}:{item_id}:3",
                attempt_id=attempt.id,
                due_at=now + timedelta(days=2),
                scope="org" if attempt.mode == "employer" else "ops",
                meta={"item_id": item_id, "stage": "third", "second_of": reviewer},
            )
    emit(
        session,
        type="tavan.grading.requested",
        subject=attempt.id,
        tenant_id=attempt.tenant_id,
        data={"attempt_id": attempt.id, "reason": "human_grade"},
        private=True,
    )
    audit(
        session,
        tenant_id=attempt.tenant_id if scope == "org" else None,
        actor=reviewer,
        action="grade.recorded" if not previous else "grade.corrected",
        target=attempt.id,
        details={"item_id": item_id, "source": source, "total": total, "reason": reason},
    )
    result.update({"grade_id": grade.id, "source": source, "total": total, "max": max_total})
    return result


async def integrity_report(
    session: AsyncSession, attempt: Attempt, *, include_code: bool = True
) -> dict[str, Any]:
    report = await session.get(IntegrityReport, attempt.id)
    if report is None:
        raise not_found("integrity report")
    decisions = (
        await session.scalars(
            select(IntegrityDecision)
            .where(IntegrityDecision.attempt_id == attempt.id)
            .order_by(IntegrityDecision.created_at)
        )
    ).all()
    statements = (
        await session.scalars(
            select(CandidateStatement)
            .where(CandidateStatement.attempt_id == attempt.id)
            .order_by(CandidateStatement.created_at)
        )
    ).all()
    matches = []
    for match in report.similarity_matches:
        entry = dict(match)
        other = match.get("other_attempt_id")
        if include_code and other:
            sibling = await session.get(Response, (other, match["item_id"]))
            entry["other_code"] = sibling.code if sibling else None
            entry["other_attempt_label"] = (
                "کاندید " + hashlib.sha256(other.encode()).hexdigest()[:6]
            )
            entry.pop("other_attempt_id", None)
        own = await session.get(Response, (attempt.id, match["item_id"]))
        entry["code"] = own.code if (include_code and own) else None
        matches.append(entry)
    return {
        "attempt_id": attempt.id,
        "level": report.level,
        "reasons": report.reasons,
        "signals": report.signals,
        "similarity_matches": matches,
        "decisions": [
            {
                "id": d.id,
                "decision": d.decision,
                "reason": d.reason,
                "reviewer_id": d.reviewer_id,
                "final": d.final,
                "at": d.created_at,
            }
            for d in decisions
        ],
        "candidate_statements": [
            {
                "id": s.id,
                "text": cipher().decrypt(attempt.tenant_id, s.text_enc),
                "at": s.created_at,
            }
            for s in statements
        ],
        "statement_open_until": (report.computed_at + STATEMENT_WINDOW)
        if report.level == "needs_review"
        else None,
    }


async def candidate_statement(
    session: AsyncSession, attempt: Attempt, text: str
) -> CandidateStatement:
    report = await session.get(IntegrityReport, attempt.id)
    if report is None or report.level != "needs_review":
        raise not_found("integrity report")
    if (
        clock.now() > report.computed_at + STATEMENT_WINDOW
        and not await session.scalar(
            select(func.count())
            .select_from(IntegrityDecision)
            .where(IntegrityDecision.attempt_id == attempt.id)
        )
        == 0
    ):
        raise Problem(409, "statement-window-closed", "The statement window has passed")
    row = CandidateStatement(
        id=new_id("stm"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        text_enc=cipher().encrypt(attempt.tenant_id, text),
    )
    session.add(row)
    return row


async def decide_integrity(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    *,
    reviewer: str,
    decision: str,
    reason: str,
    scope: str,
) -> IntegrityDecision:
    """cleared, confirmed_violation or voided (our error: a free re-take). A badge that was issued
    on an attempt now found in violation is revoked with the reason ``integrity``."""
    if decision not in {"cleared", "confirmed_violation", "voided"}:
        raise Problem(422, "validation-error", "Unknown decision")
    final = (
        await session.scalars(
            select(IntegrityDecision).where(
                IntegrityDecision.attempt_id == attempt.id, IntegrityDecision.final.is_(True)
            )
        )
    ).first()
    if final is not None:
        raise Problem(
            409,
            "invalid-transition",
            "The second reviewer's decision is final",
            current=final.decision,
            target=decision,
        )
    row = IntegrityDecision(
        id=new_id("idc"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        decision=decision,
        reviewer_id=reviewer,
        reason=reason,
    )
    session.add(row)
    now = clock.now()
    for task in (
        await session.scalars(
            select(ReviewTask).where(
                ReviewTask.attempt_id == attempt.id,
                ReviewTask.kind == "integrity",
                ReviewTask.status.in_(["open", "claimed", "escalated"]),
            )
        )
    ).all():
        task.status, task.outcome, task.done_at = "done", decision, now
    if decision == "voided":
        attempt.status, attempt.voided_reason = "voided", reason[:200]
    badge = (
        await session.scalars(
            select(Badge).where(Badge.attempt_id == attempt.id, Badge.status == "active")
        )
    ).first()
    revoke_badge: Badge | None = (
        badge if badge is not None and decision in {"confirmed_violation", "voided"} else None
    )
    emit(
        session,
        type="tavan.grading.requested",
        subject=attempt.id,
        tenant_id=attempt.tenant_id,
        data={"attempt_id": attempt.id, "reason": f"integrity:{decision}"},
        private=True,
    )
    audit(
        session,
        tenant_id=attempt.tenant_id if scope == "org" else None,
        actor=reviewer,
        action="integrity.decided",
        target=attempt.id,
        details={"decision": decision, "reason": reason},
    )
    if revoke_badge is not None:
        from tavan_api.badges import service as badges

        await badges.revoke(session, platform, revoke_badge, reason="integrity", actor=reviewer)
    if attempt.user_id:
        text = {
            "cleared": "بررسی انجام شد و مشکلی دیده نشد. از صبر شما ممنونیم.",
            "confirmed_violation": "پس از بررسی انسانی و با توجه به توضیح شما، این نتیجه با ارزیاب‌های ما تأیید نشد؛ می‌توانید اعتراض کنید.",
            "voided": "این تلاش به‌خاطر خطای ما باطل شد و آزمون مجدد رایگان دارید.",
        }[decision]
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=attempt.user_id),
                template="tavan.integrity_decision",
                data={"decision": decision, "text": text},
                channels=["in_app", "email"],
                idempotency_key=f"idc:{row.id}",
            )
        )
    return row


async def open_appeal(
    session: AsyncSession,
    attempt: Attempt,
    *,
    kind: str,
    statement: str,
    settings: OrgSettings | None,
) -> Appeal:
    now = clock.now()
    if attempt.status not in {"scored", "scored_provisional", "voided"}:
        raise Problem(409, "attempt-not-active", "The attempt has no result yet")
    if (
        attempt.updated_at
        and now > attempt.updated_at + APPEAL_WINDOW + timedelta(days=0)
        and attempt.summary.get("result_at")
        and now > datetime.fromisoformat(attempt.summary["result_at"]) + APPEAL_WINDOW
    ):
        raise Problem(409, "appeal-window-closed", "The appeal window has passed")
    first = (
        await session.scalars(
            select(IntegrityDecision.reviewer_id)
            .where(IntegrityDecision.attempt_id == attempt.id)
            .order_by(IntegrityDecision.created_at.desc())
        )
    ).first()
    if first is None:
        grader = (
            await session.scalars(
                select(EssayGrade.reviewer_id)
                .where(EssayGrade.attempt_id == attempt.id)
                .order_by(EssayGrade.created_at.desc())
            )
        ).first()
        first = grader
    appeal = Appeal(
        id=new_id("apl"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        kind=kind,
        statement_enc=cipher().encrypt(attempt.tenant_id, statement),
        status="open",
        first_reviewer_id=first,
    )
    session.add(appeal)
    await session.flush()
    await ensure_task(
        session,
        tenant_id=attempt.tenant_id,
        kind="appeal",
        subject_id=appeal.id,
        attempt_id=attempt.id,
        due_at=now + APPEAL_SLA,
        scope="org" if attempt.mode == "employer" else "ops",
        meta={"kind": kind},
    )
    return appeal


async def decide_appeal(
    session: AsyncSession,
    platform: Platform,
    appeal: Appeal,
    attempt: Attempt,
    *,
    reviewer: str,
    outcome: str,
    reason: str,
    scope: str,
) -> Appeal:
    if appeal.status != "open":
        raise Problem(
            409, "invalid-transition", "Already decided", current=appeal.status, target=outcome
        )
    if appeal.first_reviewer_id == reviewer:
        raise Problem(
            403, "second-reviewer-required", "A different reviewer must decide the appeal"
        )
    appeal.status, appeal.decided_by, appeal.decided_at, appeal.decision_reason = (
        outcome,
        reviewer,
        clock.now(),
        reason,
    )
    for task in (
        await session.scalars(
            select(ReviewTask).where(
                ReviewTask.subject_id == appeal.id, ReviewTask.kind == "appeal"
            )
        )
    ).all():
        task.status, task.outcome, task.done_at = "done", outcome, clock.now()
    if appeal.kind == "integrity" and outcome == "overturned":
        session.add(
            IntegrityDecision(
                id=new_id("idc"),
                tenant_id=attempt.tenant_id,
                attempt_id=attempt.id,
                decision="cleared",
                reviewer_id=reviewer,
                reason=reason,
                appeal_id=appeal.id,
                final=True,
            )
        )
    elif appeal.kind == "integrity":
        existing = (
            await session.scalars(
                select(IntegrityDecision)
                .where(IntegrityDecision.attempt_id == attempt.id)
                .order_by(IntegrityDecision.created_at.desc())
            )
        ).first()
        if existing is not None:
            existing.final = True
    emit(
        session,
        type="tavan.grading.requested",
        subject=attempt.id,
        tenant_id=attempt.tenant_id,
        data={"attempt_id": attempt.id, "reason": f"appeal:{outcome}"},
        private=True,
    )
    audit(
        session,
        tenant_id=attempt.tenant_id if scope == "org" else None,
        actor=reviewer,
        action="appeal.decided",
        target=appeal.id,
        details={"outcome": outcome, "reason": reason},
    )
    if attempt.user_id:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=attempt.user_id),
                template="tavan.appeal_decision",
                data={"outcome": outcome},
                channels=["email", "in_app"],
                idempotency_key=f"apl:{appeal.id}",
            )
        )
    return appeal


async def escalate_overdue(session: AsyncSession, platform: Platform) -> int:
    """Hourly: tasks past their deadline become ``escalated``; those within a day get a nudge."""
    now = clock.now()
    count = 0
    for task in (
        await session.scalars(
            select(ReviewTask)
            .where(ReviewTask.status.in_(["open", "claimed"]), ReviewTask.due_at <= now)
            .with_for_update(skip_locked=True)
        )
    ).all():
        task.status = "escalated"
        count += 1
    return count


async def approaching(session: AsyncSession) -> list[tuple[str, int]]:
    """Tenants with review tasks due within 24 hours: ``(tenant_id, count)``."""
    soon = clock.now() + timedelta(hours=24)
    rows = (
        await session.execute(
            select(ReviewTask.tenant_id, func.count())
            .where(ReviewTask.status.in_(["open", "claimed"]), ReviewTask.due_at <= soon)
            .group_by(ReviewTask.tenant_id)
        )
    ).all()
    return [(t, int(c)) for t, c in rows]


_ = get
