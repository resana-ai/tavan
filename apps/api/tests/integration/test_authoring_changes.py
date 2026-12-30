"""Check what authors can safely change after a question has already been reviewed."""

import pytest

from tavan_api.db import system_session
from tavan_api.models.content import Item, RoleTemplate
from tavan_api.models.content import Test as Exam
from tavan_api.models.content import TestVersion as ExamVersion
from tavan_api.services import items
from tavan_api.services.common import LIBRARY
from tavan_common.graderdb import ItemStat, Score
from tests.integration.conftest import ok
from tests.integration.helpers import published
from tests.integration.test_review_handoffs import paper

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_editing_a_reviewed_programming_task_keeps_the_previous_hidden_cases(
    app, client, as_user
):
    path = "/v1/items"
    old = [{"input": "8", "expected": "16"}]
    changed = [{"input": "9", "expected": "18"}]
    text = "Double the number in the first row."
    for kind, coding, code in [
        ("code", {"languages": []}, "validation_error"),
        ("code", {"languages": ["python"]}, "key_required"),
        ("sql", {"hidden_tests": old}, "validation_error"),
    ]:
        missing = await client.post(path, json={"body_md": text, "type": kind, "coding": coding})
        assert missing.status_code == 422 and missing.json()["code"] == code
    assert (await ok(await client.get(path)))["total"] == 0
    row = await ok(
        await client.post(
            path,
            json={
                "body_md": text,
                "lang": "en",
                "type": "code",
                "coding": {
                    "languages": ["python"],
                    "sample_tests": [{"input": "3", "expected": "6"}],
                    "hidden_tests": old,
                    "limits": {"time_ms": 1000},
                },
            },
        ),
        201,
    )
    question = path + "/" + row["id"]
    assert row["coding"]["hidden_tests"] == old
    assert (await client.post(question + "/approve", json={})).status_code == 409
    await ok(await client.post(question + "/submit-review"))
    assert (await client.post(question + "/submit-review")).status_code == 409
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    as_user("usr_reviewer")
    rejected = await ok(
        await client.post(question + "/reject", json={"reason": "Mention the output format"})
    )
    assert rejected["status"] == "draft"
    assert rejected["bias_flags"] == [{"code": "rejected", "message": "Mention the output format"}]
    as_user()
    draft = await ok(
        await client.patch(
            question, json={"body_md": text + " Return one integer."}, headers={"If-Match": '"1"'}
        )
    )
    assert not draft["bias_flags"] and draft["version"] == 1
    await ok(await client.post(question + "/submit-review"))
    as_user("usr_reviewer")
    approved = await ok(await client.post(question + "/approve", json={}))
    assert approved["status"] == "active" and "coding" not in approved
    as_user()
    patch = {"coding": {"hidden_tests": changed, "limits": {"time_ms": 2000}}}
    next_version = await ok(await client.patch(question, json=patch, headers={"If-Match": '"1"'}))
    assert next_version["version"] == 2 and next_version["status"] == "draft"
    assert next_version["coding"] == {**row["coding"], **patch["coding"]}
    assert not next_version["reviewed_by"]
    assert (
        await client.patch(question, json=patch, headers={"If-Match": '"1"'})
    ).status_code == 412
    active = await ok(
        await client.get(path, params={"type": "code", "status": "active", "q": "Double"})
    )
    (previous,) = active["items"]
    assert previous["version"] == 1 and "key" not in previous and "coding" not in previous
    async with system_session(app.state.sessionmaker) as db:
        first = await db.get(Item, (row["id"], 1))
        assert first is not None
        task = await items.task_of(db, first)
        public = items.public_view(first, task=task)
        assert "hidden_tests" not in public["coding"]
        assert public["coding"]["limits"] == {"time_ms": 1000}
        assert items.public_view(first, task=task, reveal=True)["coding"]["hidden_tests"] == old


async def test_images_choice_corrections_and_statistics_follow_the_selected_question(
    app, client, platform
):
    row = {
        "body_md": "Which row has the highest count?",
        "type": "mcq_single",
        "options": [{"id": "a", "text_md": "April"}, {"id": "b", "text_md": "May"}],
        "attachments": [{"id": "fil_chart"}],
        "key": {"correct": ["a"]},
    }
    for invalid, code in [
        (row, "alt_text_required"),
        ({**row, "key": {"correct": ["a", "b"]}}, "key_required"),
        ({"body_md": "How many rows?", "type": "numeric"}, "key_required"),
        ({"body_md": "Which month comes first?", "type": "short"}, "key_required"),
    ]:
        bad = await client.post("/v1/items", json=invalid)
        assert bad.status_code == 422 and bad.json()["code"] == code
    created = await ok(
        await client.post("/v1/items", json={**row, "alt_text": "April 10, May 14"}), 201
    )
    path = "/v1/items/" + created["id"]
    headers = {"If-Match": '"1"'}
    options = [{"id": "b", "text_md": "May"}, {"id": "c", "text_md": "Neither"}]
    for invalid in [{"alt_text": " "}, {"options": options}]:
        assert (await client.patch(path, json=invalid, headers=headers)).status_code == 422
    assert (await ok(await client.get(path)))["options"] == row["options"]
    patched = await ok(
        await client.patch(
            path, json={"options": options, "key": {"correct": ["b"]}}, headers=headers
        )
    )
    assert patched["key"] == {"correct": ["b"]} and patched["options"] == options

    async def feedback(prompt, data):
        assert prompt == "prompts/tavan/bias-lint" and "Neither" in data["text"]
        return {"findings": [None, {"message": "Explain the table", "excerpt": "x" * 100}]}

    platform.ai = feedback
    report = await ok(await client.post(path + "/bias-lint", json={"locale": "en"}))
    (finding,) = [row for row in report["findings"] if row.get("source") == "model"]
    assert finding["excerpt"] == "x" * 40 and finding["message_en"] == "Explain the table"
    assert (await ok(await client.get(path)))["status"] == "draft"

    async with system_session(app.state.sessionmaker) as db:
        db.add(
            ItemStat(
                item_id=created["id"],
                tenant_id="org_acme",
                version=1,
                n=29,
                option_dist={"b": 24, "c": 5},
                p_value=0.8,
                point_biserial=0.4,
            )
        )
    before = await ok(await client.get(path + "/stats"))
    assert (
        before["answers"] == 29 and not before["available"] and "option_distribution" not in before
    )
    async with system_session(app.state.sessionmaker) as db:
        entry = await db.get(ItemStat, (created["id"], 1))
        assert entry is not None
        entry.n = 30
        entry.option_dist = {"b": 24, "c": 6}
    current = await ok(await client.get(path + "/stats"))
    assert current["answers"] == 30 and current["available"]
    assert current["option_distribution"] == {"b": 24, "c": 6}
    for _ in range(2):
        assert (await ok(await client.post(path + "/retire")))["status"] == "retired"
    events = await published(app, "core.audit.recorded")
    assert [row["data"]["action"] for row in events].count("item.retired") == 1


async def test_requesting_rescoring_queues_only_the_current_workspace_scored_employer_papers(
    app, client, frozen_clock
):
    item = await ok(
        await client.post(
            "/v1/items",
            json={"body_md": "What is three plus five?", "type": "numeric", "key": {"value": 8}},
        ),
        201,
    )
    path = f"/v1/items/{item['id']}/rescore"
    assert (await ok(await client.post(path)))["attempts_queued"] == 0
    async with system_session(app.state.sessionmaker) as db:
        for key, tenant, mode, scored in [
            ("finished", "org_acme", "employer", True),
            ("waiting", "org_acme", "employer", False),
            ("elsewhere", "org_other", "employer", True),
            ("practice", "org_acme", "practice", True),
        ]:
            attempt = paper(frozen_clock)
            attempt.id, attempt.tenant_id, attempt.mode = key, tenant, mode
            attempt.plan = [{"item_id": item["id"], "item_version": 1}]
            if scored:
                db.add(Score(attempt_id=key, tenant_id=tenant, mode=mode))
            else:
                attempt.status = "submitted"
            db.add(attempt)
    job = await ok(await client.post(path))
    assert job == {"item_id": item["id"], "attempts_queued": 1}
    (event,) = await published(app, "tavan.grading.requested")
    assert event["data"] == {"attempt_id": "finished", "reason": "key_corrected:" + item["id"]}
    assert (await client.post("/v1/items/missing/rescore")).status_code == 404


async def test_role_template_fills_the_time_available_but_explicit_revisions_are_never_trimmed(
    app, client
):
    async with system_session(app.state.sessionmaker) as db:
        for skill, duration in [
            ("forecast", 20),
            ("math", 10),
            ("table", 10),
            ("unfinished", None),
        ]:
            db.add(
                Exam(
                    id=skill,
                    tenant_id=LIBRARY,
                    slug=skill,
                    title_fa=skill,
                    title_en=skill,
                    skill_id=skill,
                    level="basic",
                    status="active",
                    has_coding=skill == "table",
                )
            )
            if duration:
                db.add(
                    ExamVersion(
                        test_id=skill,
                        tenant_id=LIBRARY,
                        version=1,
                        blueprint={},
                        duration_min=duration,
                    )
                )
        db.add(
            RoleTemplate(
                id="analyst",
                tenant_id=LIBRARY,
                title_fa="تحلیلگر",
                title_en="Analyst",
                skill_ids=["math"],
                components=[{"test_id": "forecast"}, {"skill_id": "math"}, {"test_id": "table"}],
            )
        )
    endpoint = "/v1/assessments"

    async def start(**data: object):
        return await client.post(endpoint, json={"title": "Analyst exercise", **data})

    assert (await start(role_template_id="missing")).status_code == 404
    assert (await start(test_ids=["missing"])).status_code == 422
    explicit = await start(
        test_ids=["forecast", "math"], reviewed_versions={"forecast": 1, "math": 1}, max_minutes=10
    )
    assert explicit.status_code == 422 and explicit.json()["code"] == "plan_over_budget"
    created = await start(role_template_id="analyst", test_ids=["math"], max_minutes=30)
    view = await ok(created, 201)
    assert view["total_minutes"] == 30 and [c["test_id"] for c in view["components"]] == [
        "forecast",
        "math",
    ]
    path = created.headers["Location"]
    headers = {"If-Match": created.headers["ETag"]}
    test = {"id": "c1", "kind": "library", "test_id": "table"}
    for components in [
        [test, test],
        [{**test, "test_id": "missing"}],
        [{**test, "test_id": "unfinished"}],
        [{"id": "c1", "kind": "items"}],
        [{"id": "c1", "kind": "items", "item_id": "missing"}],
        [{**test, "minutes": 180}, {**test, "id": "c2", "test_id": "math"}],
    ]:
        response = await client.patch(path, json={"components": components}, headers=headers)
        assert response.status_code == 422 and response.json()["code"] == "invalid_component"
    assert (
        await client.patch(path, json={"settings": {"ai_policy": "unknown"}}, headers=headers)
    ).status_code == 422
    assert (await ok(await client.get(path)))["components"] == view["components"]
    changed = await ok(await client.patch(path, json={"components": [test]}, headers=headers))
    assert changed["total_minutes"] == 10 and changed["components"][0]["has_coding"]
    assert changed["status"] == "draft" and not changed["published_at"]
