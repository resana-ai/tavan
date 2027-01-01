"""Invitations: one candidate, one assessment, one link; sending, reminders, deadlines, consent,
withdrawal, extension requests and public links (spec §3 "دعوت و مسیر کاندید")."""

import contextlib
import json
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.domain import quiet_hours
from tavan_api.domain.display import slot_display
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.models.attempts import Attempt, AttemptSignal, Consent, Response
from tavan_api.models.hiring import (
    Assessment,
    ExtensionRequest,
    Invitation,
    OrgSettings,
    PublicLink,
)
from tavan_api.platform import Platform
from tavan_api.platform.models import Notification, Recipient
from tavan_api.services import coding
from tavan_api.services.common import cipher, contact_hmac, find_across_tenants
from tavan_api.services.tokens import new_link_token, token_hash
from tavan_api.settings import get_settings
from tavan_common.persian import to_persian_digits
from tavan_common.phone import is_iranian_mobile, normalize_phone

log = structlog.get_logger()

MAX_DEADLINE_DAYS = 30
MESSAGE_REF = "tavan:inv:"  # Core echoes this on both terminal delivery events.
MAX_RESENDS = 3
MAX_REMINDERS = 2
CHANNELS = {"email", "sms", "telegram", "bale", "link"}


def contact_of(invitation: Invitation | None) -> dict[str, Any]:
    """The decrypted contact details; call only where the caller may see them."""
    if invitation is None or invitation.contact_enc is None:
        return {}
    data: dict[str, Any] = json.loads(
        cipher().decrypt(invitation.tenant_id, invitation.contact_enc)
    )
    if invitation.name_enc:
        data["name"] = cipher().decrypt(invitation.tenant_id, invitation.name_enc)
    return data


def last_send(invitation: Invitation) -> dict[str, Any] | None:
    """One delivery outcome per accepted message, independent of attempt progress."""
    return next(
        (e for e in reversed(invitation.history or []) if e.get("event") in ("sent", "reminder")),
        None,
    )


def view(
    invitation: Invitation, *, with_contact: bool = False, link: str | None = None
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": invitation.id,
        "assessment_id": invitation.assessment_id,
        "status": invitation.status,
        "channel": invitation.channel,
        "external_ref": invitation.external_ref,
        "deadline_at": invitation.deadline_at,
        "sent_at": invitation.sent_at,
        "opened_at": invitation.opened_at,
        "started_at": invitation.started_at,
        "completed_at": invitation.completed_at,
        "resend_count": invitation.resend_count,
        "reminders_sent": invitation.reminders_sent,
        "consented": invitation.consent_at is not None,
        "created_at": invitation.created_at,
    }
    if with_contact:
        sent = last_send(invitation)
        if sent and sent.get("delivery") in ("queued", "failed", "delivered"):
            data["delivery"] = {"state": sent["delivery"], "reminder": sent["event"] == "reminder"}
        contact = contact_of(invitation)
        data["candidate"] = {
            "name": contact.get("name"),
            "email": contact.get("email"),
            "phone": contact.get("phone"),
        }
    if link:
        data["link"] = link
    return data


def link_for(token: str) -> str:
    return f"{str(get_settings().player_url).rstrip('/')}/t/{token}"


async def org_defaults(session: AsyncSession, tenant_id: str) -> OrgSettings:
    row = await session.get(OrgSettings, tenant_id)
    if row is None:
        # First admin view and the Core installation event can arrive together.
        await session.execute(
            insert(OrgSettings)
            .values(id=tenant_id, tenant_id=tenant_id)
            .on_conflict_do_nothing(index_elements=[OrgSettings.id])
        )
        row = (await session.scalars(select(OrgSettings).where(OrgSettings.id == tenant_id))).one()
    return row


def _quiet(settings: OrgSettings) -> tuple[time, time]:
    start, end = (
        settings.quiet_hours.get("start", "22:00"),
        settings.quiet_hours.get("end", "08:00"),
    )
    return time.fromisoformat(start), time.fromisoformat(end)


async def _entitlement_rows(platform: Platform, tenant_id: str) -> int:
    ent = await platform.entitlements(tenant_id)
    limit = ent.limit("bulk_rows")
    return limit if limit >= 0 else 5000


async def deadline_for(
    session: AsyncSession, assessment: Assessment, asked: datetime | None
) -> datetime:
    """The deadline asked for, or the assessment's own number of days, or the company's."""
    settings = await org_defaults(session, assessment.tenant_id)
    now = clock.now()
    days = int(assessment.settings.get("deadline_days") or settings.default_deadline_days)
    deadline = asked or now + timedelta(days=days)
    if deadline <= now or deadline > now + timedelta(days=MAX_DEADLINE_DAYS):
        raise Problem(422, "validation-error", "The deadline must be within 30 days from now")
    return deadline


async def create_many(
    session: AsyncSession,
    platform: Platform,
    assessment: Assessment,
    *,
    candidates: list[dict[str, Any]],
    channel: str,
    deadline_at: datetime | None,
    message: str | None,
    actor: str,
    send: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Invite up to 1000 people. Duplicates and invalid rows are *skipped with a reason*, never
    an error for the whole batch. Returns (invitations, skipped)."""
    if assessment.status != "active":
        raise Problem(409, "assessment-not-active", "The assessment is not active")
    await coding.require_answerable(session, assessment)
    if channel not in CHANNELS:
        raise Problem(422, "validation-error", "Unknown channel")
    cap = await _entitlement_rows(platform, assessment.tenant_id)
    if len(candidates) > cap:
        raise Problem(
            402, "quota-exceeded", "The plan's quota is used up", quota="bulk_rows", allowance=cap
        )
    deadline = await deadline_for(session, assessment, deadline_at)
    settings = await org_defaults(session, assessment.tenant_id)
    now = clock.now()
    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for position, row in enumerate(candidates):
        email = (row.get("email") or "").strip().lower() or None
        phone_raw = (row.get("phone") or "").strip()
        phone = normalize_phone(phone_raw) if phone_raw else None
        ref = row.get("external_ref")
        problem = None
        if phone_raw and (phone is None or not is_iranian_mobile(phone)):
            problem = "invalid-phone"
        elif email and ("@" not in email or "." not in email.split("@")[-1]):
            problem = "invalid-email"
        elif not email and not phone:
            problem = "no-contact"
        elif channel == "email" and not email:
            problem = "email-required"
        elif channel in {"sms", "telegram", "bale"} and not phone:
            problem = "phone-required"
        if problem is not None:
            skipped.append({"index": position, "external_ref": ref, "reason": problem})
            continue
        key = contact_hmac(assessment.tenant_id, phone or email or "")
        duplicate = (
            await session.scalars(
                select(Invitation.id).where(
                    Invitation.assessment_id == assessment.id,
                    Invitation.contact_hmac == key,
                    Invitation.status.not_in(["cancelled", "expired", "withdrawn"]),
                )
            )
        ).first()
        if duplicate is not None:
            skipped.append(
                {
                    "index": position,
                    "external_ref": ref,
                    "reason": "duplicate",
                    "invitation_id": duplicate,
                }
            )
            continue
        token = new_link_token()
        invitation = Invitation(
            id=new_id("inv"),
            tenant_id=assessment.tenant_id,
            assessment_id=assessment.id,
            assessment_version=assessment.version,
            contact_hmac=key,
            contact_enc=cipher().encrypt(
                assessment.tenant_id,
                json.dumps({"email": email, "phone": phone}, ensure_ascii=False),
            ),
            name_enc=cipher().encrypt(assessment.tenant_id, str(row.get("name") or ""))
            if row.get("name")
            else None,
            channel=channel,
            external_ref=ref,
            token_hash=token_hash(token),
            status="created",
            deadline_at=deadline,
            original_deadline_at=deadline,
            message=(message or None),
            history=[{"at": now.isoformat(), "event": "created", "by": actor}],
        )
        session.add(invitation)
        await session.flush()
        link = link_for(token)
        if send and channel != "link":
            await send_invitation(
                session, platform, invitation, assessment, link=link, settings=settings
            )
        elif channel == "link":
            invitation.status = "sent"
            invitation.sent_at = now
        created.append(view(invitation, link=link if channel == "link" else None))
    return created, skipped


async def send_invitation(
    session: AsyncSession,
    platform: Platform,
    invitation: Invitation,
    assessment: Assessment,
    *,
    link: str,
    settings: OrgSettings | None = None,
    reminder: bool = False,
    resend_number: int = 0,
    receipt: str | None = None,
) -> bool:
    """One message through Core comms; a failure leaves the invitation ``created`` for a resend."""
    contact = contact_of(invitation)
    target = contact.get("email") if invitation.channel == "email" else contact.get("phone")
    if not target or not get_settings().comms_enabled:
        return False
    org = await platform.org_profile(invitation.tenant_id)
    deadline = slot_display(invitation.deadline_at, with_year=True)
    name = f" {contact['name']}" if contact.get("name") else ""
    number = invitation.reminders_sent if reminder else resend_number
    # the link is part of the key: a reminder with a new link is a new message, never a repeat
    key = f"inv:{invitation.id}:{'r' if reminder else 's'}:{number}:{token_hash(link)[:12]}"
    subject = f"{'یادآوری: ' if reminder else ''}آزمون «{assessment.title}» از {org['name']}"
    body = (
        f"سلام{name}،\n{org['name']} شما را به آزمون «{assessment.title}» دعوت کرده است"
        f" (حدود {to_persian_digits(str(assessment.total_minutes))} دقیقه). مهلت: {deadline}.\n"
        + (f"\n{invitation.message}\n" if invitation.message else "")
        + f"\nورود: {link}\nنتیجه فقط با رضایت شما و فقط با همین سازمان به اشتراک گذاشته می‌شود."
    )
    try:
        message_id = await platform.send_message(
            channel=invitation.channel,
            to=target,
            subject=subject,
            body=body,
            locale=invitation.locale,
            org_id=invitation.tenant_id,
            recipient_name=contact.get("name"),
            ref=f"{MESSAGE_REF}{invitation.id}",
            idempotency_key=key,
        )
    except Problem:
        if (invitation.history or [{}])[-1].get("event") != "send_failed":  # once, not per retry
            invitation.history = [
                *invitation.history,
                {"at": clock.now().isoformat(), "event": "send_failed"},
            ]
        return False
    now = clock.now()
    if not reminder:
        invitation.status = "sent" if invitation.status == "created" else invitation.status
        invitation.sent_at = invitation.sent_at or now
    invitation.history = [
        *invitation.history,
        {
            "at": now.isoformat(),
            "event": "reminder" if reminder else "sent",
            "delivery": "queued",
            "_message_id": message_id,
            **({"_resend_key": receipt} if receipt else {}),
        },
    ]
    return True


async def by_token(session: AsyncSession, token: str) -> Invitation:
    """Resolve an invitation link to its row (any organisation) and scope the session to it."""
    from tavan_api.services.common import bind_tenant

    found = await find_across_tenants(
        session, select(Invitation).where(Invitation.token_hash == token_hash(token))
    )
    if found is None:
        raise Problem(404, "token-invalid", "Invalid or expired link")
    await bind_tenant(session, found.tenant_id)
    return found


def _change(session: AsyncSession, invitation: Invitation, status: str) -> None:
    now = clock.now()
    invitation.status = status
    invitation.history = [*invitation.history, {"at": now.isoformat(), "event": status}]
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
            "status": status,
            "changed_at": now,
        },
    )


async def landing(session: AsyncSession, platform: Platform, token: str) -> dict[str, Any]:
    invitation = await by_token(session, token)
    now = clock.now()
    if invitation.status == "cancelled":
        raise Problem(410, "invitation-cancelled", "This invitation was cancelled")
    if invitation.status == "withdrawn":
        raise Problem(410, "invitation-cancelled", "This invitation was withdrawn")
    if invitation.status in {"created", "sent", "opened"} and now >= invitation.deadline_at:
        _change(session, invitation, "expired")
        raise Problem(410, "invitation-expired", "This invitation has expired")
    if invitation.status == "expired":
        raise Problem(410, "invitation-expired", "This invitation has expired")
    if invitation.status in {"created", "sent"}:
        invitation.opened_at = now
        _change(session, invitation, "opened")
    assessment = await session.get(Assessment, invitation.assessment_id)
    assert assessment is not None  # noqa: S101
    org = await platform.org_profile(invitation.tenant_id)
    settings = await org_defaults(session, invitation.tenant_id)
    signals = sorted(
        {"paste", "tab_hidden"}
        | ({"similarity"} if any(c["kind"] != "library" for c in assessment.components) else set())
    )
    return {
        "organization": org["name"],
        "title": assessment.title,
        "minutes": assessment.total_minutes,
        "deadline_at": invitation.deadline_at,
        "deadline_display": slot_display(invitation.deadline_at, with_year=True),
        "signals": signals,
        "never_recorded": [
            "screen",
            "camera",
            "microphone",
            "keystrokes",
            "clipboard",
            "face",
            "eyes",
        ],
        "ai_policy": assessment.settings.get("ai_policy", settings.ai_policy_default),
        "visible_to": settings.results_visible_to,
        "result_eta": "کمتر از یک دقیقه برای سؤال‌های بسته؛ تا ۵ روز کاری اگر تشریحی داشته باشد",
        "status": invitation.status,
        "consented": invitation.consent_at is not None,
        "candidate_feedback": settings.candidate_feedback,
        "can_withdraw": invitation.status != "withdrawn",
        "extension_requested": bool(
            (
                await session.scalar(
                    select(func.count())
                    .select_from(ExtensionRequest)
                    .where(ExtensionRequest.invitation_id == invitation.id)
                )
            )
            or 0
        ),
    }


async def give_consent(
    session: AsyncSession, platform: Platform, invitation: Invitation, *, user_id: str | None
) -> Invitation:
    """The candidate agrees to share *this result with this organisation only* (a Core grant when
    they are signed in with Resana; the same record is kept here for accounts-free invitations)."""
    if invitation.status in {"cancelled", "withdrawn", "expired"}:
        raise Problem(410, "invitation-expired", "This invitation is no longer open")
    if invitation.consent_at is not None:
        return invitation
    now = clock.now()
    grant_id: str | None = None
    if user_id is not None:
        try:
            grant_id = await platform.create_grant(
                subject=f"user:{user_id}",
                audience=f"org:{invitation.tenant_id}",
                purpose="share_assessment_result",
                data=["tavan.attempt_result"],
                org_id=invitation.tenant_id,
            )
        except Problem:
            grant_id = None  # the local consent record stands; Core mirrors it when reachable
        invitation.user_id = user_id
    invitation.consent_at, invitation.consent_grant_id = now, grant_id
    session.add(
        Consent(
            id=new_id("cns"),
            tenant_id=invitation.tenant_id,
            invitation_id=invitation.id,
            subject=user_id or invitation.id,
            grant_id=grant_id,
        )
    )
    return invitation


async def withdraw(session: AsyncSession, platform: Platform, invitation: Invitation) -> Invitation:
    """ "I withdraw from this process": the organisation loses access at once; answers and contact
    are erased (the aggregate, user-less statistics stay)."""
    if invitation.status == "withdrawn":
        return invitation
    if invitation.consent_grant_id:
        with contextlib.suppress(Problem):
            await platform.revoke_grant(invitation.consent_grant_id)
    attempt_ids = list(
        (
            await session.scalars(select(Attempt.id).where(Attempt.invitation_id == invitation.id))
        ).all()
    )
    for attempt_id in attempt_ids:
        await erase_attempt_data(session, attempt_id)
    invitation.contact_enc = invitation.name_enc = None
    _change(session, invitation, "withdrawn")
    audit(
        session,
        tenant_id=invitation.tenant_id,
        actor="candidate",
        action="invitation.withdrawn",
        target=invitation.id,
        details={},
    )
    return invitation


async def of_person(
    session: AsyncSession,
    *,
    user_id: str | None,
    emails: Sequence[str] = (),
    phones: Sequence[str] = (),
) -> list[Invitation]:
    """Every invitation of one person across organisations, by account or verified contact.

    ``contact_hmac`` covers only one of the two contacts, so the encrypted pair is compared. A data
    request is rare; only ids and ciphertext are read, in batches.
    """
    wanted = {e.strip().lower() for e in emails if e} | {
        n for n in (normalize_phone(p) for p in phones if p) if n
    }
    found: set[str] = set()
    if user_id is not None:
        found |= set(
            (
                await session.scalars(select(Invitation.id).where(Invitation.user_id == user_id))
            ).all()
        )
    if wanted:
        rows = await session.stream(
            select(Invitation.id, Invitation.tenant_id, Invitation.contact_enc)
            .where(Invitation.contact_enc.is_not(None))
            .execution_options(yield_per=500)
        )
        async for invitation_id, tenant_id, sealed in rows:
            if sealed is None:
                continue
            contact = json.loads(cipher().decrypt(tenant_id, sealed))
            if wanted & {contact.get("email"), contact.get("phone")}:
                found.add(invitation_id)
    if not found:
        return []
    return list(
        (
            await session.scalars(
                select(Invitation).where(Invitation.id.in_(found)).order_by(Invitation.created_at)
            )
        ).all()
    )


def person_view(invitation: Invitation) -> dict[str, Any]:
    """What the person may see of an invitation in their own data export."""

    def opened(value: str | None) -> str | None:
        return None if value is None else cipher().decrypt(invitation.tenant_id, value)

    return {
        "id": invitation.id,
        "organisation": invitation.tenant_id,
        "assessment_id": invitation.assessment_id,
        "name": opened(invitation.name_enc),
        "contact": json.loads(opened(invitation.contact_enc) or "{}"),
        "channel": invitation.channel,
        "status": invitation.status,
        "message": invitation.message,
        "deadline_at": invitation.deadline_at,
        "started_at": invitation.started_at,
        "completed_at": invitation.completed_at,
        "consent_at": invitation.consent_at,
    }


async def erase_attempt_data(session: AsyncSession, attempt_id: str) -> None:
    from sqlalchemy import delete

    await session.execute(delete(Response).where(Response.attempt_id == attempt_id))
    await session.execute(delete(AttemptSignal).where(AttemptSignal.attempt_id == attempt_id))
    attempt = await session.get(Attempt, attempt_id)
    if attempt is not None:
        attempt.summary = {"erased": True}
        emit(
            session,
            type="tavan.attempt.erased",
            subject=attempt_id,
            tenant_id=None,
            data={"attempt_id": attempt_id},
            private=True,
        )


async def cancel(session: AsyncSession, invitation: Invitation) -> Invitation:
    if invitation.status in {"started", "completed", "withdrawn"}:
        raise Problem(
            409,
            "invalid-transition",
            "An invitation that was started cannot be cancelled",
            current=invitation.status,
            target="cancelled",
        )
    if invitation.status != "cancelled":
        _change(session, invitation, "cancelled")
    return invitation


async def extend(
    session: AsyncSession,
    invitation: Invitation,
    *,
    days: int | None = None,
    until: datetime | None = None,
) -> Invitation:
    """Up to 30 days in all from the first deadline's start (spec §3)."""
    if invitation.status in {"cancelled", "withdrawn", "completed"}:
        raise Problem(
            409,
            "invalid-transition",
            "This invitation cannot be extended",
            current=invitation.status,
            target="extended",
        )
    base = invitation.deadline_at
    target = until or base + timedelta(days=days or 3)
    limit = invitation.created_at + timedelta(days=MAX_DEADLINE_DAYS)
    if target > limit:
        raise Problem(
            422,
            "validation-error",
            "A deadline can be extended to 30 days at most",
            maximum=limit.isoformat(),
        )
    invitation.deadline_at = max(target, base)
    if invitation.status == "expired":
        invitation.status = "sent"
        invitation.history = [
            *invitation.history,
            {"at": clock.now().isoformat(), "event": "reopened"},
        ]
    invitation.history = [
        *invitation.history,
        {
            "at": clock.now().isoformat(),
            "event": "extended",
            "to": invitation.deadline_at.isoformat(),
        },
    ]
    return invitation


async def resend(
    session: AsyncSession,
    platform: Platform,
    invitation: Invitation,
    assessment: Assessment,
    *,
    receipt: str | None = None,
) -> tuple[Invitation, str]:
    """Up to three resends, deadline unchanged; the old link stops working (a new token)."""
    if (
        invitation.status not in {"created", "sent", "opened"}
        or invitation.deadline_at <= clock.now()
    ):
        raise Problem(
            409,
            "invalid-transition",
            "Only an invitation not yet started can be resent",
            current=invitation.status,
            target="sent",
        )
    if invitation.resend_count >= MAX_RESENDS:
        raise Problem(429, "rate-limited", "At most three resends", retry_after=86400)
    token = new_link_token()
    link = link_for(token)
    if invitation.channel != "link" and not await send_invitation(
        session,
        platform,
        invitation,
        assessment,
        link=link,
        resend_number=invitation.resend_count + 1,
        receipt=receipt,
    ):
        raise Problem(503, "upstream-unavailable", "The invitation could not be resent")
    invitation.token_hash = token_hash(token)
    invitation.resend_count += 1
    return invitation, link


async def expire_due(session: AsyncSession) -> int:
    """Hourly: an invitation not started by its deadline expires."""
    now = clock.now()
    rows = (
        await session.scalars(
            select(Invitation)
            .where(
                Invitation.status.in_(["created", "sent", "opened"]), Invitation.deadline_at <= now
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for invitation in rows:
        _change(session, invitation, "expired")
    return len(rows)


async def send_reminders(session: AsyncSession, platform: Platform) -> int:
    """Every 15 minutes, send the assessment's reminders outside organisation quiet hours."""
    now = clock.now()
    sent = 0
    rows = (
        await session.scalars(
            select(Invitation)
            .where(
                Invitation.status.in_(["sent", "opened"]),
                Invitation.reminders_sent < MAX_REMINDERS,
                Invitation.channel != "link",
                Invitation.deadline_at > now,
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for invitation in rows:
        invitation_id = invitation.id
        try:
            async with (
                session.begin_nested()
            ):  # one that fails is undone alone; the others keep theirs
                sent += await _remind(session, platform, invitation, now)
        except Exception:
            log.exception("reminder_failed", invitation_id=invitation_id)
    return sent


async def _remind(
    session: AsyncSession, platform: Platform, invitation: Invitation, now: datetime
) -> bool:
    assessment = await session.get(Assessment, invitation.assessment_id)
    if assessment is None:
        return False
    settings = await org_defaults(session, invitation.tenant_id)
    if quiet_hours.in_quiet_hours(now, _quiet(settings)):
        return False
    configured = assessment.settings.get("reminders")
    schedule = dict(settings.reminders or {})
    if isinstance(configured, dict):
        schedule.update(configured)
    before = int(schedule.get("before_deadline_hours") or 24)
    after = schedule.get("after_invite_hours")
    wanted = {invitation.deadline_at - timedelta(hours=before)}
    if after and invitation.sent_at:
        wanted.add(invitation.sent_at + timedelta(hours=int(after)))
    # Short deadlines can put the two notices in either order. A single delivery
    # covers coincident notices and any that fell due while the worker was asleep.
    since = invitation.last_reminder_at or invitation.sent_at or invitation.created_at
    if invitation.reminders_sent >= len(wanted) or not any(since < at <= now for at in wanted):
        return False
    token = new_link_token()  # the earlier link is never stored; a reminder carries a fresh one
    if not await send_invitation(
        session,
        platform,
        invitation,
        assessment,
        link=link_for(token),
        settings=settings,
        reminder=True,
    ):
        return False  # the earlier link stays valid; the next run tries again
    invitation.token_hash = token_hash(token)
    invitation.reminders_sent += 1
    invitation.last_reminder_at = now
    return True


# --- extension requests ----------------------------------------------------------------------------


async def request_extension(
    session: AsyncSession, platform: Platform, invitation: Invitation, *, reason: str, days: int
) -> ExtensionRequest:
    existing = await session.scalar(
        select(func.count())
        .select_from(ExtensionRequest)
        .where(ExtensionRequest.invitation_id == invitation.id)
    )
    if existing:
        raise Problem(409, "conflict", "An extension was already requested for this invitation")
    if invitation.status not in {"created", "sent", "opened", "expired"}:
        raise Problem(
            409,
            "invalid-transition",
            "This invitation cannot be extended",
            current=invitation.status,
            target="extension",
        )
    row = ExtensionRequest(
        id=new_id("ext"),
        tenant_id=invitation.tenant_id,
        invitation_id=invitation.id,
        reason=reason[:500],
        requested_days=days,
        status="pending",
    )
    session.add(row)
    assessment = await session.get(Assessment, invitation.assessment_id)
    if assessment and assessment.created_by:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=assessment.created_by),
                template="tavan.extension_requested",
                data={
                    "invitation_id": invitation.id,
                    "assessment": assessment.title,
                    "reason": reason[:200],
                },
                channels=["in_app", "email"],
                org_id=invitation.tenant_id,
                idempotency_key=f"ext:{row.id}",
            )
        )
    return row


async def decide_extension(
    session: AsyncSession, row: ExtensionRequest, *, approve: bool, actor: str
) -> ExtensionRequest:
    if row.status != "pending":
        raise Problem(
            409, "invalid-transition", "Already decided", current=row.status, target="decided"
        )
    invitation = await session.get(Invitation, row.invitation_id)
    assert invitation is not None  # noqa: S101
    if approve:
        await extend(session, invitation, days=row.requested_days)
    row.status, row.decided_by, row.decided_at = (
        ("approved" if approve else "rejected"),
        actor,
        clock.now(),
    )
    return row


# --- public links ------------------------------------------------------------------------------------


async def create_public_link(
    session: AsyncSession,
    assessment: Assessment,
    *,
    max_attempts: int | None,
    expires_at: datetime | None,
    require_otp: bool,
    label: str | None,
) -> tuple[PublicLink, str]:
    if assessment.status != "active":
        raise Problem(409, "assessment-not-active", "The assessment is not active")
    await coding.require_answerable(session, assessment)
    token = new_link_token()
    link = PublicLink(
        id=new_id("lnk"),
        tenant_id=assessment.tenant_id,
        assessment_id=assessment.id,
        token_hash=token_hash(token),
        max_attempts=max_attempts,
        expires_at=expires_at,
        require_otp=require_otp,
        label=label,
    )
    session.add(link)
    await session.flush()
    return link, f"{str(get_settings().player_url).rstrip('/')}/p/{token}"


async def public_link_by_token(session: AsyncSession, token: str) -> PublicLink:
    from tavan_api.services.common import bind_tenant

    found = await find_across_tenants(
        session, select(PublicLink).where(PublicLink.token_hash == token_hash(token))
    )
    if found is None:
        raise Problem(404, "token-invalid", "Invalid or expired link")
    await bind_tenant(session, found.tenant_id)
    now = clock.now()
    if (
        found.status != "active"
        or (found.expires_at and now >= found.expires_at)
        or (found.max_attempts is not None and found.used_count >= found.max_attempts)
    ):
        raise Problem(410, "public-link-closed", "This link is closed")
    return found


async def enter_via_public_link(
    session: AsyncSession,
    platform: Platform,
    link: PublicLink,
    *,
    phone: str,
    name: str | None,
    user_id: str | None,
) -> Invitation:
    """One attempt per mobile number: the number's HMAC is the invitation's identity."""
    assessment = await session.get(Assessment, link.assessment_id)
    assert assessment is not None  # noqa: S101
    if assessment.status != "active":
        raise Problem(410, "public-link-closed", "This link is closed")
    key = contact_hmac(link.tenant_id, phone)
    existing = (
        await session.scalars(
            select(Invitation).where(
                Invitation.assessment_id == link.assessment_id,
                Invitation.contact_hmac == key,
                Invitation.status.not_in(["cancelled", "expired", "withdrawn"]),
            )
        )
    ).first()
    if existing is not None:
        return existing
    now = clock.now()
    settings = await org_defaults(session, link.tenant_id)
    token = new_link_token()
    invitation = Invitation(
        id=new_id("inv"),
        tenant_id=link.tenant_id,
        assessment_id=link.assessment_id,
        assessment_version=assessment.version,
        contact_hmac=key,
        contact_enc=cipher().encrypt(link.tenant_id, json.dumps({"email": None, "phone": phone})),
        name_enc=cipher().encrypt(link.tenant_id, name) if name else None,
        channel="link",
        user_id=user_id,
        token_hash=token_hash(token),
        status="opened",
        deadline_at=now + timedelta(days=settings.default_deadline_days),
        original_deadline_at=now + timedelta(days=settings.default_deadline_days),
        sent_at=now,
        opened_at=now,
        public_link_id=link.id,
        history=[{"at": now.isoformat(), "event": "public_link"}],
    )
    session.add(invitation)
    link.used_count += 1
    await session.flush()
    return invitation
