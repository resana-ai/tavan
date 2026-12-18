"""The dev scheduler: runs every job on its own interval in one process (local stack, compose).
In Kubernetes each job is a CronJob instead (``deploy/helm/tavan/values.yaml``)."""

import asyncio
import contextlib
import signal
import time

import structlog

from tavan_api.db import create_sessionmaker
from tavan_api.jobs.registry import JOBS
from tavan_api.main import build_platform
from tavan_api.settings import get_settings
from tavan_common.logs import configure_logging

log = structlog.get_logger()


async def main() -> None:  # pragma: no cover - a long-running loop
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    log.info("scheduler_started", jobs=[spec.name for spec in JOBS])
    next_at = {spec.name: 0.0 for spec in JOBS}
    while not stop.is_set():
        now = time.monotonic()
        for spec in JOBS:
            if now >= next_at[spec.name]:
                next_at[spec.name] = now + spec.every_s
                try:
                    log.info("job_done", job=spec.name, **await spec.run(sessionmaker, platform))
                except Exception:
                    log.exception("job_failed", job=spec.name)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=5)
    await platform.aclose()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
