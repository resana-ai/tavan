"""A private expert can read one current question and explicitly sign a decision."""

import json
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.db import system_session
from tavan_api.models.content import Item
from tavan_api.review_inventory import inventory
from tavan_api.services import me
from tavan_api.settings import get_settings
from tests.integration.conftest import ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def sheet(app: Any, library: dict[str, int]) -> dict[str, Any]:
    packet = await inventory(app.state.sessionmaker, workbook=True)
    tests = packet["review_package"]
    assert len(tests) == library["tests"]
    assert all(t["evidence"] == "start" for t in tests)
    assert all(not t["panel_matches_current_exam"] for t in tests)
    assert not any(
        key in json.dumps(packet)
        for key in (
            "body_md",
            "answer_key",
            "options",
            "author_id",
            "reviewed_by",
            "rubric",
            "tavan-seed",
        )
    )
    return next(t for t in tests if t["slug"] == "excel-basic")


def target(sheet: dict[str, Any]) -> str:
    return f"/v1/ops/tests/{sheet['test_id']}/review"


def choose(sheet: dict[str, Any], index: int = 0) -> dict[str, Any]:
    row = sheet["exam"][index]
    return {
        "expected_version": sheet["version"],
        "pool": "library",
        "item_id": row["id"],
        "item_version": row["version"],
    }


async def test_only_independent_staff_can_record_current_questions(
    app: Any, sheet: dict[str, Any], client: AsyncClient, ops: Any, as_user: Any
) -> None:
    path = target(sheet)
    query = choose(sheet)
    save = dict(query, decision="approve", confirmed=True)
    for agent in (False, True):
        if agent:
            as_user("usr_ops", scopes={"tavan.ops"}, agent="assistant")
        assert (await client.get(path, params=query)).status_code == 403
        assert (await client.post(path, json=save)).status_code == 403
    ops()
    index = await ok(await client.get(path, params={"expected_version": 1}))
    assert index["items"] == sheet["exam"]
    assert "body_md" not in str(index) and "selected" not in index
    detail = await client.get(path, params=query)
    assert detail.headers["cache-control"] == "private, no-store"
    item = (await ok(detail))["selected"]
    assert item["body_md"] and item["points"] > 0 and item["can_decide"]
    assert set(item) == {
        "id",
        "version",
        "type",
        "lang",
        "points",
        "result",
        "can_decide",
        "options",
        "alt_text",
        "body_md",
    }
    for body in (
        dict(save, expected_version=2),
        dict(save, item_version=2),
        dict(save, pool="practice"),
        dict(save, item_id="itm_foreign"),
    ):
        assert (await client.post(path, json=body)).status_code == 409
    for body in (dict(save, confirmed=False), dict(save, actor="someone")):
        assert (await client.post(path, json=body)).status_code == 422
    async with system_session(app.state.sessionmaker) as db:
        row = await db.get(Item, (query["item_id"], query["item_version"]))
        assert row is not None
        row.author_id = " USR_OPS "
    assert not (await ok(await client.get(path, params=query)))["selected"]["can_decide"]
    assert (await client.post(path, json=save)).status_code == 403
    as_user("usr_other_expert", scopes={"tavan.ops"})
    result = await ok(await client.post(path, json=dict(save, decision="wording")))
    assert result["result"] == "revise"
    assert (await client.post(path, json=save)).status_code == 409
    assert (await ok(await client.get(path, params=query)))["selected"]["result"] == "revise"


async def test_reviewed_version_and_panel_required_only_before_purchase(
    app: Any,
    sheet: dict[str, Any],
    client: AsyncClient,
    ops: Any,
    as_user: Any,
    platform: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkout = f"/v1/badge-exams/{sheet['test_id']}/checkout"
    unchanged = await ok(await client.post(checkout, json={}), 201)
    assert unchanged["status"] == "unavailable"
    with monkeypatch.context() as patch:
        # Exercise only the in-process checkout recorder. No provider or persistent setting.
        settings = get_settings().model_copy(update={"billing_checkout": True})
        patch.setattr(me, "get_settings", lambda: settings)
        assert (await client.post(checkout, json={})).status_code == 409
        assert not platform.checkouts
        ops()
        draft = sheet["draft"]
        assert len(draft["panel"]) == 5
        for n, record in enumerate(draft["panel"]):
            assert not record["expert_id"] and set(record["ratings"].values()) == {None}
            record["expert_id"] = f"synthetic_{n}"
            record["ratings"] = dict.fromkeys(record["ratings"], 0.61)
        score = f"/v1/ops/tests/{sheet['test_id']}/cut-scores"
        assert (await client.post(score, json=draft)).status_code == 409
        for number in range(len(sheet["exam"])):
            save = dict(choose(sheet, number), decision="approve", confirmed=True)
            result = await ok(await client.post(target(sheet), json=save))
            assert result["result"] == "approved"
        as_user()
        assert (await client.post(checkout, json={})).status_code == 409
        assert not platform.checkouts
        ops()
        stale = dict(draft["question_versions"])
        stale[choose(sheet)["item_id"]] += 1
        assert (
            await client.post(score, json=dict(draft, question_versions=stale))
        ).status_code == 409
        recorded = await ok(await client.post(score, json=draft), 201)
        assert recorded["cut_basis"] == "panel" and recorded["cut_score"] == 61
        packet = await inventory(app.state.sessionmaker, workbook=True)
        available = [t for t in packet["review_package"] if t["panel_matches_current_exam"]]
        assert [row["test_id"] for row in available] == [sheet["test_id"]]
        assert (await client.get(target(sheet), params=choose(sheet))).status_code == 409
        as_user()
        charged = await ok(await client.post(checkout, json={}), 201)
        assert charged["status"] == "pending_payment" and len(platform.checkouts) == 1
        assert charged["amount_irr"] == unchanged["amount_irr"]
        async with system_session(app.state.sessionmaker) as db:
            row = await db.get(Item, (choose(sheet)["item_id"], 1))
            assert row is not None
            row.reviewed_by = None
        assert (await client.post(checkout, json={})).status_code == 409
        assert len(platform.checkouts) == 1
        packet = await inventory(app.state.sessionmaker, workbook=True)
        assert not any(t["panel_matches_current_exam"] for t in packet["review_package"])
