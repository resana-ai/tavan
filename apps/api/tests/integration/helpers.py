"""Test helpers: answer a paper like a candidate would, with the key read straight from the database
(the one place tests may look at it), and read what the outbox published."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from tavan_api.db import system_session
from tavan_api.models.attempts import Attempt
from tavan_api.models.content import Item
from tavan_api.models.platform import OutboxEvent
from tavan_api.services.common import open_secret
from tavan_common import selection
from tavan_common.cloudevents import loads
from tests.integration.conftest import bearer, ok


async def keys_of(app: Any, attempt_id: str) -> dict[str, dict[str, Any]]:
    """item id → {key, type, values} for one attempt."""
    out: dict[str, dict[str, Any]] = {}
    async with system_session(app.state.sessionmaker) as session:
        attempt = await session.get(Attempt, attempt_id)
        assert attempt is not None
        for entry in attempt.plan:
            item = await session.get(Item, (entry["item_id"], int(entry["item_version"])))
            assert item is not None
            key = open_secret(item.tenant_id, item.answer_key_enc) if item.answer_key_enc else None
            values = selection.instantiate(item.params, int(entry["seed"]), item.id)
            if key and "formula" in key:
                key = {**key, "value": selection.evaluate(key["formula"], values)}
            out[item.id] = {"key": key, "type": item.type}
    return out


def answer_for(kind: str, key: dict[str, Any] | None, *, right: bool) -> dict[str, Any] | None:
    if kind in {"mcq_single", "mcq_multi"} and key:
        return {"choice_ids": key["correct"] if right else ["zzz"]}
    if kind == "numeric" and key:
        return {"value": str(key["value"] if right else -1)}
    if kind == "short" and key:
        return {"text": key["accepted"][0] if right else "نادرست"}
    if kind == "essay":
        return {
            "text": "با سلام و احترام، لطفاً گزارش ماهانه‌ی فروش را تا پایان هفته ارسال بفرمایید. مراتب را به استحضار می‌رساند. با تشکر."
        }
    return None


async def answer_all(
    anon: AsyncClient,
    app: Any,
    attempt_id: str,
    token: str,
    *,
    right: bool = True,
    device: str = "dev-a",
    skip_types: tuple[str, ...] = (),
) -> int:
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token, device)))
    keys = await keys_of(app, attempt_id)
    saved = 0
    for section in view["sections"]:
        bundle = await ok(
            await anon.get(
                f"/v1/attempts/{attempt_id}/sections/{section['index']}",
                headers=bearer(token, device),
            )
        )
        for item in bundle["items"]:
            info = keys[item["id"]]
            if info["type"] in skip_types:
                continue
            answer = answer_for(info["type"], info["key"], right=right)
            if answer is None:
                continue
            await ok(
                await anon.put(
                    f"/v1/attempts/{attempt_id}/responses/{item['id']}",
                    json={"answer": answer},
                    headers={**bearer(token, device), "If-Match": '"0"'},
                )
            )
            saved += 1
    return saved


async def published(
    app: Any, event_type: str | None = None, *, grader: Any = None
) -> list[dict[str, Any]]:
    """CloudEvents queued by the API (and, if given, by the grader) in order."""
    from tavan_common.graderdb import GraderOutbox

    events: list[dict[str, Any]] = []
    async with system_session(app.state.sessionmaker) as session:
        events += [
            loads(r.payload) | {"_topic": r.topic}
            for r in (
                await session.scalars(
                    select(OutboxEvent).order_by(OutboxEvent.created_at, OutboxEvent.id)
                )
            ).all()
        ]
    if grader is not None:
        async with system_session(app.state.sessionmaker) as session:
            events += [
                loads(r.payload) | {"_topic": r.topic}
                for r in (
                    await session.scalars(select(GraderOutbox).order_by(GraderOutbox.created_at))
                ).all()
            ]
    return [e for e in events if event_type is None or e["type"] == event_type]


async def pump(app: Any, grading: Any, platform: Any, rounds: int = 4) -> None:
    """Deliver the events the way Kafka would: API events to the grader, the grader's to the API."""
    from tavan_api.events.consumer import handle
    from tavan_api.events.handlers import HANDLERS
    from tavan_common.graderdb import GraderOutbox

    for _ in range(rounds):
        async with system_session(app.state.sessionmaker) as session:
            api_events = (
                await session.scalars(
                    select(OutboxEvent).order_by(OutboxEvent.created_at, OutboxEvent.id)
                )
            ).all()
            raw_api = [(r.topic, r.payload) for r in api_events]
            grader_events = (
                await session.scalars(select(GraderOutbox).order_by(GraderOutbox.created_at))
            ).all()
            raw_grader = [r.payload for r in grader_events]
        for topic, payload in raw_api:
            if topic in {"tavan.attempt", "tavan-int.grading", "tavan-int.attempt"}:
                await grading.handle(payload)
        for payload in raw_grader:
            await handle(app.state.sessionmaker, platform, HANDLERS, payload)
