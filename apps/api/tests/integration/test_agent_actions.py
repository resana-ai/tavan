"""A tool of ``mcp/actions.py`` is the page's own route: one that acts, one refused, one that waits
for approval, one that only returns the page."""

from typing import Annotated, Any

import pytest
from fastapi import Depends
from httpx import AsyncClient

from tavan_api import security
from tavan_api.platform.fake import FakePlatform
from tests.integration.test_mcp import Mcp, data, error, mcp  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
DEP = security.current_principal


def sees_tools(app: Any) -> None:
    """A route behind a tool sees the tool's own caller, every other call the person of ``as_user``."""
    person = app.dependency_overrides[DEP]

    async def who(found: Annotated[Any, Depends(person)]) -> Any:
        return security.CLEARED.get() or found

    app.dependency_overrides[DEP] = who


@pytest.fixture(autouse=True)
def caller(app: Any, client: AsyncClient) -> None:
    sees_tools(app)


async def draft(mcp: Mcp) -> str:  # noqa: F811
    mcp.act("usr_recruiter", agent="hire-copilot")
    made = data(
        await mcp.call(
            "create_assessment", title="پشتیبان", skills=["customer-support"], max_minutes=60
        )
    )
    return str(made["assessment_id"])


async def test_a_write_acts_and_says_how_to_undo_it(mcp: Mcp, library: dict[str, int]) -> None:  # noqa: F811
    assessment = await draft(mcp)
    out = data(await mcp.call("update_assessment", assessment_id=assessment, title="پشتیبان پاییز"))
    assert out["status"] == "ok" and out["before"] == {"title": "پشتیبان"} and out["undo"]
    assert out["link"].endswith(f"/org/assessments/{assessment}")
    read = data(await mcp.call("get_assessment", assessment_id=assessment))["result"]
    assert read["title"] == "پشتیبان پاییز"


async def test_an_outward_action_waits_for_the_person(
    mcp: Mcp,  # noqa: F811
    library: dict[str, int],
    platform: FakePlatform,
) -> None:
    assessment = await draft(mcp)
    platform.policy = "approval"
    waiting = data(await mcp.call("publish_assessment", assessment_id=assessment))
    assert waiting["status"] == "pending_approval" and waiting["approval_id"]
    assert (
        data(await mcp.call("get_assessment", assessment_id=assessment))["result"]["status"]
        == "draft"
    )
    platform.policy = "allow"
    assert data(await mcp.call("publish_assessment", assessment_id=assessment))["status"] == "ok"
    assert (
        data(await mcp.call("get_assessment", assessment_id=assessment))["result"]["status"]
        == "active"
    )


async def test_a_critical_action_only_returns_the_page(mcp: Mcp, library: dict[str, int]) -> None:  # noqa: F811
    assessment = await draft(mcp)
    out = data(await mcp.call("delete_assessment", assessment_id=assessment))
    assert out["status"] == "requires_human" and out["link"].endswith(
        f"/org/assessments/{assessment}"
    )
    assert data(await mcp.call("get_assessment", assessment_id=assessment))["status"] == "ok"


async def test_no_right_and_no_scope_mean_no(mcp: Mcp, library: dict[str, int]) -> None:  # noqa: F811
    assessment = await draft(mcp)
    missing = await mcp.call(
        "create_question", type="essay", body_md="Describe one difficult customer."
    )
    assert "tavan.items:write" in error(missing)
    mcp.act("usr_stranger", agent="hire-copilot")
    assert "Nothing was changed" in error(
        await mcp.call("update_assessment", assessment_id=assessment, title="Other title")
    )


async def test_the_tools_have_their_own_limit(mcp: Mcp, library: dict[str, int]) -> None:  # noqa: F811
    refused = [(await mcp.call("list_programming_languages")).get("isError") for _ in range(61)]
    assert not any(refused[:60]) and refused[60]


async def test_company_settings_change_only_after_a_yes_and_never_how_long_results_are_kept(
    mcp: Mcp,  # noqa: F811
    client: AsyncClient,
    platform: FakePlatform,
) -> None:
    scope = "tavan.org:admin tavan.reviews:write"
    mcp.act("usr_admin", agent="app", scope=scope, outside=True)
    assert "own assistant" in error(await mcp.call("get_company_settings"))
    mcp.act("usr_admin", agent="hamyar", scope=scope)
    before = data(await mcp.call("get_company_settings"))["result"]["default_deadline_days"]
    days = 9 if before != 9 else 8
    platform.policy = "approval"
    waiting = data(await mcp.call("update_company_settings", default_deadline_days=days))
    assert waiting["status"] == "pending_approval"
    assert platform.approvals[-1]["payload"] == {"default_deadline_days": days}
    assert data(await mcp.call("get_company_settings"))["result"]["default_deadline_days"] == before
    platform.policy = "allow"
    done = data(await mcp.call("update_company_settings", default_deadline_days=days))
    assert done["status"] == "ok" and done["before"] == {"default_deadline_days": before}
    kept = (await client.get("/v1/org/settings")).json()
    assert kept["default_deadline_days"] == days
    await mcp.call("update_company_settings", default_deadline_days=before, retention_months=6)
    assert (await client.get("/v1/org/settings")).json()["retention_months"] == kept[
        "retention_months"
    ]
    for name in ("list_member_roles", "get_test_usage", "list_grading_tasks"):  # not allowed
        page = data(await mcp.call(name))
        assert page["status"] == "requires_human" and "/org/" in page["link"], name


QUESTION = {
    "type": "short",
    "body_md": "Write the name of the capital of Iran",
    "key": {"accepted": ["Tehran"]},
}


async def _question(client: AsyncClient) -> str:
    made = await client.post("/v1/items", json=QUESTION)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


async def _now(client: AsyncClient, item: str) -> dict[str, Any]:
    return dict((await client.get(f"/v1/items/{item}")).json())


async def test_a_private_draft_changes_without_asking(
    mcp: Mcp,  # noqa: F811
    client: AsyncClient,
    platform: FakePlatform,
) -> None:
    mcp.act("usr_admin", agent="hamyar", scope="tavan.items:write")
    platform.policy = "approval"
    made = data(await mcp.call("create_question", **QUESTION))
    item = made["result"]["id"]
    assert made["status"] == "ok" and made["result"]["status"] == "draft"
    done = data(await mcp.call("update_draft_question", item_id=item, title="Capital"))
    assert done["status"] == "ok" and done["before"] == {"title": ""}
    assert (await _now(client, item))["title"] == "Capital"
    assert data(await mcp.call("check_draft_question_for_bias", item_id=item))["status"] == "ok"
    assert not platform.approvals


@pytest.mark.parametrize("where", ["review", "published", "test"])
async def test_the_same_change_asks_once_the_question_is_in_use(
    where: str,
    mcp: Mcp,  # noqa: F811
    client: AsyncClient,
    as_user: Any,
    platform: FakePlatform,
    library: dict[str, int],
) -> None:
    item = await _question(client)
    if where == "test":  # still a draft question, in an assessment that is a draft too
        parts = [{"id": "own", "kind": "items", "item_ids": [item], "title": "Own"}]
        body = {"title": "Support", "skills": ["customer-support"]}
        test = await client.post("/v1/assessments", json=body)
        assert test.status_code == 201, test.text
        tag = {"If-Match": f'"{test.json()["version"]}"'}
        where_ = f"/v1/assessments/{test.json()['id']}"
        assert (
            await client.patch(where_, json={"components": parts}, headers=tag)
        ).status_code == 200
    else:
        assert (await client.post(f"/v1/items/{item}/submit-review")).status_code == 200
    if where == "published":
        role = {"user_id": "usr_reviewer", "role": "reviewer"}
        assert (await client.post("/v1/org/member-roles", json=role)).status_code == 201
        as_user("usr_reviewer")
        assert (await client.post(f"/v1/items/{item}/approve", json={})).status_code == 200
        as_user("usr_admin")
        # version 2 is a draft again, but candidates may have met version 1
        edit = {"title": "Second version"}
        changed = await client.patch(f"/v1/items/{item}", json=edit, headers={"If-Match": '"1"'})
        assert changed.json()["status"] == "draft" and changed.json()["version"] == 2
    before = await _now(client, item)
    mcp.act("usr_admin", agent="hamyar", scope="tavan.items:write")
    platform.policy = "approval"
    for tool, more in (
        ("update_draft_question", {"title": "Other"}),
        ("check_draft_question_for_bias", {}),
    ):
        assert "only after the person's yes" in error(await mcp.call(tool, item_id=item, **more))
    waiting = data(await mcp.call("update_question", item_id=item, title="Other"))
    assert waiting["status"] == "pending_approval"
    assert platform.approvals[-1]["payload"] == {"item_id": item, "title": "Other"}
    assert await _now(client, item) == before
    platform.policy = "allow"
    assert data(await mcp.call("update_question", item_id=item, title="Other"))["status"] == "ok"
    assert (await _now(client, item))["title"] == "Other"


async def test_publishing_and_retiring_a_question_ask(
    mcp: Mcp,  # noqa: F811
    client: AsyncClient,
    platform: FakePlatform,
) -> None:
    item = await _question(client)
    mcp.act("usr_admin", agent="hamyar", scope="tavan.items:write")
    platform.policy = "approval"
    for tool in ("send_question_to_review", "retire_question"):
        assert data(await mcp.call(tool, item_id=item))["status"] == "pending_approval"
    assert (await _now(client, item))["status"] == "draft"
