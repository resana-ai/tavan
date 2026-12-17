"""Tavan's own staff: the library, cut scores, calibration, question reports, accommodations,
voiding an attempt, leak alerts, revoking a badge (spec §6 "API عملیات"). Scope ``tavan.ops``."""

import statistics
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import func, select

from tavan_api import clock
from tavan_api.badges import service as badges
from tavan_api.deps import OpsDB, PlatformDep
from tavan_api.errors import Problem, problem_responses
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.listing import Counted, contains, listing
from tavan_api.models.attempts import Accommodation, Attempt
from tavan_api.models.badges import Badge
from tavan_api.models.content import Achievement, Item, ItemReport, Test, TestVersion
from tavan_api.pagination import Cursor, Limit, Page, paginate
from tavan_api.platform.models import Notification, Recipient
from tavan_api.problems import not_found
from tavan_api.security import Principal, current_principal
from tavan_api.services import items as items_service
from tavan_api.services import library_review
from tavan_api.services.common import LIBRARY, current_versions, get
from tavan_api.services.cut import cut_basis
from tavan_common.graderdb import Calibration

router = APIRouter(tags=["ops"])
Staff = Annotated[Principal, Depends(current_principal)]


def _test_view(test: Test, version: TestVersion | None) -> dict[str, Any]:
    return {
        "id": test.id,
        "slug": test.slug,
        "skill_id": test.skill_id,
        "level": test.level,
        "title_fa": test.title_fa,
        "title_en": test.title_en,
        "status": test.status,
        "current_version": test.current_version,
        "price_irr": test.price_irr,
        "validity_months": test.validity_months,
        "has_coding": test.has_coding,
        "calibrated_attempts": test.calibrated_attempts,
        "achievement_id": test.achievement_id,
        "blueprint": version.blueprint if version else None,
        "duration_min": version.duration_min if version else None,
        "cut_score": version.cut_score if version else None,
        "levels": version.levels if version else None,
        "angoff": version.angoff if version else None,
        **cut_basis(version),
    }


@router.get("/ops/tests", response_model=Counted[dict[str, Any]], responses=problem_responses(403))
async def list_library_tests(
    session: OpsDB,
    principal: Staff,
    status: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: Literal["created", "-created"] = "-created",
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Counted[dict[str, Any]]:
    stmt = select(Test).where(
        *contains(q, Test.slug, Test.title_fa, Test.title_en, Test.category, Test.skill_id)
    )
    if status:
        stmt = stmt.where(Test.status == status)
    page = await listing(
        session,
        stmt,
        sorts={"created": Test.created_at},
        sort=sort,
        id_=Test.id,
        limit=limit,
        cursor=cursor,
    )
    versions = {v.test_id: v for v in await session.scalars(current_versions(page.rows))}
    return Counted[dict[str, Any]](
        items=[_test_view(t, versions.get(t.id)) for t in page.rows],
        next_cursor=page.next_cursor,
        total=page.total,
    )


class TestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,78}$")
    skill_id: str = Field(max_length=80)
    level: Literal["basic", "intermediate", "advanced"]
    title_fa: str = Field(max_length=200)
    title_en: str = Field(max_length=200)
    summary_fa: str = ""
    summary_en: str = ""
    category: str = "general"
    price_irr: int = Field(default=0, ge=0)
    validity_months: int = Field(default=24, ge=6, le=60)
    blueprint: dict[str, Any]
    duration_min: int = Field(ge=5, le=180)
    cut_score: float = Field(default=60.0, ge=1, le=99)
    levels: list[dict[str, Any]] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["fa"])
    has_coding: bool = False
    status: Literal["draft", "active"] = "draft"


@router.post(
    "/ops/tests",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 409, 422),
)
async def create_library_test(body: TestIn, session: OpsDB, principal: Staff) -> dict[str, Any]:
    """A new library test with its first blueprint version and the achievement its badge awards."""
    if (await session.scalars(select(Test).where(Test.slug == body.slug))).first() is not None:
        raise Problem(409, "conflict", "A test with this slug exists")
    test_id, achievement_id = new_id("tst"), new_id("ach")
    session.add(
        Achievement(
            id=achievement_id,
            tenant_id=LIBRARY,
            name_fa=body.title_fa,
            name_en=body.title_en,
            criteria_md=f"Scored at or above the cut score of «{body.title_en}» ({body.level}), with a clear integrity review.",
            skill_ids=[body.skill_id],
            alignment=[],
            validity_months=body.validity_months,
            test_id=test_id,
        )
    )
    test = Test(
        id=test_id,
        tenant_id=LIBRARY,
        slug=body.slug,
        skill_id=body.skill_id,
        level=body.level,
        title_fa=body.title_fa,
        title_en=body.title_en,
        summary_fa=body.summary_fa,
        summary_en=body.summary_en,
        category=body.category,
        price_irr=body.price_irr,
        validity_months=body.validity_months,
        languages=body.languages,
        has_coding=body.has_coding,
        status=body.status,
        current_version=1,
        achievement_id=achievement_id,
        signals=list(body.blueprint.get("signals") or []),
    )
    session.add(test)
    await session.flush()
    session.add(
        TestVersion(
            test_id=test.id,
            tenant_id=LIBRARY,
            version=1,
            blueprint=body.blueprint,
            duration_min=body.duration_min,
            cut_score=body.cut_score,
            levels=body.levels,
        )
    )
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="library.test_created",
        target=test.id,
        details={"slug": body.slug},
    )
    return _test_view(test, await session.get(TestVersion, (test.id, 1)))


class TestPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "active", "retired"] | None = None
    price_irr: int | None = Field(default=None, ge=0)
    blueprint: dict[str, Any] | None = None
    duration_min: int | None = Field(default=None, ge=5, le=180)
    levels: list[dict[str, Any]] | None = None
    title_fa: str | None = None
    title_en: str | None = None


@router.patch(
    "/ops/tests/{test_id}", response_model=dict[str, Any], responses=problem_responses(403, 404)
)
async def update_library_test(
    test_id: str, body: TestPatch, session: OpsDB, principal: Staff
) -> dict[str, Any]:
    """A blueprint change makes a new version: running attempts stay on theirs, badges record it."""
    test = await get(session, Test, test_id, lock=True)
    current = await session.get(TestVersion, (test.id, test.current_version))
    assert current is not None  # noqa: S101
    patch = body.model_dump(exclude_unset=True)
    if {"blueprint", "duration_min", "levels"} & patch.keys():
        version = TestVersion(
            test_id=test.id,
            tenant_id=LIBRARY,
            version=test.current_version + 1,
            blueprint=patch.get("blueprint", current.blueprint),
            duration_min=patch.get("duration_min", current.duration_min),
            cut_score=current.cut_score,
            levels=patch.get("levels", current.levels),
            angoff=None,  # a panel judged the version it saw; the cut carries over as a starting value
        )
        session.add(version)
        test.current_version = version.version
        current = version
    for field in ("status", "price_irr", "title_fa", "title_en"):
        if field in patch:
            setattr(test, field, patch[field])
    if test.status == "retired":
        audit(
            session,
            tenant_id=None,
            actor=principal.sub,
            action="library.test_retired",
            target=test.id,
            details={},
        )
    return _test_view(test, current)


class PanelIn(BaseModel):
    expert_id: str = Field(max_length=40)
    ratings: dict[str, float] = Field(
        description="item id → probability a minimally competent candidate answers it correctly"
    )


class CutScoreIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    panel: list[PanelIn] = Field(min_length=5, max_length=30)
    expected_version: int | None = Field(default=None, ge=1)
    question_versions: dict[str, StrictInt] | None = None


@router.post(
    "/ops/tests/{test_id}/cut-scores",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 404, 409, 422),
)
async def set_cut_score(
    test_id: str, body: CutScoreIn, session: OpsDB, principal: Staff
) -> dict[str, Any]:
    """Angoff method: at least five experts rate each question; the cut score is the mean of their
    expected scores, saved with a new test version. Only a "Tavan level" is claimed, nothing official."""
    test = await get(session, Test, test_id, lock=True)
    current = await session.get(TestVersion, (test.id, test.current_version))
    assert current is not None  # noqa: S101
    if body.expected_version is not None and body.expected_version != test.current_version:
        raise Problem(409, "conflict", "Reload the test. Its version changed during review.")
    experts = [p.expert_id.strip() for p in body.panel]
    if not all(experts) or len({name.casefold() for name in experts}) != len(experts):
        raise Problem(422, "validation-error", "Each expert must have a distinct, nonempty ID")
    item_ids = body.panel[0].ratings.keys()
    if not item_ids or any(not key.strip() or key != key.strip() for key in item_ids):
        raise Problem(422, "validation-error", "Provide question IDs without surrounding spaces")
    if any(p.ratings.keys() != item_ids for p in body.panel):
        raise Problem(422, "validation-error", "Every expert must rate the same questions")
    if any(not 0 <= v <= 1 for p in body.panel for v in p.ratings.values()):
        raise Problem(422, "validation-error", "Ratings must be probabilities between 0 and 1")
    if body.question_versions is not None:
        if body.expected_version is None or body.question_versions.keys() != item_ids:
            raise Problem(
                422, "validation-error", "Match the test version and all rated questions."
            )
        if test.tenant_id != LIBRARY or current.tenant_id != LIBRARY:
            raise not_found()
        rows = await library_review.eligible(session, current, "library")
        if not library_review.reviewed(rows, body.question_versions):
            raise Problem(
                409, "conflict", "Review the current versions of all exam questions first."
            )
        authors = {(row.author_id or "").strip().casefold() for row in rows}
        if any(expert.casefold() in authors | {"tavan-seed"} for expert in experts):
            raise Problem(422, "validation-error", "An author cannot rate their own questions.")
    totals = [100.0 * statistics.fmean(p.ratings.values()) for p in body.panel]
    cut = round(statistics.fmean(totals), 1)
    levels = current.levels or [{"level": test.level, "min": cut}]
    levels = [{**row, "min": cut} if row["level"] == test.level else row for row in levels]
    version = TestVersion(
        test_id=test.id,
        tenant_id=LIBRARY,
        version=test.current_version + 1,
        blueprint=current.blueprint,
        duration_min=current.duration_min,
        cut_score=cut,
        levels=levels,
        angoff={
            "panel_size": len(body.panel),
            "mean": cut,
            "sd": round(statistics.pstdev(totals), 2),
            "items": len(item_ids),
            "experts": experts,
            **({"question_versions": body.question_versions} if body.question_versions else {}),
        },
    )
    session.add(version)
    test.current_version = version.version
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="library.cut_score_set",
        target=test.id,
        details={"cut": cut, "panel": len(body.panel)},
    )
    return _test_view(test, version)


@router.get(
    "/ops/tests/{test_id}/review",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 422),
)
async def review_library_questions(
    test_id: str,
    expected_version: Annotated[int, Query(ge=1)],
    session: OpsDB,
    principal: Staff,
    response: Response,
    pool: Literal["library", "practice"] = "library",
    item_id: Annotated[str | None, Query(min_length=1, max_length=40)] = None,
    item_version: Annotated[int | None, Query(ge=1)] = None,
) -> dict[str, Any]:
    """Staff can view one selected question. The index never contains questions or answers."""
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Robots-Tag"] = "noindex, noarchive"
    if (item_id is None) != (item_version is None):
        raise Problem(422, "validation-error", "Select a question and its version.")
    current = await library_review.current(session, test_id, expected_version)
    rows = await library_review.eligible(session, current, pool)
    result: dict[str, Any] = {
        "test_id": test_id,
        "version": current.version,
        "pool": pool,
        "cut_score": current.cut_score,
        "cut_basis": cut_basis(current)["cut_basis"],
        "items": [library_review.metadata(row) for row in rows],
    }
    if item_id and item_version:
        row = await library_review.selected_item(
            session, rows, item_id, item_version, pool, lock=False
        )
        library_review.log_review(session, principal.sub, row, current, "opened")
        result["selected"] = {
            **library_review.metadata(row),
            "body_md": row.body_md,
            "alt_text": row.alt_text,
            "options": [o["text_md"] for o in row.options],
            "can_decide": library_review.status(row) == "pending"
            and library_review.independent(row.author_id, principal.sub),
        }
    return result


class LibraryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    pool: Literal["library", "practice"]
    item_id: str = Field(min_length=1, max_length=40)
    item_version: int = Field(ge=1)
    decision: Literal["approve", "wording", "scoring", "accessibility", "fairness"]
    confirmed: StrictBool


@router.post(
    "/ops/tests/{test_id}/review",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409, 422),
)
async def record_library_review(
    test_id: str, body: LibraryDecision, session: OpsDB, principal: Staff, response: Response
) -> dict[str, Any]:
    """Record an independent person's explicit decision on one question version."""
    response.headers["Cache-Control"] = "private, no-store"
    if not body.confirmed:
        raise Problem(422, "validation-error", "Confirm the decision before recording it.")
    current = await library_review.current(session, test_id, body.expected_version, lock=True)
    rows = await library_review.eligible(session, current, body.pool)
    row = await library_review.selected_item(
        session, rows, body.item_id, body.item_version, body.pool, lock=True
    )
    return library_review.decide(session, principal.sub, row, current, body.decision)


class LibraryItemIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    body_md: str


@router.post(
    "/ops/items",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(403, 422),
)
async def create_library_item(
    body: dict[str, Any],
    session: OpsDB,
    principal: Staff,
    platform: PlatformDep,
    pool: Literal["library", "practice"] = "library",
    status: Literal["draft", "pilot", "active"] = "pilot",
) -> dict[str, Any]:
    """Library content: written by the content team, ``pilot`` until calibrated (spec §5)."""
    item = await items_service.create(
        session,
        platform,
        tenant_id=LIBRARY,
        actor=principal.sub,
        data=body,
        pool=pool,
        status=status,
    )
    return items_service.public_view(
        item, task=await items_service.task_of(session, item), reveal=False
    )


@router.get(
    "/ops/calibration", response_model=list[dict[str, Any]], responses=problem_responses(403)
)
async def list_calibration(session: OpsDB, principal: Staff) -> list[dict[str, Any]]:
    """Nightly 2PL proposals waiting for the content team: activate, or retire a weak question."""
    rows = (
        await session.scalars(
            select(Calibration)
            .where(Calibration.status == "proposed")
            .order_by(Calibration.created_at)
        )
    ).all()
    return [
        {
            "item_id": r.item_id,
            "version": r.version,
            "n": r.n,
            "a": r.a,
            "b": r.b,
            "proposal": r.proposal,
            "reason": r.reason,
        }
        for r in rows
    ]


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["apply", "reject"] = "apply"


@router.post(
    "/ops/calibration/{item_id}/apply",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def apply_calibration(
    item_id: str, body: ApplyIn, session: OpsDB, principal: Staff
) -> dict[str, Any]:
    """Apply a proposal: the parameters are written and the question goes ``active`` (or ``retired``)."""
    row = (
        await session.scalars(
            select(Calibration)
            .where(Calibration.item_id == item_id, Calibration.status == "proposed")
            .order_by(Calibration.version.desc())
        )
    ).first()
    if row is None:
        raise not_found("proposal")
    item = await session.get(Item, (row.item_id, row.version))
    if item is None:
        raise not_found("question")
    if body.action == "reject":
        row.status = "rejected"
    else:
        row.status = "applied"
        item.irt_a, item.irt_b = row.a, row.b
        item.status = "active" if row.proposal == "activate" else "retired"
        audit(
            session,
            tenant_id=None,
            actor=principal.sub,
            action="library.calibration_applied",
            target=item.id,
            details={"proposal": row.proposal, "a": row.a, "b": row.b},
        )
    return {"item_id": item_id, "status": row.status, "item_status": item.status}


@router.get(
    "/ops/item-reports", response_model=Page[dict[str, Any]], responses=problem_responses(403)
)
async def list_item_reports(
    session: OpsDB,
    principal: Staff,
    status: Literal["open", "accepted", "rejected"] | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    stmt = select(ItemReport)
    if status:
        stmt = stmt.where(ItemReport.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=ItemReport.created_at,
        id_=ItemReport.id,
        limit=limit,
        cursor=cursor,
    )
    counts = {
        (item_id, version): int(count)
        for item_id, version, count in await session.execute(
            select(ItemReport.item_id, ItemReport.item_version, func.count())
            .where(ItemReport.item_id.in_({r.item_id for r in rows}))
            .group_by(ItemReport.item_id, ItemReport.item_version)
        )
    }
    return Page[dict[str, Any]](
        items=[
            {
                "id": r.id,
                "attempt_id": r.attempt_id,
                "item_id": r.item_id,
                "item_version": r.item_version,
                "reason": r.reason,
                "note": r.note,
                "status": r.status,
                "reports_for_item": counts[(r.item_id, r.item_version)],
                "created_at": r.created_at,
            }
            for r in rows
        ],
        next_cursor=nxt,
    )


class ReportResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accept: bool
    resolution: str = Field(min_length=3, max_length=500)


@router.post(
    "/ops/item-reports/{report_id}/resolve",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def resolve_item_report(
    report_id: str, body: ReportResolveIn, session: OpsDB, principal: Staff
) -> dict[str, Any]:
    """Accept: the question leaves every attempt's score, the grader scores them again and publishes
    ``tavan.attempt.scored`` with the next revision. Reject: just closes the report."""
    report = await get(session, ItemReport, report_id, lock=True)
    if report.status != "open":
        raise Problem(
            409, "invalid-transition", "Already resolved", current=report.status, target="resolved"
        )
    report.status, report.resolution, report.resolved_by, report.resolved_at = (
        ("accepted" if body.accept else "rejected"),
        body.resolution,
        principal.sub,
        clock.now(),
    )
    queued = 0
    if body.accept:
        attempts = (
            await session.scalars(
                select(Attempt.id).where(
                    Attempt.status.in_(["scored", "scored_provisional", "submitted"]),
                    Attempt.mode.in_(["employer", "badge_exam"]),
                )
            )
        ).all()
        for attempt_id in attempts:
            attempt = await session.get(Attempt, attempt_id)
            if attempt and any(
                p["item_id"] == report.item_id and int(p["item_version"]) == report.item_version
                for p in attempt.plan
            ):
                emit(
                    session,
                    type="tavan.grading.requested",
                    subject=attempt_id,
                    tenant_id=attempt.tenant_id,
                    data={"attempt_id": attempt_id, "reason": f"item_excluded:{report.item_id}"},
                    private=True,
                )
                queued += 1
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="item_report.resolved",
        target=report.id,
        details={"accept": body.accept, "attempts": queued},
    )
    return {"id": report.id, "status": report.status, "attempts_queued": queued}


@router.get(
    "/ops/accommodations", response_model=Page[dict[str, Any]], responses=problem_responses(403)
)
async def list_accommodations(
    session: OpsDB,
    principal: Staff,
    status: Literal["pending", "approved", "rejected"] | None = "pending",
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    """Requests for extra time or breaks. The reason is not shown to anyone but the staff who decide."""
    stmt = select(Accommodation)
    if status:
        stmt = stmt.where(Accommodation.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=Accommodation.created_at,
        id_=Accommodation.id,
        limit=limit,
        cursor=cursor,
    )
    return Page[dict[str, Any]](
        items=[
            {
                "id": r.id,
                "user_id": r.user_id,
                "type": r.type,
                "status": r.status,
                "invitation_id": r.invitation_id,
                "created_at": r.created_at,
            }
            for r in rows
        ],
        next_cursor=nxt,
    )


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


@router.post(
    "/ops/accommodations/{accommodation_id}/decision",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def decide_accommodation(
    accommodation_id: str, body: DecisionIn, session: OpsDB, principal: Staff, platform: PlatformDep
) -> dict[str, Any]:
    row = await get(session, Accommodation, accommodation_id, lock=True)
    if row.status != "pending":
        raise Problem(
            409, "invalid-transition", "Already decided", current=row.status, target="decided"
        )
    row.status, row.approved_by, row.decided_at = (
        ("approved" if body.approve else "rejected"),
        principal.sub,
        clock.now(),
    )
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="accommodation.decided",
        target=row.id,
        details={"approve": body.approve, "type": row.type},
    )
    await platform.notify(
        Notification(
            recipient=Recipient(user_id=row.user_id),
            template="tavan.accommodation_decision",
            data={"approved": body.approve, "type": row.type},
            channels=["in_app", "email"],
            idempotency_key=f"acc:{row.id}",
        )
    )
    return {"id": row.id, "status": row.status}


class VoidIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=200)


@router.post(
    "/ops/attempts/{attempt_id}/void",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404, 409),
)
async def void_attempt(
    attempt_id: str, body: VoidIn, session: OpsDB, principal: Staff, platform: PlatformDep
) -> dict[str, Any]:
    """Our error: the attempt is voided and the candidate gets a free, immediate re-take."""
    attempt = await get(session, Attempt, attempt_id, lock=True)
    if attempt.status == "voided":
        return {"id": attempt.id, "status": "voided"}
    attempt.status, attempt.voided_reason = "voided", body.reason
    badge = (
        await session.scalars(
            select(Badge).where(Badge.attempt_id == attempt.id, Badge.status == "active")
        )
    ).first()
    if badge is not None:
        await badges.revoke(session, platform, badge, reason="key_error", actor=principal.sub)
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="attempt.voided",
        target=attempt.id,
        details={"reason": body.reason},
    )
    return {"id": attempt.id, "status": "voided", "free_retake": True}


@router.get(
    "/ops/leak-alerts", response_model=list[dict[str, Any]], responses=problem_responses(403)
)
async def leak_alerts(session: OpsDB, principal: Staff) -> list[dict[str, Any]]:
    """Library questions past their exposure cap and the reports that point to a leak."""
    rows = (
        await session.scalars(
            select(Item).where(
                Item.tenant_id == LIBRARY,
                Item.status == "active",
                Item.exposure_count >= Item.exposure_cap,
            )
        )
    ).all()
    return [
        {
            "item_id": r.id,
            "version": r.version,
            "exposure": r.exposure_count,
            "cap": r.exposure_cap,
            "action": "rotate",
        }
        for r in rows
    ]


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["integrity", "key_error"]
    note: str = Field(min_length=5, max_length=500)


@router.post(
    "/badges/{badge_id}/revoke",
    response_model=dict[str, Any],
    responses=problem_responses(403, 404),
)
async def revoke_badge(
    badge_id: str, body: RevokeIn, session: OpsDB, principal: Staff, platform: PlatformDep
) -> dict[str, Any]:
    """Revoke with a reason: the Status List is re-signed at once and ``tavan.badge.revoked`` is published."""
    badge = await badges.get_badge_public(session, badge_id)
    if badge is None:
        raise not_found("badge")
    await badges.revoke(session, platform, badge, reason=body.reason, actor=principal.sub)
    audit(
        session,
        tenant_id=None,
        actor=principal.sub,
        action="badge.revoke_note",
        target=badge.id,
        details={"note": body.note},
    )
    return {
        "id": badge.id,
        "status": badge.status,
        "reason": badge.revocation_reason,
        "revoked_at": badge.revoked_at,
    }
