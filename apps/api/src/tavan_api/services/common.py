"""Helpers shared by the use cases: rows by id with locks, tenant binding for public requests,
contact keys and field encryption, the answer-key cipher and the Jalali month of usage records."""

import json
from collections.abc import AsyncIterator, Iterable, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.db import Base
from tavan_api.domain.display import TEHRAN
from tavan_api.models.content import Test, TestVersion
from tavan_api.problems import not_found
from tavan_api.settings import get_settings
from tavan_common.crypto import FieldCipher, contact_key
from tavan_common.jalali import to_jalali

LIBRARY = "library"  # tenant of Tavan's own content


async def get[M: Base](
    session: AsyncSession, model: type[M], row_id: str, *, lock: bool = False
) -> M:
    """The row or 404; under RLS another organisation's row is simply not found."""
    row = await session.get(model, row_id, with_for_update=lock, populate_existing=lock)
    if row is None:
        raise not_found()
    return row


async def bind_tenant(session: AsyncSession, tenant_id: str) -> None:
    """Scope the rest of this transaction to one organisation (RLS on, bypass off)."""
    await session.execute(
        text(
            "SELECT set_config('app.bypass_rls', 'off', true), set_config('app.tenant_id', :t, true)"
        ),
        {"t": tenant_id},
    )


async def find_across_tenants[M](session: AsyncSession, stmt: Select[M]) -> M | None:
    """Resolve a public handle (slug, token hash, badge id) to its row, whichever tenant.

    Only lookups by an unguessable or public key go through here; the caller then binds the tenant
    of the row with :func:`bind_tenant` before touching anything else.
    """
    async with system_scope(session):
        found: M | None = (await session.scalars(stmt)).first()
        return found


def current_versions(tests: Iterable[Test]) -> Select[TestVersion]:
    """The current version of each test of a page, in one query."""
    return (
        select(TestVersion)
        .join(
            Test, and_(Test.id == TestVersion.test_id, Test.current_version == TestVersion.version)
        )
        .where(Test.id.in_([t.id for t in tests]))
    )


@asynccontextmanager
async def system_scope(session: AsyncSession) -> AsyncIterator[None]:
    """Lift row-level security for a few statements on public library data (status lists, badges
    looked up by id), then put the previous setting back."""
    previous = await session.scalar(text("SELECT current_setting('app.bypass_rls', true)"))
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    try:
        yield
    finally:
        await session.execute(
            text("SELECT set_config('app.bypass_rls', :p, true)"), {"p": previous or "off"}
        )


def contact_hmac(tenant_id: str, normalized: str) -> str:
    return contact_key(get_settings().secret_bytes, tenant_id, normalized.strip().lower())


def cipher() -> FieldCipher:
    """Personal data at rest (contact details, statements, accommodation reasons)."""
    return FieldCipher(get_settings().secret_bytes)


def secrets_cipher() -> FieldCipher:
    """Answer keys and hidden tests: their own key, so no other leak can open them."""
    return FieldCipher(get_settings().answer_key_bytes)


def seal_secret(tenant_id: str, value: Any) -> str:
    return secrets_cipher().encrypt(tenant_id, json.dumps(value, ensure_ascii=False))


def open_secret(tenant_id: str, token: str | None) -> Any:
    return None if token is None else json.loads(secrets_cipher().decrypt(tenant_id, token))


def jalali_month(at: datetime | None = None) -> str:
    j = to_jalali((at or clock.now()).astimezone(TEHRAN).date())
    return f"{j.year}-{j.month:02d}"


def ids(rows: Sequence[Any]) -> list[str]:
    return [str(r.id) for r in rows]
