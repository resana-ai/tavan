"""Every badge in the wallet is reachable in the holder's chosen display order."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api import clock
from tavan_api.db import system_session
from tavan_api.models.badges import Badge
from tests.integration.conftest import ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def badge(
    n: int,
    *,
    order: int = 0,
    age: int = 5,
    expired: bool = False,
    reason: str | None = None,
) -> Badge:
    return Badge(
        id=f"bdg_{n:026d}",
        tenant_id="personal:usr_ali",
        user_id="usr_ali",
        achievement_id=f"ach_{n:026d}",
        attempt_id=f"att_{n:026d}",
        test_id=f"tst_{n:026d}",
        test_version=1,
        level="advanced",
        issued_at=clock.now() - timedelta(days=age),
        expires_at=clock.now() + timedelta(days=-1 if expired else 30),
        status="revoked" if reason else "active",
        revocation_reason=reason,
        status_list_id="wallet-list",
        status_list_index=n,
        display_order=order,
    )


async def test_wallet_pages_filter_before_limiting_and_keep_ties_stable(
    client: AsyncClient, app: Any, as_user: Any
) -> None:
    as_user("usr_ali", org=None)
    async with system_session(app.state.sessionmaker) as db:
        db.add_all(
            [
                badge(1, order=3, age=1),
                badge(2, order=1, age=4),
                badge(3, age=7),
                badge(4),
                badge(5),
                badge(6, age=3, expired=True),
                badge(7, age=2, reason="holder_request"),
                badge(8, age=2, reason="account_deleted"),
                badge(9, order=2, expired=True, reason="key_error"),
            ]
        )

    async def page(cursor: str | None = None) -> dict[str, Any]:
        query = {"limit": "2"}
        if cursor:
            query["cursor"] = cursor
        return await ok(await client.get("/v1/me/badges", params=query))

    first = await page()
    assert first["next_cursor"]
    assert len(first["items"]) == 2
    async with system_session(app.state.sessionmaker) as db:
        # A new first card must not duplicate a card on the following page.
        db.add(badge(10, age=1))
    second = await page(first["next_cursor"])
    assert second["next_cursor"]
    third = await page(second["next_cursor"])
    assert third["next_cursor"] is None
    cards = first["items"] + second["items"] + third["items"]
    assert [card["id"] for card in cards] == [f"bdg_{n:026d}" for n in (5, 4, 3, 2, 9, 1)]
    assert cards[4]["status"] == "revoked"
    history = await ok(await client.get("/v1/me/badges", params={"include_expired": "true"}))
    assert [card["id"] for card in history["items"]] == [
        f"bdg_{n:026d}" for n in (10, 6, 5, 4, 3, 2, 9, 1)
    ]
    assert history["items"][1]["status"] == "expired"


async def test_wallet_default_page_continues_past_fifty_badges(
    client: AsyncClient, app: Any, as_user: Any
) -> None:
    as_user("usr_ali", org=None)
    async with system_session(app.state.sessionmaker) as db:
        db.add_all(badge(n) for n in range(1, 53))
    first = await ok(await client.get("/v1/me/badges"))
    assert len(first["items"]) == 50
    assert first["next_cursor"]
    last = await ok(await client.get("/v1/me/badges", params={"cursor": first["next_cursor"]}))
    assert [item["id"] for item in last["items"]] == [f"bdg_{n:026d}" for n in (2, 1)]
    assert last["next_cursor"] is None
