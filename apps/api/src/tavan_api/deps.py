"""Request-scoped dependencies: the tenant-bound DB session and the Platform client."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.db import SessionMaker, set_tenant
from tavan_api.platform import Platform, get_platform
from tavan_api.security import Principal, current_principal

PlatformDep = Annotated[Platform, Depends(get_platform)]


def get_sessionmaker(request: Request) -> SessionMaker:
    sessionmaker: SessionMaker = request.app.state.sessionmaker
    return sessionmaker


async def tenant_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """One transaction per request, scoped by RLS to the active organisation."""
    async with get_sessionmaker(request)() as session, session.begin():
        if principal.org_id:
            await set_tenant(session, principal.org_id)
        yield session


# scope="function": the transaction commits when the handler returns, before the response is sent,
# so a 2xx means the write is stored and the client's next request sees it.
TenantDB = Annotated[AsyncSession, Depends(tenant_db, scope="function")]


async def public_db(request: Request) -> AsyncIterator[AsyncSession]:
    """A transaction with no organisation yet: public handlers bind one after resolving a slug,
    tracking code or candidate token (``services.common.bind_tenant``)."""
    async with get_sessionmaker(request)() as session, session.begin():
        yield session


PublicDB = Annotated[AsyncSession, Depends(public_db, scope="function")]


async def personal_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """One transaction scoped to the signed-in person's own data (``personal:<user>``)."""
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, f"personal:{principal.sub}")
        yield session


# a candidate's own data: attempts, badges, settings (spec §5 "tenant_id … personal")
UserDB = Annotated[AsyncSession, Depends(personal_db, scope="function")]


async def ops_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """Tavan's own staff (scope ``tavan.ops``, which Core issues to staff only) work across tenants:
    badge-exam integrity, accommodations, the library. Every use is audited by the endpoints."""
    from fastapi import HTTPException

    from tavan_api.errors import Problem

    if "tavan.ops" not in principal.scopes or not principal.is_human:
        raise Problem(403, "forbidden", "Not allowed", required_scope="tavan.ops")
    del HTTPException
    async with get_sessionmaker(request)() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        yield session


OpsDB = Annotated[AsyncSession, Depends(ops_db, scope="function")]
