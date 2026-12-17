"""Human review: the queue, essay grades, integrity evidence and decisions, the candidate's statement
and appeals (spec §6 "API بازبینی، سلامت و اعتراض")."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from tavan_api.api.review_dep import Reviewing
from tavan_api.deps import PlatformDep, UserDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.models.attempts import Attempt, Response
from tavan_api.models.content import Item
from tavan_api.models.hiring import OrgSettings
from tavan_api.models.review import Appeal, EssayGrade, ReviewTask
from tavan_api.pagination import Cursor, Limit, Page, paginate
from tavan_api.problems import not_found
from tavan_api.security import Principal, require_scope
from tavan_api.services import review as svc
from tavan_api.services.common import cipher, get

router = APIRouter(tags=["review"])


@router.get("/review-tasks", response_model=Page[dict[str, Any]], responses=problem_responses(403))
async def list_review_tasks(
    ctx: Reviewing,
    kind: str | None = None,
    status: str | None = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    """The queue: essay grading, integrity, appeals, near-the-cut confirmations. Organisation
    reviewers see their own tasks; Tavan's staff see the badge-exam queue."""
    stmt = select(ReviewTask).where(ReviewTask.scope == ctx.scope)
    if kind:
        stmt = stmt.where(ReviewTask.kind == kind)
    if status:
        stmt = stmt.where(ReviewTask.status == status)
    rows, nxt = await paginate(
        ctx.session,
        stmt,
        created_at=ReviewTask.created_at,
        id_=ReviewTask.id,
        limit=limit,
        cursor=cursor,
    )
    return Page[dict[str, Any]](items=[svc.task_view(r) for r in rows], next_cursor=nxt)


@router.get(
    "/review-tasks/{task_id}", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def get_review_task(task_id: str, ctx: Reviewing) -> dict[str, Any]:
    """One task with what the reviewer needs: the rubric and the answer (essays), or the case."""
    task = await get(ctx.session, ReviewTask, task_id)
    out = svc.task_view(task)
    if task.attempt_id and task.kind == "essay_grade":
        attempt = await get(ctx.session, Attempt, task.attempt_id)
        item_id = task.meta.get("item_id")
        entries = [p for p in attempt.plan if p["item_id"] == item_id] if item_id else []
        questions = []
        for entry in entries:
            item = await ctx.session.get(Item, (entry["item_id"], int(entry["item_version"])))
            response = await ctx.session.get(Response, (attempt.id, entry["item_id"]))
            grades = (
                await ctx.session.scalars(
                    select(EssayGrade)
                    .where(
                        EssayGrade.attempt_id == attempt.id, EssayGrade.item_id == entry["item_id"]
                    )
                    .order_by(EssayGrade.created_at)
                )
            ).all()
            if item is not None:
                questions.append(
                    {
                        "item_id": item.id,
                        "body_md": item.body_md,
                        "rubric": item.rubric,
                        "answer": (response.answer if response else None),
                        "grades": [
                            {
                                "id": g.id,
                                "source": g.source,
                                "total": g.total,
                                "criteria": g.criteria,
                                "reviewer_id": g.reviewer_id,
                            }
                            for g in grades
                            if g.source != "ai_suggested" or g.reviewer_id is None
                        ],
                    }
                )
        out["questions"] = questions
    return out


@router.post(
    "/review-tasks/{task_id}/claim",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def claim_task(task_id: str, ctx: Reviewing) -> dict[str, Any]:
    return svc.task_view(
        await svc.claim(
            ctx.session, await get(ctx.session, ReviewTask, task_id, lock=True), ctx.user_id
        )
    )


@router.post(
    "/review-tasks/{task_id}/release",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def release_task(task_id: str, ctx: Reviewing) -> dict[str, Any]:
    return svc.task_view(
        await svc.release(
            ctx.session, await get(ctx.session, ReviewTask, task_id, lock=True), ctx.user_id
        )
    )


class CriterionIn(BaseModel):
    id: str = Field(max_length=40)
    score: float = Field(ge=0, le=100)
    quote: str | None = Field(default=None, max_length=1000)


class GradeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str | None = None
    criteria: list[CriterionIn] = Field(default_factory=list, max_length=20)
    reason: str | None = Field(
        default=None, max_length=1000, description="Required for a correction"
    )
    confirm: bool = Field(
        default=False, description="Confirm the automatic score as it is (near the cut score)"
    )


@router.post(
    "/attempts/{attempt_id}/grades",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404, 422),
)
async def submit_grade(
    attempt_id: str, body: GradeIn, ctx: Reviewing, platform: PlatformDep
) -> dict[str, Any]:
    """A human grade for an essay answer (or confirmation of the score); the grader then scores again
    and publishes ``tavan.attempt.scored`` with the next revision."""
    attempt = await get(ctx.session, Attempt, attempt_id)
    return await svc.submit_grade(
        ctx.session,
        platform,
        attempt,
        reviewer=ctx.user_id,
        item_id=body.item_id,
        criteria=[c.model_dump() for c in body.criteria],
        reason=body.reason,
        confirm=body.confirm,
        scope=ctx.scope,
    )


@router.get(
    "/integrity-reports/{attempt_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def get_integrity_report(attempt_id: str, ctx: Reviewing) -> dict[str, Any]:
    """The evidence behind a flag: signals with times, similar parts of code, the candidate's own statement."""
    attempt = await get(ctx.session, Attempt, attempt_id)
    return await svc.integrity_report(ctx.session, attempt)


class StatementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=3000)


@router.post(
    "/integrity-reports/{attempt_id}/candidate-statements",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(401, 403, 404, 409),
)
async def add_candidate_statement(
    attempt_id: str,
    body: StatementIn,
    session: UserDB,
    principal: Annotated[Principal, Depends(require_scope("tavan.attempts:write"))],
) -> dict[str, Any]:
    """The candidate's own words about a flag, within 72 hours and before the decision."""
    attempt = await get(session, Attempt, attempt_id)
    if attempt.user_id != principal.sub:
        raise not_found("attempt")
    row = await svc.candidate_statement(session, attempt, body.text)
    return {"id": row.id}


class IntegrityDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["cleared", "confirmed_violation", "voided"]
    reason: str = Field(min_length=5, max_length=1000)


@router.post(
    "/integrity-reports/{attempt_id}/decisions",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404, 409, 422),
)
async def decide_integrity_flag(
    attempt_id: str, body: IntegrityDecisionIn, ctx: Reviewing, platform: PlatformDep
) -> dict[str, Any]:
    """A person decides: cleared, confirmed violation, or voided (our error: a free re-take).
    The reason and the decider are recorded and audited; no flag decides anything by itself."""
    attempt = await get(ctx.session, Attempt, attempt_id, lock=True)
    row = await svc.decide_integrity(
        ctx.session,
        platform,
        attempt,
        reviewer=ctx.user_id,
        decision=body.decision,
        reason=body.reason,
        scope=ctx.scope,
    )
    return {"id": row.id, "decision": row.decision}


class AppealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["grade", "integrity"]
    statement: str = Field(min_length=5, max_length=3000)


@router.post(
    "/attempts/{attempt_id}/appeals",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(401, 403, 404, 409),
)
async def open_appeal(
    attempt_id: str,
    body: AppealIn,
    request: Request,
    session: UserDB,
    principal: Annotated[Principal, Depends(require_scope("tavan.attempts:write"))],
) -> dict[str, Any]:
    """Ask for a human review of a grade (within 14 days of the result) or an appeal of an integrity
    decision; a different reviewer answers within 7 days."""
    attempt = await get(session, Attempt, attempt_id)
    if attempt.user_id != principal.sub:
        raise not_found("attempt")
    row = await svc.open_appeal(
        session,
        attempt,
        kind=body.kind,
        statement=body.statement,
        settings=await session.get(OrgSettings, attempt.tenant_id),
    )
    return {"id": row.id, "status": row.status}


class AppealDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["upheld", "overturned"]
    reason: str = Field(min_length=5, max_length=1000)


@router.post(
    "/appeals/{appeal_id}/decisions",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def decide_appeal(
    appeal_id: str, body: AppealDecisionIn, ctx: Reviewing, platform: PlatformDep
) -> dict[str, Any]:
    """The second reviewer's decision is final."""
    appeal = await get(ctx.session, Appeal, appeal_id, lock=True)
    attempt = await get(ctx.session, Attempt, appeal.attempt_id, lock=True)
    row = await svc.decide_appeal(
        ctx.session,
        platform,
        appeal,
        attempt,
        reviewer=ctx.user_id,
        outcome=body.outcome,
        reason=body.reason,
        scope=ctx.scope,
    )
    return {"id": row.id, "status": row.status}


_ = (cipher, Problem)
