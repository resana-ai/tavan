"""Private expert review of the exact library items available to a test."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from tavan_api.errors import Problem
from tavan_api.events.outbox import audit
from tavan_api.models.content import Item, Test, TestVersion
from tavan_api.problems import not_found
from tavan_api.services.common import LIBRARY
from tavan_api.services.cut import cut_basis
from tavan_api.services.plan import section_items


def independent(author: str | None, reviewer: str | None) -> bool:
    name = (reviewer or "").strip().casefold()
    source = (author or "").strip().casefold()
    return bool(source) and name not in {"", "tavan-seed", source}


def status(item: Item) -> str:
    if any(flag.get("code") == "library_revision" for flag in item.bias_flags):
        return "revise"
    return "approved" if independent(item.author_id, item.reviewed_by) else "pending"


async def eligible(session: AsyncSession, version: TestVersion, pool: str) -> list[Item]:
    """A panel must cover all drawable versions, including any pilot pool in this blueprint."""
    rows: dict[tuple[str, int], Item] = {}
    for section in version.blueprint["sections"]:
        for item in await section_items(session, section, pool=pool, metadata_only=True):
            rows[(item.id, item.version)] = item
    return [rows[key] for key in sorted(rows)]


def reviewed(rows: list[Item], selected: dict[str, int] | None) -> bool:
    return (
        bool(rows)
        and selected is not None
        and len(rows) == len(selected)
        and all(status(row) == "approved" and selected.get(row.id) == row.version for row in rows)
    )


async def may_purchase(session: AsyncSession, test: Test) -> bool:
    if test.tenant_id != LIBRARY:
        return True
    version = await session.get(TestVersion, (test.id, test.current_version))
    if not version or version.tenant_id != LIBRARY or cut_basis(version)["cut_basis"] != "panel":
        return False
    selected = (version.angoff or {}).get("question_versions")
    return isinstance(selected, dict) and reviewed(
        await eligible(session, version, "library"), selected
    )


async def current(
    session: AsyncSession, test_id: str, number: int, *, lock: bool = False
) -> TestVersion:
    test = await session.get(Test, test_id, with_for_update=lock)
    if not test or test.tenant_id != LIBRARY or test.status == "retired":
        raise not_found()
    if number != test.current_version:
        raise Problem(409, "conflict", "Reload the test. Its version changed during review.")
    version = await session.get(TestVersion, (test.id, number))
    if not version or version.tenant_id != LIBRARY:
        raise not_found()
    return version


def metadata(item: Item) -> dict[str, Any]:
    return {
        "id": item.id,
        "version": item.version,
        "type": item.type,
        "lang": item.lang,
        "points": item.points,
        "result": status(item),
    }


async def selected_item(
    session: AsyncSession, rows: list[Item], item_id: str, number: int, pool: str, *, lock: bool
) -> Item:
    if not any(row.id == item_id and row.version == number for row in rows):
        raise Problem(409, "conflict", "Reload the current question versions.")
    stmt = (
        select(Item)
        .where(
            Item.id == item_id,
            Item.version == number,
            Item.tenant_id == LIBRARY,
            Item.pool == pool,
            Item.status.in_(("active", "pilot")),
        )
        .options(
            load_only(
                Item.id,
                Item.version,
                Item.author_id,
                Item.reviewed_by,
                Item.type,
                Item.lang,
                Item.body_md,
                Item.options,
                Item.points,
                Item.bias_flags,
                Item.alt_text,
                raiseload=True,
            )
        )
        .execution_options(populate_existing=True)
    )
    row = await session.scalar(stmt.with_for_update() if lock else stmt)
    if not row:
        raise Problem(409, "conflict", "Reload the current question versions.")
    return row


def log_review(
    session: AsyncSession,
    actor: str,
    item: Item,
    version: TestVersion,
    action: str,
) -> None:
    audit(
        session,
        tenant_id=LIBRARY,
        actor=actor,
        action="library.review_" + action,
        target=item.id,
        details={
            "version": item.version,
            "test_id": version.test_id,
            "test_version": version.version,
        },
    )


def decide(
    session: AsyncSession,
    actor: str,
    item: Item,
    version: TestVersion,
    decision: str,
) -> dict[str, Any]:
    if not independent(item.author_id, actor):
        raise Problem(403, "forbidden", "An independent expert must review this question.")
    if status(item) != "pending":
        raise Problem(409, "conflict", "A reviewer already decided this question version.")
    if decision == "approve":
        item.reviewed_by = actor
    else:
        item.bias_flags = [*item.bias_flags, {"code": "library_revision", "message": decision}]
    log_review(session, actor, item, version, decision)
    return metadata(item)
