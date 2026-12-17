"""Organisation settings, usage, webhooks (Core ``integrations``) and Tavan's product roles."""

from datetime import datetime
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from tavan_api import clock
from tavan_api.access import Access, access
from tavan_api.concurrency import check_if_match, set_etag
from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit
from tavan_api.ids import new_id
from tavan_api.models.hiring import Assessment, OrgMemberRole, OrgSettings, Webhook
from tavan_api.problems import not_found
from tavan_api.services import invitations
from tavan_api.services.common import get

router = APIRouter(tags=["org"])
Admin = Annotated[Access, Depends(access("tavan.org:admin", "admin", human=True))]
AdminOrService = Annotated[Access, Depends(access("tavan.org:admin", "admin", service=True))]

WEBHOOK_EVENTS = [
    "tavan.invitation.status_changed",
    "tavan.attempt.completed",
    "tavan.attempt.scored",
]


class SettingsOut(BaseModel):
    default_deadline_days: int
    reminders: dict[str, Any]
    quiet_hours: dict[str, Any]
    ai_policy_default: str
    accept_badges_default: bool
    candidate_feedback: str
    essay_review_sla_days: int
    results_visible_to: list[str]
    retention_months: int
    self_review_allowed: bool
    version: int


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_deadline_days: int | None = Field(default=None, ge=1, le=30)
    reminders: dict[str, Any] | None = None
    quiet_hours: dict[str, Any] | None = None
    ai_policy_default: Literal["not_allowed", "allowed_with_disclosure"] | None = None
    accept_badges_default: bool | None = None
    candidate_feedback: (
        Literal["level_only", "level_and_sections", "level_sections_and_notes"] | None
    ) = None
    essay_review_sla_days: int | None = Field(default=None, ge=1, le=30)
    results_visible_to: list[Literal["recruiter", "hiring_manager", "viewer"]] | None = None
    retention_months: int | None = Field(default=None, ge=6, le=24)
    self_review_allowed: bool | None = None


def _out(row: OrgSettings) -> SettingsOut:
    return SettingsOut(
        default_deadline_days=row.default_deadline_days,
        reminders=row.reminders,
        quiet_hours=row.quiet_hours,
        ai_policy_default=row.ai_policy_default,
        accept_badges_default=row.accept_badges_default,
        candidate_feedback=row.candidate_feedback,
        essay_review_sla_days=row.essay_review_sla_days,
        results_visible_to=list(row.results_visible_to),
        retention_months=row.retention_months,
        self_review_allowed=row.self_review_allowed,
        version=row.version,
    )


@router.get("/org/settings", response_model=SettingsOut, responses=problem_responses(403))
async def get_org_settings(response: Response, session: TenantDB, who: Admin) -> SettingsOut:
    row = await invitations.org_defaults(session, who.tenant_id)
    set_etag(response, row.version)
    return _out(row)


@router.patch(
    "/org/settings", response_model=SettingsOut, responses=problem_responses(403, 412, 428, 422)
)
async def update_org_settings(
    body: SettingsPatch,
    response: Response,
    session: TenantDB,
    who: Admin,
    platform: PlatformDep,
    if_match: Annotated[str | None, Header()] = None,
) -> SettingsOut:
    row = await invitations.org_defaults(session, who.tenant_id)
    check_if_match(if_match, row.version)
    patch = body.model_dump(exclude_unset=True)
    ent = await platform.entitlements(who.tenant_id)
    cap = ent.limit("retention_months")
    if "retention_months" in patch and cap >= 0 and patch["retention_months"] > max(cap, 6):
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            quota="retention_months",
            allowance=cap,
        )
    if patch.get("self_review_allowed"):
        members = await platform.org_members(who.tenant_id)
        if len(members) > 1:
            raise Problem(
                422, "validation-error", "Self-review is only for a one-person organisation"
            )
        audit(
            session,
            tenant_id=who.tenant_id,
            actor=who.user_id,
            action="settings.self_review_enabled",
            target=who.tenant_id,
            details={},
        )
    for field, value in patch.items():
        setattr(row, field, value)
    row.version += 1
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="settings.updated",
        target=who.tenant_id,
        details={"fields": sorted(patch)},
    )
    set_etag(response, row.version)
    return _out(row)


@router.get("/org/usage", response_model=dict[str, Any], responses=problem_responses(403))
async def org_usage(
    session: TenantDB, who: AdminOrService, platform: PlatformDep
) -> dict[str, Any]:
    """This period's use of each quota (attempts, active assessments, questions, AI drafts)."""
    from sqlalchemy import func

    from tavan_api.models.attempts import Attempt
    from tavan_api.models.content import Item
    from tavan_api.services.attempts import _employer_attempts_used

    ent = await platform.entitlements(who.tenant_id)
    active = int(
        await session.scalar(
            select(func.count()).select_from(Assessment).where(Assessment.status == "active")
        )
        or 0
    )
    items = int(
        await session.scalar(
            select(func.count(func.distinct(Item.id))).where(Item.tenant_id == who.tenant_id)
        )
        or 0
    )
    month_start = clock.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    drafts = int(
        await session.scalar(
            select(func.count())
            .select_from(Item)
            .where(
                Item.tenant_id == who.tenant_id,
                Item.origin == "ai_drafted",
                Item.created_at >= month_start,
            )
        )
        or 0
    )
    used = await _employer_attempts_used(session, who.tenant_id)
    del Attempt

    def row(key: str, value: int) -> dict[str, Any]:
        cap = ent.limit(key)
        share = None if cap <= 0 else round(value / cap, 3)
        return {"used": value, "limit": None if cap < 0 else cap, "share": share}

    return {
        "plan": ent.plan,
        "quotas": {
            "employer_attempts": row("employer_attempts", used),
            "active_assessments": row("active_assessments", active),
            "org_items": row("org_items", items),
            "ai_drafts": row("ai_drafts", drafts),
        },
        "features": ent.features,
    }


class WebhookIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(pattern=r"^https://", max_length=500)
    events: list[
        Literal[
            "tavan.invitation.status_changed", "tavan.attempt.completed", "tavan.attempt.scored"
        ]
    ] = Field(default_factory=lambda: cast(Any, list(WEBHOOK_EVENTS)), min_length=1)


def _hook(row: Webhook, *, secret: str | None = None) -> dict[str, Any]:
    out = {
        "id": row.id,
        "events": row.events,
        "status": row.status,
        "url_host": row.url_host,
        "created_at": row.created_at,
    }
    if secret:
        out["secret"] = secret  # shown once, at creation
    return out


@router.post(
    "/webhooks",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(402, 403, 422),
)
async def create_webhook(
    body: WebhookIn, session: TenantDB, who: Admin, platform: PlatformDep
) -> dict[str, Any]:
    """Register your ATS's endpoint with Core's integrations: events carry ids only, signed with
    ``Resana-Signature``; the secret is shown once. Badge events never go to organisations."""
    ent = await platform.entitlements(who.tenant_id)
    if ent.limit("webhooks") == 0 and "webhooks" not in ent.features:
        raise Problem(402, "quota-exceeded", "The plan's quota is used up", quota="webhooks")
    sub = await platform.webhook_create(
        org_id=who.tenant_id, url=body.url, events=list(body.events)
    )
    host = body.url.split("/")[2] if "//" in body.url else None
    row = Webhook(
        id=new_id("whk"),
        tenant_id=who.tenant_id,
        subscription_id=str(sub["id"]),
        events=list(body.events),
        url_host=host,
    )
    session.add(row)
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="webhook.created",
        target=row.id,
        details={"host": host},
    )
    return _hook(row, secret=sub.get("secret"))


@router.get("/webhooks", response_model=list[dict[str, Any]], responses=problem_responses(403))
async def list_webhooks(session: TenantDB, who: Admin) -> list[dict[str, Any]]:
    return [
        _hook(r)
        for r in (await session.scalars(select(Webhook).order_by(Webhook.created_at))).all()
    ]


@router.delete("/webhooks/{webhook_id}", status_code=204, responses=problem_responses(403, 404))
async def delete_webhook(
    webhook_id: str, session: TenantDB, who: Admin, platform: PlatformDep
) -> Response:
    row = await get(session, Webhook, webhook_id)
    await platform.webhook_delete(org_id=who.tenant_id, subscription_id=row.subscription_id)
    await session.delete(row)
    return Response(status_code=204)


@router.post(
    "/webhooks/{webhook_id}/test",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 503),
)
async def test_webhook(
    webhook_id: str, session: TenantDB, who: Admin, platform: PlatformDep
) -> dict[str, Any]:
    """ "Send a test": Core signs and delivers a sample event to the endpoint."""
    row = await get(session, Webhook, webhook_id)
    return await platform.webhook_test(org_id=who.tenant_id, subscription_id=row.subscription_id)


@router.get(
    "/webhooks/{webhook_id}/deliveries",
    response_model=list[dict[str, Any]],
    responses=problem_responses(403, 404),
)
async def webhook_deliveries(
    webhook_id: str, session: TenantDB, who: Admin, platform: PlatformDep
) -> list[dict[str, Any]]:
    row = await get(session, Webhook, webhook_id)
    return await platform.webhook_deliveries(
        org_id=who.tenant_id, subscription_id=row.subscription_id
    )


class RoleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(max_length=40)
    role: Literal["author", "reviewer"]


@router.get(
    "/org/member-roles", response_model=list[dict[str, Any]], responses=problem_responses(403)
)
async def list_member_roles(
    session: TenantDB, who: Admin, platform: PlatformDep
) -> list[dict[str, Any]]:
    """Core members and their Tavan roles (author, reviewer)."""
    members = await platform.org_members(who.tenant_id)
    held = (await session.scalars(select(OrgMemberRole))).all()
    return [
        {
            "user_id": m.user_id,
            "name": m.name,
            "core_role": m.role,
            "tavan_roles": sorted(r.role for r in held if r.user_id == m.user_id),
        }
        for m in members
    ]


@router.post(
    "/org/member-roles",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404, 409),
)
async def grant_member_role(
    body: RoleIn, session: TenantDB, who: Admin, platform: PlatformDep
) -> dict[str, Any]:
    members = {m.user_id for m in await platform.org_members(who.tenant_id)}
    if body.user_id not in members:
        raise not_found("member")
    existing = (
        await session.scalars(
            select(OrgMemberRole).where(
                OrgMemberRole.user_id == body.user_id, OrgMemberRole.role == body.role
            )
        )
    ).first()
    if existing is None:
        session.add(
            OrgMemberRole(
                id=new_id("mrl"),
                tenant_id=who.tenant_id,
                user_id=body.user_id,
                role=body.role,
                granted_by=who.user_id,
            )
        )
        audit(
            session,
            tenant_id=who.tenant_id,
            actor=who.user_id,
            action="role.granted",
            target=body.user_id,
            details={"role": body.role},
        )
    return {"user_id": body.user_id, "role": body.role}


@router.delete(
    "/org/member-roles/{user_id}/{role}", status_code=204, responses=problem_responses(403, 404)
)
async def revoke_member_role(
    user_id: str, role: Literal["author", "reviewer"], session: TenantDB, who: Admin
) -> Response:
    for row in (
        await session.scalars(
            select(OrgMemberRole).where(
                OrgMemberRole.user_id == user_id, OrgMemberRole.role == role
            )
        )
    ).all():
        await session.delete(row)
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="role.revoked",
        target=user_id,
        details={"role": role},
    )
    return Response(status_code=204)


_ = datetime
