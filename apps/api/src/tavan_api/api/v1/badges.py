"""Badges: public verification (page data, credential, machine check, status list) and the holder's
wallet (visibility, removal, image with baked metadata, QR, LinkedIn link, renewal)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select

from tavan_api import clock
from tavan_api.badges import service as badges
from tavan_api.deps import PlatformDep, PublicDB, UserDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.models.badges import Badge
from tavan_api.models.content import Achievement, Test
from tavan_api.pagination import Cursor, Limit, Page, decode_cursor, encode_cursor
from tavan_api.problems import not_found
from tavan_api.ratelimit import check, limit
from tavan_api.security import OptionalPrincipal, Principal, require_scope
from tavan_api.services.common import get

router = APIRouter(tags=["badges"])


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    badge_id: str | None = Field(default=None, max_length=60)
    jws: str | None = Field(
        default=None, max_length=20_000, description="The compact JWS the holder presented"
    )


class VerifyOut(BaseModel):
    valid: bool
    status: Literal["active", "expired", "revoked", "invalid", "unknown"]
    issuer: str | None = None
    achievement: dict[str, Any] | None = None
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    checks: dict[str, str]


@router.post("/badges/verify", response_model=VerifyOut, responses=problem_responses(422, 429))
async def verify_badge(
    body: VerifyIn,
    request: Request,
    response: Response,
    session: PublicDB,
    principal: OptionalPrincipal,
) -> VerifyOut:
    """Check a badge presented to a verifier: signature, revocation (Status List) and expiry.
    Anyone may call it (60 a minute per address)."""
    from tavan_api.ratelimit import ip_hash

    await check(request, response, "verify", principal.sub if principal else ip_hash(request))
    if not body.badge_id and not body.jws:
        raise Problem(422, "validation-error", "Give a badge_id or a jws")
    return VerifyOut(**await badges.verify(session, badge_id=body.badge_id, jws=body.jws))


@router.get(
    "/badges/{badge_id}/page",
    response_model=dict[str, Any],
    dependencies=[Depends(limit("catalog"))],
    responses=problem_responses(404, 429),
)
async def badge_page(badge_id: str, response: Response, session: PublicDB) -> dict[str, Any]:
    """Data for the public verification page: status, criteria, version, issuer, dates. Never the
    answers or the exact score."""
    data = await badges.page(session, badge_id)
    response.headers["Cache-Control"] = "public, max-age=30"
    return data


@router.get(
    "/badges/{badge_id}",
    response_model=dict[str, Any],
    dependencies=[Depends(limit("catalog"))],
    responses={
        **problem_responses(404, 429),
        200: {"content": {"application/ld+json": {}, "application/vc+jwt": {}}},
    },
    response_model_exclude_none=True,
)
async def get_badge_credential(
    badge_id: str, session: PublicDB, accept: Annotated[str | None, Header()] = None
) -> Response:
    """The credential itself: JSON-LD with a JwtProof2020 proof by default, or the compact JWS with
    ``Accept: application/vc+jwt``."""
    document, jws = await badges.presented_credential(session, badge_id)
    if accept and "application/vc+jwt" in accept:
        return Response(content=jws, media_type="application/vc+jwt")
    import json

    return Response(
        content=json.dumps(document, ensure_ascii=False), media_type="application/ld+json"
    )


@router.get(
    "/status-lists/{list_id}",
    response_model=dict[str, Any],
    dependencies=[Depends(limit("catalog"))],
    responses={
        **problem_responses(404, 429),
        200: {"content": {"application/ld+json": {}, "application/vc+jwt": {}}},
    },
)
async def get_status_list(
    list_id: str, session: PublicDB, accept: Annotated[str | None, Header()] = None
) -> Response:
    """The signed Bitstring Status List verifiers poll for revocation (cacheable for 5 minutes)."""
    document, jws, revision = await badges.status_list_document(session, list_id)
    headers = {"Cache-Control": f"public, max-age={300}", "ETag": f'"{revision}"'}
    if accept and "application/vc+jwt" in accept:
        return Response(content=jws, media_type="application/vc+jwt", headers=headers)
    import json

    return Response(
        content=json.dumps(document, ensure_ascii=False),
        media_type="application/ld+json",
        headers=headers,
    )


# --- the holder's wallet -----------------------------------------------------------------------------------


Holder = Annotated[Principal, Depends(require_scope("tavan.badges:read"))]
HolderWrite = Annotated[Principal, Depends(require_scope("tavan.badges:write"))]


async def _mine(session: Any, principal: Principal, badge_id: str) -> Badge:
    badge = await get(session, Badge, badge_id)
    if badge.user_id != principal.sub:
        raise not_found("badge")
    return badge


@router.get(
    "/me/badges", response_model=Page[dict[str, Any]], responses=problem_responses(401, 403)
)
async def list_my_badges_http(
    session: UserDB,
    principal: Holder,
    include_expired: bool = False,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    """The wallet: every badge with status, visibility, expiry and its verification link."""
    revoked = Badge.status == "revoked"
    stmt = select(Badge).where(
        Badge.user_id == principal.sub,
        or_(
            ~revoked,
            Badge.revocation_reason.is_(None),
            Badge.revocation_reason.not_in(("holder_request", "account_deleted")),
        ),
    )
    if not include_expired:
        # A revoked badge remains revoked even when its original expiry passes.
        stmt = stmt.where(
            or_(revoked, and_(Badge.status != "expired", Badge.expires_at > clock.now()))
        )
    if cursor:
        at, key = decode_cursor(cursor)
        position, _, last_id = key.partition(":")
        if not last_id or not position.isdecimal() or len(position) > 4:
            raise Problem(400, "invalid-cursor", "Invalid cursor")
        order = int(position)
        stmt = stmt.where(
            or_(
                Badge.display_order > order,
                and_(Badge.display_order == order, Badge.issued_at < at),
                and_(Badge.display_order == order, Badge.issued_at == at, Badge.id < last_id),
            )
        )
    stmt = stmt.order_by(Badge.display_order, Badge.issued_at.desc(), Badge.id.desc())
    found = (await session.scalars(stmt.limit(limit + 1))).all()
    rows = found[:limit]
    after = None
    if len(found) > limit:
        last = rows[-1]
        after = encode_cursor(last.issued_at, f"{last.display_order}:{last.id}")
    achievements = {
        a.id: a
        for a in await session.scalars(
            select(Achievement).where(Achievement.id.in_({b.achievement_id for b in rows}))
        )
    }
    return Page[dict[str, Any]](
        items=[badges.holder_view(b, achievements.get(b.achievement_id)) for b in rows],
        next_cursor=after,
    )


class BadgePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visibility: Literal["public", "link", "private"] | None = None
    display_order: int | None = Field(default=None, ge=0, le=1000)


@router.patch(
    "/me/badges/{badge_id}",
    response_model=dict[str, Any],
    responses=problem_responses(401, 403, 404, 409),
)
async def update_my_badge(
    badge_id: str, body: BadgePatch, session: UserDB, principal: HolderWrite
) -> dict[str, Any]:
    badge = await _mine(session, principal, badge_id)
    if badge.status != "active":
        raise Problem(409, "badge-not-active", "This badge is not active")
    if body.visibility is not None:
        badge.visibility = body.visibility
    if body.display_order is not None:
        badge.display_order = body.display_order
    return badges.holder_view(badge, await session.get(Achievement, badge.achievement_id))


@router.delete("/me/badges/{badge_id}", status_code=204, responses=problem_responses(401, 403, 404))
async def delete_my_badge(
    badge_id: str, session: UserDB, principal: HolderWrite, platform: PlatformDep
) -> Response:
    """Remove a badge: it is revoked with the reason ``holder_request`` and its page disappears."""
    badge = await _mine(session, principal, badge_id)
    await badges.delete_by_holder(session, platform, badge, principal.sub)
    return Response(status_code=204)


@router.get(
    "/me/badges/{badge_id}/image.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}, **problem_responses(401, 403, 404)},
)
async def badge_image_png(badge_id: str, session: UserDB, principal: Holder) -> Response:
    """The badge picture with the credential baked into it (Open Badges baking)."""
    badge = await _mine(session, principal, badge_id)
    if badge.credential_jws is None:
        raise not_found("badge")
    achievement = await session.get(Achievement, badge.achievement_id)
    png = badges.bake_png(
        badges.badge_image(
            achievement.name_en if achievement else "Badge", badge.level, badge.issued_at
        ),
        badge.credential_jws,
    )
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{badge.id}.png"'},
    )


@router.get(
    "/badges/{badge_id}/image.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}, **problem_responses(404)},
)
async def public_badge_image(badge_id: str, session: PublicDB) -> Response:
    """The picture the credential's ``image`` points to (public, same baked file)."""
    badge = await badges.get_badge_public(session, badge_id)
    if badge is None or badge.credential_jws is None or badge.visibility == "private":
        raise not_found("badge")
    achievement = await session.get(Achievement, badge.achievement_id)
    png = badges.bake_png(
        badges.badge_image(
            achievement.name_en if achievement else "Badge", badge.level, badge.issued_at
        ),
        badge.credential_jws,
    )
    return Response(
        content=png, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get(
    "/me/badges/{badge_id}/qr.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}, **problem_responses(401, 403, 404)},
)
async def badge_qr(badge_id: str, session: UserDB, principal: Holder) -> Response:
    """A QR code of the verification link, for a CV."""
    badge = await _mine(session, principal, badge_id)
    base, _ = badges.urls()
    return Response(content=badges.qr_svg(f"{base}/b/{badge.id}"), media_type="image/svg+xml")


@router.get(
    "/me/badges/{badge_id}/linkedin",
    response_model=dict[str, str],
    responses=problem_responses(401, 403, 404, 409),
)
async def badge_linkedin(badge_id: str, session: UserDB, principal: Holder) -> dict[str, str]:
    """The public "Add to profile" link LinkedIn offers; you open it yourself (no access to your account)."""
    badge = await _mine(session, principal, badge_id)
    if badge.status != "active":
        raise Problem(409, "badge-not-active", "This badge is not active")
    return {"url": badges.linkedin_url(badge, await session.get(Achievement, badge.achievement_id))}


@router.post(
    "/me/badges/{badge_id}/renewals",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(401, 403, 404, 409, 503),
)
async def renew_badge(
    badge_id: str, session: UserDB, principal: HolderWrite, platform: PlatformDep
) -> dict[str, Any]:
    """Start a renewal: the full exam at 30% off. A new badge is issued with ``renews_badge_id``;
    the old one stays valid until its own expiry."""
    from tavan_api.services import me as me_service

    badge = await _mine(session, principal, badge_id)
    if badge.status == "revoked":
        raise Problem(409, "badge-not-active", "This badge is not active")
    test = await get(session, Test, badge.test_id)
    return await me_service.checkout(session, platform, principal, test, renewal_of=badge.id)
