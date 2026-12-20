"""The queue consumer: reads run requests from the Redis stream (``tavan:runs``), executes them in
the jail, stores the result under ``tavan:run:<id>`` and announces it on the channel of the same
name (the API streams it to the candidate over SSE).

At-least-once: a request is acknowledged only after its result is stored; a request left pending by
a crashed replica is claimed again after 45 s. Running a request twice is harmless (same result).
"""

import asyncio
import json
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import structlog
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from redis.asyncio import Redis

from tavan_common.logs import configure_logging
from tavan_common.runs import (
    GROUP,
    RESULT_PREFIX,
    RESULT_TTL_SECONDS,
    STREAM,
    RunRequest,
    RunResult,
)
from tavan_sandbox.executor import execute
from tavan_sandbox.jail import UidPool, missing_protection
from tavan_sandbox.languages import warm_go_cache
from tavan_sandbox.settings import Settings, get_settings

ALIVE_KEY = "tavan:sandbox:alive"
log = structlog.get_logger()
RUNS = Counter(
    "tavan_sandbox_runs_total",
    "executions by language, mode and verdict",
    ["language", "mode", "verdict"],
)
DURATION = Histogram(
    "tavan_sandbox_run_seconds",
    "wall time of one run",
    buckets=(0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 30),
)
QUEUE = Gauge("tavan_sandbox_queue_length", "requests waiting in the stream")
READY = threading.Event()


def _serve_http(port: int, ready: threading.Event) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/metrics":
                body, kind, code = generate_latest(), CONTENT_TYPE_LATEST, 200
            elif self.path in {"/healthz", "/livez", "/readyz"}:
                ok = self.path != "/readyz" or ready.is_set()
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


def run_one(raw: str, settings: Settings, uids: UidPool) -> RunResult:
    request = RunRequest.model_validate_json(raw)
    started = time.monotonic()
    try:
        result = execute(request, settings, uids)
    except Exception as exc:  # an infrastructure fault is never the candidate's verdict
        log.exception("run_failed", run_id=request.run_id)
        result = RunResult(
            run_id=request.run_id, mode=request.mode, status="error", error=type(exc).__name__
        )
    DURATION.observe(time.monotonic() - started)
    RUNS.labels(
        request.language.value,
        request.mode,
        (result.verdict.value if result.verdict else result.status),
    ).inc()
    return result


async def handle(
    redis: Redis, entry_id: str, fields: dict[str, str], settings: Settings, uids: UidPool
) -> None:
    raw = fields.get("payload", "")
    try:
        run_id = json.loads(raw)["run_id"]
    except ValueError, KeyError, TypeError:
        await redis.xack(STREAM, GROUP, entry_id)  # unreadable: nothing to answer
        return
    result = await asyncio.to_thread(run_one, raw, settings, uids)
    payload = result.model_dump_json()
    await redis.set(f"{RESULT_PREFIX}{run_id}", payload, ex=RESULT_TTL_SECONDS)
    await redis.publish(f"{RESULT_PREFIX}{run_id}", payload)
    await redis.xack(STREAM, GROUP, entry_id)
    await redis.xdel(STREAM, entry_id)


async def consume(settings: Settings, stop: asyncio.Event) -> None:
    assert settings.redis_url is not None  # noqa: S101
    redis: Redis = Redis.from_url(str(settings.redis_url), decode_responses=True)
    uids = UidPool(settings.uid_base, settings.concurrency * 2 + 2)
    try:
        await redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except Exception as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    slots = asyncio.Semaphore(settings.concurrency)
    tasks: set[asyncio.Task[None]] = set()
    READY.set()
    while not stop.is_set():
        QUEUE.set(await redis.xlen(STREAM))
        await redis.set(ALIVE_KEY, settings.consumer_name, ex=15)  # the API's "sandbox is up" probe
        await slots.acquire()
        slots.release()
        free = settings.concurrency - len(tasks)
        if free <= 0:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            continue
        claimed = await redis.xautoclaim(
            STREAM, GROUP, settings.consumer_name, min_idle_time=45_000, start_id="0-0", count=free
        )
        entries = list(claimed[1]) if claimed and len(claimed) > 1 else []
        if not entries:
            fresh: Any = await redis.xreadgroup(
                GROUP, settings.consumer_name, {STREAM: ">"}, count=free, block=1000
            )
            entries = [e for _, items in (fresh or []) for e in items]
        for entry_id, fields in entries:

            async def job(entry_id: str = entry_id, fields: dict[str, str] = fields) -> None:
                async with slots:
                    await handle(redis, entry_id, fields, settings, uids)

            task = asyncio.create_task(job())
            tasks.add(task)
            task.add_done_callback(tasks.discard)
    if tasks:
        await asyncio.wait(tasks, timeout=15)
    await redis.aclose()


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.redis_url is None:
        log.warning("sandbox_disabled", reason="TAVAN_SANDBOX_REDIS_URL is not set")
        return
    if reason := missing_protection(settings):
        # no code runs, and the API answers "unavailable": nothing ever says this worker is alive
        log.error("sandbox_refuses_to_start", reason=reason)
        raise SystemExit(2)
    log.info("sandbox_start", isolation=settings.isolation, concurrency=settings.concurrency)
    await asyncio.to_thread(warm_go_cache, settings.go_cache_dir)
    _serve_http(settings.metrics_port, READY)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    await consume(settings, stop)


if __name__ == "__main__":
    asyncio.run(main())
