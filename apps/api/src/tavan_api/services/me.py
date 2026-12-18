"""The candidate's own account: history, practice progress, purchases, settings, export."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.domain import quotas, retake
from tavan_api.domain.display import toman
from tavan_api.errors import Problem
from tavan_api.ids import new_id
from tavan_api.models.attempts import Attempt, ExamCredit, UserSettings
from tavan_api.models.badges import Badge
from tavan_api.models.content import Test
from tavan_api.models.hiring import Assessment
from tavan_api.platform import Platform
from tavan_api.security import Principal
from tavan_api.services import coding, library_review
from tavan_api.services.common import LIBRARY, system_scope
from tavan_api.settings import get_settings
from tavan_common.graderdb import Score
from tavan_common.jalali import to_jalali


async def _rows(session: AsyncSession, found: list[Attempt]) -> list[dict[str, Any]]:
    out = []
    scores = {
        s.attempt_id: s
        for s in await session.scalars(
            select(Score).where(Score.attempt_id.in_([a.id for a in found]))
        )
    }
    tests = {
        t.id: t
        for t in await session.scalars(
            select(Test).where(Test.id.in_({a.test_id for a in found if a.test_id}))
        )
    }
    assessments = {
        a.id: a
        for a in await session.scalars(
            select(Assessment).where(
                Assessment.id.in_({a.assessment_id for a in found if a.assessment_id})
            )
        )
    }
    for attempt in found:
        score = scores.get(attempt.id)
        test = tests.get(attempt.test_id or "")
        title = test.title_fa if test else None
        if attempt.mode == "employer" and attempt.assessment_id:
            assessment = assessments.get(attempt.assessment_id)
            title = assessment.title if assessment else title
        practice = attempt.summary.get("practice") if attempt.mode == "practice" else None
        out.append(
            {
                "id": attempt.id,
                "mode": attempt.mode,
                "status": attempt.status,
                "test_id": attempt.test_id,
                "title": title,
                "started_at": attempt.started_at,
                "submitted_at": attempt.submitted_at,
                "scaled": (practice or {}).get("scaled")
                if practice
                else (
                    score.scaled
                    if score and score.status == "final" and not score.human_review_pending
                    else None
                ),
                "level": score.level if score and score.status == "final" else None,
                "provisional": bool(
                    score and (score.status == "provisional" or score.human_review_pending)
                ),
            }
        )
    return out


async def attempts(
    session: AsyncSession, user_id: str, *, mode: str | None, limit: int
) -> list[dict[str, Any]]:
    """The person's own history. Practice and badge exams live under their personal tenant; the tests
    an organisation sent live under that organisation's tenant, so they are read across tenants, and
    only ever by this person's own user id (the same rows the attempt and result endpoints already
    show them by id)."""
    stmt = select(Attempt).where(Attempt.user_id == user_id)
    if mode:
        stmt = stmt.where(Attempt.mode == mode)
    own = (await session.scalars(stmt.order_by(Attempt.started_at.desc()).limit(limit))).all()
    rows = await _rows(session, [a for a in own if a.mode != "employer"])
    if mode in (None, "employer"):
        async with system_scope(session):
            sent = (
                await session.scalars(
                    select(Attempt)
                    .where(Attempt.user_id == user_id, Attempt.mode == "employer")
                    .order_by(Attempt.started_at.desc())
                    .limit(limit)
                )
            ).all()
            rows += await _rows(session, list(sent))
    rows.sort(key=lambda r: r["started_at"], reverse=True)
    return rows[:limit]


async def progress(session: AsyncSession, user_id: str, skill: str | None) -> dict[str, Any]:
    """Section scores over time (Jalali dates), weak areas from the last three attempts and what to
    practise next. Never visible to an employer."""
    rows = (
        await session.scalars(
            select(Attempt)
            .where(
                Attempt.user_id == user_id, Attempt.mode == "practice", Attempt.status == "scored"
            )
            .order_by(Attempt.started_at)
        )
    ).all()
    points: list[dict[str, Any]] = []
    for attempt in rows:
        practice = attempt.summary.get("practice") or {}
        test = await session.get(Test, attempt.test_id) if attempt.test_id else None
        if skill and test and skill not in {test.skill_id, test.slug}:
            continue
        j = to_jalali(attempt.started_at.date())
        points.append(
            {
                "attempt_id": attempt.id,
                "test_id": attempt.test_id,
                "date": attempt.started_at,
                "jalali": f"{j.year}/{j.month:02d}/{j.day:02d}",
                "scaled": practice.get("scaled"),
                "sections": practice.get("sections", {}),
            }
        )
    recent = points[-3:]
    averages: dict[str, list[float]] = {}
    for point in recent:
        for section, value in point["sections"].items():
            averages.setdefault(section, []).append(float(value))
    lowest = sorted((round(sum(v) / len(v), 1), s) for s, v in averages.items())[:3]
    weak = [{"section": s, "average": average} for average, s in lowest]
    return {
        "points": points,
        "weak_areas": weak,
        "next": (
            {"section": weak[0]["section"], "hint": "تمرین بعدی را روی ضعیف‌ترین بخش انجام دهید"}
            if weak
            else None
        ),
    }


async def entitlements(session: AsyncSession, user_id: str) -> dict[str, Any]:
    now = clock.now()
    settings = await session.get(UserSettings, user_id)
    plus = bool(settings and settings.plus)
    start, end = quotas.month_window(now)
    from tavan_api.services.attempts import _practice_used

    used = await _practice_used(session, user_id, start, end)
    credits = (
        await session.scalars(
            select(ExamCredit).where(
                ExamCredit.user_id == user_id,
                ExamCredit.used_attempt_id.is_(None),
                ExamCredit.refunded_at.is_(None),
                ExamCredit.expires_at > now,
            )
        )
    ).all()
    return {
        "plus": plus,
        "practice": {
            "allowance": quotas.allowance(plus),
            "used": used,
            "remaining": max(0, quotas.allowance(plus) - used),
            "resets_at": end,
        },
        "exam_credits": [
            {"id": c.id, "test_id": c.test_id, "source": c.source, "expires_at": c.expires_at}
            for c in credits
        ],
    }


async def checkout(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    test: Test,
    *,
    renewal_of: str | None = None,
) -> dict[str, Any]:
    """Create a purchase of one badge-exam entry. Cheaper for a re-take (50 %) and a renewal (30 %)."""
    if test.has_coding and coding.switched_off():
        coding.refuse_start()  # nobody pays for an exam that cannot start
    now = clock.now()
    past = [
        retake.PastAttempt(a.started_at, bool(a.summary.get("passed")), a.status == "voided")
        for a in (
            await session.scalars(
                select(Attempt).where(
                    Attempt.user_id == principal.sub,
                    Attempt.mode == "badge_exam",
                    Attempt.test_id == test.id,
                )
            )
        ).all()
    ]
    is_retake = any(not p.voided for p in past)
    if is_retake and renewal_of is None:
        ok, reason, available = retake.check(past, now)
        if not ok:
            raise Problem(
                409,
                "retake-cooldown",
                "You cannot retake this exam yet",
                available_from=available.isoformat() if available else None,
                reason=reason,
            )
    amount = retake.price_for(
        test.price_irr, retake=is_retake and renewal_of is None, renewal=renewal_of is not None
    )
    base = str(get_settings().public_url).rstrip("/")
    if get_settings().billing_checkout and not await library_review.may_purchase(session, test):
        raise Problem(
            409,
            "conflict",
            "This exam is awaiting independent review.",
            reason="library-review-pending",
        )
    link = (
        await platform.create_checkout(
            user_id=principal.sub,
            test_id=test.id,
            amount_irr=amount,
            description=f"{test.title_fa}",
            return_url=f"{base}/me/attempts",
        )
        if get_settings().billing_checkout
        else None
    )
    if link is None:
        return {
            "status": "unavailable",
            "amount_irr": amount,
            "amount_display": toman(amount),
            "message": "پرداخت آنلاین اینجا فعال نیست.",
            "test_id": test.id,
        }
    return {
        "status": "pending_payment",
        "checkout_id": link.get("id"),
        "payment_url": link.get("url"),
        "amount_irr": amount,
        "amount_display": toman(amount),
        "test_id": test.id,
        "renewal_of": renewal_of,
    }


async def grant_credit(
    session: AsyncSession,
    user_id: str,
    test_id: str,
    *,
    source: str = "purchase",
    amount_irr: int = 0,
    payment_id: str | None = None,
) -> ExamCredit:
    """A purchase completed in Core billing becomes an exam credit: valid 90 days, one use."""
    credit = ExamCredit(
        id=new_id("crd"),
        tenant_id=f"personal:{user_id}",
        user_id=user_id,
        test_id=test_id,
        source=source,
        amount_irr=amount_irr,
        external_payment_id=payment_id,
        expires_at=clock.now() + timedelta(days=retake.CREDIT_VALID_DAYS),
    )
    session.add(credit)
    return credit


async def refund_unused(session: AsyncSession, credit: ExamCredit) -> ExamCredit:
    if credit.used_attempt_id is not None:
        raise Problem(
            409,
            "invalid-transition",
            "A credit that was started cannot be refunded",
            current="used",
            target="refunded",
        )
    credit.refunded_at = clock.now()
    return credit


async def settings_of(session: AsyncSession, user_id: str) -> UserSettings:
    row = await session.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(user_id=user_id, tenant_id=f"personal:{user_id}")
        session.add(row)
        await session.flush()
    return row


async def export(session: AsyncSession, user_id: str) -> dict[str, Any]:
    """Everything Tavan keeps about the person: attempts, badges, settings (the DSR package)."""
    from tavan_api.badges.service import holder_view
    from tavan_api.models.content import Achievement

    badges = [
        holder_view(b, await session.get(Achievement, b.achievement_id))
        for b in (await session.scalars(select(Badge).where(Badge.user_id == user_id))).all()
        if b.credential_jws or b.status == "revoked"
    ]
    settings = await settings_of(session, user_id)
    return {
        "product": "tavan",
        "exported_at": clock.now(),
        "attempts": await attempts(session, user_id, mode=None, limit=1000),
        "badges": badges,
        "settings": {
            "practice_feedback_mode": settings.practice_feedback_mode,
            "badge_default_visibility": settings.badge_default_visibility,
            "notification_channels": settings.notification_channels,
            "locale": settings.locale,
        },
    }


_ = (datetime, LIBRARY)
