"""``tavan-grader-scheduler``: the grader's jobs on the times of the Helm chart, in one process, for an
installation without Kubernetes CronJobs (``compose.external.yaml``). Every job may be repeated safely."""

import asyncio
import contextlib
import signal
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

import structlog

from tavan_common.logs import configure_logging
from tavan_grader.jobs import batch_similarity, calibrate, retention
from tavan_grader.settings import get_settings

log = structlog.get_logger()
TEHRAN = ZoneInfo("Asia/Tehran")


@dataclass
class Entry:
    name: str
    run: Callable[[], Awaitable[None]]
    every: float | None = None  # seconds
    at: str = ""  # "HH:MM" in Tehran, when `every` is not set
    last: float | None = None
    last_day: date | None = None

    def due(self, mono: float, now: datetime) -> bool:
        if self.every is not None:
            return self.last is None or mono - self.last >= self.every
        return now.strftime("%H:%M") >= self.at and self.last_day != now.date()


def schedule() -> list[Entry]:
    return [
        Entry("batch_similarity", batch_similarity.main, every=1800),
        Entry("calibrate", calibrate.main, at="02:30"),
        Entry("retention", retention.main, at="04:15"),
    ]


async def tick(entries: list[Entry], now: datetime) -> list[str]:
    mono = time.monotonic()
    due = [entry for entry in entries if entry.due(mono, now)]
    for entry in due:
        entry.last, entry.last_day = mono, now.date()
        try:
            await entry.run()
        except Exception:  # one failing job must not stop the rest
            log.exception("job_failed", job=entry.name)
    return [entry.name for entry in due]


async def main() -> None:  # pragma: no cover - a long-running loop
    configure_logging(get_settings().log_level)
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    entries = schedule()
    log.info("scheduler_started", jobs=[entry.name for entry in entries])
    while not stop.is_set():
        await tick(entries, datetime.now(TEHRAN))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=15)


if __name__ == "__main__":
    asyncio.run(main())
