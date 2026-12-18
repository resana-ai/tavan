"""Where running people's code is not switched on (``TAVAN_SANDBOX_MODE=off``), nobody can run or be
marked on a code question. So no such test is published, sent, sold or started there; an attempt
that already has one goes on, and its code waits for the judge instead of counting as wrong.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.errors import Problem
from tavan_api.models.content import Item, Test
from tavan_api.models.hiring import Assessment
from tavan_api.settings import get_settings

CODE_TYPES = ("code", "sql")


def switched_off() -> bool:
    """The deployment does not run code at all (a sandbox that is down for a while is not this)."""
    return get_settings().sandbox_mode == "off"


async def has_code(session: AsyncSession, components: list[dict[str, Any]]) -> bool:
    tests = [c["test_id"] for c in components if c.get("test_id")]
    items = [i for c in components for i in (c.get("item_ids") or [c.get("item_id")]) if i]
    if tests and await session.scalar(
        select(Test.id).where(Test.id.in_(tests), Test.has_coding).limit(1)
    ):
        return True
    return bool(
        items
        and await session.scalar(
            select(Item.id).where(Item.id.in_(items), Item.type.in_(CODE_TYPES)).limit(1)
        )
    )


async def require_answerable(session: AsyncSession, assessment: Assessment) -> None:
    """Before a company publishes a test or sends it to somebody."""
    if switched_off() and await has_code(session, assessment.components):
        raise Problem(
            409,
            "code-questions-off",
            "Running code is not switched on here, so nobody could answer the code question. "
            "Take the parts with code out of the test, then publish it",
            assessment_id=assessment.id,
        )


def refuse_start() -> None:
    raise Problem(
        409,
        "code-test-not-open",
        "This test has a code question and running code is not switched on here yet. "
        "The time has not started",
    )
