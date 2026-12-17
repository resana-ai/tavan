"""Service-to-service routes (``/internal/v1``): only tavan-grader calls them, with the internal
token; they are not part of the public contract and are never routed from the internet."""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text

from tavan_api.deps import PublicDB
from tavan_api.errors import Problem
from tavan_api.models.attempts import Attempt
from tavan_api.services import grading_bundle, runs
from tavan_api.services.common import bind_tenant, find_across_tenants
from tavan_api.settings import get_settings

router = APIRouter(prefix="", tags=["internal"], include_in_schema=False)


async def internal_only(authorization: Annotated[str | None, Header()] = None) -> None:
    token = get_settings().internal_token
    if token is None:
        raise Problem(404, "not-found", "Not found")
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), token.get_secret_value().encode()):
        raise Problem(403, "internal-only", "Internal services only")


Internal = Depends(internal_only)


async def _attempt(session: PublicDB, attempt_id: str) -> Attempt:
    row = await find_across_tenants(session, select(Attempt).where(Attempt.id == attempt_id))
    if row is None:
        raise Problem(404, "not-found", "Not found")
    await bind_tenant(session, row.tenant_id)
    return row


@router.get(
    "/attempts/{attempt_id}/grading-bundle", dependencies=[Internal], response_model=dict[str, Any]
)
async def get_grading_bundle(attempt_id: str, session: PublicDB) -> dict[str, Any]:
    """Answers, decrypted keys, rubric, human grades, integrity decisions and signals of one attempt."""
    attempt = await _attempt(session, attempt_id)
    return await grading_bundle.build(session, attempt.id)


class JudgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_id: str
    item_id: str


@router.post("/judge-jobs", dependencies=[Internal], response_model=dict[str, Any])
async def create_judge_job(body: JudgeIn, request: Request, session: PublicDB) -> dict[str, Any]:
    """Run one coding question's hidden tests in the sandbox; verdicts, times and weights come
    back, never a test's input or expected output."""
    attempt = await _attempt(session, body.attempt_id)
    return await runs.judge(
        session,
        request.app.state.sandbox,
        attempt,
        body.item_id,
        wait=get_settings().sandbox_result_wait_seconds,
    )


@router.get("/attempts/unscored", dependencies=[Internal], response_model=list[str])
async def list_unscored(session: PublicDB, older_than_s: int = 120, limit: int = 100) -> list[str]:
    """Submitted attempts nobody scored yet (a lost event): the grader sweeps these."""
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    return await grading_bundle.unscored(session, older_than_s=older_than_s, limit=min(limit, 500))
