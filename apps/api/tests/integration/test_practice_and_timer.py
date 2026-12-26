"""Practice, the player's contract (versioned saves, server timer with disconnect credit, one device
at a time) and the scheduled jobs around them."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api import clock
from tests.conftest import ALL_SCOPES
from tests.integration.conftest import bearer, ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def start_practice(
    client: AsyncClient, as_user: Any, test: str = "python-basic", **extra: Any
) -> dict[str, Any]:
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    return await ok(
        await client.post(
            "/v1/practice-attempts",
            json={"test": test, **extra},
            headers={"X-Tavan-Device": "dev-a"},
        ),
        201,
    )


async def test_practice_attempt_has_no_answer_keys_and_scores_on_the_spot(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    started = await start_practice(client, as_user)
    attempt_id, token = started["attempt"]["id"], started["token"]
    assert started["attempt"]["mode"] == "practice" and started["attempt"]["deadline_at"] is None
    assert started["attempt"]["submitted_at"] is None
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["total_items"] >= 2 and view["sections"][0]["item_count"] >= 2
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token))
    )
    assert bundle["items"] and all(
        {"id", "version", "type", "body_md", "options"} <= set(i) for i in bundle["items"]
    )
    assert (
        "correct" not in str(bundle)
        and "answer_key" not in str(bundle)
        and "explanation" not in str(bundle)
    )
    first = next(i for i in bundle["items"] if i["options"])
    saved = await ok(
        await anon.put(
            f"/v1/attempts/{attempt_id}/responses/{first['id']}",
            json={"answer": {"choice_ids": [first["options"][0]["id"]]}},
            headers={**bearer(token), "If-Match": '"0"'},
        )
    )
    assert saved["version"] == 1 and saved["time_remaining_s"] is None
    stale = await anon.put(
        f"/v1/attempts/{attempt_id}/responses/{first['id']}",
        json={"answer": {"choice_ids": ["b"]}},
        headers={**bearer(token), "If-Match": '"0"'},
    )
    assert stale.status_code == 412 and stale.json()["type"].endswith("/response-version-conflict")
    again = await ok(
        await anon.put(
            f"/v1/attempts/{attempt_id}/responses/{first['id']}",
            json={"answer": {"choice_ids": ["b"]}},
            headers={**bearer(token), "If-Match": '"1"'},
        )
    )
    assert again["version"] == 2
    feedback = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/feedback/{first['id']}", headers=bearer(token))
    )
    assert feedback["explanation_md"] and feedback["correct"] in (0.0, 1.0)
    done = await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(token)))
    assert done["status"] == "scored"
    receipt = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert receipt["submitted_at"]
    clock.travel(timedelta(minutes=1))
    twice = await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(token)))
    replayed = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert replayed["submitted_at"] == receipt["submitted_at"]
    late = await anon.put(
        f"/v1/attempts/{attempt_id}/responses/{first['id']}",
        json={"answer": {"choice_ids": ["a"]}},
        headers={**bearer(token), "If-Match": '"2"'},
    )
    assert late.status_code == 409, "an answer after the end is refused, not an error of ours"
    assert late.json()["code"] == "attempt_not_active"
    assert late.json()["status"] == 409
    assert late.json()["attempt_status"] != "in_progress"
    assert twice["status"] == "scored"  # idempotent
    result = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(token)))
    assert result["official"] is False and result["practice"]["official"] is False
    assert result["practice"]["answered"] == 1
    assert result["practice"]["total"] == view["total_items"]
    assert result["practice"]["total"] - result["practice"]["answered"] >= 1
    assert result["practice"]["calibrated"] is False


async def test_practice_questions_never_come_from_the_exam_pool(
    client: AsyncClient, as_user: Any, library: dict[str, int], app: Any
) -> None:
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.attempts import Attempt
    from tavan_api.models.content import Item

    started = await start_practice(client, as_user)
    async with system_session(app.state.sessionmaker) as session:
        attempt = await session.get(Attempt, started["attempt"]["id"])
        assert attempt is not None
        pools = set(
            (
                await session.scalars(
                    select(Item.pool).where(Item.id.in_([p["item_id"] for p in attempt.plan]))
                )
            ).all()
        )
    assert pools == {"practice"}


async def test_free_practice_is_five_a_month(
    client: AsyncClient, as_user: Any, library: dict[str, int]
) -> None:
    for _ in range(5):
        await start_practice(client, as_user)
    over = await client.post(
        "/v1/practice-attempts", json={"test": "python-basic"}, headers={"X-Tavan-Device": "dev-a"}
    )
    assert over.status_code == 402 and over.json()["type"].endswith("/quota-exceeded")
    entitlements = await ok(await client.get("/v1/me/entitlements"))
    assert entitlements["practice"]["remaining"] == 0


async def test_disconnect_credit_moves_the_deadline_up_to_ten_minutes(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    platform: Any,
) -> None:
    started = await start_practice(client, as_user, simulate_exam=True)
    attempt_id, token = started["attempt"]["id"], started["token"]
    deadline = started["attempt"]["deadline_at"]
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/heartbeat", headers=bearer(token)))
    clock.travel(timedelta(minutes=5))  # a five-minute outage
    beat = await ok(await anon.post(f"/v1/attempts/{attempt_id}/heartbeat", headers=bearer(token)))
    assert 280 <= beat["disconnect_credit_s"] <= 295  # five minutes less the normal 10 s interval
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["deadline_at"] > deadline
    clock.travel(
        timedelta(minutes=30)
    )  # a half-hour outage: the credit stops at ten minutes in all
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/heartbeat", headers=bearer(token)))
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["disconnect_credit_s"] == 600


async def test_offline_queue_is_flushed_after_the_credit_and_nothing_is_lost(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    started = await start_practice(client, as_user, simulate_exam=True)
    attempt_id, token = started["attempt"]["id"], started["token"]
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token))
    )
    items = bundle["items"][:3]
    clock.travel(timedelta(minutes=4))  # offline: the player queued three saves
    for item in items:  # the first request after reconnecting is the queued save, not a heartbeat
        saved = await ok(
            await anon.put(
                f"/v1/attempts/{attempt_id}/responses/{item['id']}",
                json={"answer": {"choice_ids": ["a"]}, "queued_offline": True},
                headers={**bearer(token), "If-Match": '"0"'},
            )
        )
        assert saved["version"] == 1
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["answered"] == 3 and view["disconnect_credit_s"] > 200


async def test_saving_after_the_deadline_submits_the_saved_answers(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    started = await start_practice(client, as_user, simulate_exam=True)
    attempt_id, token = started["attempt"]["id"], started["token"]
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token))
    )
    item = bundle["items"][0]
    await ok(
        await anon.put(
            f"/v1/attempts/{attempt_id}/responses/{item['id']}",
            json={"answer": {"choice_ids": ["a"]}},
            headers={**bearer(token), "If-Match": '"0"'},
        )
    )
    clock.travel(
        timedelta(hours=2)
    )  # far past a 40-minute exam; the heartbeat credit is capped at ten minutes
    late = await anon.put(
        f"/v1/attempts/{attempt_id}/responses/{item['id']}",
        json={"answer": {"choice_ids": ["b"]}},
        headers={**bearer(token), "If-Match": '"1"'},
    )
    assert late.status_code == 409 and late.json()["type"].endswith("/attempt-deadline-passed")
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["status"] == "scored"


async def test_one_device_at_a_time_with_a_continuation_code(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    started = await start_practice(client, as_user)
    attempt_id, token = started["attempt"]["id"], started["token"]
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token, "dev-a"))
    )
    item = bundle["items"][0]
    await ok(
        await anon.put(
            f"/v1/attempts/{attempt_id}/responses/{item['id']}",
            json={"answer": {"choice_ids": ["a"]}},
            headers={**bearer(token, "dev-a"), "If-Match": '"0"'},
        )
    )
    stranger = await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token, "dev-b"))
    assert stranger.status_code == 409 and stranger.json()["type"].endswith(
        "/device-session-locked"
    )
    code = await ok(
        await anon.post(f"/v1/attempts/{attempt_id}/resume-codes", headers=bearer(token, "dev-a")),
        201,
    )
    wrong = await anon.post(
        "/v1/attempts/resume",
        json={"attempt_id": attempt_id, "code": "000000"},
        headers={"X-Tavan-Device": "dev-b"},
    )
    assert wrong.status_code == 401
    resumed = await ok(
        await anon.post(
            "/v1/attempts/resume",
            json={"attempt_id": attempt_id, "code": code["code"]},
            headers={"X-Tavan-Device": "dev-b"},
        )
    )
    new_token = resumed["token"]
    saved = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(new_token, "dev-b"))
    )
    assert saved["saved"][item["id"]]["version"] == 1  # nothing lost
    old = await anon.put(
        f"/v1/attempts/{attempt_id}/responses/{item['id']}",
        json={"answer": {"choice_ids": ["b"]}},
        headers={**bearer(token, "dev-a"), "If-Match": '"1"'},
    )
    assert old.status_code == 409 and old.json()["type"].endswith("/device-session-locked")
    reuse = await anon.post(
        "/v1/attempts/resume",
        json={"attempt_id": attempt_id, "code": code["code"]},
        headers={"X-Tavan-Device": "dev-c"},
    )
    assert reuse.status_code == 401  # a code works once


async def test_auto_submit_job_closes_expired_attempts_within_two_minutes(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    platform: Any,
) -> None:
    from tavan_api.jobs import registry

    started = await start_practice(client, as_user, simulate_exam=True)
    attempt_id, token = started["attempt"]["id"], started["token"]
    clock.travel(timedelta(minutes=40, seconds=30))
    assert (await registry.auto_submit(app.state.sessionmaker, platform))[
        "submitted"
    ] == 0  # still inside the 60 s grace
    clock.travel(timedelta(seconds=45))
    assert (await registry.auto_submit(app.state.sessionmaker, platform))["submitted"] == 1
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    assert view["status"] == "scored"


async def test_pause_and_resume_practice_and_abandon_after_a_week(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    platform: Any,
) -> None:
    from tavan_api.jobs import registry

    started = await start_practice(client, as_user)
    attempt_id, token = started["attempt"]["id"], started["token"]
    paused = await ok(await anon.post(f"/v1/attempts/{attempt_id}/pause", headers=bearer(token)))
    assert paused["status"] == "paused"
    resumed = await ok(await anon.post(f"/v1/attempts/{attempt_id}/resume", headers=bearer(token)))
    assert resumed["status"] == "in_progress"
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/pause", headers=bearer(token)))
    clock.travel(timedelta(days=8))
    assert (await registry.abandon_practice(app.state.sessionmaker, platform))["abandoned"] == 1
