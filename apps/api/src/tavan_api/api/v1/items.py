"""The organisation's question bank (spec §6 "API بانک سؤال سازمان")."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from tavan_api.access import Access, access
from tavan_api.concurrency import check_if_match, set_etag
from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.listing import Counted, contains, listing
from tavan_api.models.attempts import Attempt
from tavan_api.models.content import CsvImport, Item
from tavan_api.models.hiring import OrgSettings
from tavan_api.pagination import Cursor, Limit
from tavan_api.problems import not_found
from tavan_api.services import items as svc
from tavan_api.services.common import get
from tavan_common.graderdb import Score

router = APIRouter(tags=["assessments"])
Author = Annotated[Access, Depends(access("tavan.items:write", "author"))]
Reviewer = Annotated[Access, Depends(access("tavan.reviews:write", "reviewer"))]
AuthorOrReviewer = Annotated[
    Access, Depends(access("tavan.items:write", any_label=("author", "reviewer")))
]

# Sent by the assistant's tools that act without asking: they may touch a private draft and nothing else.
DraftOnly = Annotated[bool, Header(alias="X-Tavan-Draft-Only", include_in_schema=False)]


class OptionIn(BaseModel):
    id: str = Field(max_length=10)
    text_md: str = Field(max_length=2000)
    pin_last: bool = False


class CodingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    languages: list[str] = Field(default_factory=list, max_length=8)
    starter_code: dict[str, str] = Field(default_factory=dict)
    sample_tests: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    hidden_tests: list[dict[str, Any]] | None = Field(default=None, max_length=200)
    checker: dict[str, Any] = Field(default_factory=dict)
    limits: dict[str, int] = Field(default_factory=dict)
    sql_schema: str | None = Field(default=None, max_length=200_000)
    similarity_threshold: float = Field(default=0.8, ge=0.3, le=1.0)


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["mcq_single", "mcq_multi", "numeric", "short", "essay", "code", "sql"]
    body_md: str = Field(min_length=8, max_length=20_000)
    title: str = Field(default="", max_length=200)
    skill_ids: list[str] = Field(default_factory=list, max_length=10)
    lang: Literal["fa", "en"] = "fa"
    options: list[OptionIn] = Field(default_factory=list, max_length=10)
    key: dict[str, Any] | None = None
    rubric: dict[str, Any] | None = None
    params: dict[str, Any] | None = None
    explanation_md: str | None = None
    alt_text: str | None = Field(default=None, max_length=500)
    attachments: list[dict[str, Any]] = Field(default_factory=list, max_length=5)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    points: float = Field(default=1.0, ge=0, le=100)
    coding: CodingIn | None = None


class ItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_md: str | None = Field(default=None, min_length=8, max_length=20_000)
    title: str | None = Field(default=None, max_length=200)
    skill_ids: list[str] | None = None
    options: list[OptionIn] | None = None
    key: dict[str, Any] | None = None
    rubric: dict[str, Any] | None = None
    params: dict[str, Any] | None = None
    explanation_md: str | None = None
    alt_text: str | None = None
    difficulty: Literal["easy", "medium", "hard"] | None = None
    points: float | None = Field(default=None, ge=0, le=100)
    coding: CodingIn | None = None


def _out(item: Item, task: Any = None) -> dict[str, Any]:
    return svc.public_view(item, task=task, reveal=True)


@router.get("/items", response_model=Counted[dict[str, Any]], responses=problem_responses(403))
async def list_items(
    session: TenantDB,
    who: AuthorOrReviewer,
    status: str | None = None,
    type: Annotated[str | None, Query(alias="type")] = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Words of the question or its skill")
    ] = None,
    sort: Literal["-created", "created"] = "-created",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Counted[dict[str, Any]]:
    stmt = select(Item).where(
        Item.tenant_id == who.tenant_id,
        *contains(q, Item.title, Item.body_md, func.array_to_string(Item.skill_ids, " ")),
    )
    if status:
        stmt = stmt.where(Item.status == status)
    if type:
        stmt = stmt.where(Item.type == type)
    page = await listing(
        session,
        stmt,
        sorts={"created": Item.created_at},
        sort=sort,
        id_=Item.id,
        limit=limit,
        cursor=cursor,
    )
    return Counted[dict[str, Any]](
        items=[svc.public_view(r, reveal=False) for r in page.rows],
        next_cursor=page.next_cursor,
        total=page.total,
    )


@router.post(
    "/items",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(402, 403, 422),
)
async def create_item(
    body: ItemIn, response: Response, session: TenantDB, who: Author, platform: PlatformDep
) -> dict[str, Any]:
    item = await svc.create(
        session, platform, tenant_id=who.tenant_id, actor=who.user_id, data=body.model_dump()
    )
    response.headers["Location"] = f"/v1/items/{item.id}"
    set_etag(response, item.version)
    return _out(item, await svc.task_of(session, item))


@router.get(
    "/items/{item_id}", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def get_item(
    item_id: str, response: Response, session: TenantDB, who: AuthorOrReviewer
) -> dict[str, Any]:
    item = await svc.latest(session, item_id)
    set_etag(response, item.version)
    return _out(item, await svc.task_of(session, item))


@router.patch(
    "/items/{item_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 412, 422, 428),
)
async def update_item(
    item_id: str,
    body: ItemPatch,
    response: Response,
    session: TenantDB,
    who: Author,
    platform: PlatformDep,
    if_match: Annotated[str | None, Header()] = None,
    draft_only: DraftOnly = False,
) -> dict[str, Any]:
    """Editing an active question creates the next version; answers stay pinned to the old one."""
    item = await svc.latest(session, item_id)
    if draft_only:
        await svc.only_a_private_draft(session, item)
    check_if_match(if_match, item.version)
    patch = body.model_dump(exclude_unset=True)
    if body.options is not None:
        patch["options"] = [o.model_dump() for o in body.options]
    updated = await svc.edit(session, platform, item, patch, who.user_id)
    set_etag(response, updated.version)
    return _out(updated, await svc.task_of(session, updated))


@router.post(
    "/items/{item_id}/submit-review",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 422),
)
async def submit_item_for_review(item_id: str, session: TenantDB, who: Author) -> dict[str, Any]:
    item = await svc.submit_review(session, await svc.latest(session, item_id))
    return svc.public_view(item)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)
    self_review: bool = Field(
        default=False,
        description="A one-person organisation's admin reviews their own question (audited)",
    )


@router.post(
    "/items/{item_id}/approve",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def approve_item(
    item_id: str, body: DecisionIn, session: TenantDB, who: Reviewer, platform: PlatformDep
) -> dict[str, Any]:
    """The reviewer must not be the author (unless the organisation allows self-review)."""
    item = await svc.latest(session, item_id)
    item = await svc.decide(
        session,
        platform,
        item,
        approve=True,
        reviewer=who.user_id,
        self_review=body.self_review,
        settings=await session.get(OrgSettings, who.tenant_id),
        reason=body.reason,
    )
    return svc.public_view(item)


@router.post(
    "/items/{item_id}/reject",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def reject_item(
    item_id: str, body: DecisionIn, session: TenantDB, who: Reviewer, platform: PlatformDep
) -> dict[str, Any]:
    item = await svc.latest(session, item_id)
    item = await svc.decide(
        session,
        platform,
        item,
        approve=False,
        reviewer=who.user_id,
        self_review=body.self_review,
        settings=await session.get(OrgSettings, who.tenant_id),
        reason=body.reason,
    )
    return svc.public_view(item)


@router.post(
    "/items/{item_id}/retire", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def retire_item(item_id: str, session: TenantDB, who: Author) -> dict[str, Any]:
    return svc.public_view(
        await svc.retire(session, await svc.latest(session, item_id), who.user_id)
    )


class LintIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: Literal["fa", "en"] = "fa"


@router.post(
    "/items/{item_id}/bias-lint",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def bias_lint_item(
    item_id: str,
    body: LintIn,
    session: TenantDB,
    who: Author,
    platform: PlatformDep,
    draft_only: DraftOnly = False,
) -> dict[str, Any]:
    """Names, cultural examples, gendered wording: rule-based always, a model's findings when it answers."""
    item = await svc.latest(session, item_id)
    if draft_only:
        await svc.only_a_private_draft(session, item, lock=False)  # not held while a model works
    found = await svc.bias_lint(session, platform, item, body.locale, who.tenant_id)
    if draft_only:  # it may have been published meanwhile: then the notes are not kept
        await session.flush()
        await svc.only_a_private_draft(session, item)
    return found


@router.get(
    "/items/{item_id}/stats", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def item_stats(item_id: str, session: TenantDB, who: Author) -> dict[str, Any]:
    """Percent correct, discrimination and option choices after 30 answers; no user ids."""
    return await svc.stats(session, await svc.latest(session, item_id))


@router.post(
    "/items/{item_id}/rescore", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def rescore_item(
    item_id: str,
    session: TenantDB,
    who: Annotated[Access, Depends(access("tavan.items:write", "recruiter"))],
) -> dict[str, Any]:
    """After correcting the key: ask the grader to score this organisation's attempts again."""
    item = await svc.latest(session, item_id)
    attempts = (
        await session.scalars(
            select(Attempt.id).where(
                Attempt.tenant_id == who.tenant_id,
                Attempt.mode == "employer",
                Attempt.status.in_(["scored", "scored_provisional", "submitted"]),
            )
        )
    ).all()
    count = 0
    for attempt_id in attempts:
        if await session.scalar(
            select(func.count()).select_from(Score).where(Score.attempt_id == attempt_id)
        ):
            emit(
                session,
                type="tavan.grading.requested",
                subject=attempt_id,
                tenant_id=who.tenant_id,
                data={"attempt_id": attempt_id, "reason": f"key_corrected:{item.id}"},
                private=True,
            )
            count += 1
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="item.rescore",
        target=item.id,
        details={"attempts": count},
    )
    return {"item_id": item.id, "attempts_queued": count}


@router.post(
    "/items/imports",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(402, 403, 422),
)
async def import_items(
    file: UploadFile, session: TenantDB, who: Author, platform: PlatformDep
) -> dict[str, Any]:
    """CSV of multiple-choice, numeric and short-answer questions (500 rows at most), reported per row."""
    text = (await file.read(2_000_000)).decode("utf-8-sig", errors="replace")
    record = await svc.import_csv(
        session, platform, tenant_id=who.tenant_id, actor=who.user_id, text=text
    )
    return {
        "id": record.id,
        "total": record.total,
        "accepted": record.accepted,
        "rows": record.rows,
    }


@router.get(
    "/items/imports/{import_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def get_item_import(import_id: str, session: TenantDB, who: Author) -> dict[str, Any]:
    record = await get(session, CsvImport, import_id)
    return {
        "id": record.id,
        "total": record.total,
        "accepted": record.accepted,
        "rows": record.rows,
    }


_ = (Request, Problem, not_found, new_id)
