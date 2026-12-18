"""The grader's outbox: ``tavan.attempt.scored`` is published after the score commits."""

from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_common.cloudevents import dumps, make_event, topic_of
from tavan_common.events import EVENTS
from tavan_common.graderdb import GraderOutbox


def emit(
    session: AsyncSession,
    *,
    source: str,
    type: str,
    subject: str,
    data: dict[str, Any],
    tenant_id: str | None,
) -> str:
    model = EVENTS.get(type)
    payload = (
        model.model_validate(data).model_dump(mode="json")
        if model is not None
        else jsonable_encoder(data)
    )
    event = make_event(type=type, source=source, subject=subject, data=payload, tenant_id=tenant_id)
    session.add(
        GraderOutbox(id=event["id"], topic=topic_of(type), key=subject, payload=dumps(event))
    )
    return str(event["id"])
