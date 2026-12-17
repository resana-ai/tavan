"""The public catalogue: tests, a sample question per test, role templates, languages (no sign-in)."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from tavan_api.deps import PublicDB
from tavan_api.domain.display import toman
from tavan_api.errors import problem_responses
from tavan_api.listing import Counted, contains, folded, listing
from tavan_api.models.content import Item, RoleTemplate, Test, TestVersion
from tavan_api.pagination import Cursor, Limit, Page, paginate
from tavan_api.problems import not_found
from tavan_api.ratelimit import limit
from tavan_api.services import coding
from tavan_api.services.common import LIBRARY, bind_tenant, current_versions
from tavan_api.services.cut import cut_basis

router = APIRouter(tags=["catalog"], dependencies=[Depends(limit("catalog"))])

FRESH_AFTER = 200  # attempts before a test stops being "new" (spec §3)


class TestSummary(BaseModel):
    id: str
    slug: str
    skill_id: str
    level: str
    title_fa: str
    title_en: str
    summary_fa: str
    summary_en: str
    languages: list[str]
    category: str
    has_coding: bool
    code_off: bool = False  # it has code and running code is not switched on here
    duration_min: int
    question_count: int
    price_irr: int
    price_display: str
    validity_months: int
    is_new: bool
    version: int


class SectionInfo(BaseModel):
    id: str
    title_fa: str
    title_en: str
    skill_id: str | None = None
    question_count: int
    minutes: int | None = None
    coding: bool = False
    calculator: bool = False


class TestDetail(TestSummary):
    sections: list[SectionInfo]
    signals: list[str]
    ai_policy: str
    level_meaning: dict[str, str]
    cut_score: float = Field(description="0 to 100; what a badge exam has to reach")
    cut_basis: Literal["panel", "start"] = Field(
        description="panel: set by experts; start: a starting value of Tavan, no panel yet"
    )
    cut_note_fa: str
    cut_note_en: str
    not_official: str
    not_official_en: str


class LanguageInfo(BaseModel):
    id: str
    label: str
    filename: str
    version: str


LEVEL_MEANING = {
    "basic": {
        "fa": "پایه: با مفاهیم اصلی آشناست و با راهنمایی کار را پیش می‌برد.",
        "en": "Basic: knows the core concepts and works with guidance.",
    },
    "intermediate": {
        "fa": "متوسط: کار روزمره را مستقل انجام می‌دهد.",
        "en": "Intermediate: handles everyday work independently.",
    },
    "advanced": {
        "fa": "پیشرفته: مسئله‌های پیچیده را حل می‌کند و دیگران را راهنمایی می‌کند.",
        "en": "Advanced: solves complex problems and guides others.",
    },
}
NOT_OFFICIAL = {
    "fa": "نشان توان گواهی‌نامه‌ی دولتی (مثل گواهی سازمان آموزش فنی و حرفه‌ای) نیست و هم‌ترازی با CEFR یا مدرک رسمی ندارد؛ فقط «سطح توان» را نشان می‌دهد.",
    "en": "A Tavan badge is not a government certificate and makes no CEFR or official equivalence claim; it shows a Tavan level only.",
}


def _questions(version: TestVersion) -> int:
    return sum(int(s["count"]) for s in version.blueprint["sections"])


def summary(test: Test, version: TestVersion) -> TestSummary:
    return TestSummary(
        id=test.id,
        slug=test.slug,
        skill_id=test.skill_id,
        level=test.level,
        title_fa=test.title_fa,
        title_en=test.title_en,
        summary_fa=test.summary_fa,
        summary_en=test.summary_en,
        languages=test.languages,
        category=test.category,
        has_coding=test.has_coding,
        code_off=test.has_coding and coding.switched_off(),
        duration_min=version.duration_min,
        question_count=_questions(version),
        price_irr=test.price_irr,
        price_display=toman(test.price_irr),
        validity_months=test.validity_months,
        is_new=test.calibrated_attempts < FRESH_AFTER,
        version=version.version,
    )


@router.get("/tests", response_model=Counted[TestSummary], responses=problem_responses(400, 429))
async def list_tests(
    session: PublicDB,
    skill: Annotated[
        str | None, Query(description="A skill id, or free text in Persian, English or Finglish")
    ] = None,
    level: Annotated[str | None, Query(pattern="^(basic|intermediate|advanced)$")] = None,
    lang: Annotated[str | None, Query(pattern="^(fa|en)$")] = None,
    max_minutes: Annotated[int | None, Query(ge=5, le=240)] = None,
    coding: bool | None = None,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Words of the title, summary, skill or subject"),
    ] = None,
    max_price: Annotated[
        int | None, Query(ge=0, le=100_000_000, description="Highest badge fee, in toman")
    ] = None,
    sort: Literal["-created", "title", "price", "-price", "minutes", "-minutes"] = "-created",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Counted[TestSummary]:
    await bind_tenant(session, LIBRARY)
    title = Test.title_en if lang == "en" else Test.title_fa
    texts = (Test.skill_id, Test.slug, Test.title_fa, Test.title_en, Test.category)
    minutes = (
        select(TestVersion.duration_min)
        .where(TestVersion.test_id == Test.id, TestVersion.version == Test.current_version)
        .scalar_subquery()
    )
    stmt = select(Test).where(
        Test.status == "active",
        minutes.is_not(None),
        *contains(q, *texts, Test.summary_fa, Test.summary_en),
    )
    if max_minutes:
        stmt = stmt.where(minutes <= max_minutes)
    if max_price is not None:
        stmt = stmt.where(Test.price_irr <= max_price * 10)
    if level:
        stmt = stmt.where(Test.level == level)
    if lang:
        stmt = stmt.where(Test.languages.contains([lang]))
    if coding is not None:
        stmt = stmt.where(Test.has_coding == coding)
    if skill:
        stmt = stmt.where(*contains(skill, *texts, Test.summary_en))
    page = await listing(
        session,
        stmt,
        sorts={
            "created": Test.created_at,
            "title": folded(title),
            "price": Test.price_irr,
            "minutes": minutes,
        },
        sort=sort,
        id_=Test.id,
        limit=limit,
        cursor=cursor,
    )
    versions = {v.test_id: v for v in await session.scalars(current_versions(page.rows))}
    return Counted[TestSummary](
        items=[summary(test, versions[test.id]) for test in page.rows],
        next_cursor=page.next_cursor,
        total=page.total,
    )


async def _by_slug(session: Any, slug: str) -> tuple[Test, TestVersion]:
    await bind_tenant(session, LIBRARY)
    test = (
        await session.scalars(
            select(Test).where(
                or_(Test.slug == slug, Test.id == slug), Test.status.in_(["active", "retired"])
            )
        )
    ).first()
    if test is None:
        raise not_found("test")
    version = await session.get(TestVersion, (test.id, test.current_version))
    assert version is not None  # noqa: S101
    return test, version


@router.get("/tests/{slug}", response_model=TestDetail, responses=problem_responses(404, 429))
async def get_test(slug: str, session: PublicDB, response: Response) -> TestDetail:
    test, version = await _by_slug(session, slug)
    sections = [
        SectionInfo(
            id=s["id"],
            title_fa=s.get("title_fa", s["id"]),
            title_en=s.get("title_en", s["id"]),
            skill_id=s.get("skill_id"),
            question_count=int(s["count"]),
            minutes=s.get("minutes"),
            coding=bool(s.get("coding")),
            calculator=bool(s.get("calculator")),
        )
        for s in version.blueprint["sections"]
    ]
    response.headers["Cache-Control"] = "public, max-age=60"
    return TestDetail(
        **summary(test, version).model_dump(),
        sections=sections,
        signals=list(version.blueprint.get("signals") or test.signals),
        ai_policy=str(version.blueprint.get("ai_policy", "not_allowed")),
        level_meaning={k: v["fa"] for k, v in LEVEL_MEANING.items()}
        | {f"{k}_en": v["en"] for k, v in LEVEL_MEANING.items()},
        cut_score=version.cut_score,
        **cut_basis(version),
        not_official=NOT_OFFICIAL["fa"],
        not_official_en=NOT_OFFICIAL["en"],
    )


class SampleQuestion(BaseModel):
    type: str
    body_md: str
    options: list[dict[str, Any]]
    note: str


@router.get(
    "/tests/{slug}/sample",
    response_model=list[SampleQuestion],
    responses=problem_responses(404, 429),
)
async def sample_questions(slug: str, session: PublicDB) -> list[SampleQuestion]:
    """Non-scored sample questions: shown only from the practice pool, with no answer."""
    _test, version = await _by_slug(session, slug)
    skills = [s.get("skill_id") for s in version.blueprint["sections"] if s.get("skill_id")]
    stmt = select(Item).where(
        Item.tenant_id == LIBRARY,
        Item.pool == "practice",
        Item.status == "active",
        Item.type.in_(["mcq_single", "mcq_multi", "numeric", "short"]),
    )
    if skills:
        stmt = stmt.where(Item.skill_ids.overlap(skills))
    rows = (await session.scalars(stmt.order_by(func.md5(Item.id)).limit(3))).all()
    return [
        SampleQuestion(
            type=r.type,
            body_md=r.body_md,
            options=[{"id": o["id"], "text_md": o["text_md"]} for o in r.options],
            note="نمونه‌سؤال غیرامتیازی",
        )
        for r in rows
    ]


class RoleTemplateOut(BaseModel):
    id: str
    title_fa: str
    title_en: str
    skill_ids: list[str]
    components: list[dict[str, Any]]


@router.get(
    "/role-templates", response_model=Page[RoleTemplateOut], responses=problem_responses(429)
)
async def list_role_templates(
    session: PublicDB, limit: Limit = 50, cursor: Cursor = None
) -> Page[RoleTemplateOut]:
    await bind_tenant(session, LIBRARY)
    rows, nxt = await paginate(
        session,
        select(RoleTemplate),
        created_at=RoleTemplate.created_at,
        id_=RoleTemplate.id,
        limit=limit,
        cursor=cursor,
    )
    return Page[RoleTemplateOut](
        items=[
            RoleTemplateOut(
                id=r.id,
                title_fa=r.title_fa,
                title_en=r.title_en,
                skill_ids=r.skill_ids,
                components=r.components,
            )
            for r in rows
        ],
        next_cursor=nxt,
    )


@router.get(
    "/role-templates/{template_id}",
    response_model=RoleTemplateOut,
    responses=problem_responses(404, 429),
)
async def get_role_template(template_id: str, session: PublicDB) -> RoleTemplateOut:
    await bind_tenant(session, LIBRARY)
    row = await session.get(RoleTemplate, template_id)
    if row is None:
        raise not_found("role template")
    return RoleTemplateOut(
        id=row.id,
        title_fa=row.title_fa,
        title_en=row.title_en,
        skill_ids=row.skill_ids,
        components=row.components,
    )


@router.get("/languages", response_model=list[LanguageInfo], responses=problem_responses(429))
async def list_languages(request: Request, response: Response) -> list[LanguageInfo]:
    """The coding languages and the compiler or interpreter version each runs with."""
    from tavan_api.services import languages

    response.headers["Cache-Control"] = "public, max-age=3600"
    return [LanguageInfo(**row) for row in languages.catalogue()]
