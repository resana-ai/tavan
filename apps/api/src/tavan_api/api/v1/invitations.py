"""Invitations and public links: the organisation's side (invite, resend, extend, cancel, links)
and the candidate's side (landing page, consent, extension request, withdraw, start)."""

import hashlib
import json
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

import jwt
from fastapi import APIRouter, Depends, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from tavan_api import clock
from tavan_api.access import Access, access
from tavan_api.api.v1.attempts import DeviceHeader, Started, _device, _started
from tavan_api.deps import PlatformDep, PublicDB, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit
from tavan_api.idempotency import TTL_SECONDS
from tavan_api.models.attempts import Attempt
from tavan_api.models.hiring import Assessment, ExtensionRequest, Invitation, PublicLink
from tavan_api.pagination import Cursor, Limit, Page, paginate
from tavan_api.ratelimit import check
from tavan_api.security import OptionalPrincipal
from tavan_api.services import attempts as attempts_service
from tavan_api.services import csv_invites
from tavan_api.services import invitations as svc
from tavan_api.services.common import contact_hmac, get
from tavan_api.settings import get_settings
from tavan_common.crypto import derive_key
from tavan_common.phone import is_iranian_mobile, normalize_phone

router = APIRouter(tags=["assessments"])
Inviter = Annotated[Access, Depends(access("tavan.invitations:write", "recruiter", service=True))]
Viewer = Annotated[Access, Depends(access("tavan.assessments:read", "recruiter", service=True))]


class CandidateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    external_ref: str | None = Field(
        default=None,
        max_length=120,
        description="The ATS's id; returned unchanged in every event and report",
    )


class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: Literal["email", "sms", "telegram", "bale", "link"]
    candidates: list[CandidateIn] = Field(min_length=1, max_length=1000)
    deadline_at: datetime | None = None
    message: str | None = Field(default=None, max_length=500)


class InviteOut(BaseModel):
    items: list[dict[str, Any]]
    skipped: list[dict[str, Any]]
    quota: dict[str, int | None]


async def _quota(session: Any, platform: Any, tenant_id: str) -> dict[str, int | None]:
    ent = await platform.entitlements(tenant_id)
    cap = ent.limit("employer_attempts")
    used = await attempts_service._employer_attempts_used(session, tenant_id)
    return {"employer_attempts_remaining": None if cap < 0 else max(0, cap - used)}


@router.post(
    "/assessments/{assessment_id}/invitations",
    response_model=InviteOut,
    status_code=201,
    responses=problem_responses(402, 403, 404, 409, 422, 429),
)
async def invite_candidates(
    assessment_id: str,
    body: InviteIn,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Inviter,
    platform: PlatformDep,
) -> InviteOut:
    """Invite up to 1000 people; duplicates and bad rows are *skipped with a reason*, never a failure."""
    await check(request, response, "bulk_invite", who.tenant_id)
    assessment = await get(session, Assessment, assessment_id)
    created, skipped = await svc.create_many(
        session,
        platform,
        assessment,
        candidates=[c.model_dump() for c in body.candidates],
        channel=body.channel,
        deadline_at=body.deadline_at,
        message=body.message,
        actor=who.user_id,
    )
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="invitations.created",
        target=assessment.id,
        details={"count": len(created), "skipped": len(skipped), "channel": body.channel},
    )
    return InviteOut(
        items=created, skipped=skipped, quota=await _quota(session, platform, who.tenant_id)
    )


@router.post(
    "/assessments/{assessment_id}/invitation-imports",
    response_model=InviteOut,
    status_code=201,
    responses=problem_responses(402, 403, 404, 409, 422),
)
async def invite_from_csv(
    assessment_id: str,
    file: UploadFile,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Inviter,
    platform: PlatformDep,
    channel: Literal["email", "sms", "telegram", "bale", "link"] = "email",
) -> InviteOut:
    """Invite from a CSV (email, phone, name, external_ref), at most 1000 rows, with a report per row."""
    await check(request, response, "bulk_invite", who.tenant_id)
    assessment = await get(session, Assessment, assessment_id)
    text = (await file.read(2_000_000)).decode("utf-8-sig", errors="replace")
    parsed = csv_invites.parse(text)
    created, skipped = await svc.create_many(
        session,
        platform,
        assessment,
        candidates=[r.data for r in parsed.rows if r.ok and r.data],
        channel=channel,
        deadline_at=None,
        message=None,
        actor=who.user_id,
    )
    skipped += [{"row": r.row, "reason": r.error} for r in parsed.rows if not r.ok]
    return InviteOut(
        items=created, skipped=skipped, quota=await _quota(session, platform, who.tenant_id)
    )


@router.get(
    "/assessments/{assessment_id}/invitations",
    response_model=Page[dict[str, Any]],
    responses=problem_responses(403, 404),
)
async def list_invitations(
    assessment_id: str,
    session: TenantDB,
    who: Viewer,
    status: str | None = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    await get(session, Assessment, assessment_id)
    stmt = select(Invitation).where(
        Invitation.assessment_id == assessment_id, Invitation.status != "withdrawn"
    )
    if status:
        stmt = stmt.where(Invitation.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=Invitation.created_at,
        id_=Invitation.id,
        limit=limit,
        cursor=cursor,
    )
    return Page[dict[str, Any]](
        items=[svc.view(r, with_contact=True) for r in rows],
        next_cursor=nxt,
    )


@router.get(
    "/invitations/{invitation_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def get_invitation(invitation_id: str, session: TenantDB, who: Viewer) -> dict[str, Any]:
    row = await get(session, Invitation, invitation_id)
    history = [{k: v for k, v in entry.items() if not k.startswith("_")} for entry in row.history]
    return {**svc.view(row, with_contact=row.status != "withdrawn"), "history": history}


@router.post(
    "/invitations/{invitation_id}/resend",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 429),
)
async def resend_invitation(
    invitation_id: str,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Inviter,
    platform: PlatformDep,
) -> dict[str, Any]:
    row = await get(session, Invitation, invitation_id, lock=True)
    assessment = await get(session, Assessment, row.assessment_id)
    # Record accepted outbound sends in the same transaction as the link rotation.
    # A manual link is never stored here and cannot be reconstructed from a receipt.
    key = request.headers.get("Idempotency-Key")
    receipt = None
    if key and row.channel != "link":
        if len(key) > 255:
            raise Problem(400, "invalid-idempotency-key", "Idempotency-Key too long")
        actor = who.principal
        scope = [who.tenant_id, actor.kind, actor.sub, actor.agent, row.id, key]
        receipt = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
        cutoff = clock.now() - timedelta(seconds=TTL_SECONDS)
        if any(
            item.get("_resend_key") == receipt and datetime.fromisoformat(item["at"]) > cutoff
            for item in row.history
        ):
            response.headers["Idempotent-Replayed"] = "true"
            return svc.view(row)
    row, link = await svc.resend(session, platform, row, assessment, receipt=receipt)
    return svc.view(row, link=link if row.channel == "link" else None)


class ExtendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: int | None = Field(default=None, ge=1, le=30)
    deadline_at: datetime | None = None


@router.post(
    "/invitations/{invitation_id}/extend",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 422),
)
async def extend_invitation(
    invitation_id: str, body: ExtendIn, session: TenantDB, who: Inviter
) -> dict[str, Any]:
    row = await svc.extend(
        session,
        await get(session, Invitation, invitation_id, lock=True),
        days=body.days,
        until=body.deadline_at,
    )
    return svc.view(row)


@router.post(
    "/invitations/{invitation_id}/cancel",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def cancel_invitation(invitation_id: str, session: TenantDB, who: Inviter) -> dict[str, Any]:
    row = await svc.cancel(session, await get(session, Invitation, invitation_id, lock=True))
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="invitation.cancelled",
        target=row.id,
        details={},
    )
    return svc.view(row)


@router.get(
    "/assessments/{assessment_id}/extension-requests",
    response_model=list[dict[str, Any]],
    responses=problem_responses(403, 404),
)
async def list_extension_requests(
    assessment_id: str, session: TenantDB, who: Viewer, status: str = "pending"
) -> list[dict[str, Any]]:
    """Requests for more time on this assessment's invitations, with the candidate's reason (a recruiter decides)."""
    await get(session, Assessment, assessment_id)
    rows = (
        await session.execute(
            select(ExtensionRequest, Invitation)
            .join(Invitation, Invitation.id == ExtensionRequest.invitation_id)
            .where(Invitation.assessment_id == assessment_id, ExtensionRequest.status == status)
            .order_by(ExtensionRequest.created_at.desc())
            .limit(100)
        )
    ).all()
    return [
        {
            "id": req.id,
            "invitation_id": inv.id,
            "status": req.status,
            "reason": req.reason,
            "requested_days": req.requested_days,
            "created_at": req.created_at,
            "deadline_at": inv.deadline_at,
        }
        for req, inv in rows
    ]


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


@router.post(
    "/extension-requests/{request_id}/decision",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def decide_extension_request(
    request_id: str, body: DecisionIn, session: TenantDB, who: Inviter
) -> dict[str, Any]:
    row = await svc.decide_extension(
        session,
        await get(session, ExtensionRequest, request_id, lock=True),
        approve=body.approve,
        actor=who.user_id,
    )
    return {"id": row.id, "status": row.status, "invitation_id": row.invitation_id}


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_attempts: int | None = Field(default=None, ge=1, le=100_000)
    expires_at: datetime | None = None
    require_otp: bool = True
    label: str | None = Field(default=None, max_length=120)


@router.get(
    "/assessments/{assessment_id}/public-links",
    response_model=list[dict[str, Any]],
    responses=problem_responses(403, 404),
)
async def list_public_links(
    assessment_id: str, session: TenantDB, who: Viewer
) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(PublicLink)
            .where(PublicLink.assessment_id == assessment_id)
            .order_by(PublicLink.created_at.desc())
        )
    ).all()
    return [
        {
            "id": r.id,
            "status": r.status,
            "max_attempts": r.max_attempts,
            "used_count": r.used_count,
            "expires_at": r.expires_at,
            "require_otp": r.require_otp,
            "label": r.label,
        }
        for r in rows
    ]


@router.post(
    "/assessments/{assessment_id}/public-links",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404, 409),
)
async def create_public_link(
    assessment_id: str, body: LinkIn, session: TenantDB, who: Inviter
) -> dict[str, Any]:
    """A shareable link (a job ad, a channel) with an attempt cap and an expiry; each mobile number gets one attempt."""
    link, url = await svc.create_public_link(
        session,
        await get(session, Assessment, assessment_id),
        max_attempts=body.max_attempts,
        expires_at=body.expires_at,
        require_otp=body.require_otp,
        label=body.label,
    )
    return {
        "id": link.id,
        "url": url,
        "status": link.status,
        "max_attempts": link.max_attempts,
        "expires_at": link.expires_at,
    }


@router.delete("/public-links/{link_id}", status_code=204, responses=problem_responses(403, 404))
async def close_public_link(link_id: str, session: TenantDB, who: Inviter) -> Response:
    link = await get(session, PublicLink, link_id, lock=True)
    link.status = "closed"
    return Response(status_code=204)


# --- the candidate's side ----------------------------------------------------------------------------


@router.get(
    "/invitations/{token}/landing",
    response_model=dict[str, Any],
    responses=problem_responses(404, 410, 429),
)
async def invitation_landing(
    token: str, request: Request, response: Response, session: PublicDB, platform: PlatformDep
) -> dict[str, Any]:
    """What the candidate sees first: who invites, what, how long, what is recorded, who sees the result."""
    await check(request, response, "catalog", token[:12])
    return await svc.landing(session, platform, token)


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    share_result: Literal[True]


@router.post(
    "/invitations/{token}/consent",
    response_model=dict[str, Any],
    responses=problem_responses(404, 410),
)
async def give_invitation_consent(
    token: str,
    body: ConsentIn,
    session: PublicDB,
    platform: PlatformDep,
    principal: OptionalPrincipal,
) -> dict[str, Any]:
    """Agree to share the result with this organisation only (``POST /platform/v1/grants`` in Core)."""
    invitation = await svc.by_token(session, token)
    await svc.give_consent(
        session, platform, invitation, user_id=principal.sub if principal else None
    )
    return {"consented": True, "grant_id": invitation.consent_grant_id}


class ExtensionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    days: int = Field(default=3, ge=1, le=14)


@router.post(
    "/invitations/{token}/extension-requests",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(404, 409, 410),
)
async def request_more_time(
    token: str, body: ExtensionIn, session: PublicDB, platform: PlatformDep
) -> dict[str, Any]:
    invitation = await svc.by_token(session, token)
    row = await svc.request_extension(
        session, platform, invitation, reason=body.reason, days=body.days
    )
    return {"id": row.id, "status": row.status}


@router.post(
    "/invitations/{token}/withdraw", status_code=204, responses=problem_responses(404, 410)
)
async def withdraw_from_process(token: str, session: PublicDB, platform: PlatformDep) -> Response:
    """ "I withdraw from this process": the organisation loses access at once; the data is erased."""
    invitation = await svc.by_token(session, token)
    await svc.withdraw(session, platform, invitation)
    return Response(status_code=204)


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: Literal["fa", "en"] = "fa"
    low_bandwidth: bool = False


@router.post(
    "/invitations/{token}/attempts",
    response_model=Started,
    status_code=201,
    responses=problem_responses(402, 403, 404, 409, 410),
)
async def start_invited_attempt(
    token: str,
    body: StartIn,
    session: PublicDB,
    platform: PlatformDep,
    principal: OptionalPrincipal,
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """Start (or continue) the attempt of an invitation; the result-sharing consent comes first."""
    invitation = await svc.by_token(session, token)
    if principal is not None and invitation.user_id is None and invitation.consent_at is not None:
        invitation.user_id = principal.sub
    attempt = await attempts_service.start_employer(
        session,
        platform,
        invitation,
        principal=principal,
        device=_device(x_tavan_device),
        locale=body.locale,
        low_bandwidth=body.low_bandwidth,
    )
    return _started(attempt, await attempts_service.full_view(session, attempt))


# --- public links: OTP, captcha, start ----------------------------------------------------------------


def _captcha_key() -> bytes:
    return derive_key(get_settings().secret_bytes, "captcha")


def new_captcha() -> dict[str, str]:
    import random

    a, b = random.randint(2, 9), random.randint(2, 9)  # noqa: S311
    token = jwt.encode(
        {"a": a * 1000 + b, "exp": int(clock.now().timestamp()) + 600, "sum": a + b},
        _captcha_key(),
        algorithm="HS256",
    )
    return {"question": f"{a} + {b} = ?", "token": token}


def captcha_ok(token: str | None, answer: str | None) -> bool:
    if not token or answer is None:
        return False
    try:
        claims = jwt.decode(
            token, _captcha_key(), algorithms=["HS256"], options={"verify_exp": False}
        )
    except jwt.PyJWTError:
        return False
    return (
        clock.now().timestamp() <= float(claims["exp"])
        and str(claims["sum"]) == str(answer).strip()
    )


class OtpIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(max_length=32)


@router.get(
    "/public-links/{token}/captcha",
    response_model=dict[str, str],
    responses=problem_responses(404, 410),
)
async def public_link_captcha(token: str, session: PublicDB) -> dict[str, str]:
    """Shown after three failed code attempts (spec §3)."""
    await svc.public_link_by_token(session, token)
    return new_captcha()


@router.post(
    "/public-links/{token}/otp", status_code=201, responses=problem_responses(404, 410, 422, 429)
)
async def send_public_link_code(
    token: str, body: OtpIn, request: Request, session: PublicDB, platform: PlatformDep
) -> dict[str, Any]:
    """Text a one-time code to the candidate's mobile (3 per 10 minutes per number)."""
    link = await svc.public_link_by_token(session, token)
    phone = normalize_phone(body.phone)
    if phone is None or not is_iranian_mobile(phone):
        raise Problem(422, "not-iranian-mobile", "Only Iranian mobile numbers are accepted")
    await check(request, None, "otp_phone", phone, slug="otp-rate-limited")
    challenge = await platform.send_otp(
        destination=phone, purpose="tavan_public_link", binding=_code_binding(link, phone)
    )
    return {
        "otp_id": challenge.id,
        "expires_at": challenge.expires_at,
        "destination": challenge.destination_masked,
    }


def _code_binding(link: PublicLink, phone: str) -> str:
    """The code proves one number on one link: another number's code must not open its attempt."""
    return f"{link.id}:{contact_hmac(link.tenant_id, phone)}"


class PublicStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=32)
    otp_id: str | None = None
    code: str | None = Field(default=None, pattern=r"^\d{4,8}$")
    name: str | None = Field(default=None, max_length=120)
    share_result: Literal[True]
    captcha_token: str | None = None
    captcha_answer: str | None = None
    locale: Literal["fa", "en"] = "fa"
    low_bandwidth: bool = False


@router.post(
    "/public-links/{token}/attempts",
    response_model=Started,
    status_code=201,
    responses=problem_responses(401, 403, 404, 410, 422, 429),
)
async def start_from_public_link(
    token: str,
    body: PublicStartIn,
    request: Request,
    session: PublicDB,
    platform: PlatformDep,
    principal: OptionalPrincipal,
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """Enter with a Resana sign-in or a mobile code. One attempt per mobile; captcha after 3 failed codes."""
    link = await svc.public_link_by_token(session, token)
    user_id = principal.sub if principal else None
    phone: str | None = None
    if user_id is None:
        if link.require_otp is False and body.phone:
            phone = normalize_phone(body.phone)
        else:
            phone = normalize_phone(body.phone or "")
            failures_key = f"{phone}"
            if phone is None or body.otp_id is None or body.code is None:
                raise Problem(401, "otp-invalid", "Invalid or expired code")
            fails = (
                await request.app.state.limiter.hit(f"otp_fail:{failures_key}", 600) - 1
            )  # counted before verifying
            if fails >= 3 and not captcha_ok(body.captcha_token, body.captcha_answer):
                raise Problem(
                    429,
                    "otp-rate-limited",
                    "Too many code requests",
                    retry_after=60,
                    captcha_required=True,
                )
            if not await platform.verify_otp(
                otp_id=body.otp_id, code=body.code, binding=_code_binding(link, phone)
            ):
                raise Problem(
                    401, "otp-invalid", "Invalid or expired code", captcha_required=fails + 1 >= 3
                )
        if phone is None or not is_iranian_mobile(phone):
            raise Problem(422, "not-iranian-mobile", "Only Iranian mobile numbers are accepted")
    else:
        user = await platform.get_user(user_id)
        phone = user.phone or f"user:{user_id}"
    invitation = await svc.enter_via_public_link(
        session, platform, link, phone=phone or "", name=body.name, user_id=user_id
    )
    if user_id is None and link.require_otp is False:
        await _same_device(
            session, link, invitation, _device(x_tavan_device) if x_tavan_device else None
        )
    await svc.give_consent(session, platform, invitation, user_id=user_id)
    attempt = await attempts_service.start_employer(
        session,
        platform,
        invitation,
        principal=principal,
        device=_device(x_tavan_device),
        locale=body.locale,
        low_bandwidth=body.low_bandwidth,
    )
    return _started(attempt, await attempts_service.full_view(session, attempt))


async def _same_device(
    session: PublicDB, link: PublicLink, invitation: Invitation, device: str | None
) -> None:
    """A link without a code trusts a typed number for a new attempt only. What already belongs to
    that number (an employer's own invitation, a started attempt) needs the device it began on."""
    started = (
        await session.scalars(select(Attempt).where(Attempt.invitation_id == invitation.id))
    ).first()
    if invitation.public_link_id != link.id or (
        started is not None and (device is None or started.device_hash != device)
    ):
        raise Problem(409, "duplicate-attempt", "An attempt already exists for this mobile number")
