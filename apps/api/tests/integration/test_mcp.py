"""The MCP tools against PostgreSQL: the same scopes and roles as REST, ids and counts only,
``invite_to_assessment`` waiting for approval when an agent is outside its limits, ``external_ref``
carried from the invitation to the result (spec §6, brief §4)."""

import time
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from tavan_api import mcp as mcp_module
from tavan_api import ratelimit
from tavan_api.mcp.tools import CATALOG
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

AGENT_SCOPES = "tavan.assessments:read tavan.assessments:write tavan.invitations:write tavan.results:read tavan.badges:read tavan.sandbox:write"


def acting(agent: str | None, org: str | None, outside: bool = False) -> dict[str, Any]:
    """The claims of a token of Core's gateway: Resana's own assistant, or an app from outside."""
    if not agent:
        return {}
    chain = {"act": {"sub": "agt_app"}} if outside else {}
    who = {"sub": "resana-core", "agent": agent, **chain}
    client = "app_from_outside" if outside else "resana-core"
    return {"token_type": "exchanged", "azp": client, "org_id": org, "act": who}


class Mcp:
    def __init__(self, app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        self.app = app
        self.claims: dict[str, Any] = {"sub": "usr_recruiter", "scope": AGENT_SCOPES}
        self.org = "org_acme"

        async def decode(token: str) -> dict[str, Any]:
            return dict(self.claims)

        monkeypatch.setattr(mcp_module, "decode_token", decode)

    def act(
        self,
        sub: str,
        agent: str | None = None,
        scope: str = AGENT_SCOPES,
        org: str = "org_acme",
        outside: bool = False,
    ) -> None:
        self.claims, self.org = (
            {"sub": sub, "scope": scope, **acting(agent, org, outside)},
            org,
        )

    async def call(self, name: str, **arguments: Any) -> dict[str, Any]:
        async with AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://test"
        ) as http:
            response = await http.post(
                "/mcp/",
                headers={
                    "accept": "application/json, text/event-stream",
                    "content-type": "application/json",
                    "authorization": "Bearer t",
                    "x-resana-org": self.org,
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                },
            )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()["result"]
        return result


@pytest.fixture
def mcp(app: Any, monkeypatch: pytest.MonkeyPatch) -> Mcp:
    return Mcp(app, monkeypatch)


def data(result: dict[str, Any]) -> dict[str, Any]:
    assert not result.get("isError"), result
    return dict(result["structuredContent"])


def error(result: dict[str, Any]) -> str:
    assert result["isError"], result
    return str(result["content"][0]["text"])


async def test_tools_are_listed_with_their_classes_and_answer_on_the_slash_path(app: Any) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.post(
            "/mcp/",
            headers={
                "accept": "application/json, text/event-stream",
                "content-type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
    assert response.status_code == 200  # no redirect: Core's gateway posts here
    names = {t["name"] for t in response.json()["result"]["tools"]}
    assert {
        "create_assessment",
        "invite_to_assessment",
        "get_attempt_result",
        "list_my_badges",
        "list_assessments",
        "run_code_snippet",
    } <= names


async def test_create_list_invite_and_read_the_result_by_external_ref(
    mcp: Mcp,
    library: dict[str, int],
    app: Any,
    anon: AsyncClient,
    client: AsyncClient,
    as_user: Any,
    grading: Any,
    platform: Any,
) -> None:
    made = data(
        await mcp.call(
            "create_assessment",
            title="استخدام پشتیبان",
            skills=["customer-support"],
            max_minutes=60,
            publish=True,
        )
    )
    assert (
        made["status"] == "active"
        and made["components"]
        and made["total_minutes"] <= 60
        and made["edit_url"].endswith(made["assessment_id"])
    )
    listed = data(await mcp.call("list_assessments"))
    assert (
        [a["id"] for a in listed["items"]] == [made["assessment_id"]]
        and listed["items"][0]["max_minutes"] == made["total_minutes"]
        and listed["items"][0]["status"] == "active"
    )
    assert data(await mcp.call("list_assessments", status="draft"))["items"] == []
    invited = data(
        await mcp.call(
            "invite_to_assessment",
            assessment_id=made["assessment_id"],
            channel="link",
            candidates=[
                {"name": "الف", "email": "a@example.com", "external_ref": "kadr:app_77"},
                {"name": "الف", "email": "a@example.com"},
            ],
        )
    )
    assert [i["external_ref"] for i in invited["invitations"]] == ["kadr:app_77"] and invited[
        "skipped"
    ][0]["reason"] == "duplicate"
    # the candidate takes it (link channel: the recruiter gets the link through the REST list; here we use the DB)
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.hiring import Invitation
    from tavan_api.services.tokens import new_link_token, token_hash

    async with system_session(app.state.sessionmaker) as session:
        invitation = (await session.scalars(select(Invitation))).first()
        assert invitation is not None
        token = new_link_token()
        invitation.token_hash = token_hash(token)
    await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    started = await ok(
        await anon.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    pending = data(
        await mcp.call(
            "get_attempt_result", assessment_id=made["assessment_id"], external_ref="kadr:app_77"
        )
    )
    assert pending["status"] == "in_progress" and "scaled" not in pending
    await answer_all(anon, app, started["attempt"]["id"], started["token"])
    await ok(
        await anon.post(
            f"/v1/attempts/{started['attempt']['id']}/submit", headers=bearer(started["token"])
        )
    )
    await grading.grade(started["attempt"]["id"])
    result = data(
        await mcp.call(
            "get_attempt_result", assessment_id=made["assessment_id"], external_ref="kadr:app_77"
        )
    )
    assert (
        result["status"] == "scored"
        and result["external_ref"] == "kadr:app_77"
        and result["scaled"] > 50
        and result["integrity_level"] == "clear"
    )
    assert (
        result["human_review_pending"] is False
        and result["report_url"].endswith(f"/org/attempts/{started['attempt']['id']}")
        and result["sections"]
    )
    # another organisation's person cannot read it, by id or by reference
    mcp.act("usr_other_admin", org="org_other")
    assert "not-found" in error(
        await mcp.call("get_attempt_result", attempt_id=started["attempt"]["id"])
    ) or "forbidden" in error(
        await mcp.call("get_attempt_result", attempt_id=started["attempt"]["id"])
    )


async def test_an_agent_outside_its_limits_gets_pending_approval_and_nothing_is_sent(
    mcp: Mcp, library: dict[str, int], platform: Any
) -> None:
    made = data(
        await mcp.call(
            "create_assessment", title="آزمون", test_ids=[], skills=["excel"], publish=True
        )
    )
    mcp.act("usr_recruiter", agent="agt_niroo")
    platform.policy = "approval"
    held = data(
        await mcp.call(
            "invite_to_assessment",
            assessment_id=made["assessment_id"],
            channel="email",
            candidates=[{"name": "الف", "email": "a@example.com", "external_ref": "niroo:1"}],
        )
    )
    assert held["status"] == "pending_approval" and held["approval_id"]
    assert platform.messages == []
    approval = platform.approvals[0]
    asked = {
        "assessment_id": made["assessment_id"],
        "channel": "email",
        "candidates": [{"name": "الف", "email": "a@example.com", "external_ref": "niroo:1"}],
    }
    # exactly what arrived, without our defaults: Core compares it with what the person approved
    assert approval["payload"] == asked == platform.policy_calls[-1]["arguments"]
    # nobody gave a deadline: the card still says which one will hold
    assert "الف" in approval["summary"] and "مهلت" in approval["summary"]
    platform.policy = "deny"
    assert "autonomy" in error(
        await mcp.call(
            "invite_to_assessment",
            assessment_id=made["assessment_id"],
            channel="email",
            candidates=[{"email": "b@example.com"}],
        )
    )
    platform.policy = "allow"
    done = data(
        await mcp.call(
            "invite_to_assessment",
            assessment_id=made["assessment_id"],
            channel="email",
            candidates=[{"name": "ب", "email": "b@example.com", "external_ref": "niroo:2"}],
        )
    )
    assert done["invitations"][0]["status"] == "sent" and len(platform.messages) == 1


async def test_roles_and_scopes_are_enforced_like_rest(mcp: Mcp, library: dict[str, int]) -> None:
    mcp.act("usr_viewer")
    assert "forbidden" in error(
        await mcp.call("create_assessment", title="نباید ساخته شود", skills=["excel"])
    )
    mcp.act("usr_recruiter", scope="tavan.assessments:read")
    assert "insufficient-scope" in error(
        await mcp.call("create_assessment", title="بدون دسترسی", skills=["excel"])
    )
    mcp.act("usr_recruiter")
    assert "invalid-component" in error(await mcp.call("create_assessment", title="بدون جزء"))
    too_many = await mcp.call(
        "invite_to_assessment",
        assessment_id="asm_x",
        channel="link",
        candidates=[{"email": f"{i}@example.com"} for i in range(51)],
    )
    assert "1 to 50" in error(too_many)


async def test_list_my_badges_and_the_sohbat_sandbox_tool(
    mcp: Mcp,
    library: dict[str, int],
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    app: Any,
    grading: Any,
    platform: Any,
    sandbox: Any,
) -> None:
    from tests.integration.test_badges import take_exam

    await take_exam(client, anon, app, as_user, grading, platform)
    mcp.act("usr_ali", scope="tavan.badges:read")
    badges = data(await mcp.call("list_my_badges"))["badges"]
    assert (
        len(badges) == 1
        and badges[0]["verify_url"].startswith("https://tavan.test/b/bdg_")
        and badges[0]["status"] == "active"
    )
    mcp.act("usr_recruiter", agent="agt_sohbat")
    run = data(
        await mcp.call(
            "run_code_snippet", room_id="room_9", language="python", source="print(1)", stdin=""
        )
    )
    assert run["kind"] == "custom" and run["status"] in {"done", "queued"}
    assert (
        sandbox.requests[-1].mode == "custom"
        and sandbox.requests[-1].limits.output_bytes == 64 * 1024
    )
    assert "unknown-language" in error(
        await mcp.call("run_code_snippet", room_id="room_9", language="cobol", source="x")
    )


async def test_the_sohbat_http_api_runs_a_snippet_and_is_rate_limited_per_room(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    sandbox: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # thirteen calls belong to one minute, also when the clock turns over between them
    now = time.time()
    monkeypatch.setattr(ratelimit, "time", SimpleNamespace(time=lambda: now))
    as_user("usr_recruiter")
    started = await ok(
        await client.post(
            "/v1/integrations/sohbat/runs",
            json={"room_id": "room_1", "language": "python", "source": "print(2)", "stdin": ""},
        ),
        202,
    )
    got = await ok(await client.get(f"/v1/integrations/sohbat/runs/{started['id']}"))
    assert got["status"] == "done" and got["verdict"] == "AC"
    for _ in range(11):
        await client.post(
            "/v1/integrations/sohbat/runs",
            json={"room_id": "room_1", "language": "python", "source": "print(2)"},
        )
    limited = await client.post(
        "/v1/integrations/sohbat/runs",
        json={"room_id": "room_1", "language": "python", "source": "print(2)"},
    )
    assert limited.status_code == 429 and "retry-after" in limited.headers


class _Full:
    """A counter that is already past every limit; it keeps what was counted."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    async def hit(self, key: str, window: int) -> int:
        self.keys.append(key)
        return 10_000


async def test_the_tools_have_their_own_limit(mcp: Mcp, app: Any) -> None:
    app.state.limiter = full = _Full()
    for tool in ("list_assessments", "search_tests"):
        mcp.act("usr_recruiter", scope=CATALOG[tool][1])
        assert "rate-limited" in error(await mcp.call(tool)), tool
    assert len(full.keys) == 2 and all(key.startswith("mcp:") for key in full.keys)


async def test_more_assessments_than_the_limit_come_with_a_cursor_and_the_card_counts_everybody(
    mcp: Mcp, library: dict[str, int], platform: Any
) -> None:
    made = [
        data(
            await mcp.call(
                "create_assessment",
                title=f"پشتیبان {n}",
                skills=["customer-support"],
                max_minutes=60,
                publish=True,
            )
        )["assessment_id"]
        for n in range(3)
    ]
    one = data(await mcp.call("list_assessments", limit=2))
    assert len(one["items"]) == 2 and one["next_cursor"]
    two = data(await mcp.call("list_assessments", limit=2, cursor=one["next_cursor"]))
    assert {a["id"] for a in one["items"] + two["items"]} == set(made) and not two["next_cursor"]
    mcp.act("usr_recruiter", agent="hire-copilot")
    platform.policy = "approval"
    people = [{"name": f"نفر {n}", "email": f"p{n}@example.com"} for n in range(7)]
    await mcp.call(
        "invite_to_assessment", assessment_id=made[0], channel="email", candidates=people
    )
    summary = platform.approvals[-1]["summary"]
    assert "دعوت 7 نفر" in summary and "و 2 نفر دیگر" in summary and "پشتیبان 0" in summary
