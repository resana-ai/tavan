"""The scheduled jobs of tavan-api (spec §4 table). Each is an async function over a session maker and
the Platform; ``python -m tavan_api.jobs.<name>`` runs one as a Kubernetes CronJob, and
``python -m tavan_api.jobs.scheduler`` runs them all on their intervals for the local stack."""

import asyncio
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import delete, func, select, text

from tavan_api import clock
from tavan_api.badges import service as badges
from tavan_api.db import SessionMaker, system_session
from tavan_api.events.outbox import audit
from tavan_api.models.attempts import Attempt, AttemptSignal, Response, Run
from tavan_api.models.badges import Badge
from tavan_api.models.content import Item
from tavan_api.models.hiring import Assessment, Invitation, OrgSettings
from tavan_api.models.review import Appeal, CandidateStatement
from tavan_api.platform import Platform
from tavan_api.services import attempts as attempts_service
from tavan_api.services import invitations as invitations_service
from tavan_api.services import review as review_service
from tavan_api.services.common import LIBRARY, bind_tenant

log = structlog.get_logger()
type Job = Callable[[SessionMaker, Platform], Awaitable[dict[str, int]]]


@dataclass(frozen=True)
class Spec:
    name: str
    every_s: int
    run: Job
    doc: str


async def auto_submit(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Every minute: an in-progress attempt whose (credited) deadline passed 60 seconds ago is
    submitted with its last saved answers (``completion = auto_submitted``)."""
    from tavan_api.domain import timer

    submitted = 0
    async with system_session(sessionmaker) as session:
        due = (
            await session.scalars(
                select(Attempt.id)
                .where(
                    Attempt.status == "in_progress",
                    Attempt.deadline_at.is_not(None),
                    Attempt.deadline_at
                    <= clock.now() - timedelta(seconds=timer.AUTO_SUBMIT_AFTER_S),
                )
                .limit(500)
            )
        ).all()
    for attempt_id in due:
        async with system_session(sessionmaker) as session:
            attempt = await session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is not None and attempt.status == "in_progress":
                await attempts_service.submit(session, platform, attempt, auto=True)
                submitted += 1
    return {"submitted": submitted}


async def abandon_practice(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Daily: a practice attempt paused for more than 7 days is abandoned."""
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(Attempt).where(
                    Attempt.mode == "practice",
                    Attempt.status == "paused",
                    Attempt.paused_at <= clock.now() - timedelta(days=7),
                )
            )
        ).all()
        for attempt in rows:
            attempt.status = "abandoned"
        return {"abandoned": len(rows)}


async def expire_invitations(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Hourly: an invitation not started by its deadline expires (``tavan.invitation.status_changed``)."""
    async with system_session(sessionmaker) as session:
        return {"expired": await invitations_service.expire_due(session)}


async def send_reminders(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Every 15 minutes: reminders, never in quiet hours (22:00-08:00 Tehran), at most two."""
    async with system_session(sessionmaker) as session:
        return {"sent": await invitations_service.send_reminders(session, platform)}


async def purge_previews(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Hourly: recruiters' preview attempts older than 24 hours are deleted."""
    async with system_session(sessionmaker) as session:
        ids = (
            await session.scalars(
                select(Attempt.id).where(
                    Attempt.mode == "preview",
                    Attempt.started_at <= clock.now() - timedelta(hours=24),
                )
            )
        ).all()
        for attempt_id in ids:
            for model in (Response, AttemptSignal, Run):
                await session.execute(delete(model).where(model.attempt_id == attempt_id))
            await session.execute(delete(Attempt).where(Attempt.id == attempt_id))
        return {"deleted": len(ids)}


async def warm_cache(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Every 15 minutes: 30 minutes before a group assessment's announced start, load its paper
    structure so thousands of simultaneous starts hit a warm database (the pool's items are read once)."""
    warmed = 0
    async with system_session(sessionmaker) as session:
        soon = clock.now() + timedelta(minutes=30)
        for assessment in (
            await session.scalars(select(Assessment).where(Assessment.status == "active"))
        ).all():
            start = assessment.settings.get("group_start_at")
            if not start:
                continue
            from datetime import datetime

            if clock.now() <= datetime.fromisoformat(start) <= soon:
                await bind_tenant(session, assessment.tenant_id)
                from tavan_api.services import plan as planner

                await planner.from_assessment(session, assessment, seed=0)
                warmed += 1
    return {"warmed": warmed}


async def meter_usage(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Hourly: employer attempts started and sandbox minutes used in the last hour, to Core billing."""
    hour = clock.now().replace(minute=0, second=0, microsecond=0)
    start = hour - timedelta(hours=1)
    sent = 0
    async with system_session(sessionmaker) as session:
        per_org = (
            await session.execute(
                select(Attempt.tenant_id, func.count())
                .where(
                    Attempt.mode == "employer",
                    Attempt.started_at >= start,
                    Attempt.started_at < hour,
                )
                .group_by(Attempt.tenant_id)
            )
        ).all()
        minutes = (
            await session.execute(
                select(Run.tenant_id, func.coalesce(func.sum(Run.cpu_ms), 0))
                .where(
                    Run.created_at >= start,
                    Run.created_at < hour,
                    ~Run.tenant_id.like("personal:%"),
                )
                .group_by(Run.tenant_id)
            )
        ).all()
    for tenant, count in per_org:
        await platform.report_usage(
            org_id=tenant,
            metric="attempt",
            quantity=int(count),
            idempotency_key=f"meter:attempt:{tenant}:{start:%Y%m%d%H}",
        )
        sent += 1
    for tenant, cpu_ms in minutes:
        quantity = max(1, math.ceil(int(cpu_ms) / 60_000))
        await platform.report_usage(
            org_id=tenant,
            metric="sandbox_minute",
            quantity=quantity,
            idempotency_key=f"meter:sandbox:{tenant}:{start:%Y%m%d%H}",
        )
        sent += 1
    return {"reported": sent}


async def retention(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Nightly: answers, evidence and run output are deleted on schedule (spec §5 retention table)."""
    now = clock.now()
    counts = {"employer": 0, "badge_exam": 0, "practice": 0, "runs": 0, "contacts": 0, "appeals": 0}
    async with system_session(sessionmaker) as session:
        for settings in (await session.scalars(select(OrgSettings))).all():
            cutoff = now - timedelta(days=round(settings.retention_months * 30.4375))
            for attempt in (
                await session.scalars(
                    select(Attempt).where(
                        Attempt.tenant_id == settings.id,
                        Attempt.mode == "employer",
                        Attempt.submitted_at < cutoff,
                    )
                )
            ).all():
                await invitations_service.erase_attempt_data(session, attempt.id)
                counts["employer"] += 1
            for invitation in (
                await session.scalars(
                    select(Invitation).where(
                        Invitation.tenant_id == settings.id,
                        Invitation.contact_enc.is_not(None),
                        Invitation.deadline_at < cutoff,
                    )
                )
            ).all():
                invitation.contact_enc = invitation.name_enc = None
                counts["contacts"] += 1
        for attempt in (
            await session.scalars(
                select(Attempt).where(
                    Attempt.mode == "badge_exam", Attempt.submitted_at.is_not(None)
                )
            )
        ).all():
            badge = (
                await session.scalars(select(Badge).where(Badge.attempt_id == attempt.id))
            ).first()
            anchor = badge.expires_at if badge else attempt.submitted_at
            if (
                anchor
                and now > anchor + timedelta(days=183)
                and attempt.summary.get("erased") is not True
            ):
                await invitations_service.erase_attempt_data(session, attempt.id)
                counts["badge_exam"] += 1
        practice_cutoff = now - timedelta(days=365)
        for attempt_id in (
            await session.scalars(
                select(Attempt.id).where(
                    Attempt.mode == "practice", Attempt.last_activity_at < practice_cutoff
                )
            )
        ).all():
            await session.execute(delete(Response).where(Response.attempt_id == attempt_id))
            await session.execute(delete(Attempt).where(Attempt.id == attempt_id))
            counts["practice"] += 1
        for run in (
            await session.scalars(
                select(Run).where(
                    Run.output.is_not(None), Run.finished_at < now - timedelta(days=30)
                )
            )
        ).all():
            run.output = None  # the output is kept only until scoring is done
            counts["runs"] += 1
        await session.execute(delete(Run).where(Run.created_at < now - timedelta(days=365)))
        for appeal in (
            await session.scalars(
                select(Appeal).where(Appeal.created_at < now - timedelta(days=730))
            )
        ).all():
            appeal.statement_enc = ""
            counts["appeals"] += 1
        await session.execute(
            delete(CandidateStatement).where(
                CandidateStatement.created_at < now - timedelta(days=730)
            )
        )
    return counts


async def badge_expiry(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Daily: badges past ``expires_at`` become ``expired``; 60 and 30 days before, the holder is reminded."""
    async with system_session(sessionmaker) as session:
        expired = await badges.expire_due(session)
        reminded = await badges.remind_renewals(session, platform)
        return {"expired": expired, "reminded": reminded}


async def publish_status_lists(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Every 5 minutes: re-sign the Bitstring Status Lists (right after a revocation too)."""
    async with system_session(sessionmaker) as session:
        return {"published": await badges.republish_lists(session)}


async def review_deadlines(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Hourly: review tasks near or past their deadline notify reviewers and admins; late ones escalate."""
    from tavan_api.platform.models import Notification, Recipient

    async with system_session(sessionmaker) as session:
        escalated = await review_service.escalate_overdue(session, platform)
        due = await review_service.approaching(session)
        notified = 0
        for tenant_id, count in due:
            if tenant_id.startswith("personal:") or tenant_id == LIBRARY:
                continue
            for member in await platform.org_members(tenant_id):
                if member.role in {"owner", "admin"}:
                    await platform.notify(
                        Notification(
                            recipient=Recipient(user_id=member.user_id),
                            template="tavan.review_due",
                            data={"count": count},
                            channels=["in_app", "email"],
                            org_id=tenant_id,
                            idempotency_key=f"due:{tenant_id}:{clock.now():%Y%m%d%H}",
                        )
                    )
                    notified += 1
        return {"escalated": escalated, "notified": notified}


async def leak_watch(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    """Daily: library questions past their exposure cap are flagged for rotation, and the content team
    is alerted. (Searching public sources for question text needs an approved provider: ADR 0007.)"""
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(Item).where(
                    Item.tenant_id == LIBRARY,
                    Item.status == "active",
                    Item.exposure_count >= Item.exposure_cap,
                )
            )
        ).all()
        for item in rows:
            await review_service.ensure_task(
                session,
                tenant_id=LIBRARY,
                kind="item_review",
                subject_id=f"{item.id}:{item.version}",
                attempt_id=None,
                due_at=clock.now() + timedelta(days=7),
                scope="ops",
                meta={"reason": "exposure_cap", "item_id": item.id},
            )
        if rows:
            audit(
                session,
                tenant_id=None,
                actor="tavan",
                action="library.exposure_flagged",
                target="library",
                details={"items": len(rows)},
            )
        return {"flagged": len(rows)}


JOBS: list[Spec] = [
    Spec("auto_submit", 60, auto_submit, auto_submit.__doc__ or ""),
    Spec("abandon_practice", 86_400, abandon_practice, abandon_practice.__doc__ or ""),
    Spec("expire_invitations", 3_600, expire_invitations, expire_invitations.__doc__ or ""),
    Spec("send_reminders", 900, send_reminders, send_reminders.__doc__ or ""),
    Spec("purge_previews", 3_600, purge_previews, purge_previews.__doc__ or ""),
    Spec("warm_cache", 900, warm_cache, warm_cache.__doc__ or ""),
    Spec("meter_usage", 3_600, meter_usage, meter_usage.__doc__ or ""),
    Spec("retention", 86_400, retention, retention.__doc__ or ""),
    Spec("badge_expiry", 86_400, badge_expiry, badge_expiry.__doc__ or ""),
    Spec("publish_status_lists", 300, publish_status_lists, publish_status_lists.__doc__ or ""),
    Spec("review_deadlines", 3_600, review_deadlines, review_deadlines.__doc__ or ""),
    Spec("leak_watch", 86_400, leak_watch, leak_watch.__doc__ or ""),
]
BY_NAME = {spec.name: spec for spec in JOBS}


async def run_named(name: str) -> dict[str, int]:
    from tavan_api.db import create_sessionmaker
    from tavan_api.main import build_platform
    from tavan_api.settings import get_settings

    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    try:
        result = await BY_NAME[name].run(sessionmaker, platform)
        log.info("job_done", job=name, **result)
        return result
    finally:
        await platform.aclose()
        await engine.dispose()


def entrypoint(name: str) -> None:  # pragma: no cover - thin wrapper for the CronJob command
    from tavan_common.logs import configure_logging

    configure_logging("INFO")
    asyncio.run(run_named(name))


_ = (text, Any)
