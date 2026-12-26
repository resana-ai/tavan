"""Staff can identify missing evidence without exposing test content."""

import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tavan_api.db import system_session
from tavan_api.models.content import Item
from tavan_api.review_inventory import inventory, main
from tests.integration.conftest import ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_empty_library_still_needs_review(app: Any) -> None:
    rows = await inventory(app.state.sessionmaker)
    assert rows["missing_library"]
    assert rows["active_tests"] == rows["question_versions"] == 0


async def test_cli_reports_missing_evidence_without_changing_the_library(
    app: Any, library: dict[str, int], capsys: pytest.CaptureFixture[str]
) -> None:
    report = await inventory(app.state.sessionmaker)
    capsys.readouterr()
    assert await main(require_evidence=True) == 1
    assert json.loads(capsys.readouterr().out) == report
    assert await main(require_evidence=False) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert report == await inventory(app.state.sessionmaker)


async def test_inventory_is_limited_to_library_versions(app: Any, library: dict[str, int]) -> None:
    maker = app.state.sessionmaker
    first = await inventory(maker)
    assert first == await inventory(maker)
    assert not first["missing_library"]
    assert first["question_versions"] == library["items"] == len(first["needs_question_review"])
    assert first["active_tests"] == library["tests"] == len(first["needs_panel_review"])
    assert first["pools"]["library"] > 0 and first["pools"]["practice"] > 0
    assert {test["evidence"] for test in first["needs_panel_review"]} == {"start"}
    print("LIBRARY", first["question_versions"], first["pools"], "tests", first["active_tests"])
    async with system_session(maker) as session:
        rows = (await session.scalars(select(Item).order_by(Item.id).limit(5))).all()
        rows[0].reviewed_by = "independent_reviewer"
        rows[1].reviewed_by = " TAVAN-SEED "
        rows[2].reviewed_by = " "
        rows[3].author_id = " Example_Author "
        rows[3].reviewed_by = "example_author"
        rows[4].author_id = None
        rows[4].reviewed_by = "missing_author"
        session.add(
            Item(
                id="private_item",
                version=1,
                tenant_id="org_test",
                type="short",
                pool="library",
                status="active",
                body_md="private text",
            )
        )
    final = await inventory(maker)
    assert final["question_versions"] == first["question_versions"]
    pending = final["needs_question_review"]
    assert len(pending) == first["question_versions"] - 1
    assert all(set(row) == {"id", "version", "pool", "type", "status"} for row in pending)
    assert "private_item" not in str(final) and "independent_reviewer" not in str(final)


async def test_panel_applies_only_to_its_current_version(
    app: Any, client: AsyncClient, anon: AsyncClient, ops: Any, library: dict[str, int]
) -> None:
    ops()
    test = await ok(await anon.get("/v1/tests/excel-basic"))
    path = f"/v1/ops/tests/{test['id']}"
    panel = [{"expert_id": f"fixture_{n}", "ratings": {"a": 0.6, "b": 0.7}} for n in range(5)]
    result = await ok(
        await client.post(
            f"{path}/cut-scores",
            json={
                "expected_version": test["version"],
                "panel": panel,
            },
        ),
        201,
    )
    current = await inventory(app.state.sessionmaker)
    assert len(current["needs_panel_review"]) == library["tests"] - 1
    assert "excel-basic" not in str(current) and "fixture_" not in str(current)
    changed = await ok(await client.patch(path, json={"blueprint": result["blueprint"]}))
    latest = await inventory(app.state.sessionmaker)
    assert {
        "slug": "excel-basic",
        "version": changed["current_version"],
        "evidence": "start",
    } in latest["needs_panel_review"]
