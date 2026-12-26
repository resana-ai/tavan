"""Running people's code is off (``TAVAN_SANDBOX_MODE=off``): no company publishes or sends a test
with a code question nobody can answer, nobody starts or buys one, and an attempt that already has
one keeps its time and gets no 0 for code that was never run."""

from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.services.sandbox import OffSandbox
from tavan_api.settings import get_settings
from tests.integration.conftest import bearer, ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def question(client: AsyncClient, as_user: Any, body: dict[str, Any]) -> str:
    as_user("usr_admin")
    item = await ok(await client.post("/v1/items", json=body), 201)
    await ok(await client.post(f"/v1/items/{item['id']}/submit-review"))
    roles = {"user_id": "usr_reviewer", "role": "reviewer"}
    assert (await client.post("/v1/org/member-roles", json=roles)).status_code < 500
    as_user("usr_reviewer")
    await ok(await client.post(f"/v1/items/{item['id']}/approve", json={}))
    return str(item["id"])


async def draft(client: AsyncClient, as_user: Any) -> dict[str, Any]:
    """A draft with two parts: a short question and a code question."""
    short = await question(
        client,
        as_user,
        {
            "type": "short",
            "body_md": "کلمه‌ی رمز این آزمون را بنویسید؟",
            "key": {"accepted": ["آلفا"]},
        },
    )
    code = await question(
        client,
        as_user,
        {
            "type": "code",
            "body_md": "مجموع دو عدد ورودی را چاپ کنید.",
            "coding": {
                "languages": ["python"],
                "sample_tests": [{"id": "s1", "input": "1 2\n", "expected": "3\n"}],
                "hidden_tests": [{"input": "4 5\n", "expected": "9\n"}],
                "sql_schema": None,
            },
        },
    )
    as_user("usr_recruiter")
    made = await ok(
        await client.post("/v1/assessments", json={"title": "آزمون با کد", "test_ids": []}), 201
    )
    parts = [
        {"id": "words", "kind": "items", "item_ids": [short], "title": "واژه", "minutes": 5},
        {"id": "code", "kind": "items", "item_ids": [code], "title": "کد", "minutes": 20},
    ]
    changed: dict[str, Any] = await ok(
        await client.patch(
            f"/v1/assessments/{made['id']}",
            json={"components": parts},
            headers={"If-Match": '"1"'},
        )
    )
    return changed


@pytest.fixture
def switch_off(app: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    def off() -> None:
        monkeypatch.setattr(get_settings(), "sandbox_mode", "off")
        monkeypatch.setitem(app.state._state, "sandbox", OffSandbox())

    return off


def refused(response: Any, code: str) -> None:
    assert response.status_code == 409, response.text
    assert response.json()["code"] == code


async def test_a_company_cannot_publish_or_send_it_and_the_page_says_why(
    client: AsyncClient, as_user: Any, library: dict[str, int], switch_off: Any
) -> None:
    made = await draft(client, as_user)
    path = f"/v1/assessments/{made['id']}"
    assert made["code_off"] is False
    sent = await draft(client, as_user)
    await ok(await client.post(f"/v1/assessments/{sent['id']}/publish"))

    switch_off()
    assert (await ok(await client.get(path)))["code_off"] is True
    answer = await client.post(f"{path}/publish", headers={"Accept-Language": "fa"})
    refused(answer, "code_questions_off")
    assert "کدنویسی" in answer.json()["title"]
    assert (await ok(await client.get(path)))["status"] == "draft"
    # one that was published before: nobody new is asked to take it
    people = {"channel": "link", "candidates": [{"name": "الف", "email": "a@example.com"}]}
    refused(
        await client.post(f"/v1/assessments/{sent['id']}/invitations", json=people),
        "code_questions_off",
    )
    refused(
        await client.post(f"/v1/assessments/{sent['id']}/public-links", json={}),
        "code_questions_off",
    )
    # without the part with code it goes out
    version = (await ok(await client.get(path)))["version"]
    kept = await ok(
        await client.patch(
            path,
            json={"components": made["components"][:1]},
            headers={"If-Match": f'"{version}"'},
        )
    )
    assert kept["code_off"] is False
    assert (await ok(await client.post(f"{path}/publish")))["status"] == "active"


async def test_a_library_test_with_code_is_neither_sold_nor_started_but_practice_goes_on(
    client: AsyncClient, as_user: Any, library: dict[str, int], switch_off: Any
) -> None:
    as_user("usr_ali", org=None)
    tests = (await ok(await client.get("/v1/tests?coding=true&limit=100")))["items"]
    assert tests and not any(t["code_off"] for t in tests)
    switch_off()
    tests = (await ok(await client.get("/v1/tests?limit=100")))["items"]
    assert all(t["code_off"] == t["has_coding"] for t in tests)
    test = next(t for t in tests if t["has_coding"] and t["slug"].startswith("python"))
    refused(
        await client.post(f"/v1/badge-exams/{test['id']}/checkout", json={}),
        "code_test_not_open",
    )
    refused(
        await client.post(
            f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        "code_test_not_open",
    )
    started = await ok(
        await client.post(
            "/v1/practice-attempts",
            json={"test": test["slug"]},
            headers={"X-Tavan-Device": "dev-a"},
        ),
        201,
    )
    sections = started["attempt"]["sections"]
    assert sections and not any(s["coding"] for s in sections)


async def test_an_invited_person_loses_nothing_and_a_running_attempt_gets_no_zero(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    sandbox: Any,
    switch_off: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tavan_common.runs import CaseResult, RunResult, Verdict

    made = await draft(client, as_user)
    path = f"/v1/assessments/{made['id']}"
    await ok(await client.post(f"{path}/publish"))
    people = [{"name": n, "email": f"{n}@example.com"} for n in ("early", "late")]
    out = await ok(
        await client.post(f"{path}/invitations", json={"channel": "link", "candidates": people}),
        201,
    )
    early, late = (i["link"].rsplit("/", 1)[-1] for i in out["items"])
    for token in (early, late):
        await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    device = {"X-Tavan-Device": "dev-a"}
    started = await ok(
        await anon.post(f"/v1/invitations/{early}/attempts", json={}, headers=device), 201
    )
    attempt, me = started["attempt"]["id"], bearer(started["token"])

    switch_off()
    refused(
        await anon.post(f"/v1/invitations/{late}/attempts", json={}, headers=device),
        "code_test_not_open",
    )
    as_user("usr_recruiter")
    rows = (await ok(await client.get(f"{path}/invitations")))["items"]
    assert [r["status"] for r in rows if r["id"] == out["items"][1]["id"]] != ["started"]

    # the running attempt: sample runs say so, and the clock is not promised to stand still
    beat = await ok(await anon.post(f"/v1/attempts/{attempt}/heartbeat", json={}, headers=me))
    assert beat["code_runs_off"] is True and beat["sandbox_available"] is False
    source = "print(sum(map(int, input().split())))"
    for index in (0, 1):
        bundle = await ok(await anon.get(f"/v1/attempts/{attempt}/sections/{index}", headers=me))
        for entry in bundle["items"]:
            is_code = entry["type"] == "code"
            if is_code:
                run = await anon.post(
                    f"/v1/attempts/{attempt}/runs",
                    json={"item_id": entry["id"], "language": "python", "source": source},
                    headers=me,
                )
                assert run.status_code == 503 and run.json()["code"] == "code_runs_off"
            await ok(
                await anon.put(
                    f"/v1/attempts/{attempt}/responses/{entry['id']}",
                    json={"code": source, "language": "python"}
                    if is_code
                    else {"answer": {"text": "آلفا"}},
                    headers={**me, "If-Match": '"0"'},
                )
            )
    await ok(await anon.post(f"/v1/attempts/{attempt}/submit", headers=me))
    await grading.grade(attempt)
    row = (await ok(await client.get(f"{path}/results")))["items"][0]
    assert row["provisional"] is True and row["code_pending"] is True
    assert row["scaled"] == 100.0, "code that was never run counted as wrong"
    assert {s["id"]: s["scaled"] for s in row["sections"]} == {"words": 100.0, "code": None}
    report = await ok(await client.get(f"/v1/attempts/{attempt}/report"))
    assert [q["correct"] for q in report["own_questions"] if q["type"] == "code"] == [None]
    mine = await ok(await anon.get(f"/v1/attempts/{attempt}/result", headers=me))
    assert mine["status"] == "provisional" and mine["scaled"] is None

    # switched on: the saved code is judged, and only then the score is final
    def judge(request: Any) -> RunResult:
        cases = [CaseResult(id=c.id, verdict=Verdict.WA, weight=c.weight) for c in request.cases]
        return RunResult(
            run_id=request.run_id,
            mode=request.mode,
            verdict=Verdict.WA,
            cases=cases,
            passed_weight=0,
            total_weight=sum(c.weight for c in cases),
        )

    monkeypatch.setattr(get_settings(), "sandbox_mode", "queue")
    monkeypatch.setattr(app.state, "sandbox", sandbox)
    sandbox.handler = judge
    await grading.grade(attempt)
    row = (await ok(await client.get(f"{path}/results")))["items"][0]
    assert row["provisional"] is False and row["code_pending"] is False
    assert {s["id"]: s["scaled"] for s in row["sections"]} == {"words": 100.0, "code": 0.0}
    assert row["scaled"] == 50.0
