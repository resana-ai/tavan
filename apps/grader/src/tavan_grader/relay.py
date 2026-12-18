"""Publish the grader's committed outbox rows to Kafka, in order."""

import signal
from typing import Protocol

import anyio
import structlog
from sqlalchemy import func, select

from tavan_common.graderdb import GraderOutbox
from tavan_common.logs import configure_logging
from tavan_grader.db import SessionMaker, create_sessionmaker, system_session
from tavan_grader.settings import get_settings

log = structlog.get_logger()


class Producer(Protocol):
    async def send_and_wait(
        self, topic: str, value: bytes, key: bytes, headers: list[tuple[str, bytes]]
    ) -> object: ...


async def relay_once(sessionmaker: SessionMaker, producer: Producer, batch: int = 200) -> int:
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(GraderOutbox)
                .where(GraderOutbox.published_at.is_(None))
                .order_by(GraderOutbox.created_at, GraderOutbox.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for event in rows:
            await producer.send_and_wait(
                event.topic,
                value=event.payload,
                key=event.key.encode(),
                headers=[("content-type", b"application/cloudevents+json")],
            )
            event.published_at = func.now()
    return len(rows)


async def run(
    sessionmaker: SessionMaker, stop: anyio.Event
) -> None:  # pragma: no cover - needs Kafka
    from aiokafka import AIOKafkaProducer

    settings = get_settings()
    if settings.kafka_bootstrap is None:
        return
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap, enable_idempotence=True, acks="all"
    )
    await producer.start()
    try:
        while not stop.is_set():
            if await relay_once(sessionmaker, producer) == 0:
                with anyio.move_on_after(0.5):
                    await stop.wait()
    finally:
        await producer.stop()


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    stop = anyio.Event()
    async with anyio.create_task_group() as tg:

        async def watch() -> None:
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                async for _ in signals:
                    stop.set()
                    return

        tg.start_soon(watch)
        await run(sessionmaker, stop)
        tg.cancel_scope.cancel()
    await engine.dispose()


if __name__ == "__main__":
    anyio.run(main)
