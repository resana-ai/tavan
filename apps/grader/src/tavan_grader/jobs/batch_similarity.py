"""After the deadline of an employer assessment (daily): compare every submission with every other
and re-score the ones that now have a match, so the *first* of two copied solutions is flagged too
(at submission time it had nobody to be compared with)."""

import asyncio

import structlog
from sqlalchemy import func, select

from tavan_common.graderdb import Fingerprint, GradingNote, IntegrityReport
from tavan_common.ids import new_id
from tavan_common.logs import configure_logging
from tavan_grader import ai as ai_module
from tavan_grader import evidence as evidence_module
from tavan_grader.api_client import HttpApi
from tavan_grader.db import SessionMaker, create_sessionmaker, system_session
from tavan_grader.pipeline import grade_attempt
from tavan_grader.settings import Settings, get_settings

log = structlog.get_logger()


async def run(
    sessionmaker: SessionMaker,
    api: HttpApi,
    ai: ai_module.EssayAi,
    evidence: evidence_module.EvidenceStore,
    settings: Settings,
) -> int:
    async with system_session(sessionmaker) as session:
        scopes = [
            r
            for (r,) in (
                await session.execute(
                    select(Fingerprint.scope)
                    .where(Fingerprint.item_id != "__wrong__")
                    .group_by(Fingerprint.scope)
                    .having(func.count() > 1)
                )
            ).all()
        ]
        todo: list[str] = []
        for scope in scopes:
            count = await session.scalar(
                select(func.count()).select_from(Fingerprint).where(Fingerprint.scope == scope)
            )
            marker = f"batch:{scope}:{count}"
            if await session.scalar(
                select(func.count()).select_from(GradingNote).where(GradingNote.note == marker)
            ):
                continue
            session.add(
                GradingNote(id=new_id("gnt"), attempt_id=scope, tenant_id="library", note=marker)
            )
            todo += [
                a
                for (a,) in (
                    await session.execute(
                        select(Fingerprint.attempt_id)
                        .where(Fingerprint.scope == scope, Fingerprint.item_id != "__wrong__")
                        .distinct()
                    )
                ).all()
            ]
        flagged = {
            r
            for (r,) in (
                await session.execute(
                    select(IntegrityReport.attempt_id).where(
                        IntegrityReport.level == "needs_review"
                    )
                )
            ).all()
        }
    regraded = 0
    for attempt_id in todo:
        if attempt_id in flagged:
            continue
        await grade_attempt(sessionmaker, api, ai, evidence, settings, attempt_id)
        regraded += 1
    return regraded


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    api = HttpApi(settings)
    log.info(
        "batch_similarity_done",
        regraded=await run(
            sessionmaker, api, ai_module.build(settings), evidence_module.build(settings), settings
        ),
    )
    await api.aclose()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
