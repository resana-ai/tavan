"""Read-only checklist of the library questions and test versions awaiting review."""

import argparse
import asyncio
import json
from collections import Counter
from typing import Any

from sqlalchemy import and_, func, select, text
from sqlalchemy.orm import load_only

from tavan_api.db import SessionMaker, create_sessionmaker, set_tenant
from tavan_api.models.content import Item, Test, TestVersion
from tavan_api.services import library_review
from tavan_api.services.common import LIBRARY
from tavan_api.services.cut import cut_basis
from tavan_api.settings import get_settings


async def inventory(maker: SessionMaker, *, workbook: bool = False) -> dict[str, Any]:
    """Collect metadata in one library snapshot without reading questions, answers or attempts."""
    async with maker() as session, session.begin():
        await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        await set_tenant(session, LIBRARY)
        reviewer = func.lower(func.btrim(Item.reviewed_by))
        author = func.lower(func.btrim(Item.author_id))
        independent = and_(
            reviewer.is_not(None),
            reviewer.not_in(("", "tavan-seed")),
            author.is_not(None),
            author != "",
            reviewer != author,
        )
        selected = await session.execute(
            select(
                Item.id,
                Item.version,
                Item.pool,
                Item.type,
                Item.status,
                independent.label("evidence"),
            )
            .where(
                Item.tenant_id == LIBRARY,
                Item.pool.in_(("library", "practice")),
                Item.status.in_(("active", "pilot")),
            )
            .order_by(Item.pool, Item.type, Item.id, Item.version)
        )
        questions = list(selected)
        versions = await session.execute(
            select(Test.id, Test.slug, Test.current_version, TestVersion)
            .select_from(Test)
            .outerjoin(
                TestVersion,
                and_(
                    TestVersion.tenant_id == LIBRARY,
                    TestVersion.test_id == Test.id,
                    TestVersion.version == Test.current_version,
                ),
            )
            .options(
                load_only(
                    TestVersion.angoff, TestVersion.cut_score, TestVersion.blueprint, raiseload=True
                )
            )
            .where(Test.tenant_id == LIBRARY, Test.status == "active")
            .order_by(Test.slug)
        )
        tests: list[dict[str, Any]] = []
        packet: list[dict[str, Any]] = []
        for test_id, slug, number, row in versions:
            test = {
                "slug": slug,
                "version": number,
                "evidence": cut_basis(row)["cut_basis"] if row else "missing",
            }
            tests.append(test)
            if workbook and row:
                exam = await library_review.eligible(session, row, "library")
                practice = await library_review.eligible(session, row, "practice")
                bound = (row.angoff or {}).get("question_versions")
                packet.append(
                    {
                        **test,
                        "test_id": test_id,
                        "review_path": f"/studio/review/{test_id}?version={number}",
                        "current_cut_score": row.cut_score,
                        "panel_matches_current_exam": (
                            test["evidence"] == "panel"
                            and isinstance(bound, dict)
                            and library_review.reviewed(exam, bound)
                        ),
                        "exam": [library_review.metadata(item) for item in exam],
                        "practice": [library_review.metadata(item) for item in practice],
                        "draft": {
                            "expected_version": number,
                            "question_versions": {item.id: item.version for item in exam},
                            "panel": [
                                {"expert_id": "", "ratings": {item.id: None for item in exam}}
                                for _ in range(5)
                            ],
                        },
                    }
                )
        unreviewed = [
            {"id": q.id, "version": q.version, "pool": q.pool, "type": q.type, "status": q.status}
            for q in questions
            if not q.evidence
        ]
    return {
        "question_versions": len(questions),
        "pools": dict(Counter(q.pool for q in questions)),
        "needs_question_review": unreviewed,
        "active_tests": len(tests),
        "needs_panel_review": [test for test in tests if test["evidence"] != "panel"],
        "missing_library": not questions or not tests,
        **({"review_package": packet} if workbook else {}),
    }


async def main(require_evidence: bool, *, workbook: bool = False) -> int:
    engine, maker = create_sessionmaker(str(get_settings().database_url))
    try:
        report = await inventory(maker, workbook=workbook or require_evidence)
    finally:
        await engine.dispose()
    sheets = report.get("review_package", [])
    if not workbook:
        report.pop("review_package", None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    pending = bool(
        report["missing_library"]
        or report["needs_panel_review"]
        or report["needs_question_review"]
        or any(not row["panel_matches_current_exam"] for row in sheets)
    )
    return int(require_evidence and pending)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-evidence",
        action="store_true",
        help="Exit 1 for missing content or review records.",
    )
    parser.add_argument(
        "--review-package",
        action="store_true",
        help="Include versioned test memberships, marks, private review paths and blank rating sheets.",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.require_evidence, workbook=args.review_package)))
