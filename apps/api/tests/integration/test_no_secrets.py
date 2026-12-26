"""Answer keys and hidden tests never leave the API (spec §11, §4): a canary string in every secret
is searched for in the response of **every** GET endpoint of the OpenAPI document, for every kind of
caller who is not the question's author, reviewer or Tavan's staff."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import ALL_SCOPES
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_for, published

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

CANARIES = ["CANARYKEY", "CANARYRUBRIC", "CANARYHIDDEN", "CANARYEXPLAIN", "7.7777", "CANARYDB"]
AUTHOR_SIDE = (
    "/v1/items",
    "/v1/ops",
    "/v1/review-tasks",
    "/v1/integrity-reports",
    "/v1/appeals",
    "/internal",
    "/v1/assessments/{assessment_id}/ai-drafts",
)


async def build_world(
    client: AsyncClient, anon: AsyncClient, as_user: Any, app: Any, grading: Any
) -> dict[str, str]:
    as_user("usr_admin")
    short = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "short",
                "body_md": "کلمه‌ی رمز این آزمون را بنویسید؟",
                "key": {"accepted": ["CANARYKEY-alpha"]},
                "explanation_md": "CANARYEXPLAIN",
                "skill_ids": ["x"],
            },
        ),
        201,
    )
    numeric = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "numeric",
                "body_md": "حاصل عبارت چند می‌شود؟ پاسخ را عددی بنویسید",
                "key": {"value": 7.7777, "tolerance": 0.001},
            },
        ),
        201,
    )
    essay = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "essay",
                "body_md": "درباره‌ی نقش پشتیبانی در حفظ مشتری بنویسید.",
                "rubric": {"criteria": [{"id": "c1", "title": "CANARYRUBRIC", "max": 5}]},
            },
        ),
        201,
    )
    code = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "code",
                "body_md": "مجموع دو عدد ورودی را چاپ کنید.",
                "coding": {
                    "languages": ["python"],
                    "sample_tests": [{"id": "s1", "input": "1 2\n", "expected": "3\n"}],
                    "hidden_tests": [
                        {"input": "CANARYHIDDEN-in\n", "expected": "CANARYHIDDEN-out\n"}
                    ],
                    "sql_schema": None,
                },
            },
        ),
        201,
    )
    for item in (short, numeric, essay, code):
        await ok(await client.post(f"/v1/items/{item['id']}/submit-review"))
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    as_user("usr_reviewer")
    for item in (short, numeric, essay, code):
        await ok(await client.post(f"/v1/items/{item['id']}/approve", json={}))
    as_user("usr_recruiter")
    assessment = await ok(
        await client.post("/v1/assessments", json={"title": "آزمون کاناری", "test_ids": []}), 201
    )
    await ok(
        await client.patch(
            f"/v1/assessments/{assessment['id']}",
            json={
                "components": [
                    {
                        "id": "own",
                        "kind": "items",
                        "item_ids": [short["id"], numeric["id"], essay["id"], code["id"]],
                        "title": "سؤال‌های ما",
                        "minutes": 20,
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
                "candidates": [{"name": "الف", "email": "a@example.com", "external_ref": "ats:1"}],
            },
        ),
        201,
    )
    link = out["items"][0]["link"]
    token = link.rsplit("/", 1)[-1]
    await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    started = await ok(
        await anon.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    attempt_id, attempt_token = started["attempt"]["id"], started["token"]
    bundle = await ok(
        await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(attempt_token))
    )
    assert not [c for c in CANARIES if c in str(bundle)], (
        "the candidate's questions carry an answer"
    )
    for entry in bundle["items"]:
        if entry["type"] == "short":
            await ok(
                await anon.put(
                    f"/v1/attempts/{attempt_id}/responses/{entry['id']}",
                    json={"answer": {"text": "جواب من"}},
                    headers={**bearer(attempt_token), "If-Match": '"0"'},
                )
            )
        if entry["type"] == "code":
            await ok(
                await anon.put(
                    f"/v1/attempts/{attempt_id}/responses/{entry['id']}",
                    json={"code": "print(sum(map(int, input().split())))", "language": "python"},
                    headers={**bearer(attempt_token), "If-Match": '"0"'},
                )
            )
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(attempt_token)))
    await grading.grade(attempt_id)
    return {
        "assessment_id": assessment["id"],
        "attempt_id": attempt_id,
        "attempt_token": attempt_token,
        "invitation_token": token,
        "invitation_id": out["items"][0]["id"],
        "short": short["id"],
        "numeric": numeric["id"],
        "essay": essay["id"],
        "code": code["id"],
        "slug": "excel-basic",
        "template_id": "rt_accountant",
    }


def fill(path: str, ids: dict[str, str]) -> str | None:
    mapping = {
        "attempt_id": ids["attempt_id"],
        "assessment_id": ids["assessment_id"],
        "item_id": ids["short"],
        "invitation_id": ids["invitation_id"],
        "token": ids["invitation_token"],
        "slug": ids["slug"],
        "template_id": ids["template_id"],
        "run_id": "run_none",
        "n": "0",
        "badge_id": "bdg_none",
        "list_id": "sl_none",
        "webhook_id": "whk_none",
        "link_id": "lnk_none",
        "request_id": "ext_none",
        "test_id": "tst_none",
        "task_id": "rvt_none",
        "appeal_id": "apl_none",
        "import_id": "imp_none",
        "report_id": "rpt_none",
        "accommodation_id": "acc_none",
        "user_id": "usr_ali",
        "role": "author",
    }
    out = path
    for name, value in mapping.items():
        out = out.replace("{" + name + "}", value)
    return None if "{" in out else out


async def test_no_endpoint_reveals_a_key_a_rubric_or_a_hidden_test(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
) -> None:
    ids = await build_world(client, anon, as_user, app, grading)
    spec = app.openapi()
    endpoints = [
        (path, method)
        for path, ops in spec["paths"].items()
        for method in ops
        if method == "get"
        and not any(
            path.startswith(p.split("{")[0]) and p.split("{")[0] != "/v1/assessments/"
            for p in AUTHOR_SIDE
        )
    ]
    assert len(endpoints) > 25
    callers: dict[str, dict[str, Any]] = {
        "anonymous": {"switch": None, "headers": {}},
        "candidate-token": {"switch": None, "headers": bearer(ids["attempt_token"])},
        "recruiter": {"switch": "usr_recruiter", "headers": {}},
        "hiring-manager": {"switch": "usr_manager", "headers": {}},
        "viewer": {"switch": "usr_viewer", "headers": {}},
        "other-org-admin": {"switch": "usr_other_admin", "headers": {"X-Resana-Org": "org_other"}},
        "candidate-user": {"switch": "usr_ali", "headers": {}},
    }
    scanned = 0
    for name, caller in callers.items():
        for path, _ in endpoints:
            url = fill(path, ids)
            if url is None or url.startswith("/internal"):
                continue
            if caller["switch"]:
                as_user(
                    caller["switch"],
                    org=None
                    if caller["switch"] in {"usr_ali"}
                    else ("org_other" if "other" in caller["switch"] else "org_acme"),
                    scopes=ALL_SCOPES - {"tavan.items:write", "tavan.reviews:write"},
                )
                response = await client.get(url, headers=caller["headers"])
            else:
                response = await anon.get(url, headers=caller["headers"])
            scanned += 1
            text = response.text
            for canary in CANARIES:
                assert canary not in text, f"{canary} leaked by GET {url} for {name}: {text[:300]}"
    assert scanned > 100
    # the candidate's own run and result endpoints too, and every event published
    for event in await published(app, grader=grading):
        assert not any(c in str(event) for c in CANARIES), event
    report = (
        await ok(
            await client.get(
                f"/v1/attempts/{ids['attempt_id']}/report", headers={"X-Resana-Org": "org_acme"}
            )
        )
        if as_user("usr_recruiter")
        else None
    )
    assert report is not None and "own_questions" in report
    assert not any(c in str(report) for c in CANARIES)


async def test_judging_returns_verdicts_only(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    sandbox: Any,
) -> None:
    from tavan_common.runs import CaseResult, RunResult, Verdict

    def judge(request: Any) -> RunResult:
        cases = [
            CaseResult(
                id=c.id,
                verdict=Verdict.AC if i == 0 else Verdict.WA,
                weight=c.weight,
                time_ms=5,
                memory_kb=3000,
            )
            for i, c in enumerate(request.cases)
        ]
        return RunResult(
            run_id=request.run_id,
            mode=request.mode,
            verdict=Verdict.WA,
            cases=cases,
            passed_weight=cases[0].weight,
            total_weight=sum(c.weight for c in cases),
        )

    sandbox.handler = judge
    ids = await build_world(client, anon, as_user, app, grading)
    judged = [r for r in sandbox.requests if r.mode == "judge"]
    assert judged and judged[0].cases[0].input.startswith(
        "CANARYHIDDEN"
    )  # the sandbox is the only place that sees them
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.attempts import Run

    async with system_session(app.state.sessionmaker) as session:
        runs = (
            await session.scalars(
                select(Run).where(Run.attempt_id == ids["attempt_id"], Run.kind == "hidden")
            )
        ).all()
        assert runs and all(
            "CANARYHIDDEN" not in str(r.verdicts) and r.output is None for r in runs
        )
    assert answer_for("essay", None, right=True)
