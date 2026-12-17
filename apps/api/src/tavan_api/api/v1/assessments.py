"""Employer assessments: list, build, edit with ``If-Match``, publish, duplicate, archive, preview,
AI drafts and statistics (spec §6 "API آزمون‌های سازمان")."""

import hashlib
import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from tavan_api.access import Access, access
from tavan_api.concurrency import check_if_match, set_etag
from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit
from tavan_api.idempotency import IdempotencyStore
from tavan_api.listing import Counted
from tavan_api.models.hiring import Assessment
from tavan_api.pagination import Cursor, Limit
from tavan_api.ratelimit import check
from tavan_api.services import assessments as svc
from tavan_api.services import items as items_service
from tavan_api.services import results as results_service
from tavan_api.services.common import get

router = APIRouter(tags=["assessments"])

Recruiter = Annotated[Access, Depends(access("tavan.assessments:write", "recruiter", service=True))]
Reader = Annotated[Access, Depends(access("tavan.assessments:read", "member", service=True))]
Author = Annotated[Access, Depends(access("tavan.items:write", "author"))]


class ComponentIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(max_length=20)
    kind: Literal["library", "items", "code"]
    title: str | None = Field(default=None, max_length=200)
    test_id: str | None = None
    item_ids: list[str] | None = None
    item_id: str | None = None
    minutes: int | None = Field(default=None, ge=1, le=180)
    weight: float = Field(default=1.0, ge=0, le=100)
    expectation: float | None = Field(
        default=None, ge=0, le=100, description="Highlight only; nobody is rejected by it"
    )
    calculator: bool = False


class AssessmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    role_template_id: str | None = None
    test_ids: list[str] | None = Field(default=None, max_length=10)
    reviewed_versions: dict[str, int] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
        description="Exact reviewed catalogue test versions for draft-only planning. Reject changes and time overruns instead of trimming.",
    )
    skills: list[str] | None = Field(default=None, max_length=20)
    max_minutes: int | None = Field(default=None, ge=5, le=180)
    ai_policy: Literal["not_allowed", "allowed_with_disclosure"] | None = None
    publish: bool = False


class AssessmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    components: list[ComponentIn] | None = Field(default=None, max_length=10)
    settings: dict[str, Any] | None = None


class FromJobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=20, max_length=20_000, description="The job ad text")
    locale: Literal["fa", "en"] = "fa"


@router.get(
    "/assessments", response_model=Counted[dict[str, Any]], responses=problem_responses(403, 429)
)
async def list_assessments(
    session: TenantDB,
    who: Reader,
    status: Annotated[str | None, Query(pattern="^(draft|active|archived)$")] = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Words of the title or the skills")
    ] = None,
    coding: bool | None = None,
    max_minutes: Annotated[int | None, Query(ge=1, le=600)] = None,
    sort: svc.Sort = "-created",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Counted[dict[str, Any]]:
    page = await svc.listed(
        session,
        status=status,
        q=q,
        coding=coding,
        max_minutes=max_minutes,
        sort=sort,
        limit=limit,
        cursor=cursor,
    )
    return Counted[dict[str, Any]](
        items=[svc.view(r) for r in page.rows], next_cursor=page.next_cursor, total=page.total
    )


@router.post(
    "/assessments",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(402, 403, 422),
)
async def create_assessment(
    body: AssessmentIn,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Recruiter,
    platform: PlatformDep,
) -> dict[str, Any]:
    """Create from library tests, a role template, skill names or empty. ``publish`` makes it active
    but sends no invitation."""
    await check(request, response, "org_api", who.tenant_id)
    # Leaf APIRoutes do not inherit the parent router's route_class. Reserve only
    # after validating current recruiter access. Never cache the assessment itself.
    key = request.headers.get("Idempotency-Key")
    if not key or body.reviewed_versions is None:
        return await _create(body, response, session, who, platform)
    if len(key) > 255:
        raise Problem(400, "invalid-idempotency-key", "Idempotency-Key too long")
    caller = json.dumps([who.tenant_id, who.user_id, key]).encode()
    scoped = "plan:" + hashlib.sha256(caller).hexdigest()
    payload = json.dumps(body.model_dump(), sort_keys=True).encode()
    fingerprint = hashlib.sha256(payload).hexdigest()
    store: IdempotencyStore = request.app.state.idempotency
    existing = await store.reserve(scoped, fingerprint)
    if existing is not None:
        if existing.get("fingerprint") != fingerprint:
            raise Problem(422, "idempotency-key-reused", "Idempotency-Key reused")
        if not existing.get("id"):
            raise Problem(409, "idempotency-in-progress", "Request still in progress")
        row = await session.get(Assessment, existing["id"])
        if not row or row.tenant_id != who.tenant_id or row.created_by != who.user_id:
            raise Problem(
                409, "idempotency-in-progress", "Draft unavailable. Refresh before retrying."
            )
        response.headers["Idempotent-Replayed"] = "true"
        response.headers["Location"] = f"/v1/assessments/{row.id}"
        set_etag(response, row.version)
        return svc.view(row)
    try:
        saved = await _create(body, response, session, who, platform)
        await store.complete(scoped, {"fingerprint": fingerprint, "id": saved["id"]})
    except Exception:
        await store.release(scoped)
        raise
    return saved


async def _create(
    body: AssessmentIn, response: Response, session: TenantDB, who: Recruiter, platform: PlatformDep
) -> dict[str, Any]:
    row = await svc.create(
        session,
        platform,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        title=body.title,
        test_ids=body.test_ids,
        reviewed_versions=body.reviewed_versions,
        role_template_id=body.role_template_id,
        skills=body.skills,
        max_minutes=body.max_minutes,
        ai_policy=body.ai_policy,
        publish=body.publish,
    )
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="assessment.created",
        target=row.id,
        details={"status": row.status},
    )
    set_etag(response, row.version)
    response.headers["Location"] = f"/v1/assessments/{row.id}"
    return svc.view(row)


@router.post(
    "/assessments/from-job", response_model=dict[str, Any], responses=problem_responses(403, 422)
)
async def suggest_from_job(
    body: FromJobIn, session: TenantDB, who: Recruiter, platform: PlatformDep
) -> dict[str, Any]:
    """Suggested components from a job ad (a person edits and confirms)."""
    return await svc.suggest_from_job(session, platform, body.text, body.locale, who.tenant_id)


@router.get(
    "/assessments/{assessment_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def get_assessment(
    assessment_id: str, response: Response, session: TenantDB, who: Reader
) -> dict[str, Any]:
    row = await get(session, Assessment, assessment_id)
    set_etag(response, row.version)
    data = svc.view(row)
    if row.status == "draft" and who.can("recruiter"):
        data["publication_review"] = await svc.publication_review(session, row)
    return data


@router.patch(
    "/assessments/{assessment_id}",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 412, 428),
)
async def update_assessment(
    assessment_id: str,
    body: AssessmentPatch,
    response: Response,
    session: TenantDB,
    who: Recruiter,
    platform: PlatformDep,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Edit with ``If-Match``. After publishing only the default deadline and reminders change."""
    row = await get(session, Assessment, assessment_id, lock=True)
    check_if_match(if_match, row.version)
    patch = body.model_dump(exclude_unset=True)
    if "components" in patch:
        patch["components"] = [c.model_dump(exclude_none=True) for c in (body.components or [])]
    await svc.update(session, platform, row, patch)
    set_etag(response, row.version)
    return svc.view(row)


@router.delete(
    "/assessments/{assessment_id}", status_code=204, responses=problem_responses(403, 404, 409)
)
async def delete_assessment(assessment_id: str, session: TenantDB, who: Recruiter) -> Response:
    await svc.delete_draft(session, await get(session, Assessment, assessment_id, lock=True))
    return Response(status_code=204)


@router.post(
    "/assessments/{assessment_id}/publish",
    response_model=dict[str, Any],
    responses=problem_responses(402, 403, 404, 409, 422),
)
async def publish_assessment(
    assessment_id: str,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Recruiter,
    platform: PlatformDep,
) -> dict[str, Any]:
    """draft → active: components and question versions are locked."""
    row = await svc.do_publish(
        session,
        platform,
        await get(session, Assessment, assessment_id, lock=True),
        who.user_id,
        review_key=request.headers.get("X-Tavan-Review"),
    )
    set_etag(response, row.version)
    return svc.view(row)


@router.post(
    "/assessments/{assessment_id}/archive",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def archive_assessment(
    assessment_id: str, session: TenantDB, who: Recruiter
) -> dict[str, Any]:
    return svc.view(
        await svc.archive(
            session, await get(session, Assessment, assessment_id, lock=True), who.user_id
        )
    )


@router.post(
    "/assessments/{assessment_id}/duplicate",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404),
)
async def duplicate_assessment(
    assessment_id: str, session: TenantDB, who: Recruiter
) -> dict[str, Any]:
    """The way to change published content: a copy as a new draft; sent invitations stay as they were."""
    return svc.view(
        await svc.duplicate(session, await get(session, Assessment, assessment_id), who.user_id)
    )


class AiDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill: str = Field(max_length=80)
    level: Literal["easy", "medium", "hard"] = "medium"
    type: Literal["mcq_single", "mcq_multi", "short", "numeric"] = "mcq_single"
    count: int = Field(default=5, ge=1, le=20)
    locale: Literal["fa", "en"] = "fa"
    samples: list[str] = Field(default_factory=list, max_length=5)


@router.post(
    "/assessments/{assessment_id}/ai-drafts",
    response_model=list[dict[str, Any]],
    status_code=201,
    responses=problem_responses(402, 403, 404, 503),
)
async def draft_questions_with_ai(
    assessment_id: str,
    body: AiDraftIn,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Author,
    platform: PlatformDep,
) -> list[dict[str, Any]]:
    """Up to 20 draft questions. All are ``draft`` + ``ai_drafted``: they enter no assessment until a
    reviewer approves them."""
    await get(session, Assessment, assessment_id)
    await check(request, response, "ai_draft", who.tenant_id)
    rows = await items_service.ai_drafts(
        session,
        platform,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        skill=body.skill,
        level=body.level,
        kind=body.type,
        count=body.count,
        locale=body.locale,
        samples=body.samples,
    )
    return [items_service.public_view(r, reveal=True) for r in rows]


@router.get(
    "/assessments/{assessment_id}/stats",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def assessment_stats(
    assessment_id: str,
    session: TenantDB,
    who: Annotated[Access, Depends(access("tavan.results:read", "results", service=True))],
) -> dict[str, Any]:
    """Start and completion rates, average time and score distribution."""
    return await results_service.stats(session, await get(session, Assessment, assessment_id))
