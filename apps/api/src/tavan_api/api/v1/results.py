"""The employer's results: ranked table, one candidate's report, comparison, export, lookup by the
ATS's own id (spec §6 "API نتایج و گزارش"). Only for the organisation that invited the candidate."""

import io
import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from tavan_api.access import Access, access
from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit
from tavan_api.listing import Counted
from tavan_api.models.attempts import Attempt
from tavan_api.models.hiring import Assessment
from tavan_api.pagination import Cursor, Limit
from tavan_api.problems import not_found
from tavan_api.ratelimit import check
from tavan_api.services import results as svc
from tavan_api.services.common import get

router = APIRouter(tags=["assessments"])
Results = Annotated[Access, Depends(access("tavan.results:read", "results", service=True))]


@router.get(
    "/assessments/{assessment_id}/results",
    response_model=Counted[dict[str, Any]],
    responses=problem_responses(403, 404),
)
async def list_results(
    assessment_id: str,
    session: TenantDB,
    who: Results,
    sort: Annotated[Literal["score", "time", "recent"], Query()] = "score",
    status: str | None = None,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Words of the candidate's name or the reference"),
    ] = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Counted[dict[str, Any]]:
    """Ranked results with section scores, the uncertainty band, integrity status and ``external_ref``.
    Expectations only highlight; nobody is hidden or rejected by them."""
    assessment = await get(session, Assessment, assessment_id)
    rows, nxt, total = await svc.results_table(
        session, assessment, sort=sort, status=status, q=q, limit=limit, cursor=cursor
    )
    return Counted[dict[str, Any]](items=rows, next_cursor=nxt, total=total)


class ExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["csv", "xlsx"] = "csv"


@router.post(
    "/assessments/{assessment_id}/results/exports",
    responses={
        **problem_responses(403, 404, 429),
        200: {
            "content": {
                "text/csv": {},
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
            }
        },
    },
    response_model=None,
)
async def export_results(
    assessment_id: str,
    body: ExportIn,
    request: Request,
    response: Response,
    session: TenantDB,
    who: Results,
    platform: PlatformDep,
) -> Response:
    """CSV or XLSX with Jalali and Gregorian dates; candidates who withdrew are not in it. 5 an hour."""
    await check(request, response, "exports", who.tenant_id, slug="export-limit")
    assessment = await get(session, Assessment, assessment_id)
    rows, _, _ = await svc.results_table(
        session, assessment, sort="score", status=None, limit=100_000, cursor=None
    )
    if body.format == "csv":
        data, kind, name = (
            svc.to_csv(rows, assessment),
            "text/csv; charset=utf-8",
            f"tavan-{assessment.id}.csv",
        )
    else:
        data, kind, name = (
            _xlsx(rows, assessment),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"tavan-{assessment.id}.xlsx",
        )
    file_id = await platform.store_file(
        filename=name, content_type=kind, data=data, purpose="tavan_export", org_id=who.tenant_id
    )
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="results.exported",
        target=assessment.id,
        details={"rows": len(rows), "format": body.format},
    )
    return Response(
        content=data,
        media_type=kind.split(";")[0],
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Tavan-File": file_id},
    )


def _xlsx(rows: list[dict[str, Any]], assessment: Assessment) -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    assert sheet is not None  # noqa: S101
    sheet.title = "results"
    sheet.sheet_view.rightToLeft = True
    columns = [c["id"] for c in assessment.components]
    sheet.append(
        [
            "attempt_id",
            "external_ref",
            "candidate",
            "status",
            "scaled",
            "low",
            "high",
            "integrity",
            "completed_jalali",
            "completed_gregorian",
            *columns,
        ]
    )
    for row in rows:
        lo, hi = row["interval"] or [None, None]
        by_component = {str(s.get("component")): s.get("scaled") for s in row["sections"]}
        dates = svc.fa_date(row["completed_at"])
        sheet.append(
            [
                row["attempt_id"],
                row["external_ref"] or "",
                row["candidate"] or "",
                row["status"],
                row["scaled"],
                lo,
                hi,
                row["integrity"],
                dates["jalali"],
                dates["gregorian"],
                *[by_component.get(c, "") for c in columns],
            ]
        )
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


class CompareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_ids: list[str] = Field(min_length=2, max_length=5)


@router.post(
    "/assessments/{assessment_id}/comparisons",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 422),
)
async def compare_attempts(
    assessment_id: str, body: CompareIn, session: TenantDB, who: Results
) -> dict[str, Any]:
    """Up to five candidates side by side, section by section."""
    return await svc.comparison(
        session, await get(session, Assessment, assessment_id), body.attempt_ids
    )


@router.get(
    "/attempts/by-ref", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def attempt_by_ref(
    external_ref: str, session: TenantDB, who: Results, assessment_id: str | None = None
) -> dict[str, Any]:
    """Find an attempt by the ATS's own id (carried from the invitation to every event)."""
    stmt = select(Attempt).where(Attempt.external_ref == external_ref, Attempt.mode == "employer")
    if assessment_id:
        stmt = stmt.where(Attempt.assessment_id == assessment_id)
    attempt = (await session.scalars(stmt.order_by(Attempt.created_at.desc()))).first()
    if attempt is None:
        raise not_found("attempt")
    invitation = await svc.visible_invitation(session, attempt)
    if attempt.invitation_id and invitation is None:
        raise Problem(
            403, "results-not-shared", "The candidate did not share, or withdrew, the result"
        )
    return {
        "attempt_id": attempt.id,
        "invitation_id": attempt.invitation_id,
        "status": attempt.status,
        "external_ref": attempt.external_ref,
        "report_url": report_url(attempt),
    }


def report_url(attempt: Attempt) -> str:
    from tavan_api.settings import get_settings

    return f"{str(get_settings().public_url).rstrip('/')}/org/attempts/{attempt.id}"


@router.get(
    "/attempts/{attempt_id}/report",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def attempt_report(
    attempt_id: str,
    session: TenantDB,
    who: Results,
    response: Response,
    kadr_application: str | None = None,
) -> dict[str, Any]:
    """The full report. Answers and code only for the organisation's own questions; for library
    questions, section performance only (the bank stays safe)."""
    attempt = await get(session, Attempt, attempt_id)
    if attempt.mode != "employer":
        raise not_found("attempt")
    response.headers["Cache-Control"] = "private, no-store"
    if kadr_application is not None:
        if (
            not who.principal.is_human
            or not re.fullmatch(r"app_[0-9A-HJKMNP-TV-Z]{26}", kadr_application)
            or attempt.external_ref != f"kadr:{kadr_application}"
            or attempt.tenant_id != who.tenant_id
            or not attempt.invitation_id
        ):
            raise not_found("attempt")
        invitation = await svc.visible_invitation(session, attempt)
        if (
            invitation is None
            or invitation.tenant_id != who.tenant_id
            or invitation.external_ref != attempt.external_ref
            or invitation.status in {"withdrawn", "cancelled", "expired"}
        ):
            raise Problem(403, "results-not-shared", "Assessment result unavailable")
    audit(
        session,
        tenant_id=who.tenant_id,
        actor=who.user_id,
        action="report.viewed",
        target=attempt.id,
        details={},
    )
    return {**await svc.report(session, attempt), "report_url": report_url(attempt)}


@router.get(
    "/attempts/{attempt_id}/report/code",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def attempt_report_code(attempt_id: str, session: TenantDB, who: Results) -> dict[str, Any]:
    """Submitted code and the runs of the organisation's own coding questions."""
    from tavan_api.services import runs as runs_service

    attempt = await get(session, Attempt, attempt_id)
    if attempt.mode != "employer":
        raise not_found("attempt")
    full = await svc.report(session, attempt, with_code=True)
    own = [i for i in full["own_questions"] if i["type"] in {"code", "sql"}]
    runs = [
        runs_service.public_view(r)
        for r in await runs_service.runs_of(session, attempt.id)
        if r.item_id in {i["item_id"] for i in own}
    ]
    return {"attempt_id": attempt.id, "questions": own, "runs": runs}
