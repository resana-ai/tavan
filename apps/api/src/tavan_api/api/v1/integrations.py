"""Partner integrations that sit behind a setting (off until the partner is reachable).

Sohbat (live interviews) offers an interviewer and candidate a code editor that *runs*. It uses
Tavan's sandbox through this API (or the ``run_code_snippet`` MCP tool): the same jail and limits as
a test (no network, 10 s, 64 KB), no hidden tests and nothing stored beyond the run's own record.
"""

import hashlib
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from tavan_api.access import Access, access
from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.ids import new_id
from tavan_api.models.attempts import Run
from tavan_api.ratelimit import check
from tavan_api.services import runs as runs_service
from tavan_api.services.sandbox import Sandbox
from tavan_api.settings import get_settings
from tavan_common.runs import Case, Language, Limits, RunRequest

router = APIRouter(tags=["integrations"])
Sohbat = Annotated[Access, Depends(access("tavan.sandbox:write", "member", service=True))]


class SnippetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_id: str = Field(max_length=80, description="Sohbat's interview room (the rate-limit key)")
    language: str = Field(max_length=16)
    source: str = Field(max_length=100_000)
    stdin: str = Field(default="", max_length=100_000)
    time_ms: int = Field(default=3000, ge=100, le=10_000)


async def run_snippet(
    session: Any,
    sandbox: Sandbox,
    *,
    tenant_id: str,
    room_id: str,
    language: str,
    source: str,
    stdin: str,
    time_ms: int,
) -> Run:
    if not get_settings().sohbat_enabled:
        raise Problem(404, "feature-off", "This feature is not enabled")
    if language not in {lang.value for lang in Language}:
        raise Problem(422, "unknown-language", "Unsupported programming language")
    if not await sandbox.available():
        raise Problem(
            503, "sandbox-unavailable", "Running code is temporarily unavailable", retry_after=10
        )
    run = Run(
        id=new_id("run"),
        tenant_id=tenant_id,
        attempt_id=f"room:{room_id}"[:40],
        item_id="snippet",
        kind="custom",
        language=language,
        source_hash=hashlib.sha256(source.encode()).hexdigest(),
        status="queued",
    )
    session.add(run)
    await session.flush()
    await sandbox.submit(
        RunRequest(
            run_id=run.id,
            language=Language(language),
            source=source,
            mode="custom",
            cases=[Case(id="custom", input=stdin)],
            limits=Limits(time_ms=time_ms),
        )
    )
    return run


@router.post(
    "/integrations/sohbat/runs",
    response_model=dict[str, Any],
    status_code=202,
    responses=problem_responses(403, 404, 422, 429, 503),
)
async def sohbat_run_code(
    body: SnippetIn, request: Request, response: Response, session: TenantDB, who: Sohbat
) -> dict[str, Any]:
    """Run a snippet for an interview room. Poll ``GET …/runs/{id}`` for the output."""
    if who.is_service and not 1 <= len(body.room_id) <= 35:
        raise Problem(422, "invalid-input", "Invalid room identifier")
    await check(
        request,
        response,
        "sohbat_run",
        f"{who.tenant_id}:{body.room_id}",
        quota=(get_settings().sohbat_room_runs_per_minute, 60),
    )
    run = await run_snippet(
        session,
        request.app.state.sandbox,
        tenant_id=who.tenant_id,
        room_id=body.room_id,
        language=body.language,
        source=body.source,
        stdin=body.stdin,
        time_ms=body.time_ms,
    )
    return {"id": run.id, "status": run.status}


@router.get(
    "/integrations/sohbat/runs/{run_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def sohbat_get_run(
    run_id: str, request: Request, session: TenantDB, who: Sohbat
) -> dict[str, Any]:
    run = await session.get(Run, run_id)
    if (
        run is None
        or run.item_id != "snippet"
        or run.tenant_id != who.tenant_id
        or (who.is_service and run.attempt_id != f"room:{request.query_params.get('room_id', '')}")
    ):
        raise Problem(404, "not-found", "Not found")
    run = await runs_service.settle(session, request.app.state.sandbox, run)
    return runs_service.public_view(run)


_ = PlatformDep
