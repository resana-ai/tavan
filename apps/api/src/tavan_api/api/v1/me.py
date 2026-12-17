"""The signed-in candidate's own account (spec §6 "API حساب من")."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from tavan_api.concurrency import check_if_match, set_etag
from tavan_api.deps import PlatformDep, UserDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.models.content import Test
from tavan_api.security import CurrentPrincipal, Principal, require_scope
from tavan_api.services import me as svc
from tavan_api.services.common import LIBRARY, find_across_tenants
from tavan_api.settings import get_settings

router = APIRouter(tags=["me"])
Me = Annotated[Principal, Depends(require_scope("tavan.attempts:write"))]


class WhoAmI(BaseModel):
    id: str
    name: str
    locale: str
    org_id: str | None
    orgs: list[dict[str, Any]]
    roles: list[str]
    product_roles: list[str]
    ops: bool
    can: dict[str, bool]


@router.get("/me", response_model=WhoAmI, responses=problem_responses(401))
async def whoami(request: Request, principal: CurrentPrincipal, platform: PlatformDep) -> WhoAmI:
    """The signed-in person, their organisations and what they may do in the active one (the web
    app shows or hides pages from this; every endpoint still checks for itself)."""
    from tavan_api.access import core_roles, load_access
    from tavan_api.db import tenant_session

    user = await platform.get_user(principal.sub)
    orgs = [{"id": o.id, "name": o.name, "role": o.role} for o in user.orgs]
    active = (
        principal.org_id
        if principal.org_id in {o["id"] for o in orgs}
        else (orgs[0]["id"] if orgs else None)
    )
    roles: set[str] = set()
    product: frozenset[str] = frozenset()
    can: dict[str, bool] = {}
    if active is not None:
        scoped = Principal(
            sub=principal.sub, scopes=principal.scopes, org_id=active, kind=principal.kind
        )
        roles = await core_roles(platform, scoped)
        async with tenant_session(request.app.state.sessionmaker, active) as session:
            who = await load_access(session, scoped, roles)
        product = who.product_roles
        can = {
            label: who.can(label)
            for label in ("admin", "recruiter", "results", "author", "reviewer")
        }
    return WhoAmI(
        id=user.id,
        name=user.name,
        locale=user.locale,
        org_id=active,
        orgs=orgs,
        roles=sorted(roles),
        product_roles=sorted(product),
        ops="tavan.ops" in principal.scopes,
        can=can,
    )


@router.get(
    "/me/attempts", response_model=list[dict[str, Any]], responses=problem_responses(401, 403)
)
async def my_attempts(
    session: UserDB,
    principal: Me,
    mode: Literal["practice", "badge_exam", "employer"] | None = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 50,
) -> list[dict[str, Any]]:
    """Practice, badge-exam and employer attempts with level and (final) scores."""
    return await svc.attempts(session, principal.sub, mode=mode, limit=limit)


@router.get("/me/progress", response_model=dict[str, Any], responses=problem_responses(401, 403))
async def my_progress(session: UserDB, principal: Me, skill: str | None = None) -> dict[str, Any]:
    """Section scores over time (Jalali), weak areas from the last three attempts, what to practise next."""
    return await svc.progress(session, principal.sub, skill)


@router.get(
    "/me/entitlements", response_model=dict[str, Any], responses=problem_responses(401, 403)
)
async def my_entitlements(session: UserDB, principal: Me) -> dict[str, Any]:
    """Unused badge-exam purchases and the practice quota of this month."""
    return await svc.entitlements(session, principal.sub)


@router.post(
    "/badge-exams/{test_id}/checkout",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(401, 403, 404, 409),
)
async def start_exam_checkout(
    test_id: str, session: UserDB, principal: Me, platform: PlatformDep
) -> dict[str, Any]:
    """Create the purchase in Core billing; the exam can be started after payment (within 90 days)."""
    test = await session.get(Test, test_id)
    if test is None or test.status != "active":
        raise Problem(404, "not-found", "Not found")
    return await svc.checkout(session, platform, principal, test)


class SettingsOut(BaseModel):
    practice_feedback_mode: str
    badge_default_visibility: str
    notification_channels: list[str]
    locale: str
    plus: bool
    version: int


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    practice_feedback_mode: Literal["per_item", "end"] | None = None
    badge_default_visibility: Literal["public", "link", "private"] | None = None
    notification_channels: (
        list[Literal["email", "in_app", "sms", "telegram", "bale", "push"]] | None
    ) = Field(default=None, max_length=6)
    locale: Literal["fa", "en"] | None = None


def _settings_out(row: Any) -> SettingsOut:
    return SettingsOut(
        practice_feedback_mode=row.practice_feedback_mode,
        badge_default_visibility=row.badge_default_visibility,
        notification_channels=list(row.notification_channels),
        locale=row.locale,
        plus=row.plus,
        version=row.version,
    )


@router.get("/me/settings", response_model=SettingsOut, responses=problem_responses(401, 403))
async def get_my_settings(response: Response, session: UserDB, principal: Me) -> SettingsOut:
    row = await svc.settings_of(session, principal.sub)
    set_etag(response, row.version)
    return _settings_out(row)


@router.patch(
    "/me/settings", response_model=SettingsOut, responses=problem_responses(401, 403, 412, 428)
)
async def update_my_settings(
    body: SettingsPatch,
    response: Response,
    session: UserDB,
    principal: Me,
    if_match: Annotated[str | None, Header()] = None,
) -> SettingsOut:
    row = await svc.settings_of(session, principal.sub)
    check_if_match(if_match, row.version)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    row.version += 1
    set_etag(response, row.version)
    return _settings_out(row)


@router.get("/me/export", response_model=dict[str, Any], responses=problem_responses(401, 403))
async def export_my_data(session: UserDB, principal: Me) -> dict[str, Any]:
    """Everything Tavan keeps about you: attempts, badges, settings."""
    return await svc.export(session, principal.sub)


@router.post(
    "/dev/credits", response_model=dict[str, Any], status_code=201, include_in_schema=False
)
async def dev_grant_credit(test_id: str, session: UserDB, principal: Me) -> dict[str, Any]:
    """Local stand-in for a completed payment (dev and test environments only)."""
    if get_settings().env not in {"dev", "test"}:
        raise Problem(404, "not-found", "Not found")
    credit = await svc.grant_credit(session, principal.sub, test_id, source="grant")
    return {"id": credit.id, "test_id": test_id, "expires_at": credit.expires_at}


_ = (LIBRARY, find_across_tenants)
