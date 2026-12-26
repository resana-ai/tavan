"""Published questions belong to the invitation, even across edits to a copied draft."""

from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.db import system_session
from tavan_api.models.attempts import Attempt
from tavan_api.models.hiring import Assessment
from tests.integration.conftest import bearer, ok
from tests.integration.test_review_and_items import ESSAY

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_publish_after_review_keeps_existing_attempts_and_outstanding_invitations(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    app: Any,
    library: dict[str, int],
) -> None:
    as_user("usr_admin")
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    item = await ok(await client.post("/v1/items", json=ESSAY), 201)
    item_id = item["id"]
    item_path = f"/v1/items/{item_id}"

    async def approve() -> None:
        as_user("usr_admin")
        await ok(await client.post(f"{item_path}/submit-review"))
        as_user("usr_reviewer")
        await ok(await client.post(f"{item_path}/approve", json={}))
        as_user("usr_recruiter")

    async def invite(path: str, name: str) -> str:
        result = await ok(
            await client.post(
                f"{path}/invitations",
                json={
                    "channel": "link",
                    "candidates": [{"name": name, "email": f"{name}@example.test"}],
                },
            ),
            201,
        )
        return str(result["items"][0]["link"]).rsplit("/", 1)[-1]

    async def begin(token: str) -> dict[str, Any]:
        await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
        return await ok(
            await anon.post(
                f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
            ),
            201,
        )

    await approve()
    created = await ok(
        await client.post("/v1/assessments", json={"title": "توان نگارش", "test_ids": []}), 201
    )
    path = f"/v1/assessments/{created['id']}"
    await ok(
        await client.patch(
            path,
            json={
                "components": [
                    {
                        "id": "c1",
                        "kind": "items",
                        "item_ids": [item_id],
                        "title": "نامه",
                        "minutes": 12,
                    }
                ]
            },
            headers={"If-Match": '"1"'},
        )
    )
    first = (await ok(await client.get(path)))["publication_review"]
    assert first["ready"]
    await ok(await client.post(f"{path}/publish", headers={"X-Tavan-Review": first["key"]}))
    saved = await ok(await client.get(path))
    assert saved["components"][0]["pins"] == {item_id: 1}
    earlier = await begin(await invite(path, "first"))
    outstanding = await invite(path, "second")
    copied = await ok(await client.post(f"{path}/duplicate"), 201)
    draft = f"/v1/assessments/{copied['id']}"
    before = (await ok(await client.get(draft)))["publication_review"]
    assert before["rows"][0]["version"] == before["rows"][0]["previous"] == 1
    as_user("usr_admin")
    await ok(
        await client.patch(
            item_path,
            json={"body_md": "نامه‌ای کوتاه برای درخواست گزارش مالی بنویسید."},
            headers={"If-Match": '"1"'},
        )
    )
    pending = (await ok(await client.get(draft)))["publication_review"]
    assert pending["ready"] is False
    assert pending["rows"][0]["ready"] is False
    assert (
        await client.post(f"{draft}/publish", headers={"X-Tavan-Review": pending["key"]})
    ).status_code == 422
    await approve()
    stale = await client.post(f"{draft}/publish", headers={"X-Tavan-Review": before["key"]})
    assert stale.status_code == 412
    fresh = (await ok(await client.get(draft)))["publication_review"]
    assert fresh["ready"]
    assert fresh["rows"] == [
        {
            "id": item_id,
            "kind": "item",
            "component_id": "c1",
            "previous": 1,
            "version": 2,
            "ready": True,
        }
    ]
    await ok(await client.post(f"{draft}/publish", headers={"X-Tavan-Review": fresh["key"]}))
    assert (await ok(await client.get(draft)))["components"][0]["pins"] == {item_id: 2}

    # Reproduce a historical row whose JSON section was missing pins, while
    # the publication snapshot retained the version selected by the recruiter.
    async with system_session(app.state.sessionmaker) as session:
        row = await session.get(Assessment, created["id"])
        assert row is not None
        row.components = [{k: v for k, v in row.components[0].items() if k != "pins"}]
        await session.commit()
    later = await begin(outstanding)
    current = await begin(await invite(draft, "third"))
    async with system_session(app.state.sessionmaker) as session:
        for started, expected in ((earlier, 1), (later, 1), (current, 2)):
            attempt = await session.get(Attempt, started["attempt"]["id"])
            assert attempt is not None
            assert attempt.plan[0]["item_version"] == expected
            assert attempt.plan[0]["item_id"] == item_id
    view = await ok(
        await anon.get(
            f"/v1/attempts/{earlier['attempt']['id']}/sections/0", headers=bearer(earlier["token"])
        )
    )
    assert view["items"][0]["body_md"] == ESSAY["body_md"]
