"""Load the library: 30 tests, their question banks (exam and practice pools), coding tasks with
hidden tests, achievements and role templates. Idempotent: ``python -m tavan_api.seed``.

Nothing here claims evidence that does not exist: questions carry no IRT parameters (scores are the
share of right answers until the nightly calibration has 200 real answers and a person applied its
proposal), no reviewer is named, and a cut score is a starting value by level until a panel sets it."""

import asyncio
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.db import SessionMaker, create_sessionmaker, system_session
from tavan_api.ids import new_id
from tavan_api.models.content import Achievement, CodingTask, Item, RoleTemplate, Test, TestVersion
from tavan_api.seed import banks_general as general
from tavan_api.seed import banks_tech as tech
from tavan_api.seed import catalog, parametric, tasks
from tavan_api.services.common import LIBRARY, seal_secret
from tavan_api.settings import get_settings
from tavan_common.persian import normalize_text

log = structlog.get_logger()
# the starting cut by level, in percent of right answers; ``services/cut.py`` says so wherever it is shown
STARTING_CUT = {"basic": 55.0, "intermediate": 60.0, "advanced": 65.0}
BANKS: dict[str, list[tech.MC]] = {
    "python.core": tech.PYTHON_CORE,
    "python.ds": tech.PYTHON_DS,
    "python.backend": tech.PYTHON_BACKEND,
    "js.core": tech.JS_CORE,
    "ts.core": tech.TS_CORE,
    "java.core": tech.JAVA_CORE,
    "go.core": tech.GO_CORE,
    "php.core": tech.PHP_CORE,
    "cpp.core": tech.CPP_CORE,
    "sql.core": tech.SQL_CORE,
    "react.core": tech.REACT_CORE,
    "git.core": tech.GIT_CORE,
    "web.core": tech.WEB_CORE,
    "excel.formulas": general.EXCEL,
    "accounting.general": general.ACCOUNTING,
    "payroll.insurance": general.PAYROLL,
    "english.grammar": general.EN_GRAMMAR,
    "english.reading": general.EN_READING,
    "persian.writing": general.PERSIAN_WRITING,
    "support.core": general.SUPPORT,
    "marketing.digital": general.MARKETING,
}
PRACTICE_SHARE = 3  # the last items of every bank go to the practice pool; exam and practice never share a question


def _en(skill: str) -> str:
    return "en" if skill.startswith("english.") else "fa"


def _mcq(skill: str, row: tech.MC, *, pool: str, status: str) -> Item:
    difficulty, body, options, correct, explanation = row
    letters = "abcd"
    return Item(
        id=new_id("itm"),
        version=1,
        tenant_id=LIBRARY,
        type="mcq_single",
        pool=pool,
        skill_ids=[skill],
        lang=_en(skill),
        title="",
        body_md=normalize_text(body) if _en(skill) == "fa" else body,
        options=[{"id": letters[i], "text_md": text} for i, text in enumerate(options)],
        answer_key_enc=seal_secret(LIBRARY, {"correct": [letters[correct]]}),
        explanation_md=explanation if pool == "practice" else None,
        difficulty=difficulty,
        points=1.0,
        status=status,
        origin="seed",
        author_id="tavan-seed",
        exposure_cap=20000,
    )


def build_items() -> list[Item]:
    rows: list[Item] = []
    for skill, bank in BANKS.items():
        split = max(len(bank) - PRACTICE_SHARE, 1)
        exam, practice = bank[:split], bank[split:] if len(bank) > PRACTICE_SHARE else bank[-1:]
        for index, row in enumerate(exam):
            rows.append(
                _mcq(
                    skill,
                    row,
                    pool="library",
                    status="pilot" if index == len(exam) - 1 and len(exam) > 4 else "active",
                )
            )
        rows.extend(_mcq(skill, row, pool="practice", status="active") for row in practice)
    for skill, difficulty, body, params, key in parametric.PARAMETRIC:
        for pool in ("library", "practice"):
            rows.append(
                Item(
                    id=new_id("itm"),
                    version=1,
                    tenant_id=LIBRARY,
                    type="numeric",
                    pool=pool,
                    skill_ids=[skill],
                    lang="fa",
                    body_md=body,
                    params=params,
                    answer_key_enc=seal_secret(LIBRARY, key),
                    explanation_md=(
                        "پاسخ را با همان فرمول درس حساب کنید؛ ارقام هر بار فرق می‌کنند."
                        if pool == "practice"
                        else None
                    ),
                    difficulty=difficulty,
                    status="active",
                    origin="seed",
                    author_id="tavan-seed",
                    exposure_cap=20000,
                )
            )
    for skill, difficulty, body, accepted, explanation in parametric.SHORT:
        for pool in ("library", "practice"):
            rows.append(
                Item(
                    id=new_id("itm"),
                    version=1,
                    tenant_id=LIBRARY,
                    type="short",
                    pool=pool,
                    skill_ids=[skill],
                    lang="fa",
                    body_md=body,
                    answer_key_enc=seal_secret(LIBRARY, {"accepted": accepted}),
                    explanation_md=explanation if pool == "practice" else None,
                    difficulty=difficulty,
                    status="active",
                    origin="seed",
                    author_id="tavan-seed",
                    exposure_cap=20000,
                )
            )
    for essay in catalog.ESSAYS:
        rows.append(
            Item(
                id=new_id("itm"),
                version=1,
                tenant_id=LIBRARY,
                type="essay",
                pool="library",
                skill_ids=[essay["skill"]],
                lang="fa",
                body_md=essay["body"],
                rubric=essay["rubric"],
                difficulty=essay["difficulty"],
                points=3.0,
                status="active",
                origin="seed",
                author_id="tavan-seed",
                exposure_cap=20000,
            )
        )
    return rows


def build_tasks() -> list[tuple[Item, CodingTask]]:
    out: list[tuple[Item, CodingTask]] = []
    for spec in tasks.TASKS + tasks.SQL_TASKS:
        is_sql = "schema" in spec
        item = Item(
            id=new_id("itm"),
            version=1,
            tenant_id=LIBRARY,
            type="sql" if is_sql else "code",
            pool="library",
            skill_ids=[spec["skill"]],
            lang="fa",
            title=spec["key"],
            body_md=spec["body"],
            difficulty=spec["difficulty"],
            points=4.0,
            status="active",
            origin="seed",
            author_id="tavan-seed",
            exposure_cap=20000,
        )
        task = CodingTask(
            item_id=item.id,
            item_version=1,
            tenant_id=LIBRARY,
            languages=["sql"] if is_sql else tasks.ALL_LANGS,
            starter_code={} if is_sql else tasks.STARTERS,
            sample_tests=spec["samples"],
            hidden_tests_enc=seal_secret(
                LIBRARY,
                [
                    {"input": t["input"], "expected": t["expected"], "weight": t.get("weight", 1)}
                    for t in spec["hidden"]
                ],
            ),
            checker=spec.get("checker", {"kind": "exact"}),
            limits=spec.get("limits", {"time_ms": 2000, "memory_mb": 256}),
            sql_schema=spec.get("schema"),
        )
        out.append((item, task))
    return out


async def seed_library(session: AsyncSession) -> dict[str, int]:
    if (await session.scalars(select(Test.id).limit(1))).first() is not None:
        return {"tests": 0, "items": 0}
    items = build_items()
    session.add_all(items)
    for item, task in build_tasks():
        session.add(item)
        await session.flush()
        session.add(task)
    by_slug: dict[str, str] = {}
    for (
        slug,
        skill,
        level,
        fa,
        en,
        sum_fa,
        sum_en,
        category,
        minutes,
        langs,
        sections,
    ) in catalog.TESTS:
        test_id, achievement_id = new_id("tst"), new_id("ach")
        by_slug[slug] = test_id
        coding = any(s["coding"] for s in sections)
        session.add(
            Achievement(
                id=achievement_id,
                tenant_id=LIBRARY,
                name_fa=fa,
                name_en=en,
                criteria_md=f"Reached the cut score of the Tavan test “{en}” ({level}) with a clear integrity review. The level is a Tavan level; it makes no claim of equivalence to an official certificate.",
                skill_ids=[skill],
                alignment=[
                    {
                        "uri": f"https://tavan.resana.ai/skills/{skill}",
                        "name": en,
                        "framework": "Tavan",
                    }
                ],
                validity_months=24,
                test_id=test_id,
            )
        )
        session.add(
            Test(
                id=test_id,
                tenant_id=LIBRARY,
                slug=slug,
                skill_id=skill,
                level=level,
                title_fa=fa,
                title_en=en,
                summary_fa=sum_fa,
                summary_en=sum_en,
                languages=langs,
                category=category,
                has_coding=coding,
                status="active",
                current_version=1,
                price_irr=catalog.PRICE[level],
                validity_months=24,
                achievement_id=achievement_id,
                signals=catalog.SIGNALS_CODE if coding else catalog.SIGNALS,
            )
        )
        await session.flush()
        cut = STARTING_CUT[level]
        session.add(
            TestVersion(
                test_id=test_id,
                tenant_id=LIBRARY,
                version=1,
                blueprint={
                    "sections": sections,
                    "tools": {"calculator": any(s.get("calculator") for s in sections)},
                    "signals": catalog.SIGNALS_CODE if coding else catalog.SIGNALS,
                    "ai_policy": "not_allowed",
                    "randomize": True,
                },
                duration_min=minutes,
                cut_score=cut,
                levels=[{"level": level, "min": cut}],
            )
        )
    for rid, fa, en, slugs in catalog.ROLE_TEMPLATES:
        session.add(
            RoleTemplate(
                id=f"rt_{rid}",
                tenant_id=LIBRARY,
                title_fa=fa,
                title_en=en,
                skill_ids=sorted({s for s in slugs}),
                components=[{"test_id": by_slug[s], "slug": s} for s in slugs],
            )
        )
    await session.flush()
    return {
        "tests": len(catalog.TESTS),
        "items": len(items) + len(tasks.TASKS) + len(tasks.SQL_TASKS),
    }


async def seed(sessionmaker: SessionMaker) -> dict[str, Any]:
    async with system_session(sessionmaker) as session:
        return await seed_library(session)


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    print(await seed(sessionmaker))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
