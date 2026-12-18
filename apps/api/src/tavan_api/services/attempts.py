"""The life of an attempt: start (practice, badge exam, invitation, public link, preview), the
bundle the player caches, versioned saves, marks, section closing, heartbeat with disconnect credit,
signals, pause/resume, continue-on-another-device, item reports, submit and the result.

Everything that must hold even when the connection does not is decided here, on the server:
the clock, the deadline, the version of every answer, which device is current.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.domain import quotas, resume, retake, timer
from tavan_api.errors import CommittedProblem, Problem
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.models.attempts import (
    Accommodation,
    Attempt,
    AttemptSignal,
    DeviceSession,
    ExamCredit,
    Response,
    UserSettings,
)
from tavan_api.models.content import CodingTask, Item, ItemReport, Test, TestVersion
from tavan_api.models.hiring import Assessment, Invitation
from tavan_api.platform import Platform
from tavan_api.problems import not_found
from tavan_api.schemas.common import (
    AnswerIn,
    AnswerSaved,
    AttemptView,
    Heartbeat,
    SavedAnswer,
    Section,
    SectionBundle,
    SectionItem,
)
from tavan_api.security import Principal
from tavan_api.services import coding
from tavan_api.services import plan as planner
from tavan_api.services.common import LIBRARY, get, open_secret, system_scope
from tavan_api.services.tokens import issue_attempt_token
from tavan_common import scoring, selection
from tavan_common.answers import mark
from tavan_common.crypto import token_hash

ACTIVE = {"in_progress", "paused"}
SIGNAL_KINDS = {"paste", "tab_hidden", "fullscreen_exit", "blur"}
RUN_LIMIT = 60


def device_of(raw: str | None) -> str:
    """The player sends a random per-browser id; only its hash is stored."""
    return hashlib.sha256((raw or "unknown").encode()).hexdigest()


# --- reading an attempt ----------------------------------------------------------------------------


def view(
    attempt: Attempt,
    *,
    built_title: str,
    tools: dict[str, bool],
    signals: list[str],
    ai_policy: str,
    answered: int,
    marked: list[str],
    now: datetime | None = None,
) -> AttemptView:
    now = now or clock.now()
    sections = [
        Section(
            index=s["index"],
            id=s["id"],
            title=s["title"],
            item_count=s["item_count"],
            minutes=s.get("minutes"),
            timed=bool(s.get("minutes")),
            calculator=bool(s.get("calculator")),
            coding=bool(s.get("coding")),
            closed=bool(s.get("closed_at")),
            closes_at=s.get("closes_at"),
        )
        for s in attempt.sections
    ]
    clk = timer.Clock(attempt.deadline_at, attempt.disconnect_credit_s)
    return AttemptView(
        id=attempt.id,
        mode=attempt.mode,
        status=attempt.status,
        title=built_title,
        locale=attempt.locale,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        deadline_at=attempt.deadline_at,
        server_time=now,
        time_remaining_s=clk.remaining_s(now)
        if attempt.status == "in_progress"
        else (0 if attempt.status != "paused" else None),
        disconnect_credit_s=attempt.disconnect_credit_s,
        extra_time_pct=attempt.extra_time_pct,
        sections=sections,
        tools=tools,
        ai_policy=ai_policy,
        signals=signals,
        answered=answered,
        total_items=len(attempt.plan),
        marked=marked,
        feedback_mode=attempt.feedback_mode,
        simulate=attempt.simulate,
        low_bandwidth=attempt.low_bandwidth,
        version=attempt.version,
        run_limit=RUN_LIMIT,
        runs_used=attempt.run_count,
    )


async def context_of(session: AsyncSession, attempt: Attempt) -> dict[str, Any]:
    """Title, tools, signals and AI policy of the paper (from the pinned test or assessment)."""
    if attempt.assessment_id:
        assessment = await session.get(Assessment, attempt.assessment_id)
        if assessment is not None:
            tools = {"calculator": any(s.get("calculator") for s in attempt.sections)}
            signals = attempt.summary.get("signals") or ["paste", "tab_hidden"]
            return {
                "title": assessment.title,
                "tools": tools,
                "signals": signals,
                "ai_policy": str(assessment.settings.get("ai_policy", "not_allowed")),
            }
    test = await session.get(Test, attempt.test_id) if attempt.test_id else None
    signals = attempt.summary.get("signals") or []
    title = (test.title_fa if attempt.locale == "fa" else test.title_en) if test else ""
    return {
        "title": title,
        "tools": {"calculator": any(s.get("calculator") for s in attempt.sections)},
        "signals": signals,
        "ai_policy": attempt.summary.get("ai_policy", "not_allowed"),
    }


async def counts(session: AsyncSession, attempt_id: str) -> tuple[int, list[str]]:
    rows = (
        await session.execute(
            select(Response.item_id, Response.marked, Response.answer, Response.code).where(
                Response.attempt_id == attempt_id
            )
        )
    ).all()
    answered = sum(1 for _, _, a, c in rows if a or (c and c.strip()))
    return answered, [r[0] for r in rows if r[1]]


async def full_view(session: AsyncSession, attempt: Attempt) -> AttemptView:
    ctx = await context_of(session, attempt)
    answered, marked = await counts(session, attempt.id)
    return view(
        attempt,
        built_title=ctx["title"],
        tools=ctx["tools"],
        signals=ctx["signals"],
        ai_policy=ctx["ai_policy"],
        answered=answered,
        marked=marked,
    )


# --- liveness and the clock ------------------------------------------------------------------------


async def touch(
    session: AsyncSession, platform: Platform, attempt: Attempt, *, heartbeat: bool = False
) -> list[int]:
    """Every request from the player proves the connection is up: credit an outage, move the
    deadline accordingly and remember the moment. Returns the warnings that are due now."""
    now = clock.now()
    if attempt.status != "in_progress":
        return []
    if attempt.deadline_at is not None:
        credit = timer.heartbeat_credit(attempt.last_heartbeat_at, now, attempt.disconnect_credit_s)
        if credit:
            attempt.deadline_at = timer.extend(attempt.deadline_at, credit)
            attempt.disconnect_credit_s += credit
    if attempt.sandbox_down_since is not None:
        # the sandbox was down: the coding time that passed is given back in full
        lost = int((now - attempt.sandbox_down_since).total_seconds())
        if attempt.deadline_at is not None and lost > 0:
            attempt.deadline_at = timer.extend(attempt.deadline_at, lost)
        attempt.sandbox_pause_s += max(lost, 0)
        attempt.sandbox_down_since = None
    attempt.last_heartbeat_at = now
    attempt.last_activity_at = now
    sent = set(attempt.summary.get("warnings_sent", []))
    due = timer.warnings_due(timer.Clock(attempt.deadline_at).remaining_s(now), sent)
    if due and heartbeat:
        attempt.summary = {**attempt.summary, "warnings_sent": sorted(sent | set(due))}
    return due


async def ensure_open(
    session: AsyncSession, platform: Platform, attempt: Attempt, *, device: str | None = None
) -> None:
    """The gate every write passes: the attempt is in progress, on the current device and within
    its (credited) deadline; past the deadline the saved answers are submitted and the call is a 409."""
    if device is not None and attempt.device_hash and attempt.device_hash != device:
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    if attempt.status not in {"in_progress"}:
        raise Problem(
            409,
            "attempt-not-active",
            "This attempt is no longer active",
            attempt_id=attempt.id,
            attempt_status=attempt.status,
        )
    await touch(session, platform, attempt)
    if attempt.deadline_at is not None and clock.now() >= attempt.deadline_at:
        await submit(session, platform, attempt, auto=True)
        raise CommittedProblem(
            409,
            "attempt-deadline-passed",
            "Time is over",
            "زمان آزمون تمام شد و پاسخ‌های ذخیره‌شده را فرستادیم.",
            attempt_id=attempt.id,
        )


# --- starting ----------------------------------------------------------------------------------------


def _new_attempt(
    *,
    tenant_id: str,
    mode: str,
    user_id: str | None,
    candidate_ref: str,
    built: planner.Built,
    seed: int,
    device: str,
    locale: str,
    minutes: int | None,
    extra_pct: int = 0,
    **extra: Any,
) -> Attempt:
    now = clock.now()
    base = timer.duration_s(minutes, extra_pct) if minutes else 0
    return Attempt(
        id=new_id("att"),
        tenant_id=tenant_id,
        mode=mode,
        user_id=user_id,
        candidate_ref=candidate_ref,
        plan=built.plan,
        sections=built.sections,
        seed=seed,
        status="in_progress",
        started_at=now,
        deadline_at=now + timedelta(seconds=base) if base else None,
        base_duration_s=base,
        extra_time_pct=extra_pct,
        last_activity_at=now,
        last_heartbeat_at=now,
        locale=locale,
        device_hash=device,
        summary={"signals": built.signals, "ai_policy": built.ai_policy, "warnings_sent": []},
        **extra,
    )


async def _register_device(session: AsyncSession, attempt: Attempt) -> None:
    session.add(
        DeviceSession(
            id=new_id("dev"),
            tenant_id=attempt.tenant_id,
            attempt_id=attempt.id,
            device_hash=attempt.device_hash or "",
            started_at=attempt.started_at,
        )
    )


async def _bump_exposure(session: AsyncSession, plan: list[dict[str, Any]]) -> None:
    # always in the same order: two people who start at once share questions, and rows locked in
    # different orders end in a deadlock
    keys = sorted({(p["item_id"], int(p["item_version"])) for p in plan})
    async with system_scope(
        session
    ):  # library rows are written by the product, never by a tenant's session
        for item_id, version in keys:
            await session.execute(
                update(Item)
                .where(Item.id == item_id, Item.version == version, Item.tenant_id == LIBRARY)
                .values(exposure_count=Item.exposure_count + 1)
            )


async def start_practice(
    session: AsyncSession,
    principal: Principal,
    *,
    test_slug: str,
    device: str,
    simulate: bool,
    feedback_mode: str | None,
    locale: str,
    low_bandwidth: bool,
) -> Attempt:

    test = (
        await session.scalars(select(Test).where(Test.slug == test_slug, Test.status == "active"))
    ).first()
    if test is None:
        raise not_found("test")
    settings = await session.get(UserSettings, principal.sub)
    plus = bool(settings and settings.plus)
    start, end = quotas.month_window(clock.now())
    used = await _practice_used(session, principal.sub, start, end)
    if used >= quotas.allowance(plus):
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            used=used,
            allowance=quotas.allowance(plus),
        )
    version = await session.get(TestVersion, (test.id, test.current_version))
    assert version is not None  # noqa: S101
    seed = secrets.randbits(48)
    built = await planner.from_test(session, test, version, seed=seed, pool="practice", lang=locale)
    if not built.plan and version.blueprint["sections"] and coding.switched_off():
        coding.refuse_start()
    if not built.plan:
        raise Problem(409, "invalid-component", "No practice questions yet", test_id=test.id)
    attempt = _new_attempt(
        tenant_id=f"personal:{principal.sub}",
        mode="practice",
        user_id=principal.sub,
        candidate_ref=principal.sub,
        built=built,
        seed=seed,
        device=device,
        locale=locale,
        minutes=version.duration_min if simulate else None,
        test_id=test.id,
        test_version=version.version,
        simulate=simulate,
        low_bandwidth=low_bandwidth,
        feedback_mode=feedback_mode
        or (settings.practice_feedback_mode if settings else "per_item"),
    )
    if not simulate:
        attempt.deadline_at = None
    session.add(attempt)
    await session.flush()
    await _register_device(session, attempt)
    return attempt


async def _practice_used(
    session: AsyncSession, user_id: str, start: datetime, end: datetime
) -> int:
    answered = (
        select(func.count())
        .select_from(Response)
        .where(Response.attempt_id == Attempt.id)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Attempt.status, answered).where(
            Attempt.user_id == user_id,
            Attempt.mode == "practice",
            Attempt.started_at >= start,
            Attempt.started_at < end,
        )
    )
    return sum(quotas.counts(int(count or 0), status) for status, count in rows)


async def start_badge_exam(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    *,
    test_id: str,
    device: str,
    locale: str,
    low_bandwidth: bool,
    require_mobile: bool = True,
) -> Attempt:
    test = await session.get(Test, test_id)
    if test is None or test.status != "active":
        raise not_found("test")
    if test.has_coding and coding.switched_off():
        coding.refuse_start()
    if require_mobile:
        user = await platform.get_user(principal.sub)
        if not user.phone:
            raise Problem(
                403, "mobile-verification-required", "A verified mobile number is required"
            )
    now = clock.now()
    past = [
        retake.PastAttempt(
            a.started_at,
            a.status in {"scored"} and bool(a.summary.get("passed")),
            a.status == "voided",
        )
        for a in (
            await session.scalars(
                select(Attempt).where(
                    Attempt.user_id == principal.sub,
                    Attempt.mode == "badge_exam",
                    Attempt.test_id == test_id,
                )
            )
        ).all()
    ]
    free = any(
        a.status == "voided" for a in await _voided_unredeemed(session, principal.sub, test_id)
    )
    ok, reason, available = retake.check(past, now)
    if not ok and not free:
        raise Problem(
            409,
            "retake-cooldown",
            "You cannot retake this exam yet",
            available_from=available.isoformat() if available else None,
            reason=reason,
        )
    credit = (
        await session.scalars(
            select(ExamCredit)
            .where(
                ExamCredit.user_id == principal.sub,
                ExamCredit.test_id == test_id,
                ExamCredit.used_attempt_id.is_(None),
                ExamCredit.refunded_at.is_(None),
                ExamCredit.expires_at > now,
            )
            .order_by(ExamCredit.expires_at)
            .with_for_update()
        )
    ).first()
    if credit is None and free:
        credit = ExamCredit(
            id=new_id("crd"),
            tenant_id=f"personal:{principal.sub}",
            user_id=principal.sub,
            test_id=test_id,
            source="free_retake",
            amount_irr=0,
            expires_at=now + timedelta(days=retake.CREDIT_VALID_DAYS),
        )
        session.add(credit)
    if credit is None:
        raise Problem(
            402,
            "entitlement-required",
            "A purchase is required for this exam",
            test_id=test_id,
            price_irr=test.price_irr,
        )
    version = await session.get(TestVersion, (test.id, test.current_version))
    assert version is not None  # noqa: S101
    accommodation = await _approved_accommodation(session, principal.sub, None)
    seed = secrets.randbits(48)
    built = await planner.from_test(session, test, version, seed=seed, pool="library", lang=locale)
    attempt = _new_attempt(
        tenant_id=f"personal:{principal.sub}",
        mode="badge_exam",
        user_id=principal.sub,
        candidate_ref=principal.sub,
        built=built,
        seed=seed,
        device=device,
        locale=locale,
        minutes=version.duration_min,
        extra_pct=accommodation,
        test_id=test.id,
        test_version=version.version,
        low_bandwidth=low_bandwidth,
    )
    session.add(attempt)
    await session.flush()
    credit.used_attempt_id = attempt.id
    await _register_device(session, attempt)
    await _bump_exposure(session, attempt.plan)
    return attempt


async def _voided_unredeemed(session: AsyncSession, user_id: str, test_id: str) -> list[Attempt]:
    """A voided attempt (our error) gives one immediate free retake; it counts once it is used."""
    voided = list(
        (
            await session.scalars(
                select(Attempt).where(
                    Attempt.user_id == user_id,
                    Attempt.mode == "badge_exam",
                    Attempt.test_id == test_id,
                    Attempt.status == "voided",
                )
            )
        ).all()
    )
    redeemed = set(
        (
            await session.scalars(
                select(ExamCredit.source).where(
                    ExamCredit.user_id == user_id,
                    ExamCredit.test_id == test_id,
                    ExamCredit.source == "free_retake",
                )
            )
        ).all()
    )
    return voided[len(redeemed) :]


async def _approved_accommodation(
    session: AsyncSession, user_id: str, invitation_id: str | None
) -> int:
    rows = (
        await session.scalars(
            select(Accommodation).where(
                Accommodation.user_id == user_id,
                Accommodation.status == "approved",
                Accommodation.attempt_id.is_(None),
            )
        )
    ).all()
    pct = 0
    for row in rows:
        pct = max(
            pct, 50 if row.type == "extra_time_50" else 25 if row.type == "extra_time_25" else 0
        )
    return pct


async def start_employer(
    session: AsyncSession,
    platform: Platform,
    invitation: Invitation,
    *,
    principal: Principal | None,
    device: str,
    locale: str,
    low_bandwidth: bool,
    preview: bool = False,
) -> Attempt:
    """Start from a valid invitation (already resolved, tenant bound). Consent is required first."""
    await session.flush()
    # a double click or two open tabs: the second waits here, then finds the first one's attempt
    await session.refresh(invitation, with_for_update=True)
    now = clock.now()
    if invitation.status == "cancelled":
        raise Problem(410, "invitation-cancelled", "This invitation was cancelled")
    if invitation.status in {"expired", "withdrawn"} or (
        now >= invitation.deadline_at and invitation.status not in {"started", "completed"}
    ):
        raise Problem(410, "invitation-expired", "This invitation has expired")
    existing = (
        await session.scalars(
            select(Attempt).where(
                Attempt.invitation_id == invitation.id, Attempt.mode == "employer"
            )
        )
    ).first()
    if existing is not None:
        if (
            existing.status in ACTIVE
        ):  # the same person coming back: continue (and lock other devices)
            existing.device_hash = device
            return existing
        raise Problem(
            409,
            "duplicate-attempt",
            "An attempt already exists for this invitation",
            attempt_id=existing.id,
        )
    if invitation.consent_at is None:
        raise Problem(403, "consent-required", "Consent to share the result is required")
    assessment = await get(session, Assessment, invitation.assessment_id)
    if assessment.status != "active":
        raise Problem(409, "assessment-not-active", "The assessment is not active")
    if coding.switched_off() and await coding.has_code(session, assessment.components):
        coding.refuse_start()  # before anything is counted: no time, no quota, no used invitation
    ent = await platform.entitlements(invitation.tenant_id)
    used = await _employer_attempts_used(session, invitation.tenant_id)
    cap = ent.limit("employer_attempts")
    if cap >= 0 and used >= cap:
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            quota="employer_attempts",
            used=used,
            allowance=cap,
        )
    seed = secrets.randbits(48)
    built = await planner.from_assessment(session, assessment, seed=seed, lang=locale)
    accommodation = (
        await _approved_accommodation(session, invitation.user_id, invitation.id)
        if invitation.user_id
        else 0
    )
    attempt = _new_attempt(
        tenant_id=invitation.tenant_id,
        mode="employer",
        user_id=invitation.user_id,
        candidate_ref=invitation.user_id or invitation.id,
        built=built,
        seed=seed,
        device=device,
        locale=locale,
        minutes=built.duration_min,
        extra_pct=accommodation,
        invitation_id=invitation.id,
        assessment_id=assessment.id,
        assessment_version=assessment.version,
        external_ref=invitation.external_ref,
        low_bandwidth=low_bandwidth,
    )
    session.add(attempt)
    await session.flush()
    await _register_device(session, attempt)
    invitation.status = "started"
    invitation.started_at = now
    invitation.history = [*invitation.history, {"at": now.isoformat(), "event": "started"}]
    emit(
        session,
        type="tavan.invitation.status_changed",
        subject=invitation.id,
        tenant_id=invitation.tenant_id,
        data={
            "invitation_id": invitation.id,
            "assessment_id": invitation.assessment_id,
            "tenant_id": invitation.tenant_id,
            "external_ref": invitation.external_ref,
            "status": "started",
            "changed_at": now,
        },
    )
    return attempt


async def _employer_attempts_used(session: AsyncSession, tenant_id: str) -> int:
    start, end = quotas.month_window(clock.now())
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Attempt)
            .where(
                Attempt.tenant_id == tenant_id,
                Attempt.mode == "employer",
                Attempt.started_at >= start,
                Attempt.started_at < end,
            )
        )
        or 0
    )


async def start_preview(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    assessment: Assessment,
    *,
    device: str,
    locale: str,
) -> Attempt:
    seed = secrets.randbits(48)
    built = await planner.from_assessment(session, assessment, seed=seed, lang=locale)
    attempt = _new_attempt(
        tenant_id=assessment.tenant_id,
        mode="preview",
        user_id=principal.sub,
        candidate_ref=f"preview:{principal.sub}",
        built=built,
        seed=seed,
        device=device,
        locale=locale,
        minutes=built.duration_min,
        assessment_id=assessment.id,
        assessment_version=assessment.version,
    )
    session.add(attempt)
    await session.flush()
    await _register_device(session, attempt)
    return attempt


def token_for(attempt: Attempt) -> str:
    return issue_attempt_token(
        attempt_id=attempt.id,
        tenant_id=attempt.tenant_id,
        mode=attempt.mode,
        device=attempt.device_hash or "",
        valid_until=attempt.deadline_at,
    )


# --- the paper ---------------------------------------------------------------------------------------


def _fill(item: Item, values: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    body = selection.fill(item.body_md, values)
    options = [
        {
            "id": o["id"],
            "text_md": selection.fill(o.get("text_md", ""), values),
            **({"pin_last": True} if o.get("pin_last") else {}),
        }
        for o in item.options
    ]
    return body, options


async def section_bundle(session: AsyncSession, attempt: Attempt, index: int) -> SectionBundle:
    if index < 0 or index >= len(attempt.sections):
        raise not_found("section")
    sections = attempt.sections
    spec = sections[index]
    if (
        index > 0
        and not sections[index - 1].get("closed_at")
        and sections[index - 1].get("minutes")
    ):
        pass  # a timed previous section does not gate the next one until it is closed or expired
    entries = [p for p in attempt.plan if p["section"] == spec["id"]]
    items = await planner.items_of(session, entries)
    tasks = {
        (t.item_id, t.item_version): t
        for t in (
            await session.scalars(
                select(CodingTask).where(CodingTask.item_id.in_({e["item_id"] for e in entries}))
            )
        ).all()
    }
    saved_rows = {
        r.item_id: r
        for r in (
            await session.scalars(select(Response).where(Response.attempt_id == attempt.id))
        ).all()
    }
    out_items: list[SectionItem] = []
    for entry in entries:
        item = items[(entry["item_id"], int(entry["item_version"]))]
        values = selection.instantiate(item.params, int(entry["seed"]), item.id)
        body, options = _fill(item, values)
        if item.type in {"mcq_single", "mcq_multi"} and attempt.summary.get("shuffle", True):
            options = selection.shuffle_options(options, attempt.seed, item.id)
        coding = None
        task = tasks.get((item.id, item.version))
        if item.type in {"code", "sql"} and task is not None:
            coding = {
                "languages": task.languages,
                "starter_code": task.starter_code,
                "sample_tests": [
                    {
                        "id": t.get("id", str(i)),
                        "input": t.get("input", ""),
                        "expected": t.get("expected"),
                    }
                    for i, t in enumerate(task.sample_tests)
                ],
                "limits": {
                    "time_ms": task.limits.get("time_ms", 2000),
                    "memory_mb": task.limits.get("memory_mb", 256),
                },
                "sql_schema": task.sql_schema if item.type == "sql" else None,
            }
        out_items.append(
            SectionItem(
                id=item.id,
                version=item.version,
                n=entry["n"],
                type=item.type,
                body_md=body,
                options=[{"id": o["id"], "text_md": o["text_md"]} for o in options],
                attachments=item.attachments,
                alt_text=item.alt_text,
                points=item.points,
                title=item.title,
                coding=coding,
                calculator=bool(spec.get("calculator")),
            )
        )
    saved = {
        item.id: SavedAnswer(
            answer=saved_rows[item.id].answer if item.id in saved_rows else None,
            code=saved_rows[item.id].code if item.id in saved_rows else None,
            language=saved_rows[item.id].language if item.id in saved_rows else None,
            codes=saved_rows[item.id].codes if item.id in saved_rows else {},
            version=saved_rows[item.id].version if item.id in saved_rows else 0,
            marked=saved_rows[item.id].marked if item.id in saved_rows else False,
        )
        for item in out_items
    }
    section = Section(
        index=index,
        id=spec["id"],
        title=spec["title"],
        item_count=spec["item_count"],
        minutes=spec.get("minutes"),
        timed=bool(spec.get("minutes")),
        calculator=bool(spec.get("calculator")),
        coding=bool(spec.get("coding")),
        closed=bool(spec.get("closed_at")),
        closes_at=spec.get("closes_at"),
    )
    bundle = SectionBundle(section=section, items=out_items, saved=saved, version=attempt.version)
    bundle.bundle_bytes = len(bundle.model_dump_json().encode())
    return bundle


async def start_section(session: AsyncSession, attempt: Attempt, index: int) -> None:
    """The first time a timed section is opened, its own clock starts."""
    spec = attempt.sections[index]
    if spec.get("closed_at"):
        raise Problem(409, "section-closed", "This section is closed", section=spec["id"])
    if spec.get("minutes") and not spec.get("started_at"):
        now = clock.now()
        sections = [dict(s) for s in attempt.sections]
        sections[index]["started_at"] = now.isoformat()
        sections[index]["closes_at"] = (now + timedelta(minutes=int(spec["minutes"]))).isoformat()
        attempt.sections = sections


def _section_of(attempt: Attempt, item_id: str) -> dict[str, Any]:
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    return next(s for s in attempt.sections if s["id"] == entry["section"])


def _closed(section: dict[str, Any], now: datetime) -> bool:
    if section.get("closed_at"):
        return True
    closes = section.get("closes_at")
    return bool(
        closes and now >= datetime.fromisoformat(closes)
        if isinstance(closes, str)
        else closes and now >= closes
    )


# --- answers -----------------------------------------------------------------------------------------


async def save_answer(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    item_id: str,
    body: AnswerIn,
    *,
    if_match: str | None,
    device: str | None,
) -> tuple[AnswerSaved, bool]:
    await ensure_open(session, platform, attempt, device=device)
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    section = _section_of(attempt, item_id)
    now = clock.now()
    if _closed(section, now):
        raise Problem(409, "section-closed", "This section is closed", section=section["id"])
    row = await session.get(Response, (attempt.id, item_id), with_for_update=True)
    expected = int(if_match.strip('"').removeprefix("W/").strip('"') or 0) if if_match else None
    current = row.version if row else 0
    if expected is not None and expected != current:
        raise Problem(
            412,
            "response-version-conflict",
            "The answer changed elsewhere",
            current_version=current,
        )
    codes: dict[str, str] = dict(row.codes or {}) if row else {}
    if body.codes:
        codes.update(body.codes)
    if body.language and body.code is not None:
        codes[body.language] = body.code
    if row is None:
        row = Response(
            attempt_id=attempt.id,
            item_id=item_id,
            tenant_id=attempt.tenant_id,
            item_version=int(entry["item_version"]),
            version=1,
            saved_at=now,
        )
        session.add(row)
    else:
        row.version = current + 1
    row.answer = body.answer
    row.code = body.code if body.code is not None else row.code
    row.language = body.language or row.language
    row.codes = codes
    row.saved_at = now
    row.client_saved_at = body.client_saved_at
    row.queued_offline = body.queued_offline
    row.history = [
        *(row.history or [])[-19:],
        {
            "at": now.isoformat(),
            "v": row.version,
            "len": len(body.code or ""),
            "offline": body.queued_offline,
        },
    ]
    attempt.version += 1
    await session.flush()
    remaining = timer.Clock(attempt.deadline_at).remaining_s(now)
    return AnswerSaved(
        item_id=item_id, version=row.version, saved_at=now, time_remaining_s=remaining
    ), current == 0


async def set_mark(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    item_id: str,
    marked: bool,
    *,
    device: str | None,
) -> None:
    await ensure_open(session, platform, attempt, device=device)
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    row = await session.get(Response, (attempt.id, item_id), with_for_update=True)
    if row is None:
        row = Response(
            attempt_id=attempt.id,
            item_id=item_id,
            tenant_id=attempt.tenant_id,
            item_version=int(entry["item_version"]),
            version=0,
            saved_at=clock.now(),
        )
        session.add(row)
    row.marked = marked


async def close_section(
    session: AsyncSession, platform: Platform, attempt: Attempt, index: int, *, device: str | None
) -> None:
    await ensure_open(session, platform, attempt, device=device)
    if index < 0 or index >= len(attempt.sections):
        raise not_found("section")
    sections = [dict(s) for s in attempt.sections]
    if not sections[index].get("closed_at"):
        sections[index]["closed_at"] = clock.now().isoformat()
    attempt.sections = sections


async def heartbeat(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    *,
    device: str | None,
    sandbox_ok: bool,
) -> Heartbeat:
    if device is not None and attempt.device_hash and attempt.device_hash != device:
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    warnings = await touch(session, platform, attempt, heartbeat=True)
    now = clock.now()
    if (
        attempt.status == "in_progress"
        and attempt.deadline_at is not None
        and now >= attempt.deadline_at
    ):
        await submit(session, platform, attempt, auto=True)
    return Heartbeat(
        time_remaining_s=timer.Clock(attempt.deadline_at).remaining_s(now)
        if attempt.status == "in_progress"
        else 0,
        disconnect_credit_s=attempt.disconnect_credit_s,
        server_time=now,
        status=attempt.status,
        warnings=warnings,
        sandbox_available=sandbox_ok,
        code_runs_off=coding.switched_off(),
    )


async def record_signals(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    events: list[dict[str, Any]],
    *,
    device: str | None,
) -> int:
    """Batched paste sizes, tab leaves and full-screen exits. No keystrokes, no clipboard content."""
    if attempt.mode in {"preview"} or attempt.status != "in_progress":
        return 0
    if device is not None and attempt.device_hash and attempt.device_hash != device:
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    stored = 0
    for event in events[:100]:
        if event.get("kind") not in SIGNAL_KINDS:
            continue
        at = event.get("at") or clock.now()
        session.add(
            AttemptSignal(
                id=new_id("sig"),
                tenant_id=attempt.tenant_id,
                attempt_id=attempt.id,
                kind=str(event["kind"]),
                item_id=event.get("item_id"),
                value=max(0, min(int(event.get("value", 0)), 10_000_000)),
                at=at if isinstance(at, datetime) else clock.now(),
            )
        )
        stored += 1
    return stored


# --- pause, resume, devices -----------------------------------------------------------------------


async def pause(session: AsyncSession, attempt: Attempt) -> None:
    if attempt.mode != "practice":
        raise Problem(409, "practice-only", "Only available in practice mode")
    if attempt.status != "in_progress":
        raise Problem(409, "attempt-not-active", "This attempt is no longer active")
    attempt.status, attempt.paused_at = "paused", clock.now()


async def resume_practice(session: AsyncSession, attempt: Attempt) -> None:
    if attempt.mode != "practice":
        raise Problem(409, "practice-only", "Only available in practice mode")
    if attempt.status != "paused":
        raise Problem(409, "attempt-not-active", "This attempt is not paused")
    now = clock.now()
    if attempt.deadline_at is not None and attempt.paused_at is not None:
        attempt.deadline_at += now - attempt.paused_at  # the clock stood still
    attempt.status, attempt.paused_at, attempt.last_heartbeat_at = "in_progress", None, now


async def new_resume_code(session: AsyncSession, attempt: Attempt) -> tuple[str, datetime]:
    if attempt.status not in ACTIVE:
        raise Problem(409, "attempt-not-active", "This attempt is no longer active")
    code = resume.new_code()
    expires = clock.now() + resume.CODE_TTL
    row = (
        await session.scalars(
            select(DeviceSession).where(
                DeviceSession.attempt_id == attempt.id, DeviceSession.locked_at.is_(None)
            )
        )
    ).first()
    if row is None:
        row = DeviceSession(
            id=new_id("dev"),
            tenant_id=attempt.tenant_id,
            attempt_id=attempt.id,
            device_hash=attempt.device_hash or "",
            started_at=clock.now(),
        )
        session.add(row)
    row.resume_code_hash = token_hash(f"{attempt.id}:{code}")
    row.resume_code_expires_at = expires
    return code, expires


async def resume_with_code(
    session: AsyncSession, platform: Platform, attempt_id: str, code: str, new_device: str
) -> Attempt:
    """The new device takes over; the old one is locked, its queued answers already synced (the
    player flushes before asking for the code) and every later write from it is a 409."""
    attempt = await session.get(Attempt, attempt_id, with_for_update=True)
    now = clock.now()
    row = None
    if attempt is not None:
        row = (
            await session.scalars(
                select(DeviceSession).where(
                    DeviceSession.attempt_id == attempt.id,
                    DeviceSession.resume_code_hash == token_hash(f"{attempt.id}:{code}"),
                )
            )
        ).first()
    if (
        attempt is None
        or row is None
        or resume.expired(row.resume_code_expires_at, now)
        or attempt.status not in ACTIVE
    ):
        raise Problem(401, "resume-code-invalid", "The continuation code is invalid or expired")
    for device in (
        await session.scalars(
            select(DeviceSession).where(
                DeviceSession.attempt_id == attempt.id, DeviceSession.locked_at.is_(None)
            )
        )
    ).all():
        device.locked_at, device.resume_code_hash = now, None
    session.add(
        DeviceSession(
            id=new_id("dev"),
            tenant_id=attempt.tenant_id,
            attempt_id=attempt.id,
            device_hash=new_device,
            started_at=now,
        )
    )
    attempt.device_hash = new_device
    attempt.last_heartbeat_at = now
    attempt.version += 1
    return attempt


# --- reports, submit, result -----------------------------------------------------------------------


async def report_item(
    session: AsyncSession, attempt: Attempt, item_id: str, reason: str, note: str | None
) -> ItemReport:
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    row = ItemReport(
        id=new_id("rpt"),
        tenant_id=attempt.tenant_id,
        attempt_id=attempt.id,
        item_id=item_id,
        item_version=int(entry["item_version"]),
        reason=reason,
        note=(note or "")[:1000] or None,
        status="open",
    )
    session.add(row)
    return row


async def submit(
    session: AsyncSession, platform: Platform, attempt: Attempt, *, auto: bool = False
) -> Attempt:
    """End the attempt (idempotent): later calls return the same submitted attempt."""
    if attempt.status not in ACTIVE:
        return attempt
    now = clock.now()
    attempt.status = "submitted"
    attempt.submitted_at = now
    attempt.completion = "auto_submitted" if auto else "submitted"
    answered, _ = await counts(session, attempt.id)
    attempt.summary = {**attempt.summary, "answered": answered}
    if attempt.mode == "preview":
        return attempt  # a preview is never scored or announced
    if attempt.mode == "practice":
        await _finish_practice(session, attempt)
        return attempt
    if attempt.invitation_id:
        invitation = await session.get(Invitation, attempt.invitation_id)
        if invitation is not None:
            invitation.status, invitation.completed_at = "completed", now
            invitation.history = [
                *invitation.history,
                {"at": now.isoformat(), "event": "completed"},
            ]
    emit(
        session,
        type="tavan.attempt.completed",
        subject=attempt.id,
        tenant_id=attempt.tenant_id if attempt.mode == "employer" else None,
        data={
            "attempt_id": attempt.id,
            "mode": attempt.mode,
            "assessment_id": attempt.assessment_id,
            "invitation_id": attempt.invitation_id,
            "tenant_id": attempt.tenant_id if attempt.mode == "employer" else None,
            "external_ref": attempt.external_ref,
            "completion": attempt.completion,
            "completed_at": now,
        },
    )
    if attempt.mode == "employer":
        audit(
            session,
            tenant_id=attempt.tenant_id,
            actor="candidate",
            action="attempt.submitted",
            target=attempt.id,
            details={"completion": attempt.completion},
        )
    await session.flush()
    return attempt


async def _finish_practice(session: AsyncSession, attempt: Attempt) -> None:
    """Practice is scored on the spot with the same rules (no official score is recorded)."""
    result = await practice_result(session, attempt)
    attempt.status = "scored"
    attempt.summary = {**attempt.summary, "practice": result}


async def keyed_items(
    session: AsyncSession, attempt: Attempt
) -> list[tuple[dict[str, Any], Item, Any]]:
    items = await planner.items_of(session, attempt.plan)
    out = []
    for entry in attempt.plan:
        item = items.get((entry["item_id"], int(entry["item_version"])))
        if item is None:
            continue
        key = open_secret(item.tenant_id, item.answer_key_enc)
        out.append((entry, item, key))
    return out


def resolve_key(key: dict[str, Any] | None, values: dict[str, Any]) -> dict[str, Any]:
    """Parametric numeric keys: ``{"formula": "a*b/100"}`` becomes the number for this attempt."""
    key = dict(key or {})
    if "formula" in key:
        key["value"] = selection.evaluate(str(key["formula"]), values)
    return key


async def practice_result(session: AsyncSession, attempt: Attempt) -> dict[str, Any]:
    responses = {
        r.item_id: r
        for r in (
            await session.scalars(select(Response).where(Response.attempt_id == attempt.id))
        ).all()
    }
    scored: list[scoring.Scored] = []
    per_item: list[dict[str, Any]] = []
    for entry, item, key in await keyed_items(session, attempt):
        values = selection.instantiate(item.params, int(entry["seed"]), item.id)
        response = responses.get(item.id)
        correct = mark(item.type, resolve_key(key, values), response.answer if response else None)
        if correct is None:
            continue  # essays and code are not marked automatically in practice
        scored.append(scoring.Scored(item.id, correct, item.points, entry["section"]))
        per_item.append({"item_id": item.id, "correct": correct})
    result = scoring.score(scored)
    return {
        "official": False,
        "scaled": result.scaled,
        "calibrated": False,
        "sections": result.sections,
        "answered": sum(1 for r in responses.values() if r.answer or (r.code and r.code.strip())),
        "total": len(attempt.plan),
        "items": per_item,
    }


async def feedback_for(
    session: AsyncSession, platform: Platform, attempt: Attempt, item_id: str
) -> dict[str, Any]:
    """Practice only: the right answer and the human-written explanation of one question."""
    if attempt.mode != "practice":
        raise Problem(403, "practice-only", "Only available in practice mode")
    entry = next((p for p in attempt.plan if p["item_id"] == item_id), None)
    if entry is None:
        raise not_found("question")
    items = await planner.items_of(session, [entry])
    item = items[(entry["item_id"], int(entry["item_version"]))]
    key = open_secret(item.tenant_id, item.answer_key_enc) or {}
    values = selection.instantiate(item.params, int(entry["seed"]), item.id)
    response = await session.get(Response, (attempt.id, item_id))
    correct = mark(item.type, resolve_key(key, values), response.answer if response else None)
    return {
        "item_id": item_id,
        "correct": correct,
        "key": resolve_key(key, values) if item.type != "essay" else None,
        "explanation_md": selection.fill(item.explanation_md or "", values),
        "ai_feedback": None,
        "ai_label": None,
    }


async def request_accommodation(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    attempt: Attempt,
    kind: str,
    reason: str | None,
) -> Accommodation:
    from tavan_api.services.common import cipher

    row = Accommodation(
        id=new_id("acc"),
        tenant_id=attempt.tenant_id,
        attempt_id=None,
        user_id=principal.sub,
        invitation_id=attempt.invitation_id,
        type=kind,
        status="pending",
        reason_enc=cipher().encrypt(attempt.tenant_id, reason) if reason else None,
    )
    session.add(row)
    return row
