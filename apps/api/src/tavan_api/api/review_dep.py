"""Reviewers work in two places: an organisation's own reviewers (``org:reviewer``) review that
organisation's attempts; Tavan's staff (``tavan.ops``) review badge exams and the library. One
dependency gives an endpoint the right session and tells it which of the two it is."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.access import core_roles, load_access
from tavan_api.deps import get_sessionmaker
from tavan_api.errors import Problem
from tavan_api.platform import get_platform
from tavan_api.security import Principal, current_principal


@dataclass
class ReviewCtx:
    session: AsyncSession
    user_id: str
    scope: Literal["org", "ops"]
    tenant_id: str | None
    principal: Principal


async def review_ctx(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[ReviewCtx]:
    if "tavan.reviews:write" not in principal.scopes and "tavan.ops" not in principal.scopes:
        raise Problem(
            403, "insufficient-scope", "Missing scope", required_scope="tavan.reviews:write"
        )
    if not principal.is_human:
        raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
    async with get_sessionmaker(request)() as session, session.begin():
        if "tavan.ops" in principal.scopes and principal.org_id is None:
            await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
            yield ReviewCtx(session, principal.sub, "ops", None, principal)
            return
        if principal.org_id is None:
            raise Problem(400, "org-required", "Organization header required")
        await session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": principal.org_id}
        )
        platform = get_platform(request)
        who = await load_access(session, principal, await core_roles(platform, principal))
        who.require("reviewer")
        yield ReviewCtx(session, principal.sub, "org", principal.org_id, principal)


Reviewing = Annotated[ReviewCtx, Depends(review_ctx, scope="function")]
