"""Reactions to Core's events and to this product's own ``tavan.attempt.scored`` (spec §9).

Every handler runs in a system session after its CloudEvent id was recorded, so a redelivered event
changes nothing twice; handlers bind the tenant of the rows they touch.
"""

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.badges import service as badges
from tavan_api.events.consumer import Handler
from tavan_api.models.attempts import (
    Accommodation,
    Attempt,
    Consent,
    Run,
    UserSettings,
)
from tavan_api.models.badges import Badge
from tavan_api.models.content import Test
from tavan_api.models.hiring import Assessment, Invitation, OrgMemberRole, OrgSettings, PublicLink
from tavan_api.models.review import ReviewTask
from tavan_api.platform import Platform
from tavan_api.platform.http import valid_identifier
from tavan_api.services import invitations
from tavan_api.services import me as me_service
from tavan_api.services import review as review_service
from tavan_api.services.common import bind_tenant, system_scope
from tavan_common.graderdb import Score

log = structlog.get_logger()

TOPICS = [
    "tavan.attempt",
    "core.dsr",
    "core.consent",
    "core.user",
    "core.entitlement",
    "core.message",
    "core.member",
    "core.approval",
    "core.org",
    "core.product",
]


async def _count(session: AsyncSession, attempt: Attempt) -> None:
    """One more finished attempt of the library tests in it: a test is "new" until it has 200."""
    tests = {attempt.test_id} if attempt.test_id else set()
    if attempt.assessment_id and (
        assessment := await session.get(Assessment, attempt.assessment_id)
    ):
        tests |= {str(c["test_id"]) for c in assessment.components if c.get("test_id")}
    async with system_scope(session):
        await session.execute(
            update(Test)
            .where(Test.id.in_(sorted(tests)))
            .values(calibrated_attempts=Test.calibrated_attempts + 1)
            .execution_options(synchronize_session=False)
        )
    attempt.summary = {**attempt.summary, "counted": True}


async def on_attempt_scored(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """The grader scored an attempt: open the human-review tasks it asks for, record the outcome on
    the attempt and, for a badge exam that passed cleanly, issue the badge."""
    data = event["data"]
    attempt = await session.get(Attempt, data["attempt_id"])
    if attempt is None:
        return
    await bind_tenant(session, attempt.tenant_id)
    score = await session.get(Score, attempt.id)
    if score is None:
        return
    now = clock.now()
    settings = (
        await session.get(OrgSettings, attempt.tenant_id) if attempt.mode == "employer" else None
    )
    scope = "org" if attempt.mode == "employer" else "ops"
    reasons = set(score.pending_reasons)
    if "essay" in reasons:
        due = review_service.sla_for(attempt, settings, now)
        for entry in attempt.plan:
            item_open = [
                g for g in score.items if g["item_id"] == entry["item_id"] and g.get("needs_human")
            ]
            if item_open:
                await review_service.ensure_task(
                    session,
                    tenant_id=attempt.tenant_id,
                    kind="essay_grade",
                    subject_id=f"{attempt.id}:{entry['item_id']}",
                    attempt_id=attempt.id,
                    due_at=due,
                    scope=scope,
                    meta={"item_id": entry["item_id"], "stage": "first"},
                )
    if "integrity" in reasons:
        await review_service.ensure_task(
            session,
            tenant_id=attempt.tenant_id,
            kind="integrity",
            subject_id=attempt.id,
            attempt_id=attempt.id,
            due_at=now + timedelta(hours=72 if attempt.mode == "badge_exam" else 24 * 5),
            scope=scope,
        )
    if "near_cut" in reasons:
        await review_service.ensure_task(
            session,
            tenant_id=attempt.tenant_id,
            kind="near_cut",
            subject_id=attempt.id,
            attempt_id=attempt.id,
            due_at=now + timedelta(hours=72),
            scope=scope,
        )
    attempt.status = (
        "scored_provisional"
        if (score.status == "provisional" or score.human_review_pending)
        else "scored"
    )
    attempt.summary = {
        **attempt.summary,
        "passed": score.passed,
        "result_at": attempt.summary.get("result_at") or now.isoformat(),
        "revision": score.revision,
    }
    if attempt.status == "scored" and not attempt.summary.get("counted"):
        await _count(session, attempt)
    if attempt.mode == "badge_exam" and attempt.status == "scored":
        await badges.issue(session, platform, attempt, score)
        if score.integrity_level in {"confirmed_violation", "voided"}:
            existing = (
                await session.scalars(
                    select(Badge).where(Badge.attempt_id == attempt.id, Badge.status == "active")
                )
            ).first()
            if existing is not None:
                await badges.revoke(session, platform, existing, reason="integrity", actor="tavan")
    log.info("attempt_scored_handled", attempt_id=attempt.id, status=attempt.status)


async def on_consent_revoked(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """The person took their sharing consent back: the organisation sees nothing of it from now on."""
    grant_id = event["data"].get("grant_id")
    if not grant_id:
        return
    shared = (
        await session.scalars(select(Invitation).where(Invitation.consent_grant_id == grant_id))
    ).all()
    for invitation in shared:
        await bind_tenant(session, invitation.tenant_id)
        invitation.consent_at = None
        for consent in (
            await session.scalars(select(Consent).where(Consent.invitation_id == invitation.id))
        ).all():
            consent.revoked_at = clock.now()


def _user_of(data: dict[str, Any]) -> str | None:
    subject = data.get("subject") or {}
    return data.get("user_id") or subject.get("user_id")


async def erase_user(
    session: AsyncSession,
    platform: Platform,
    user_id: str | None,
    emails: Sequence[str] = (),
    phones: Sequence[str] = (),
) -> int:
    """Delete or anonymise everything of one person, found by account or (someone invited without
    an account) by verified contact: personal attempts and answers go, badges are revoked
    ``account_deleted`` (only the status bit stays), invitations are withdrawn, which removes the
    answers, the name and the contact and closes the organisation's access."""
    count = 0
    invited = await invitations.of_person(session, user_id=user_id, emails=emails, phones=phones)
    for invitation in invited:
        await bind_tenant(session, invitation.tenant_id)
        await invitations.withdraw(session, platform, invitation)
        invitation.contact_enc = invitation.name_enc = None
        invitation.user_id = None
        await session.flush()
        count += 1
    if user_id is None:
        return count
    # read across organisations before the first row binds this transaction to one of them
    async with system_scope(session):
        personal = (await session.scalars(select(Attempt).where(Attempt.user_id == user_id))).all()
        held = (await session.scalars(select(Badge).where(Badge.user_id == user_id))).all()
        await session.execute(delete(Accommodation).where(Accommodation.user_id == user_id))
        await session.execute(delete(UserSettings).where(UserSettings.user_id == user_id))
    for attempt in personal:
        await bind_tenant(session, attempt.tenant_id)
        await session.execute(delete(Run).where(Run.attempt_id == attempt.id))
        # the grader drops the score, the fingerprint and the integrity evidence on this event
        await invitations.erase_attempt_data(session, attempt.id)
        if attempt.mode == "employer":
            attempt.user_id, attempt.candidate_ref = None, f"erased:{attempt.id}"
        else:
            await session.delete(attempt)
        await session.flush()
        count += 1
    for badge in held:
        await bind_tenant(session, badge.tenant_id)
        await badges.revoke(session, platform, badge, reason="account_deleted", actor="dsr")
        await session.flush()
    return count


async def on_dsr_requested(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Export (Core's ``access``) or erase (``delete``) the person's data, then report to Core
    (``POST /platform/v1/dsr/{id}/result``). An unknown kind is never guessed."""
    data = event["data"]
    dsr_id = data.get("dsr_id")
    products = data.get("products", ["tavan"])
    if not valid_identifier(dsr_id) or not isinstance(products, list) or "tavan" not in products:
        return
    subject = data.get("subject") or {}
    user_id = _user_of(data)
    emails, phones = subject.get("emails") or [], subject.get("phones") or []
    kind = data.get("kind")
    if kind in {"delete", "erase"}:
        await erase_user(session, platform, user_id, emails, phones)
        await platform.report_dsr_result(dsr_id=dsr_id, status="completed")
        return
    if kind not in {"access", "export"}:
        log.error("dsr_kind_unknown", dsr_id=dsr_id, kind=kind)
        await platform.report_dsr_result(dsr_id=dsr_id, status="failed")
        return
    package: dict[str, Any] = {"product": "tavan", "exported_at": clock.now()}
    invited = await invitations.of_person(session, user_id=user_id, emails=emails, phones=phones)
    if user_id is not None:
        await bind_tenant(session, f"personal:{user_id}")
        package = await me_service.export(session, user_id)
    package["invitations"] = [invitations.person_view(i) for i in invited]
    file_id = await platform.store_file(
        filename=f"tavan-dsr-{dsr_id}.json",
        content_type="application/json",
        data=json.dumps(package, ensure_ascii=False, default=str, indent=2).encode(),
        purpose="dsr_export",
        org_id=None,
    )
    await platform.report_dsr_result(dsr_id=dsr_id, status="completed", export_file_id=file_id)


async def _close_invitations(session: AsyncSession, org_id: str, reason: str) -> None:
    """Links nobody has started yet stop working and are no longer reminded; attempts under way
    and results stay for the organisation's retention period."""
    await bind_tenant(session, org_id)
    rows = (
        await session.scalars(
            select(Invitation).where(
                Invitation.tenant_id == org_id,
                Invitation.status.in_(["created", "sent", "opened"]),
            )
        )
    ).all()
    for invitation in rows:
        await invitations.cancel(session, invitation)
    for link in (
        await session.scalars(
            select(PublicLink).where(PublicLink.tenant_id == org_id, PublicLink.status == "active")
        )
    ).all():
        link.status = "closed"
    log.info("invitations_closed", org_id=org_id, reason=reason, count=len(rows))


async def on_org_closed(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    org_id = event["data"].get("org_id")
    if org_id:
        await _close_invitations(session, str(org_id), "org_closed")


async def on_product_uninstalled(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Core refuses Tavan's calls for this organisation from now on; other products' events are
    on the same topic."""
    data = event["data"]
    if data.get("product") == "tavan" and data.get("org_id"):
        await _close_invitations(session, str(data["org_id"]), "uninstalled")


async def on_user_deleted(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    user_id = event["data"].get("user_id")
    if user_id:
        await erase_user(session, platform, user_id)


async def on_entitlement_changed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Quotas are read live from Core on every use, so there is nothing to cache or refresh here."""
    if _event_org(event):
        log.info("entitlement_changed", product="tavan")


def _event_org(event: dict[str, Any], *, member: bool = False) -> str | None:
    """Core broadcasts share topics. Require the envelope and the payload to agree."""
    data = event.get("data")
    if event.get("source") not in ("core", "resana/core") or not isinstance(data, dict):
        return None
    org = data.get("org_id")
    if not isinstance(org, str) or not org.startswith("org_") or len(org) > 40:
        return None
    if event.get("tenantid") != org:
        return None
    # Membership is organization-wide and does not carry a product in Core.
    if data.get("product") != "tavan" and not (member and "product" not in data):
        return None
    return org


async def on_member_removed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Drop local author and reviewer grants and free unfinished work for a colleague."""
    org = _event_org(event, member=True)
    if not org:
        return
    user = event["data"].get("user_id")
    if not isinstance(user, str) or not user or len(user) > 40:
        return
    await bind_tenant(session, org)
    await session.execute(
        delete(OrgMemberRole).where(OrgMemberRole.tenant_id == org, OrgMemberRole.user_id == user)
    )
    tasks = await session.scalars(
        select(ReviewTask)
        .where(
            ReviewTask.tenant_id == org,
            ReviewTask.scope == "org",
            ReviewTask.assignee_id == user,
            ReviewTask.status == "claimed",
        )
        .order_by(ReviewTask.id)
        .with_for_update()
    )
    for task in tasks:
        await review_service.release(session, task, user)


async def on_product_installed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Create the same defaults as first use. Reinstall never resets an admin's choices."""
    org = _event_org(event)
    if org:
        await bind_tenant(session, org)
        await invitations.org_defaults(session, org)


async def on_approval_decided(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Only report the outcome for operations. Core owns execution and any one-time grant."""
    if not _event_org(event):
        return
    data = event["data"]
    decision = data.get("decision")
    if decision not in ("approved", "rejected", "expired", "cancelled", "changes_requested"):
        return
    action = data.get("action")
    if (
        not isinstance(action, str)
        or not isinstance(data.get("approval_id"), str)
        or not data["approval_id"]
    ):
        return
    name = action.removeprefix("tavan.")
    if data.get("tool") not in (None, name, f"tavan.{name}"):
        return
    from tavan_api.mcp import Authority
    from tavan_api.mcp.tools import CATALOG

    if name in CATALOG and CATALOG[name][0] is Authority.OUTWARD:
        log.info("tavan_approval_decided", action=name, decision=decision, executed_here=False)


async def on_message_receipt(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Correlate a real delivery with its exact send. No retries or candidate actions."""
    org = _event_org(event)
    if not org:
        return
    data = event["data"]
    ref = data.get("ref")
    message_id = data.get("message_id")
    if (
        not isinstance(ref, str)
        or not ref.startswith(invitations.MESSAGE_REF)
        or not isinstance(message_id, str)
        or not message_id
    ):
        return
    await bind_tenant(session, org)
    invitation = await session.get(
        Invitation, ref.removeprefix(invitations.MESSAGE_REF), with_for_update=True
    )
    if not invitation or invitation.tenant_id != org or invitation.status == "withdrawn":
        return
    if data.get("channel") not in (None, invitation.channel):
        return
    # An older failed invitation must not supersede a new link. A bounced reminder
    # must never take an already delivered invitation back to the unsent queue.
    sent = invitations.last_send(invitation)
    if not sent or sent.get("_message_id") != message_id or sent.get("delivery") != "queued":
        return
    failed = event["type"] == "core.message.failed"
    if failed and sent["event"] == "sent" and invitation.status == "sent":
        invitation.status = "created"
    outcome = "failed" if failed else "delivered"
    history = [
        {**entry, "delivery": outcome} if entry is sent else entry for entry in invitation.history
    ]
    invitation.history = [
        *history,
        {
            "at": clock.now().isoformat(),
            "event": "send_failed" if failed else "delivered",
            "kind": sent["event"],
        },
    ]


HANDLERS: dict[str, Handler] = {
    "tavan.attempt.scored": on_attempt_scored,
    "core.dsr.requested": on_dsr_requested,
    "core.consent.revoked": on_consent_revoked,
    "core.user.deleted": on_user_deleted,
    "core.entitlement.changed": on_entitlement_changed,
    "core.member.removed": on_member_removed,
    "core.product.installed": on_product_installed,
    "core.approval.decided": on_approval_decided,
    "core.message.failed": on_message_receipt,
    "core.message.delivered": on_message_receipt,
    "core.org.closed": on_org_closed,
    "core.product.uninstalled": on_product_uninstalled,
}
