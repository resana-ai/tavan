"""Tavan's tools (spec §6 "ابزارهای MCP"); each mirrors a REST endpoint with the same scope and the
same rules and returns ids, statuses and counts: never a candidate's answers.

- ``invite_to_assessment`` is ``outward``: an agent outside its autonomy limits gets
  ``pending_approval`` and nothing is sent. Every candidate carries the caller's ``external_ref``,
  which every event and result of that invitation and attempt carries back unchanged.
- ``run_code_snippet`` serves Sohbat's technical interviews and exists only when
  ``TAVAN_SOHBAT_ENABLED`` is on.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.access import Access, core_roles, load_access
from tavan_api.db import tenant_session
from tavan_api.domain.display import slot_display
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit
from tavan_api.mcp import (
    Authority,
    ToolDeps,
    ToolError,
    arguments_of,
    authorize,
    count_call,
    gate,
    records,
)
from tavan_api.mcp.actions import ACTIONS, HIDDEN, OURS, PERSON, WAITING
from tavan_api.mcp.registry import add_actions
from tavan_api.models.attempts import Attempt
from tavan_api.models.badges import Badge
from tavan_api.models.content import Achievement, TestVersion
from tavan_api.models.hiring import Assessment
from tavan_api.problems import not_found
from tavan_api.security import Principal
from tavan_api.services import assessments as assessments_service
from tavan_api.services import invitations as invitations_service
from tavan_api.services import results as results_service
from tavan_api.services.common import system_scope
from tavan_api.services.cut import cut_basis
from tavan_api.settings import get_settings

# name → (authority, scope); docs/README "API, MCP and events" tables are generated from this.
CATALOG: dict[str, tuple[Authority, str]] = {
    "create_assessment": (Authority.WRITE, "tavan.assessments:write"),
    "invite_to_assessment": (Authority.OUTWARD, "tavan.invitations:write"),
    "get_attempt_result": (Authority.READ, "tavan.results:read"),
    "list_my_badges": (Authority.READ, "tavan.badges:read"),
    "list_assessments": (Authority.READ, "tavan.assessments:read"),
    "run_code_snippet": (Authority.WRITE, "tavan.sandbox:write"),
}
FIRST = tuple(CATALOG)  # the tools written in this file; the others call a page's route
CATALOG |= {action.name: (action.authority, action.scope) for action in ACTIONS}
# Resana's search over all products; records.py looks at the scope of each kind of record
CATALOG["search_records"] = (Authority.READ, "tavan.assessments:read")
# What an agent may hold: never a scope that still waits for the user's yes.
AGENT_SCOPES = {scope for _, scope in CATALOG.values()} - WAITING
# What an outside app may ask a person for.
OUTSIDE_SCOPES = AGENT_SCOPES - OURS


class CandidateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    external_ref: str | None = Field(
        default=None,
        max_length=120,
        description="Your own id for this person; returned unchanged in every event and result",
    )


@asynccontextmanager
async def acting(
    ctx: Context,
    deps: ToolDeps,
    tool: str,
    *,
    scope: str | tuple[str, ...] | None = None,
    personal: bool = False,
) -> AsyncIterator[tuple[Principal, Access | None, AsyncSession]]:
    """Authenticate like REST, rate-limit per agent run, open the caller's tenant session (their org,
    or their own data) and load their roles; problems become tool errors with the RFC 9457 slug."""
    principal = await authorize(ctx, deps, scope=scope or CATALOG[tool][1], need_org=not personal)
    try:
        await count_call(deps, principal)
        tenant = f"personal:{principal.sub}" if personal else (principal.org_id or "")
        async with tenant_session(deps.sessionmaker, tenant) as session:
            who = (
                None
                if personal
                else await load_access(
                    session, principal, await core_roles(deps.platform, principal)
                )
            )
            yield principal, who, session
            audit(
                session,
                tenant_id=None if personal else principal.org_id,
                actor=principal.sub,
                action=f"mcp.{tool}",
                target=tool,
                details={
                    "agent": principal.agent,
                    "run": principal.run_id,
                    "client": principal.client_id,
                },
            )
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc


def register(server: MCPServer[Any], tool_deps: ToolDeps) -> None:
    add_actions(server, tool_deps, ACTIONS, HIDDEN, PERSON, OURS)

    @server.tool(
        name="search_records",
        description=(
            "Search assessments of the company and tests of the library (by title or skill) "
            "that this person may open. Every word of q must occur. total counts all of them; url opens the record."
        ),
    )
    async def search_records(
        ctx: Context,
        q: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=20)] = 6,
    ) -> dict[str, Any]:
        return await records.search(ctx, tool_deps, q, limit)

    @server.tool(
        name="create_assessment",
        description=(
            "Create an assessment for the organisation from library tests, a role template or skill names "
            "(skills are normalised). It sends nothing: invitations are a separate, approved step. "
            "publish=true makes it active (locks its content) but still invites nobody. "
            "Returns assessment_id, status, components[] (test_id, title, minutes), total_minutes and edit_url."
        ),
    )
    async def create_assessment(
        ctx: Context,
        title: str,
        role_template_id: str | None = None,
        test_ids: list[str] | None = None,
        skills: list[str] | None = None,
        max_minutes: int | None = None,
        ai_policy: Literal["not_allowed", "allowed_with_disclosure"] | None = None,
        publish: bool = False,
    ) -> dict[str, Any]:
        async with acting(ctx, tool_deps, "create_assessment") as (_principal, who, session):
            assert who is not None  # noqa: S101
            who.require("recruiter")
            if not (role_template_id or test_ids or skills):
                raise Problem(
                    422, "invalid-component", "Give a role_template_id, test_ids or skills"
                )
            row = await assessments_service.create(
                session,
                tool_deps.platform,
                tenant_id=who.tenant_id,
                actor=who.user_id,
                title=title,
                test_ids=test_ids,
                role_template_id=role_template_id,
                skills=skills,
                max_minutes=max_minutes,
                ai_policy=ai_policy,
                publish=publish,
            )
            base = str(get_settings().public_url).rstrip("/")
            return {
                "assessment_id": row.id,
                "status": row.status,
                "components": [
                    {
                        "test_id": c.get("test_id"),
                        "title": c.get("title"),
                        "minutes": c.get("minutes"),
                    }
                    for c in row.components
                ],
                "total_minutes": row.total_minutes,
                "edit_url": f"{base}/org/assessments/{row.id}",
            }

    @server.tool(
        name="invite_to_assessment",
        description=(
            "Invite 1 to 50 candidates to an *active* assessment by email, SMS, Telegram, Bale, or only a link. "
            "Candidates need no record in Resana: use the email or mobile the user gave as it is. "
            "Every candidate may carry external_ref (your own id): it comes back unchanged in every invitation "
            "and attempt event, in get_attempt_result and in the report. Duplicates are skipped with a reason. "
            "OUTWARD: a person approves before anything is sent (status pending_approval)."
        ),
    )
    async def invite_to_assessment(
        ctx: Context,
        assessment_id: str,
        candidates: list[CandidateIn],
        channel: Literal["email", "sms", "telegram", "bale", "link"],
        deadline_at: datetime | None = None,
        message: str | None = None,
    ) -> dict[str, Any]:
        if not 1 <= len(candidates) <= 50:
            raise ToolError("validation-error", "1 to 50 candidates per call")
        principal = await authorize(ctx, tool_deps, scope=CATALOG["invite_to_assessment"][1])
        try:  # the card names the deadline that will hold, also when nobody gave one
            async with tenant_session(tool_deps.sessionmaker, principal.org_id or "") as session:
                access = await load_access(
                    session, principal, await core_roles(tool_deps.platform, principal)
                )
                access.require("recruiter")
                asked_for = await session.get(Assessment, assessment_id)
                if asked_for is None:
                    raise not_found("assessment")
                until = await invitations_service.deadline_for(session, asked_for, deadline_at)
                title = asked_for.title
        except Problem as exc:
            raise ToolError(exc.slug, exc.detail or exc.title) from exc
        people = [c.name or c.email or c.phone or "؟" for c in candidates]
        more = f" و {len(people) - 5} نفر دیگر" if len(people) > 5 else ""
        held = await gate(
            tool_deps,
            principal,
            authority=Authority.OUTWARD,
            action="invite_to_assessment",
            arguments=arguments_of(ctx),
            summary=(
                f"دعوت {len(candidates)} نفر به آزمون «{title}» از راه {channel}، "
                f"مهلت {slot_display(until, with_year=True)}: {'، '.join(people[:5])}{more}"
            ),
        )
        if held is not None:
            return held
        async with acting(ctx, tool_deps, "invite_to_assessment") as (principal, who, session):
            assert who is not None  # noqa: S101
            who.require("recruiter")
            assessment = await session.get(Assessment, assessment_id)
            if assessment is None:
                raise not_found("assessment")
            if assessment.status != "active":
                raise Problem(409, "assessment-not-active", "The assessment is not active")
            created, skipped = await invitations_service.create_many(
                session,
                tool_deps.platform,
                assessment,
                candidates=[c.model_dump() for c in candidates],
                channel=channel,
                deadline_at=deadline_at,
                message=message,
                actor=who.user_id,
            )
            from tavan_api.services.attempts import _employer_attempts_used

            ent = await tool_deps.platform.entitlements(who.tenant_id)
            cap = ent.limit("employer_attempts")
            return {
                "invitations": [
                    {"id": i["id"], "status": i["status"], "external_ref": i["external_ref"]}
                    for i in created
                ],
                "skipped": skipped,
                "quota": {
                    "employer_attempts_remaining": None
                    if cap < 0
                    else max(0, cap - await _employer_attempts_used(session, who.tenant_id))
                },
            }

    @server.tool(
        name="get_attempt_result",
        description=(
            "The result of one attempt: status, scaled score (0-100), level, section scores, integrity status, "
            "whether a human review is still pending, completed_at and the report link. calibrated=false "
            "means the plain share of right answers; cut_note says how the cut score came about: repeat "
            "it, never call a starting value an expert's. Find it by attempt_id, "
            "or by assessment_id + external_ref (the id you gave when inviting). Only attempts of invitations of "
            "your organisation, or your own attempts. Before scoring only status is returned; the result "
            "of a candidate who withdrew is never shown."
        ),
    )
    async def get_attempt_result(
        ctx: Context,
        attempt_id: str | None = None,
        assessment_id: str | None = None,
        external_ref: str | None = None,
    ) -> dict[str, Any]:
        if not attempt_id and not (assessment_id and external_ref):
            raise ToolError(
                "validation-error", "Give attempt_id, or assessment_id and external_ref"
            )
        principal = await authorize(
            ctx, tool_deps, scope=("tavan.results:read", "tavan.attempts:write"), need_org=False
        )
        own = "tavan.results:read" not in principal.scopes
        async with acting(
            ctx,
            tool_deps,
            "get_attempt_result",
            scope=("tavan.results:read", "tavan.attempts:write"),
            personal=own or principal.org_id is None,
        ) as (principal, who, session):
            if who is not None:
                who.require("results")
            stmt = select(Attempt)
            if attempt_id:
                stmt = stmt.where(Attempt.id == attempt_id)
            else:
                stmt = stmt.where(
                    Attempt.assessment_id == assessment_id,
                    Attempt.external_ref == external_ref,
                    Attempt.mode == "employer",
                )
            attempt = (await session.scalars(stmt.order_by(Attempt.created_at.desc()))).first()
            if (
                attempt is None
                or (who is None and attempt.user_id != principal.sub)
                or (who is not None and attempt.tenant_id != who.tenant_id)
            ):
                raise ToolError("not-found", "No such attempt for you")
            from tavan_api.api.v1.results import report_url

            if attempt.status in {"in_progress", "paused"} or (
                who is not None
                and attempt.invitation_id
                and await results_service.visible_invitation(session, attempt) is None
            ):
                if (
                    who is not None
                    and attempt.invitation_id
                    and attempt.status not in {"in_progress", "paused"}
                ):
                    raise ToolError(
                        "forbidden", "The candidate did not share, or withdrew, the result"
                    )
                return {
                    "attempt_id": attempt.id,
                    "status": attempt.status,
                    "external_ref": attempt.external_ref,
                }
            from tavan_common.graderdb import Score

            score = await session.get(Score, attempt.id)
            if score is None:
                return {
                    "attempt_id": attempt.id,
                    "status": attempt.status,
                    "external_ref": attempt.external_ref,
                }
            level = await results_service.integrity_level_of(session, attempt.id, score)
            basis: dict[str, Any] = {}
            if attempt.mode == "badge_exam" and attempt.test_id:
                async with system_scope(session):  # the library's row
                    basis = cut_basis(
                        await session.get(TestVersion, (attempt.test_id, attempt.test_version or 1))
                    )
            return {
                **basis,
                "attempt_id": attempt.id,
                "external_ref": attempt.external_ref,
                "status": "provisional" if score.status == "provisional" else "scored",
                "scaled": None
                if score.human_review_pending and score.status == "provisional"
                else score.scaled,
                "level": score.level,
                "calibrated": score.calibrated,  # false: the share of right answers, no more
                "sections": [
                    {"name": s.get("title"), "scaled": s.get("scaled")} for s in score.sections
                ],
                "integrity_level": level,
                "human_review_pending": score.human_review_pending,
                "report_url": report_url(attempt)
                if who is not None
                else f"{str(get_settings().public_url).rstrip('/')}/me/attempts/{attempt.id}",
                "completed_at": attempt.submitted_at,
            }

    @server.tool(
        name="list_my_badges",
        description="The signed-in person's badges with their verification link, expiry, status and visibility. Expired ones only with include_expired.",
    )
    async def list_my_badges(ctx: Context, include_expired: bool = False) -> dict[str, Any]:
        async with acting(ctx, tool_deps, "list_my_badges", personal=True) as (
            principal,
            _,
            session,
        ):
            from tavan_api.badges.service import holder_view

            out: list[dict[str, Any]] = []
            for badge in (
                await session.scalars(
                    select(Badge)
                    .where(Badge.user_id == principal.sub)
                    .order_by(Badge.issued_at.desc())
                )
            ).all():
                if badge.status == "revoked" and badge.revocation_reason in {
                    "holder_request",
                    "account_deleted",
                }:
                    continue
                view = holder_view(badge, await session.get(Achievement, badge.achievement_id))
                if view["status"] == "expired" and not include_expired:
                    continue
                out.append(
                    {
                        k: view[k]
                        for k in (
                            "id",
                            "name_fa",
                            "name_en",
                            "level",
                            "issued_at",
                            "expires_at",
                            "status",
                            "visibility",
                            "verify_url",
                        )
                    }
                )
            return {"badges": out}

    @server.tool(
        name="list_assessments",
        description="The organisation's assessments: id, title, skills, max_minutes (total duration) and status. Published (active) ones by default; status=draft|archived|all to see others. q searches titles and skills over all of them; total is the number of hits. cursor/limit page through them.",
    )
    async def list_assessments(
        ctx: Context,
        status: Literal["active", "draft", "archived", "all"] = "active",
        q: Annotated[str | None, Field(max_length=100)] = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with acting(ctx, tool_deps, "list_assessments") as (_, who, session):
            assert who is not None  # noqa: S101
            who.require("hiring_manager")
            page = await assessments_service.listed(
                session,
                status=None if status == "all" else status,
                q=q,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            return {
                "items": [
                    {
                        "id": a.id,
                        "title": a.title,
                        "skills": a.skills,
                        "max_minutes": a.total_minutes,
                        "status": a.status,
                    }
                    for a in page.rows
                ],
                "next_cursor": page.next_cursor,
                "total": page.total,
            }

    if get_settings().sohbat_enabled:

        @server.tool(
            name="run_code_snippet",
            description=(
                "Run a code snippet for a live interview (Sohbat) in Tavan's sandbox: no network, 10 s, 64 KB of output, capped CPU and memory. "
                "Languages: python, javascript, typescript, java, go, php, cpp, sql. Returns the run id; read the output with the same id."
            ),
        )
        async def run_code_snippet(
            ctx: Context,
            room_id: str,
            language: str,
            source: str,
            stdin: str = "",
            time_ms: int = 3000,
        ) -> dict[str, Any]:
            from tavan_api.api.v1.integrations import run_snippet
            from tavan_api.services import runs as runs_service

            async with acting(ctx, tool_deps, "run_code_snippet") as (principal, _, session):
                run = await run_snippet(
                    session,
                    tool_deps.sandbox(),
                    tenant_id=principal.org_id or "",
                    room_id=room_id,
                    language=language,
                    source=source,
                    stdin=stdin,
                    time_ms=time_ms,
                )
                import asyncio

                for _ in range(100):
                    await session.flush()
                    run = await runs_service.settle(session, tool_deps.sandbox(), run)
                    if run.status != "queued":
                        break
                    await asyncio.sleep(0.1)
                return runs_service.public_view(run)
