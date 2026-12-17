"""Emit events inside the business transaction. Payloads carry ids and status enums only."""

from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.models.platform import OutboxEvent
from tavan_api.settings import get_settings
from tavan_common.cloudevents import dumps, make_event, topic_of
from tavan_common.events import EVENTS

AUDIT_TOPIC = "core.audit.ingest"


PRIVATE_PREFIX = "tavan-int."  # private topics between tavan-api and tavan-grader (README §7)


def emit(
    session: AsyncSession,
    *,
    type: str,
    subject: str,
    data: dict[str, Any],
    tenant_id: str | None,
    private: bool = False,
) -> str:
    """Queue an event (``tavan.<entity>.<verb>``); published after commit by the relay. ``private``
    events go to ``tavan-int.<entity>`` and are not part of the public contract."""
    model = EVENTS.get(type)
    # public events are validated against their schema: a stray field (a name, a score) fails here
    payload = (
        model.model_validate(data).model_dump(mode="json")
        if model is not None
        else jsonable_encoder(data)
    )
    event = make_event(
        type=type,
        source=str(get_settings().public_url).rstrip("/"),
        subject=subject,
        data=payload,
        tenant_id=tenant_id,
    )
    topic = f"{PRIVATE_PREFIX}{type.split('.')[1]}" if private else topic_of(type)
    session.add(OutboxEvent(id=event["id"], topic=topic, key=subject, payload=dumps(event)))
    return str(event["id"])


def audit(
    session: AsyncSession,
    *,
    tenant_id: str | None,
    actor: str,
    action: str,
    target: str,
    agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append to Core's tamper-evident audit log (``core.audit.ingest``).

    ``details`` must hold no personal data.
    """
    event = make_event(
        type="core.audit.recorded",
        source=str(get_settings().public_url).rstrip("/"),
        subject=target,
        data={
            "actor": actor,
            "agent": agent,
            "action": action,
            "target": target,
            "details": jsonable_encoder(details or {}),
        },
        tenant_id=tenant_id,
    )
    session.add(OutboxEvent(id=event["id"], topic=AUDIT_TOPIC, key=target, payload=dumps(event)))
