"""Authoring and review: own questions with a reviewer who is not the author, essay grading with a
second reader, appeals decided by another reviewer, AI drafts that need a human, bias lint, CSV
import, question reports that take a question out of every score (spec §3, §7, §11)."""

import io
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import ALL_SCOPES
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all, published, pump

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ESSAY = {
    "type": "essay",
    "body_md": "یک نامه‌ی اداری کوتاه برای درخواست گزارش بنویسید.",
    "rubric": {
        "criteria": [
            {"id": "format", "title": "ساختار", "max": 3},
            {"id": "tone", "title": "لحن", "max": 3},
        ]
    },
}


async def approved_item(client: AsyncClient, as_user: Any, data: dict[str, Any]) -> dict[str, Any]:
    as_user("usr_admin")
    item = await ok(await client.post("/v1/items", json=data), 201)
    await ok(await client.post(f"/v1/items/{item['id']}/submit-review"))
    await ok(
        await client.post(
            f"/v1/items/{item['id']}/approve", json={"reason": "ok", "self_review": True}
        ),
        403,
    ) if False else None
    return item


async def test_review_needs_someone_who_is_not_the_author_and_edits_make_versions(
    client: AsyncClient, as_user: Any, library: dict[str, int]
) -> None:
    as_user("usr_admin")
    item = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "mcq_single",
                "body_md": "پایتیخت ایران کدام شهر است؟ یک گزینه را انتخاب کنید",
                "options": [{"id": "a", "text_md": "تهران"}, {"id": "b", "text_md": "شیراز"}],
                "key": {"correct": ["a"]},
            },
        ),
        201,
    )
    assert item["status"] == "draft" and "key" in item  # the author sees the key
    broken = await client.post(
        "/v1/items",
        json={
            "type": "mcq_single",
            "body_md": "یک پرسش بدون کلید درست است",
            "options": [{"id": "a", "text_md": "x"}, {"id": "b", "text_md": "y"}],
            "key": {"correct": ["z"]},
        },
    )
    assert broken.status_code == 422 and broken.json()["type"].endswith("/key-required")
    await ok(await client.post(f"/v1/items/{item['id']}/submit-review"))
    own = await client.post(f"/v1/items/{item['id']}/approve", json={})
    assert own.status_code == 403 and own.json()["type"].endswith("/reviewer-is-author")
    alone = await client.post(f"/v1/items/{item['id']}/approve", json={"self_review": True})
    assert alone.status_code == 403  # the organisation did not allow self-review
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    as_user("usr_reviewer")
    approved = await ok(await client.post(f"/v1/items/{item['id']}/approve", json={}))
    assert approved["status"] == "active" and approved["reviewed_by"] == "usr_reviewer"
    as_user("usr_admin")
    edited = await ok(
        await client.patch(
            f"/v1/items/{item['id']}",
            json={"body_md": "پایتخت ایران کدام شهر است؟ یک گزینه را انتخاب کنید"},
            headers={"If-Match": '"1"'},
        )
    )
    assert (
        edited["version"] == 2 and edited["status"] == "draft"
    )  # a new version; version 1 stays active for existing attempts
    stats = await ok(await client.get(f"/v1/items/{item['id']}/stats"))
    assert stats["available"] is False and stats["needed"] == 30
    await ok(await client.post(f"/v1/items/{item['id']}/retire"))
    revived = await ok(
        await client.patch(
            f"/v1/items/{item['id']}", json={"title": "Again"}, headers={"If-Match": '"2"'}
        )
    )
    # what candidates answered stays as it was: a retired question goes on as a new draft
    assert revived["version"] == 3
    assert revived["status"] == "draft"
    lint = await ok(await client.post(f"/v1/items/{item['id']}/bias-lint", json={"locale": "fa"}))
    assert lint["method"] == "rules" and lint["ai_available"] is False


async def test_a_one_person_organisation_may_review_itself_when_it_says_so_and_it_is_audited(
    client: AsyncClient, as_user: Any, library: dict[str, int], platform: Any, app: Any
) -> None:
    as_user("usr_other_admin", org="org_other")
    solo = {"X-Resana-Org": "org_other"}
    settings = await client.get("/v1/org/settings", headers=solo)
    allowed = await ok(
        await client.patch(
            "/v1/org/settings",
            json={"self_review_allowed": True},
            headers={**solo, "If-Match": settings.headers["etag"]},
        )
    )
    assert allowed["self_review_allowed"] is True
    item = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "short",
                "body_md": "نام پایتخت ایران چیست؟ فقط نام را بنویسید",
                "key": {"accepted": ["تهران"]},
            },
            headers=solo,
        ),
        201,
    )
    await ok(await client.post(f"/v1/items/{item['id']}/submit-review", headers=solo))
    done = await ok(
        await client.post(
            f"/v1/items/{item['id']}/approve", json={"self_review": True}, headers=solo
        )
    )
    assert done["status"] == "active"
    from tests.integration.helpers import published

    assert any(
        e["data"]["details"]["version"] == 1
        for e in await published(app, "core.audit.recorded")
        if e["data"]["action"] == "item.self_review"
    )


async def test_ai_drafts_are_drafts_and_cannot_enter_an_assessment_without_a_reviewer(
    client: AsyncClient, as_user: Any, library: dict[str, int], platform: Any
) -> None:
    as_user("usr_recruiter")
    created = await ok(
        await client.post("/v1/assessments", json={"title": "با پیش‌نویس AI", "skills": ["excel"]}),
        201,
    )
    as_user("usr_admin")
    unavailable = await client.post(
        f"/v1/assessments/{created['id']}/ai-drafts", json={"skill": "excel", "count": 3}
    )
    assert unavailable.status_code == 503 and unavailable.json()["type"].endswith(
        "/ai-unavailable"
    )  # no model: the feature is simply off

    async def model(prompt: str, data: dict[str, Any]) -> dict[str, Any]:
        assert prompt == "prompts/tavan/draft-item"
        if data["type"] == "numeric":
            return {
                "items": [
                    {"type": "numeric", "body": "What is =SUM(3,4)?", "value": 7},
                    {"type": "short", "body": "Unexpected question", "accepted": ["seven"]},
                ]
            }
        return {
            "items": [
                {
                    "type": "mcq_single",
                    "body": f"پرسش پیش‌نویس شماره‌ی {i} درباره‌ی اکسل",
                    "options": [{"id": "a", "text": "الف"}, {"id": "b", "text": "ب"}],
                    "correct": ["a"],
                    "explanation": "...",
                }
                for i in range(3)
            ]
        }

    platform.ai = model
    drafted = await ok(
        await client.post(
            f"/v1/assessments/{created['id']}/ai-drafts", json={"skill": "excel", "count": 3}
        ),
        201,
    )
    assert len(drafted) == 3 and all(
        d["status"] == "draft" and d["origin"] == "ai_drafted" for d in drafted
    )
    numeric = await ok(
        await client.post(
            f"/v1/assessments/{created['id']}/ai-drafts",
            json={"skill": "excel", "count": 2, "type": "numeric", "locale": "en"},
        ),
        201,
    )
    assert len(numeric) == 1
    assert numeric[0]["key"] == {"value": 7} and numeric[0]["lang"] == "en"
    as_user("usr_recruiter")
    refused = await client.patch(
        f"/v1/assessments/{created['id']}",
        json={
            "components": [
                {"id": "ai", "kind": "items", "item_ids": [drafted[0]["id"]], "title": "AI"}
            ]
        },
        headers={"If-Match": str(created["version"]).join('""')},
    )
    assert refused.status_code == 200  # a draft may be *listed* in a draft assessment …
    published_ = await client.post(f"/v1/assessments/{created['id']}/publish")
    assert published_.status_code == 422 and published_.json()["type"].endswith(
        "/invalid-component"
    )  # … but never published


async def test_csv_import_reports_every_row(
    client: AsyncClient, as_user: Any, library: dict[str, int]
) -> None:
    as_user("usr_admin")
    csv = (
        "type,body,option_a,option_b,option_c,option_d,correct,skill,difficulty,explanation,tolerance\n"
        "mcq_single,کدام تابع مجموع می‌گیرد؟,SUM,COUNT,MAX,AVERAGE,a,excel,easy,SUM جمع می‌گیرد,\n"
        "numeric,حاصل ۲ ضرب در ۳۰۰۱ چند است؟,,,,,6002,math,easy,,0\n"
        "short,نام کتابخانه‌ی رایج برای HTTP در پایتون؟,,,,,requests;httpx,python,medium,,\n"
        "mcq_single,بدون گزینه‌ی کافی,onlyone,,,,a,x,easy,,\n"
        "essay,نوع نامعتبر برای این فایل,,,,,a,x,easy,,\n"
    )
    report = await ok(
        await client.post(
            "/v1/items/imports", files={"file": ("q.csv", io.BytesIO(csv.encode()), "text/csv")}
        ),
        201,
    )
    assert report["total"] == 5 and report["accepted"] == 3
    assert [r["ok"] for r in report["rows"]] == [True, True, True, False, False]
    assert (await ok(await client.get(f"/v1/items/imports/{report['id']}")))["accepted"] == 3


async def test_essay_is_graded_by_a_person_with_a_second_reader_and_the_grade_can_be_corrected_with_a_reason(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    as_user("usr_admin")
    item = await ok(await client.post("/v1/items", json=ESSAY), 201)
    await ok(await client.post(f"/v1/items/{item['id']}/submit-review"))
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    as_user("usr_reviewer")
    await ok(await client.post(f"/v1/items/{item['id']}/approve", json={}))
    as_user("usr_recruiter")
    assessment = await ok(
        await client.post("/v1/assessments", json={"title": "نگارش", "test_ids": []}), 201
    )
    await ok(
        await client.patch(
            f"/v1/assessments/{assessment['id']}",
            json={
                "components": [
                    {
                        "id": "c1",
                        "kind": "items",
                        "item_ids": [item["id"]],
                        "title": "نامه",
                        "minutes": 15,
                    }
                ]
            },
            headers={"If-Match": '"1"'},
        )
    )
    await ok(await client.post(f"/v1/assessments/{assessment['id']}/publish"))
    out = await ok(
        await client.post(
            f"/v1/assessments/{assessment['id']}/invitations",
            json={
                "channel": "link",
                "candidates": [{"name": "الف", "email": "a@example.com", "external_ref": "ats:3"}],
            },
        ),
        201,
    )
    token = out["items"][0]["link"].rsplit("/", 1)[-1]
    await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    started = await ok(
        await anon.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    attempt_id, atoken = started["attempt"]["id"], started["token"]
    await answer_all(anon, app, attempt_id, atoken)
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(atoken)))
    await grading.grade(attempt_id)
    await pump(app, grading, platform)
    pending = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(atoken)))
    assert pending["status"] == "provisional" and pending["human_review_pending"] is True
    assert (
        await client.get("/v1/review-tasks?kind=essay_grade")
    ).status_code == 403  # the recruiter is not a reviewer
    as_user("usr_reviewer")
    tasks = await ok(await client.get("/v1/review-tasks?kind=essay_grade"))
    assert len(tasks["items"]) == 1
    detail = await ok(await client.get(f"/v1/review-tasks/{tasks['items'][0]['id']}"))
    assert detail["questions"][0]["rubric"]["criteria"][0]["id"] == "format"
    await ok(await client.post(f"/v1/review-tasks/{tasks['items'][0]['id']}/claim"))
    out_of_range = await client.post(
        f"/v1/attempts/{attempt_id}/grades",
        json={
            "item_id": item["id"],
            "criteria": [{"id": "format", "score": 9}, {"id": "tone", "score": 1}],
        },
    )
    assert out_of_range.status_code == 422
    grade = await ok(
        await client.post(
            f"/v1/attempts/{attempt_id}/grades",
            json={
                "item_id": item["id"],
                "criteria": [{"id": "format", "score": 3}, {"id": "tone", "score": 2}],
            },
        ),
        201,
    )
    assert grade["total"] == 5 and grade["max"] == 6
    needs_reason = await client.post(
        f"/v1/attempts/{attempt_id}/grades",
        json={
            "item_id": item["id"],
            "criteria": [{"id": "format", "score": 2}, {"id": "tone", "score": 2}],
        },
    )
    assert needs_reason.status_code == 422
    await ok(
        await client.post(
            f"/v1/attempts/{attempt_id}/grades",
            json={
                "item_id": item["id"],
                "criteria": [{"id": "format", "score": 2}, {"id": "tone", "score": 2}],
                "reason": "رسم‌الخط نیم‌فاصله رعایت نشده بود",
            },
        ),
        201,
    )
    await pump(app, grading, platform)
    final = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(atoken)))
    assert final["status"] == "scored" and final["scaled"] is not None
    scored = [
        e
        for e in await published(app, "tavan.attempt.scored", grader=grading)
        if e["data"]["attempt_id"] == attempt_id
    ]
    assert (
        next(e["data"]["revision"] for e in scored) == 1
        and scored[-1]["data"]["human_review_pending"] is False
        and scored[-1]["data"]["revision"] >= 2
    )
    assert any(
        a["action"] == "grade.corrected"
        for a in [
            {"action": e["data"]["action"]} for e in await published(app, "core.audit.recorded")
        ]
    )


async def test_an_appeal_is_decided_by_another_reviewer(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    from tests.integration.test_badges import take_exam

    attempt_id, _token, _ = await take_exam(
        client, anon, app, as_user, grading, platform, right=False
    )
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    appeal = await ok(
        await client.post(
            f"/v1/attempts/{attempt_id}/appeals",
            json={"kind": "grade", "statement": "فکر می‌کنم دو پاسخ من درست بوده‌اند"},
        ),
        201,
    )
    assert appeal["status"] == "open"
    as_user("usr_ops", org=None, scopes=ALL_SCOPES | {"tavan.ops"})
    tasks = await ok(await client.get("/v1/review-tasks?kind=appeal"))
    assert len(tasks["items"]) == 1
    decided = await ok(
        await client.post(
            f"/v1/appeals/{appeal['id']}/decisions",
            json={"outcome": "upheld", "reason": "پاسخ‌ها بازبینی شد و نمره درست بود"},
        )
    )
    assert decided["status"] == "upheld"
    again = await client.post(
        f"/v1/appeals/{appeal['id']}/decisions",
        json={"outcome": "overturned", "reason": "دوباره تصمیم می‌گیرم"},
    )
    assert again.status_code == 409  # decided once; the second reviewer's word is final


async def test_an_accepted_question_report_removes_the_question_and_rescores_everyone(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    from tests.integration.test_badges import take_exam

    attempt_id, token, _ = await take_exam(
        client, anon, app, as_user, grading, platform, right=False
    )
    view = await ok(await anon.get(f"/v1/attempts/{attempt_id}", headers=bearer(token)))
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token))
    )
    victim = bundle["items"][0]["id"]
    report = await ok(
        await anon.post(
            f"/v1/attempts/{attempt_id}/item-reports",
            json={
                "item_id": victim,
                "reason": "wrong_key",
                "note": "کلید این سؤال به نظر اشتباه است",
            },
            headers=bearer(token),
        ),
        201,
    )
    assert report["status"] == "open" and view["status"] in {"scored", "scored_provisional"}
    as_user("usr_ops", org=None, scopes=ALL_SCOPES | {"tavan.ops"})
    listed = await ok(await client.get("/v1/ops/item-reports?status=open"))
    assert listed["items"][0]["item_id"] == victim
    resolved = await ok(
        await client.post(
            f"/v1/ops/item-reports/{report['id']}/resolve",
            json={"accept": True, "resolution": "کلید اصلاح شد و سؤال از نمره حذف شد"},
        )
    )
    assert resolved["status"] == "accepted" and resolved["attempts_queued"] == 1
    before = [
        e
        for e in await published(app, "tavan.attempt.scored", grader=grading)
        if e["data"]["attempt_id"] == attempt_id
    ]
    await pump(app, grading, platform)
    after = [
        e
        for e in await published(app, "tavan.attempt.scored", grader=grading)
        if e["data"]["attempt_id"] == attempt_id
    ]
    assert (
        len(after) == len(before) + 1
        and after[-1]["data"]["revision"] == before[-1]["data"]["revision"] + 1
    )
    from tavan_api.db import system_session
    from tavan_common.graderdb import Score

    async with system_session(app.state.sessionmaker) as session:
        score = await session.get(Score, attempt_id)
        assert score is not None and victim in score.excluded_items


async def test_a_job_suggestion_says_model_only_when_the_model_chose_a_test(
    client: AsyncClient, as_user: Any, library: dict[str, int], platform: Any
) -> None:
    as_user("usr_recruiter")
    advert = {"text": "Accountant with Excel skills and a careful eye for numbers", "locale": "en"}
    matched = await ok(await client.post("/v1/assessments/from-job", json=advert))
    ids = [c["test_id"] for c in matched["components"]]
    assert ids and matched["method"] == "keywords"
    answer: dict[str, Any] = {"components": [{"test_id": "tst_invented", "reason": "It fits"}]}

    async def model(prompt: str, data: dict[str, Any]) -> dict[str, Any]:
        return answer

    platform.ai = model
    invented = await ok(await client.post("/v1/assessments/from-job", json=advert))
    assert (
        invented["method"] == "keywords" and [c["test_id"] for c in invented["components"]] == ids
    )
    answer["components"] = [{"test_id": ids[0], "reason": "The advert asks for Excel"}]
    chosen = await ok(await client.post("/v1/assessments/from-job", json=advert))
    assert chosen["method"] == "model" and [c["test_id"] for c in chosen["components"]] == ids[:1]
    assert chosen["components"][0]["reason"] == "The advert asks for Excel"
