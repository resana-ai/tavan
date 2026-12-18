"""The grader process: consumes ``tavan.attempt.completed`` and the API's private grading requests,
scores, sweeps for lost events, retries judging that could not run, and relays its own outbox.

``python -m tavan_grader`` runs everything in one process (one Kafka consumer, one relay loop, the
sweep, the metrics endpoint); the nightly jobs are separate entrypoints (``tavan_grader.jobs.*``).
"""

import asyncio
import contextlib
import signal
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import structlog
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from tavan_common.cloudevents import loads
from tavan_common.graderdb import (
    Fingerprint,
    GraderProcessed,
    IntegrityReport,
    Score,
    ScoreRevision,
)
from tavan_common.logs import configure_logging
from tavan_grader import ai as ai_module
from tavan_grader import evidence as evidence_module
from tavan_grader import pipeline, relay
from tavan_grader.api_client import Api, HttpApi
from tavan_grader.db import SessionMaker, create_sessionmaker, system_session
from tavan_grader.settings import Settings, get_settings

log = structlog.get_logger()
CONSUMER = "tavan-grader"
GRADED = Counter("tavan_grader_attempts_total", "attempts graded", ["status"])
DURATION = Histogram(
    "tavan_grader_seconds", "time to grade one attempt", buckets=(0.05, 0.25, 1, 5, 15, 60)
)
TOPICS = ["tavan.attempt", "tavan-int.grading", "tavan-int.attempt"]


class Grader:
    def __init__(
        self,
        sessionmaker: SessionMaker,
        api: Api,
        ai: ai_module.EssayAi,
        evidence: evidence_module.EvidenceStore,
        settings: Settings,
    ) -> None:
        self.sessionmaker, self.api, self.ai, self.evidence, self.settings = (
            sessionmaker,
            api,
            ai,
            evidence,
            settings,
        )

    async def grade(self, attempt_id: str) -> pipeline.Graded | None:
        with DURATION.time():
            graded = await pipeline.grade_attempt(
                self.sessionmaker, self.api, self.ai, self.evidence, self.settings, attempt_id
            )
        if graded is not None:
            GRADED.labels(graded.score.status).inc()
        return graded

    async def erase(self, attempt_id: str) -> None:
        async with system_session(self.sessionmaker) as session:
            report = await session.get(IntegrityReport, attempt_id)
            if report is not None:
                await self.evidence.delete(f"integrity/{attempt_id}.json")
            for model in (Score, ScoreRevision, IntegrityReport, Fingerprint):
                await session.execute(delete(model).where(model.attempt_id == attempt_id))

    async def handle(self, raw: bytes) -> bool:
        """One CloudEvent; idempotent through ``processed_events``."""
        event = loads(raw)
        kind = event["type"]
        if kind not in {
            "tavan.attempt.completed",
            "tavan.grading.requested",
            "tavan.attempt.erased",
        }:
            return False
        async with system_session(self.sessionmaker) as session:
            inserted = await session.execute(
                insert(GraderProcessed)
                .values(id=event["id"], consumer=CONSUMER)
                .on_conflict_do_nothing()
                .returning(GraderProcessed.id)
            )
            if inserted.scalar_one_or_none() is None:
                return False
        attempt_id = event["data"]["attempt_id"]
        if kind == "tavan.attempt.erased":
            await self.erase(attempt_id)
        else:
            if event["data"].get("mode") == "practice":
                return False
            await self.grade(attempt_id)
        return True

    async def sweep(self) -> int:
        """Attempts that were submitted but never scored (a lost event), and judging that could not run."""
        done = 0
        for attempt_id in await self.api.unscored(self.settings.sweep_seconds):
            await self.grade(attempt_id)
            done += 1
        cutoff = datetime.now(UTC) - timedelta(seconds=self.settings.judge_retry_seconds)
        async with system_session(self.sessionmaker) as session:
            stuck = (
                await session.scalars(
                    select(Score.attempt_id)
                    .where(Score.pending_reasons.contains(["judge"]), Score.scored_at < cutoff)
                    .limit(50)
                )
            ).all()
        for attempt_id in stuck:
            await self.grade(attempt_id)
            done += 1
        return done


def _http(port: int, ready: threading.Event) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/metrics":
                body, kind, code = generate_latest(), CONTENT_TYPE_LATEST, 200
            elif self.path in {"/healthz", "/readyz"}:
                ok = self.path == "/healthz" or ready.is_set()
                body, kind, code = (b"ok" if ok else b"starting"), "text/plain", 200 if ok else 503
            else:
                body, kind, code = b"not found", "text/plain", 404
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # noqa: S104 — pod port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def consume(grader: Grader, stop: asyncio.Event) -> None:  # pragma: no cover - needs Kafka
    from aiokafka import AIOKafkaConsumer

    settings = grader.settings
    if settings.kafka_bootstrap is None:
        log.warning("consumer_disabled", reason="TAVAN_GRADER_KAFKA_BOOTSTRAP is not set")
        await stop.wait()
        return
    consumer = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=settings.kafka_bootstrap,
        group_id=CONSUMER,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        while not stop.is_set():
            batch = await consumer.getmany(timeout_ms=500, max_records=50)
            for records in batch.values():
                for record in records:
                    try:
                        await grader.handle(record.value)
                    except Exception:
                        log.exception("event_failed", offset=record.offset)
            if batch:
                await consumer.commit()
    finally:
        await consumer.stop()


async def sweep_loop(grader: Grader, stop: asyncio.Event) -> None:  # pragma: no cover
    while not stop.is_set():
        try:
            await grader.sweep()
        except Exception:
            log.exception("sweep_failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=grader.settings.sweep_seconds)


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    grader = Grader(
        sessionmaker,
        HttpApi(settings),
        ai_module.build(settings),
        evidence_module.build(settings),
        settings,
    )
    ready = threading.Event()
    _http(settings.metrics_port, ready)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    ready.set()
    import anyio

    relay_stop = anyio.Event()

    async def run_relay() -> None:
        await relay.run(sessionmaker, relay_stop)

    tasks = [
        asyncio.create_task(consume(grader, stop)),
        asyncio.create_task(sweep_loop(grader, stop)),
        asyncio.create_task(run_relay()),
    ]
    await stop.wait()
    relay_stop.set()
    await asyncio.gather(*tasks, return_exceptions=True)
    await grader.api.aclose()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
