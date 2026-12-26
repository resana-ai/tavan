"""A plan saves exactly the reviewed catalogue tests as a new organization draft."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_planning_keeps_reviewed_versions_and_order(
    client: AsyncClient, as_user: Any, library: dict[str, int]
) -> None:
    as_user("usr_recruiter")
    items = [
        await ok(await client.get(f"/v1/tests/{slug}"))
        for slug in ("excel-basic", "accounting-basic")
    ]
    ids = [item["id"] for item in items]
    versions = {item["id"]: item["version"] for item in items}
    plan = {
        "title": "Accounting + Excel",
        "test_ids": ids,
        "reviewed_versions": versions,
        "max_minutes": 75,
    }
    invalid: list[dict[str, Any]] = [
        {"max_minutes": 74},
        {"reviewed_versions": {**versions, ids[0]: versions[ids[0]] + 1}},
        {"reviewed_versions": {ids[0]: versions[ids[0]]}},
        {"test_ids": [ids[0], ids[0]]},
        {"publish": True},
        {"skills": ["excel"]},
    ]
    for change in invalid:
        assert (await client.post("/v1/assessments", json={**plan, **change})).status_code == 422
    headers = {"Idempotency-Key": "review-test"}
    one = await ok(await client.post("/v1/assessments", json=plan, headers=headers), 201)
    repeat = await client.post("/v1/assessments", json=plan, headers=headers)
    assert (
        repeat.status_code == 201
        and repeat.json()["id"] == one["id"]
        and repeat.headers.get("Idempotent-Replayed") == "true"
    )
    mismatch = await client.post(
        "/v1/assessments", json={**plan, "title": "Changed"}, headers=headers
    )
    assert mismatch.status_code == 422
    assert one["status"] == "draft" and one["total_minutes"] == 75
    assert [c["test_id"] for c in one["components"]] == ids
    assert {c["test_id"]: c["test_version"] for c in one["components"]} == versions
    second = await ok(
        await client.post(
            "/v1/assessments",
            json={
                **plan,
                "title": "Shorter plan",
                "test_ids": [ids[1]],
                "reviewed_versions": {ids[1]: versions[ids[1]]},
            },
        ),
        201,
    )
    assert second["id"] != one["id"] and second["total_minutes"] == items[1]["duration_min"]
    stored = await ok(await client.get("/v1/assessments/" + one["id"]))
    assert stored["components"] == one["components"] and stored["published_at"] is None
