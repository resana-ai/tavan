"""Taking a test: start (practice, badge exam, invitation, public link, preview), the paper, answers,
marks, section closing, heartbeat, signals, pause, continue on another device, item reports,
submit, accommodations, result and the code runs of a coding question."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from tavan_api import clock
from tavan_api.access import Access, access
from tavan_api.api.attempt_dep import Ctx
from tavan_api.concurrency import set_etag
from tavan_api.deps import PlatformDep, PublicDB, TenantDB, UserDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit
from tavan_api.models.attempts import Attempt
from tavan_api.models.hiring import Assessment
from tavan_api.ratelimit import check
from tavan_api.schemas.common import AnswerIn, AnswerSaved, AttemptView, Heartbeat, SectionBundle
from tavan_api.security import Principal, require_scope
from tavan_api.services import attempts as svc
from tavan_api.services import results as results_service
from tavan_api.services import runs as runs_service
from tavan_api.services.common import bind_tenant, get
from tavan_api.settings import get_settings

router = APIRouter(tags=["attempts"])


class Started(BaseModel):
    attempt: AttemptView
    token: str = Field(
        description="Attempt token: the player's only credential, valid for this attempt"
    )
    player_url: str


class PracticeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test: str = Field(description="Slug or id of the test")
    simulate_exam: bool = False
    feedback_mode: Literal["per_item", "end"] | None = None
    locale: Literal["fa", "en"] = "fa"
    low_bandwidth: bool = False


class BadgeExamIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: Literal["fa", "en"] = "fa"
    low_bandwidth: bool = False


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: Literal["fa", "en"] = "fa"


def _started(attempt: Attempt, view: AttemptView) -> Started:
    base = str(get_settings().player_url).rstrip("/")
    return Started(attempt=view, token=svc.token_for(attempt), player_url=f"{base}/launch")


def _device(raw: str | None) -> str:
    return svc.device_of(raw)


DeviceHeader = Annotated[
    str | None,
    Header(
        alias="X-Tavan-Device", description="Random id of this browser (only its hash is stored)"
    ),
]


@router.post(
    "/practice-attempts",
    response_model=Started,
    status_code=201,
    responses=problem_responses(402, 404, 409),
)
async def start_practice_attempt(
    body: PracticeIn,
    request: Request,
    response: Response,
    session: UserDB,
    principal: Annotated[Principal, Depends(require_scope("tavan.attempts:write"))],
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """Start a free practice attempt (5 a month; unlimited with Tavan Plus)."""
    attempt = await svc.start_practice(
        session,
        principal,
        test_slug=body.test,
        device=_device(x_tavan_device),
        simulate=body.simulate_exam,
        feedback_mode=body.feedback_mode,
        locale=body.locale,
        low_bandwidth=body.low_bandwidth,
    )
    response.headers["Location"] = f"/v1/attempts/{attempt.id}"
    return _started(attempt, await svc.full_view(session, attempt))


@router.post(
    "/badge-exams/{test_id}/attempts",
    response_model=Started,
    status_code=201,
    responses=problem_responses(402, 403, 404, 409),
)
async def start_badge_exam_attempt(
    test_id: str,
    body: BadgeExamIn,
    response: Response,
    session: UserDB,
    platform: PlatformDep,
    principal: Annotated[Principal, Depends(require_scope("tavan.attempts:write"))],
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """Start a badge exam (needs an unused purchase and a verified mobile in Resana)."""
    if principal.agent is not None:
        raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
    attempt = await svc.start_badge_exam(
        session,
        platform,
        principal,
        test_id=test_id,
        device=_device(x_tavan_device),
        locale=body.locale,
        low_bandwidth=body.low_bandwidth,
    )
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="badge_exam.started",
        target=attempt.id,
        details={"test_id": test_id},
    )
    response.headers["Location"] = f"/v1/attempts/{attempt.id}"
    return _started(attempt, await svc.full_view(session, attempt))


@router.post(
    "/assessments/{assessment_id}/preview-attempts",
    response_model=Started,
    status_code=201,
    responses=problem_responses(404, 409),
)
async def start_preview_attempt(
    assessment_id: str,
    body: PreviewIn,
    session: TenantDB,
    who: Annotated[Access, Depends(access("tavan.assessments:write", "recruiter"))],
    platform: PlatformDep,
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """The recruiter takes the assessment exactly like a candidate; nothing counts and it is deleted
    after 24 hours."""
    assessment = await get(session, Assessment, assessment_id)
    attempt = await svc.start_preview(
        session,
        platform,
        who.principal,
        assessment,
        device=_device(x_tavan_device),
        locale=body.locale,
    )
    return _started(attempt, await svc.full_view(session, attempt))


class ResumeIn(BaseModel):
    attempt_id: str
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/attempts/resume", response_model=Started, responses=problem_responses(401, 429))
async def resume_attempt(
    body: ResumeIn,
    request: Request,
    session: PublicDB,
    platform: PlatformDep,
    x_tavan_device: DeviceHeader = None,
) -> Started:
    """Continue on this device with a six-digit code; the previous device is locked."""
    await check(request, None, "otp_ip", body.attempt_id, slug="otp-rate-limited")
    from tavan_api.services.common import find_across_tenants

    row = await find_across_tenants(session, select(Attempt).where(Attempt.id == body.attempt_id))
    if row is None:
        raise Problem(401, "resume-code-invalid", "The continuation code is invalid or expired")
    await bind_tenant(session, row.tenant_id)
    attempt = await svc.resume_with_code(
        session, platform, body.attempt_id, body.code, _device(x_tavan_device)
    )
    return _started(attempt, await svc.full_view(session, attempt))


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptView,
    responses=problem_responses(401, 403, 404, 409),
)
async def get_attempt(
    attempt_id: str, ctx: Ctx, response: Response, platform: PlatformDep
) -> AttemptView:
    """Status and the outline of the paper: sections, tools and what is recorded. No answer keys."""
    attempt = ctx.attempt
    if (
        attempt.device_hash and ctx.device != attempt.device_hash and attempt.status in svc.ACTIVE
    ):  # a finished attempt is readable from anywhere
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    await svc.touch(ctx.session, platform, attempt)
    set_etag(response, attempt.version)
    return await svc.full_view(ctx.session, attempt)


@router.get(
    "/attempts/{attempt_id}/sections/{n}",
    response_model=SectionBundle,
    responses=problem_responses(401, 403, 404, 409),
)
async def get_section(
    attempt_id: str, n: int, ctx: Ctx, response: Response, platform: PlatformDep
) -> SectionBundle:
    """One section's questions (for the player's offline cache) with the answers saved so far."""
    attempt = ctx.attempt
    if attempt.device_hash and ctx.device != attempt.device_hash and attempt.status in svc.ACTIVE:
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    if attempt.status in {"in_progress", "paused"}:
        await svc.touch(ctx.session, platform, attempt)
        await svc.start_section(ctx.session, attempt, n)
    bundle = await svc.section_bundle(ctx.session, attempt, n)
    response.headers["Cache-Control"] = "private, no-store"
    return bundle


@router.put(
    "/attempts/{attempt_id}/responses/{item_id}",
    response_model=AnswerSaved,
    responses=problem_responses(401, 404, 409, 412, 428),
)
async def save_response(
    attempt_id: str,
    item_id: str,
    body: AnswerIn,
    request: Request,
    response: Response,
    ctx: Ctx,
    platform: PlatformDep,
    if_match: Annotated[str | None, Header()] = None,
) -> AnswerSaved:
    """Save an answer. ``If-Match`` carries the version the client last saw (0 for a first save);
    a stale version is a 412. The answer is stored before the 200 is sent."""
    await check(request, response, "save", ctx.attempt.id)
    saved, _created = await svc.save_answer(
        ctx.session, platform, ctx.attempt, item_id, body, if_match=if_match, device=ctx.device
    )
    response.headers["ETag"] = f'"{saved.version}"'
    return saved


@router.put(
    "/attempts/{attempt_id}/marks/{item_id}",
    status_code=204,
    responses=problem_responses(401, 404, 409),
)
async def mark_for_review(
    attempt_id: str, item_id: str, ctx: Ctx, platform: PlatformDep
) -> Response:
    await svc.set_mark(ctx.session, platform, ctx.attempt, item_id, True, device=ctx.device)
    return Response(status_code=204)


@router.delete(
    "/attempts/{attempt_id}/marks/{item_id}",
    status_code=204,
    responses=problem_responses(401, 404, 409),
)
async def unmark_for_review(
    attempt_id: str, item_id: str, ctx: Ctx, platform: PlatformDep
) -> Response:
    await svc.set_mark(ctx.session, platform, ctx.attempt, item_id, False, device=ctx.device)
    return Response(status_code=204)


@router.post(
    "/attempts/{attempt_id}/sections/{n}/close",
    status_code=204,
    responses=problem_responses(401, 404, 409),
)
async def close_section(attempt_id: str, n: int, ctx: Ctx, platform: PlatformDep) -> Response:
    """Close a timed section; going back is then impossible (the player warns first)."""
    await svc.close_section(ctx.session, platform, ctx.attempt, n, device=ctx.device)
    return Response(status_code=204)


@router.post(
    "/attempts/{attempt_id}/heartbeat",
    response_model=Heartbeat,
    responses=problem_responses(401, 409, 429),
)
async def post_heartbeat(
    attempt_id: str, request: Request, response: Response, ctx: Ctx, platform: PlatformDep
) -> Heartbeat:
    """Proof of life every 10 seconds. A gap longer than that is credited back to the timer (up to 10
    minutes in all), so an outage never costs exam time."""
    await check(request, response, "heartbeat", ctx.attempt.id)
    sandbox_ok = (
        await request.app.state.sandbox.available() if ctx.attempt.mode != "preview" else True
    )
    return await svc.heartbeat(
        ctx.session, platform, ctx.attempt, device=ctx.device, sandbox_ok=sandbox_ok
    )


class SignalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["paste", "tab_hidden", "fullscreen_exit", "blur"]
    value: int = Field(
        default=0, ge=0, le=10_000_000, description="Characters pasted, or milliseconds away"
    )
    item_id: str | None = None
    at: datetime | None = None


class SignalsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[SignalIn] = Field(max_length=100)


@router.post(
    "/attempts/{attempt_id}/events", status_code=202, responses=problem_responses(401, 409, 429)
)
async def post_signals(
    attempt_id: str,
    body: SignalsIn,
    request: Request,
    response: Response,
    ctx: Ctx,
    platform: PlatformDep,
) -> dict[str, int]:
    """Integrity signals in a batch: paste size, time away from the tab, full-screen exits. The
    player never sends keystrokes or clipboard contents (spec §10)."""
    await check(request, response, "signals", ctx.attempt.id)
    stored = await svc.record_signals(
        ctx.session, platform, ctx.attempt, [e.model_dump() for e in body.events], device=ctx.device
    )
    return {"stored": stored}


@router.post(
    "/attempts/{attempt_id}/pause",
    response_model=AttemptView,
    responses=problem_responses(401, 409),
)
async def pause_attempt(attempt_id: str, ctx: Ctx) -> AttemptView:
    await svc.pause(ctx.session, ctx.attempt)
    return await svc.full_view(ctx.session, ctx.attempt)


@router.post(
    "/attempts/{attempt_id}/resume",
    response_model=AttemptView,
    responses=problem_responses(401, 409),
)
async def resume_paused_attempt(attempt_id: str, ctx: Ctx) -> AttemptView:
    await svc.resume_practice(ctx.session, ctx.attempt)
    return await svc.full_view(ctx.session, ctx.attempt)


class ResumeCode(BaseModel):
    code: str
    expires_at: datetime


@router.post(
    "/attempts/{attempt_id}/resume-codes",
    response_model=ResumeCode,
    status_code=201,
    responses=problem_responses(401, 409),
)
async def create_resume_code(attempt_id: str, ctx: Ctx) -> ResumeCode:
    """A one-time code (valid 10 minutes) to continue on another device. Sync your answers first."""
    code, expires = await svc.new_resume_code(ctx.session, ctx.attempt)
    return ResumeCode(code=code, expires_at=expires)


class ItemReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    reason: Literal["wrong_key", "ambiguous", "typo", "broken_media", "other"]
    note: str | None = Field(default=None, max_length=1000)


@router.post(
    "/attempts/{attempt_id}/item-reports",
    status_code=201,
    responses=problem_responses(401, 404, 409),
)
async def report_question(attempt_id: str, body: ItemReportIn, ctx: Ctx) -> dict[str, str]:
    """ "This question has a problem": the timer keeps running; the content team decides."""
    row = await svc.report_item(ctx.session, ctx.attempt, body.item_id, body.reason, body.note)
    return {"id": row.id, "status": row.status}


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AttemptView,
    responses=problem_responses(401, 409),
)
async def submit_attempt(attempt_id: str, ctx: Ctx, platform: PlatformDep) -> AttemptView:
    """End the attempt. Idempotent: submitting twice answers the same."""
    attempt = ctx.attempt
    if attempt.device_hash and ctx.device != attempt.device_hash and attempt.status in svc.ACTIVE:
        raise Problem(
            409,
            "device-session-locked",
            "This attempt continues on another device",
            attempt_id=attempt.id,
        )
    await svc.submit(ctx.session, platform, attempt)
    return await svc.full_view(ctx.session, attempt)


class AccommodationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["extra_time_25", "extra_time_50", "breaks"]
    reason: str | None = Field(
        default=None, max_length=1000, description="Optional; never shown to the employer"
    )


@router.post(
    "/attempts/{attempt_id}/accommodations", status_code=201, responses=problem_responses(401, 409)
)
async def request_accommodation(
    attempt_id: str, body: AccommodationIn, ctx: Ctx, platform: PlatformDep
) -> dict[str, str]:
    """Ask for extra time or breaks. Tavan's team decides within two working days; no medical
    document is asked and the employer never sees the reason."""
    attempt = ctx.attempt
    if attempt.user_id is None:
        raise Problem(
            403, "mobile-verification-required", "Sign in with Resana to ask for an accommodation"
        )
    row = await svc.request_accommodation(
        ctx.session,
        platform,
        Principal(sub=attempt.user_id, scopes=frozenset(), org_id=None),
        attempt,
        body.type,
        body.reason,
    )
    return {"id": row.id, "status": row.status}


class ResultOut(BaseModel):
    status: str
    provisional: bool = False
    official: bool = True
    scaled: float | None = None
    interval: list[float] | None = None
    level: str | None = None
    passed: bool | None = None
    sections: list[dict[str, Any]] = Field(default_factory=list)
    calibrated: bool | None = None
    cut_basis: str | None = None  # of a badge exam: panel | start (services/cut.py)
    cut_note_fa: str | None = None
    cut_note_en: str | None = None
    integrity_level: str | None = None
    human_review_pending: bool = False
    message: str | None = None
    practice: dict[str, Any] | None = None
    feedback: str | None = None


@router.get(
    "/attempts/{attempt_id}/result", response_model=ResultOut, responses=problem_responses(401, 404)
)
async def get_attempt_result(attempt_id: str, ctx: Ctx) -> ResultOut:
    """The candidate's own result: level and section scores, or "provisional, awaiting review"."""
    return cast(ResultOut, await results_service.candidate_result(ctx.session, ctx.attempt))


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    language: str
    source: str = Field(max_length=100_000)
    stdin: str | None = Field(
        default=None,
        max_length=100_000,
        description="Run with this input instead of the sample tests",
    )


@router.post(
    "/attempts/{attempt_id}/runs",
    status_code=202,
    responses=problem_responses(401, 404, 409, 422, 429, 503),
)
async def run_code(
    attempt_id: str,
    body: RunIn,
    request: Request,
    response: Response,
    ctx: Ctx,
    platform: PlatformDep,
) -> dict[str, Any]:
    """Run the code against the sample tests (or your own input) in the sandbox: no network, capped
    CPU, memory, time (10 s) and output (64 KB). 6 runs a minute, 60 in all."""
    await check(request, response, "run", ctx.attempt.id, slug="rate-limited")
    run = await runs_service.start(
        ctx.session,
        platform,
        request.app.state.sandbox,
        ctx.attempt,
        item_id=body.item_id,
        language=body.language,
        source=body.source,
        stdin=body.stdin,
        device=ctx.device,
    )
    response.headers["Location"] = f"/v1/attempts/{attempt_id}/runs/{run.id}"
    return {"id": run.id, "status": run.status}


@router.get("/attempts/{attempt_id}/runs/{run_id}", responses=problem_responses(401, 404))
async def get_run(attempt_id: str, run_id: str, request: Request, ctx: Ctx) -> dict[str, Any]:
    """Poll a run (the fallback for networks that close SSE)."""
    run = await runs_service.get(ctx.session, request.app.state.sandbox, ctx.attempt, run_id)
    return runs_service.public_view(run)


@router.get("/attempts/{attempt_id}/feedback/{item_id}", responses=problem_responses(401, 403, 404))
async def practice_feedback(
    attempt_id: str, item_id: str, ctx: Ctx, platform: PlatformDep
) -> dict[str, Any]:
    """Practice only: the right answer and the human-written explanation for one question."""
    return await svc.feedback_for(ctx.session, platform, ctx.attempt, item_id)


@router.get("/attempts/{attempt_id}/stream", responses=problem_responses(401, 404))
async def attempt_stream(attempt_id: str, request: Request, ctx: Ctx) -> StreamingResponse:
    """Server-sent events: run results and the 10- and 2-minute warnings."""
    sandbox = request.app.state.sandbox
    sessionmaker = request.app.state.sessionmaker
    tenant, device = ctx.attempt.tenant_id, ctx.device
    # the dependency's transaction ends when this function returns (scope="function"), before the
    # first byte is streamed, so the stream below holds no lock on the attempt

    async def events() -> AsyncIterator[bytes]:
        sent_runs: set[str] = set()
        warned: set[int] = set()
        yield b": connected\n\n"
        for _ in range(3600):  # one hour at most; the player reconnects
            if await request.is_disconnected():
                return
            async with sessionmaker() as session, session.begin():
                await bind_tenant(session, tenant)
                attempt = await session.get(Attempt, attempt_id)
                if attempt is None:
                    return
                from tavan_api.models.attempts import Run

                rows = (
                    await session.scalars(
                        select(Run).where(Run.attempt_id == attempt_id, Run.kind != "hidden")
                    )
                ).all()
                for run in rows:
                    if run.id in sent_runs:
                        continue
                    run = await runs_service.settle(session, sandbox, run)
                    if run.status != "queued":
                        sent_runs.add(run.id)
                        yield f"event: run\ndata: {json.dumps(runs_service.public_view(run), default=str, ensure_ascii=False)}\n\n".encode()
                if attempt.deadline_at is not None and attempt.status == "in_progress":
                    remaining = int((attempt.deadline_at - clock.now()).total_seconds())
                    for mark in (600, 120):
                        if remaining <= mark and mark not in warned:
                            warned.add(mark)
                            yield f"event: warning\ndata: {json.dumps({'remaining_s': remaining, 'mark': mark})}\n\n".encode()
                if attempt.status not in {"in_progress", "paused"}:
                    yield f"event: ended\ndata: {json.dumps({'status': attempt.status})}\n\n".encode()
                    return
            yield b": keep-alive\n\n"
            await asyncio.sleep(1.0)

    _ = device
    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
