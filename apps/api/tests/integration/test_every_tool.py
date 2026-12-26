"""Every tool of ``mcp/actions.py`` is called once with valid values and reaches a real route.

A tool that names a route which is not there, or sends it something it cannot read, looks fine until
a person asks for it. ``STEPS`` are valid calls that must succeed, in this order. ``UNKNOWN`` are
tools whose thing only a longer story makes (another test has it): they get valid values and an id
that does not exist, and the route must answer that there is no such thing.
"""

import re
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.mcp import Authority, registry
from tavan_api.mcp.actions import ACTIONS
from tavan_api.mcp.registry import REQUIRED, _versioned, inputs, routes
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all
from tests.integration.test_agent_actions import QUESTION, sees_tools
from tests.integration.test_employer_flow import invite, make_assessment, start_as_candidate
from tests.integration.test_mcp import Mcp, mcp  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def CURRENT(action: Any) -> str | None:  # noqa: N802
    return action.current  # type: ignore[no-any-return]


NONE = "x_none"
EARLIER: set[str] = set()
STEPS: list[tuple[str, dict[str, Any], str]] = [
    ("get_test", {"slug": "excel-basic"}, ""),
    ("get_sample_questions", {"slug": "excel-basic"}, ""),
    ("list_role_templates", {}, "template:items.0.id"),
    ("get_role_template", {"template_id": "$template"}, ""),
    ("update_my_settings", {"locale": "en"}, ""),
    ("get_assessment", {"assessment_id": "$test"}, ""),
    (
        "suggest_assessment_from_job",
        {"text": "Accountant with Excel skills and a careful eye for numbers"},
        "",
    ),
    ("duplicate_assessment", {"assessment_id": "$test"}, "copy:id"),
    ("update_assessment", {"assessment_id": "$copy", "title": "Second round"}, ""),
    ("draft_test_questions", {"assessment_id": "$copy", "skill": "excel", "count": 1}, ""),
    ("publish_assessment", {"assessment_id": "$copy"}, ""),
    ("archive_assessment", {"assessment_id": "$copy"}, ""),
    ("get_assessment_statistics", {"assessment_id": "$test"}, ""),
    ("list_test_invitations", {"assessment_id": "$test"}, ""),
    ("get_test_invitation", {"invitation_id": "$invited"}, ""),
    ("resend_test_invitation", {"invitation_id": "$invited"}, ""),
    ("extend_test_deadline", {"invitation_id": "$invited", "days": 2}, ""),
    ("list_extension_requests", {"assessment_id": "$test"}, "wish:0.id"),
    ("answer_extension_request", {"request_id": "$wish", "approve": True}, ""),
    ("cancel_test_invitation", {"invitation_id": "$invited"}, ""),
    (
        "create_public_test_link",
        {"assessment_id": "$test", "max_attempts": 2, "expires_at": None},
        "public:id",
    ),
    ("list_public_test_links", {"assessment_id": "$test"}, ""),
    ("close_public_test_link", {"link_id": "$public"}, ""),
    ("list_assessment_results", {"assessment_id": "$test"}, ""),
    ("compare_test_results", {"assessment_id": "$test", "attempt_ids": ["$one", "$two"]}, ""),
    ("get_candidate_test_report", {"attempt_id": "$one"}, ""),
    ("find_test_result", {"external_ref": "ats:1"}, ""),
    ("get_integrity_report", {"attempt_id": "$one"}, ""),
    ("create_question", QUESTION, "question:id"),
    ("get_question", {"item_id": "$question"}, ""),
    (
        "update_draft_question",
        {"item_id": "$question", "body_md": "Write the name of the capital of France"},
        "",
    ),
    ("check_draft_question_for_bias", {"item_id": "$question"}, ""),
    ("get_question_statistics", {"item_id": "$question"}, ""),
    ("send_question_to_review", {"item_id": "$question"}, ""),
    ("reject_question", {"item_id": "$question", "reason": "The answer is not clear"}, ""),
    (
        "update_question",
        {"item_id": "$question", "body_md": "Write the name of the capital of Spain"},
        "",
    ),
    ("check_question_for_bias", {"item_id": "$question"}, ""),
    ("retire_question", {"item_id": "$question"}, ""),
    ("update_company_settings", {"default_deadline_days": 9}, ""),
    # asking about a badge that does not exist is answered, not refused: it is not valid
    ("verify_badge", {"badge_id": NONE}, "badge:status"),
]
UNKNOWN: dict[str, dict[str, Any]] = {
    "appeal_my_result": {
        "attempt_id": NONE,
        "kind": "grade",
        "statement": "Please look at my answer again",
    },
    "explain_integrity_flag": {"attempt_id": NONE, "text": "My connection was lost"},
    "update_my_badge": {"badge_id": NONE, "visibility": "private"},
    "get_badge_linkedin_link": {"badge_id": NONE},
    "get_candidate_code": {"attempt_id": NONE},
    "get_grading_task": {"task_id": NONE},
    "take_grading_task": {"task_id": NONE},
    "return_grading_task": {"task_id": NONE},
}


async def test_a_change_can_read_the_item_it_changes() -> None:
    """``If-Match`` needs the version, so the address it is read from must exist."""
    for action in ACTIONS:
        path = action.route.split(" ")[1]
        if _versioned(routes()[action.route]):
            source = re.sub(r"{\w+}", "{}", f"GET {CURRENT(action) or path}")
            assert source in {re.sub(r"{\w+}", "{}", name) for name in routes()}, action.name


def _fill(value: Any, known: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {key: _fill(one, known) for key, one in value.items()}
    if isinstance(value, list):
        return [_fill(one, known) for one in value]
    return known[value[1:]] if isinstance(value, str) and value.startswith("$") else value


async def walk(call: Callable[..., Awaitable[dict[str, Any]]], known: dict[str, Any]) -> None:
    page = {
        a.name
        for a in ACTIONS
        if a.authority is Authority.CRITICAL and not getattr(a, "after_yes", False)
    }
    named = {step[0] for step in STEPS} | set(UNKNOWN) | EARLIER
    plain: list[tuple[str, dict[str, Any], str]] = [
        (action.name, {}, "")
        for action in ACTIONS
        if action.name not in named
        and (action.name in page or not any(f.default is REQUIRED for f in inputs(action)))
    ]
    left = {a.name for a in ACTIONS} - named - {name for name, _, _ in plain}
    assert not left, f"no valid call for {sorted(left)}"
    wrong: dict[str, str] = {}
    for name, given, keep in [
        *STEPS,
        *((name, args, "") for name, args in UNKNOWN.items()),
        *plain,
    ]:
        if name in page:
            continue  # it never acts: test_a_critical_action_only_returns_the_page
        try:
            answer = await call(name, **_fill(given, known))
        except KeyError as exc:
            wrong[name] = f"an earlier call did not give {exc}"
            continue
        said = str(answer["content"][0]["text"]) if answer.get("content") else ""
        if name in UNKNOWN:
            if not answer.get("isError") or not re.search(r"\bnot-found\b|-not-found:", said):
                wrong[name] = f"expected no such thing: {said[:300]}"
        elif answer.get("isError"):
            wrong[name] = said[:300]
        elif (done := answer["structuredContent"]).get("status") != "ok":
            wrong[name] = str(done)[:300]
        elif keep:
            found = done["result"]
            for part in keep.split(":", 1)[1].split("."):
                found = found[int(part)] if isinstance(found, list) else found[part]
            known[keep.split(":", 1)[0]] = found
    assert known.get("badge", "unknown") == "unknown"
    assert not wrong, "\n" + "\n".join(f"{name}: {why}" for name, why in wrong.items())


async def test_every_tool_reaches_its_route_with_valid_values(
    app: Any, client: AsyncClient, anon: AsyncClient, as_user: Any, library: dict[str, int], grading: Any, platform: Any,
    mcp: Mcp, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:  # fmt: skip
    async def unlimited(*_: Any) -> None: ...

    async def model(prompt: str, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "items": [{**QUESTION, "difficulty": 2, "explanation_md": "Tehran", "rationale": "x"}],
            "issues": [],
        }

    monkeypatch.setattr(registry, "count_call", unlimited)
    test = (await make_assessment(client, as_user, ["excel-basic"]))["id"]
    people = [
        {"name": n, "email": f"{n}@example.com", "external_ref": f"ats:{i}"}
        for i, n in enumerate("abc", 1)
    ]
    invited = (await invite(client, test, people))["items"]
    known: dict[str, Any] = {"test": test, "invited": invited[2]["id"]}
    for name, place in (("one", 0), ("two", 1)):
        begun = await start_as_candidate(anon, invited[place]["link"], device=name)
        known[name] = begun["attempt"]["id"]
        await answer_all(anon, app, known[name], begun["token"], device=name)
        await ok(
            await anon.post(
                f"/v1/attempts/{known[name]}/submit", headers=bearer(begun["token"], name)
            )
        )
        await grading.grade(known[name])
    wish = invited[2]["link"].rsplit("/", 1)[-1]
    await ok(
        await anon.post(
            f"/v1/invitations/{wish}/extension-requests", json={"reason": "I travel", "days": 4}
        ),
        201,
    )
    as_user("usr_admin")
    role = {"user_id": "usr_reviewer", "role": "reviewer"}
    await ok(await client.post("/v1/org/member-roles", json=role), 201)
    platform.ai = model
    sees_tools(app)  # ``as_user`` put its own caller in place of the tools' one
    scopes = " ".join(sorted({action.scope for action in ACTIONS}))

    async def call(name: str, **arguments: Any) -> dict[str, Any]:
        # nobody reviews an own question: a colleague sends it back
        mcp.act("usr_reviewer" if name == "reject_question" else "usr_admin", scope=scopes)
        return await mcp.call(name, **arguments)

    await walk(call, known)
