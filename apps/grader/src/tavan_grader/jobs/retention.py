"""Nightly: integrity evidence is kept 180 days (or until an open appeal closes); score history and
fingerprints follow the attempt's own retention, which tavan-api announces by erasing the attempt."""

import asyncio
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import select

from tavan_common.graderdb import IntegrityReport
from tavan_common.logs import configure_logging
from tavan_grader import evidence as evidence_module
from tavan_grader.db import SessionMaker, create_sessionmaker, system_session
from tavan_grader.evidence import RETENTION_DAYS, EvidenceStore
from tavan_grader.settings import get_settings

log = structlog.get_logger()


async def run(
    sessionmaker: SessionMaker, store: EvidenceStore, open_appeals: set[str] | None = None
) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=RETENTION_DAYS)
    removed = 0
    async with system_session(sessionmaker) as session:
        for report in (
            await session.scalars(
                select(IntegrityReport).where(IntegrityReport.computed_at < cutoff)
            )
        ).all():
            if open_appeals and report.attempt_id in open_appeals:
                continue
            await store.delete(f"integrity/{report.attempt_id}.json")
            report.signals, report.similarity_matches = [], []
            removed += 1
    return removed


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    log.info("retention_done", removed=await run(sessionmaker, evidence_module.build(settings)))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
