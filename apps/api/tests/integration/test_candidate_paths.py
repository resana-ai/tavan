"""The remaining candidate and organisation paths: public links with a mobile code, extension
requests, accessibility extra time, the organisation's settings and webhooks, data requests,
consent withdrawn in Core, and the real sandbox judging code with similarity between candidates."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import ALL_SCOPES, OPS_SCOPES
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all, published, pump
from tests.integration.test_employer_flow import invite, make_assessment, start_as_candidate

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_public_link_needs_a_code_gives_one_attempt_per_mobile_and_asks_a_captcha_after_three_failures(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient, platform: Any
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    link = await ok(
        await client.post(
            f"/v1/assessments/{assessment['id']}/public-links",
            json={"max_attempts": 2, "label": "دیوار"},
        ),
        201,
    )
    token = link["url"].rsplit("/", 1)[-1]
    sent = await ok(
        await anon.post(f"/v1/public-links/{token}/otp", json={"phone": "۰۹۱۲۳۳۳۴۴۵۵"}), 201
    )
    wrong = await anon.post(
        f"/v1/public-links/{token}/attempts",
        json={
            "phone": "09123334455",
            "otp_id": sent["otp_id"],
            "code": "000000",
            "share_result": True,
        },
        headers={"X-Tavan-Device": "d1"},
    )
    assert wrong.status_code == 401 and wrong.json()["type"].endswith("/otp-invalid")
    for _ in range(3):
        await anon.post(
            f"/v1/public-links/{token}/attempts",
            json={
                "phone": "09123334455",
                "otp_id": sent["otp_id"],
                "code": "111111",
                "share_result": True,
            },
            headers={"X-Tavan-Device": "d1"},
        )
    blocked = await anon.post(
        f"/v1/public-links/{token}/attempts",
        json={
            "phone": "09123334455",
            "otp_id": sent["otp_id"],
            "code": "123456",
            "share_result": True,
        },
        headers={"X-Tavan-Device": "d1"},
    )
    assert blocked.status_code == 429 and blocked.json()["captcha_required"] is True
    puzzle = await ok(await anon.get(f"/v1/public-links/{token}/captcha"))
    answer = sum(int(x) for x in puzzle["question"].split("=")[0].split("+"))
    entered = await ok(
        await anon.post(
            f"/v1/public-links/{token}/attempts",
            json={
                "phone": "09123334455",
                "otp_id": sent["otp_id"],
                "code": "123456",
                "share_result": True,
                "captcha_token": puzzle["token"],
                "captcha_answer": str(answer),
            },
            headers={"X-Tavan-Device": "d1"},
        ),
        201,
    )
    assert entered["attempt"]["mode"] == "employer"
    bad = await anon.post(f"/v1/public-links/{token}/otp", json={"phone": "+441234567890"})
    assert bad.status_code == 422 and bad.json()["type"].endswith("/not-iranian-mobile")
    as_user("usr_recruiter")
    closed = await client.delete(f"/v1/public-links/{link['id']}")
    assert closed.status_code == 204
    gone = await anon.get(f"/v1/public-links/{token}/captcha")
    assert gone.status_code == 410 and gone.json()["type"].endswith("/public-link-closed")


async def test_a_public_link_never_hands_one_persons_attempt_to_another(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    """Neither a code of another number nor a bare number opens an attempt that somebody began."""
    victim, attacker = "09123334455", "09125556677"
    for coded in (True, False):
        assessment = await make_assessment(client, as_user, ["excel-basic"])
        link = await ok(
            await client.post(
                f"/v1/assessments/{assessment['id']}/public-links",
                json={"max_attempts": 5, "require_otp": coded},
            ),
            201,
        )
        path = f"/v1/public-links/{link['url'].rsplit('/', 1)[-1]}"

        async def code(phone: str, path: str = path, coded: bool = coded) -> dict[str, str]:
            if not coded:
                return {}
            sent = await ok(await anon.post(f"{path}/otp", json={"phone": phone}), 201)
            return {"otp_id": sent["otp_id"], "code": "123456"}

        body = {"phone": victim, "share_result": True}
        own = {"X-Tavan-Device": "victims-phone"}
        begun = await ok(
            await anon.post(f"{path}/attempts", json={**body, **await code(victim)}, headers=own),
            201,
        )
        proof = await code(attacker)
        taken = await anon.post(
            f"{path}/attempts", json={**body, **proof}, headers={"X-Tavan-Device": "other"}
        )
        assert taken.status_code == (401 if coded else 409), taken.text
        back = await anon.post(f"{path}/attempts", json={**body, **await code(victim)}, headers=own)
        assert back.status_code == 201, back.text
        assert back.json()["attempt"]["id"] == begun["attempt"]["id"]


async def test_candidate_asks_for_more_time_once_and_the_recruiter_decides(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient, platform: Any
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [{"name": "الف", "email": "a@example.com", "external_ref": "ats:4"}],
    )
    token = out["items"][0]["link"].rsplit("/", 1)[-1]
    asked = await ok(
        await anon.post(
            f"/v1/invitations/{token}/extension-requests",
            json={"reason": "سفر کاری دارم", "days": 4},
        ),
        201,
    )
    again = await anon.post(
        f"/v1/invitations/{token}/extension-requests", json={"reason": "باز هم", "days": 4}
    )
    assert again.status_code == 409
    assert any(n.template == "tavan.extension_requested" for n in platform.notifications)
    decision = await ok(
        await client.post(f"/v1/extension-requests/{asked['id']}/decision", json={"approve": True})
    )
    assert decision["status"] == "approved"
    refreshed = await ok(await client.get(f"/v1/invitations/{out['items'][0]['id']}"))
    assert refreshed["deadline_at"] > out["items"][0]["deadline_at"]
    over = await client.post(f"/v1/invitations/{out['items'][0]['id']}/extend", json={"days": 30})
    assert over.status_code == 422  # never more than 30 days in all


async def test_approved_extra_time_lengthens_the_clock_and_the_employer_never_sees_the_reason(
    client: AsyncClient,
    as_user: Any,
    anon: AsyncClient,
    library: dict[str, int],
    app: Any,
    platform: Any,
) -> None:
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    started = await ok(
        await client.post(
            "/v1/practice-attempts",
            json={"test": "python-basic", "simulate_exam": True},
            headers={"X-Tavan-Device": "dev-a"},
        ),
        201,
    )
    attempt_id, token = started["attempt"]["id"], started["token"]
    asked = await ok(
        await anon.post(
            f"/v1/attempts/{attempt_id}/accommodations",
            json={"type": "extra_time_50", "reason": "نارساخوانی"},
            headers=bearer(token),
        ),
        201,
    )
    assert asked["status"] == "pending"
    as_user("usr_ops", org=None, scopes=OPS_SCOPES)
    listed = await ok(await client.get("/v1/ops/accommodations"))
    assert listed["items"][0]["type"] == "extra_time_50" and "reason" not in str(listed)
    await ok(
        await client.post(f"/v1/ops/accommodations/{asked['id']}/decision", json={"approve": True})
    )
    assert any(n.template == "tavan.accommodation_decision" for n in platform.notifications)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    test = await ok(await client.get("/v1/tests/excel-basic"))
    await ok(await client.post(f"/v1/dev/credits?test_id={test['id']}"), 201)
    exam = await ok(
        await client.post(
            f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-b"}
        ),
        201,
    )
    assert exam["attempt"]["extra_time_pct"] == 50  # 30 minutes become 45


async def test_organisation_settings_usage_webhooks_and_roles(
    client: AsyncClient, as_user: Any, library: dict[str, int], platform: Any
) -> None:
    as_user("usr_admin")
    settings = await client.get("/v1/org/settings")
    assert settings.json()["default_deadline_days"] == 7 and settings.json()[
        "results_visible_to"
    ] == ["recruiter", "hiring_manager"]
    updated = await ok(
        await client.patch(
            "/v1/org/settings",
            json={"default_deadline_days": 10, "retention_months": 9},
            headers={"If-Match": settings.headers["etag"]},
        )
    )
    assert updated["default_deadline_days"] == 10 and updated["version"] == 2
    stale = await client.patch(
        "/v1/org/settings",
        json={"default_deadline_days": 3},
        headers={"If-Match": settings.headers["etag"]},
    )
    assert stale.status_code == 412
    too_long = await client.patch(
        "/v1/org/settings", json={"retention_months": 18}, headers={"If-Match": '"2"'}
    )
    assert too_long.status_code == 402  # the team plan keeps results 12 months at most
    assert (
        await client.patch(
            "/v1/org/settings", json={"retention_months": 30}, headers={"If-Match": '"2"'}
        )
    ).status_code == 422
    usage = await ok(await client.get("/v1/org/usage"))
    assert usage["quotas"]["employer_attempts"]["limit"] == 150 and usage["plan"] == "team"
    hook = await ok(
        await client.post("/v1/webhooks", json={"url": "https://ats.example.com/hooks/tavan"}), 201
    )
    assert hook["secret"] and hook["events"] == [
        "tavan.invitation.status_changed",
        "tavan.attempt.completed",
        "tavan.attempt.scored",
    ]
    listed = await ok(await client.get("/v1/webhooks"))
    assert listed[0]["url_host"] == "ats.example.com" and "secret" not in listed[0]
    tested = await ok(await client.post(f"/v1/webhooks/{hook['id']}/test"))
    assert tested["status"] == "delivered"
    assert (await ok(await client.get(f"/v1/webhooks/{hook['id']}/deliveries")))[0][
        "http_status"
    ] == 200
    assert (
        await client.post("/v1/webhooks", json={"url": "http://insecure.example.com"})
    ).status_code == 422
    assert (await client.delete(f"/v1/webhooks/{hook['id']}")).status_code == 204
    as_user("usr_recruiter")
    assert (await client.get("/v1/org/settings")).status_code == 403
    as_user("usr_other_admin", org="org_other")
    free = await client.post(
        "/v1/webhooks",
        json={"url": "https://x.example.com/h"},
        headers={"X-Resana-Org": "org_other"},
    )
    assert free.status_code == 402  # the free plan has no webhooks


async def test_free_plan_quota_stops_the_sixteenth_employer_attempt(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    platform: Any,
    app: Any,
) -> None:
    as_user("usr_other_admin", org="org_other")
    org = {"X-Resana-Org": "org_other"}
    ids = [(await ok(await client.get("/v1/tests/excel-basic")))["id"]]
    created = await ok(
        await client.post(
            "/v1/assessments", json={"title": "رایگان", "test_ids": ids}, headers=org
        ),
        201,
    )
    await ok(await client.post(f"/v1/assessments/{created['id']}/publish", headers=org))
    platform.plans["org_other"].limits["bulk_rows"] = 100
    out = await ok(
        await client.post(
            f"/v1/assessments/{created['id']}/invitations",
            json={
                "channel": "link",
                "candidates": [
                    {"email": f"p{i}@example.com", "external_ref": f"r{i}"} for i in range(16)
                ],
            },
            headers=org,
        ),
        201,
    )
    assert out["quota"]["employer_attempts_remaining"] == 15
    statuses = []
    for item in out["items"]:
        token = item["link"].rsplit("/", 1)[-1]
        await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
        response = await anon.post(
            f"/v1/invitations/{token}/attempts",
            json={},
            headers={"X-Tavan-Device": f"d{item['id']}"},
        )
        statuses.append(response.status_code)
    assert statuses.count(201) == 15 and statuses[-1] == 402


async def test_a_data_request_exports_and_an_erase_removes_everything_but_the_status_bit(
    client: AsyncClient,
    as_user: Any,
    anon: AsyncClient,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    from tavan_api.events.consumer import handle
    from tavan_api.events.handlers import HANDLERS
    from tavan_common.cloudevents import dumps, make_event
    from tests.integration.test_badges import take_exam

    _attempt_id, _token, _ = await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    badge_id = (await ok(await client.get("/v1/me/badges")))["items"][0]["id"]
    exported = await ok(await client.get("/v1/me/export"))
    assert exported["product"] == "tavan" and exported["attempts"] and exported["badges"]
    export_event = make_event(
        type="core.dsr.requested",
        source="core",
        subject="dsr_1",
        data={
            "dsr_id": "dsr_1",
            "kind": "access",
            "subject": {"user_id": "usr_ali", "emails": ["ali@example.com"], "phones": []},
            "products": ["tavan", "tik"],
        },
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, dumps(export_event)) is True
    assert (
        await handle(app.state.sessionmaker, platform, HANDLERS, dumps(export_event)) is False
    )  # a redelivery changes nothing
    assert (
        platform.dsr_results[-1]["status"] == "completed"
        and platform.dsr_results[-1]["export_file_id"] in platform.files
    )
    erase_event = make_event(
        type="core.dsr.requested",
        source="core",
        subject="dsr_2",
        data={
            "dsr_id": "dsr_2",
            "kind": "delete",
            "subject": {"user_id": "usr_ali", "emails": ["ali@example.com"], "phones": []},
            "products": ["tavan", "tik"],
        },
    )
    files_before = len(platform.files)
    await handle(app.state.sessionmaker, platform, HANDLERS, dumps(erase_event))
    assert platform.dsr_results[-1] == {
        "dsr_id": "dsr_2",
        "status": "completed",
        "export_file_id": None,
    }
    assert len(platform.files) == files_before  # a deletion never writes the data out
    assert (await ok(await client.get("/v1/me/attempts"))) == []
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert verified["valid"] is False and verified["status"] == "revoked"
    assert (
        await anon.get(f"/v1/badges/{badge_id}")
    ).status_code == 404  # the credential itself is gone
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.badges import Badge

    async with system_session(app.state.sessionmaker) as session:
        row = (await session.scalars(select(Badge))).one()
        assert (
            row.credential_jws is None
            and row.credential is None
            and row.name_hint is None
            and row.revocation_reason == "account_deleted"
        )


async def test_a_person_without_an_account_is_found_by_either_contact(
    client: AsyncClient,
    as_user: Any,
    anon: AsyncClient,
    library: dict[str, int],
    app: Any,
    platform: Any,
) -> None:
    import json

    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.events.consumer import handle
    from tavan_api.events.handlers import HANDLERS
    from tavan_api.models.hiring import Invitation
    from tavan_common.cloudevents import dumps, make_event

    assessment = await make_assessment(client, as_user, ["excel-basic"])
    await invite(
        client,
        assessment["id"],
        [
            {"name": "الف", "email": "a@example.com", "phone": "09121110001"},
            {"name": "ب", "email": "b@example.com"},
        ],
    )

    async def ask(dsr_id: str, kind: str) -> None:
        event = make_event(
            type="core.dsr.requested",
            source="core",
            subject=dsr_id,
            data={
                "dsr_id": dsr_id,
                "kind": kind,
                "subject": {"emails": ["a@example.com"], "phones": []},
                "products": ["tavan"],
            },
        )
        assert await handle(app.state.sessionmaker, platform, HANDLERS, dumps(event))

    await ask("dsr_a", "access")
    package = json.loads(platform.files[platform.dsr_results[-1]["export_file_id"]])
    assert [i["name"] for i in package["invitations"]] == ["الف"]
    await ask("dsr_d", "delete")
    assert platform.dsr_results[-1]["status"] == "completed"
    async with system_session(app.state.sessionmaker) as session:
        rows = {row.status: row for row in (await session.scalars(select(Invitation))).all()}
    assert rows["withdrawn"].contact_enc is None and rows["withdrawn"].name_enc is None
    assert len(rows) == 2, "the other person's invitation is untouched"
    await ask("dsr_x", "something_new")
    assert platform.dsr_results[-1] == {
        "dsr_id": "dsr_x",
        "status": "failed",
        "export_file_id": None,
    }


async def test_a_closed_organisation_or_an_uninstall_ends_open_invitations(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    platform: Any,
) -> None:
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.events.consumer import handle
    from tavan_api.events.handlers import HANDLERS, TOPICS
    from tavan_api.manifest import CONSUMES
    from tavan_api.models.hiring import Invitation
    from tavan_common.cloudevents import dumps, make_event, topic_of

    assert {t for t in HANDLERS if t.startswith("core.")} == set(CONSUMES)
    assert {topic_of(t) for t in HANDLERS} <= set(TOPICS)
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    await invite(
        client, assessment["id"], [{"name": "الف", "email": "a@example.com"}], channel="email"
    )
    async with system_session(app.state.sessionmaker) as session:
        invitation = (await session.scalars(select(Invitation))).one()
        org_id, ref = invitation.tenant_id, f"tavan:inv:{invitation.id}"

    async def status_after(type_: str, data: dict[str, Any]) -> str:
        event = make_event(
            type=type_, source="resana/core", subject=org_id, data=data, tenant_id=org_id
        )
        await handle(app.state.sessionmaker, platform, HANDLERS, dumps(event))
        async with system_session(app.state.sessionmaker) as session:
            return str((await session.scalars(select(Invitation.status))).one())

    gone = "core.product.uninstalled"
    assert await status_after(gone, {"org_id": org_id, "product": "kadr"}) == "sent"
    bounced = {
        "org_id": org_id,
        "product": "tavan",
        "ref": ref,
        "reason": "bounced",
        "message_id": platform.messages[0]["id"],
    }
    assert await status_after("core.message.failed", bounced) == "created", "it can be resent"
    assert await status_after(gone, {"org_id": org_id, "product": "tavan"}) == "cancelled"


async def test_consent_revoked_in_core_cuts_the_organisation_off(
    client: AsyncClient,
    as_user: Any,
    anon: AsyncClient,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    from tavan_api.events.consumer import handle
    from tavan_api.events.handlers import HANDLERS
    from tavan_common.cloudevents import dumps, make_event

    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [{"name": "الف", "email": "a@example.com", "external_ref": "ats:8"}],
    )
    link = out["items"][0]["link"]
    token = link.rsplit("/", 1)[-1]
    await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.hiring import Invitation

    async with system_session(app.state.sessionmaker) as session:
        invitation = (await session.scalars(select(Invitation))).one()
        invitation.consent_grant_id = "grt_x"
    started = await ok(
        await anon.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "d"}
        ),
        201,
    )
    await answer_all(anon, app, started["attempt"]["id"], started["token"], device="d")
    await ok(
        await anon.post(
            f"/v1/attempts/{started['attempt']['id']}/submit", headers=bearer(started["token"], "d")
        )
    )
    await grading.grade(started["attempt"]["id"])
    as_user("usr_recruiter")
    assert (await ok(await client.get(f"/v1/assessments/{assessment['id']}/results")))["items"]
    event = make_event(
        type="core.consent.revoked",
        source="core",
        subject="grt_x",
        data={"grant_id": "grt_x", "purpose": "share_assessment_result"},
    )
    await handle(app.state.sessionmaker, platform, HANDLERS, dumps(event))
    assert (await ok(await client.get(f"/v1/assessments/{assessment['id']}/results")))[
        "items"
    ] == []


async def test_real_sandbox_judges_hidden_tests_and_similarity_flags_two_copies(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    import os

    from tavan_api.services.sandbox import InlineSandbox

    try:
        from tavan_sandbox.jail import namespaces_available
    except ImportError:  # pragma: no cover
        pytest.skip("the sandbox package is not installed")
    if os.geteuid() != 0 or not namespaces_available():
        pytest.skip("the namespace jail needs root")
    app.state.sandbox = InlineSandbox()
    as_user("usr_admin")
    task = await ok(
        await client.post(
            "/v1/items",
            json={
                "type": "code",
                "body_md": "مجموع دو عدد ورودی را چاپ کنید.",
                "coding": {
                    "languages": ["python"],
                    "sample_tests": [{"id": "s1", "input": "1 2\n", "expected": "3\n"}],
                    "hidden_tests": [
                        {"input": "5 6\n", "expected": "11\n", "weight": 2},
                        {"input": "-1 1\n", "expected": "0\n"},
                    ],
                },
            },
        ),
        201,
    )
    await ok(await client.post(f"/v1/items/{task['id']}/submit-review"))
    await ok(
        await client.post(
            "/v1/org/member-roles", json={"user_id": "usr_reviewer", "role": "reviewer"}
        ),
        201,
    )
    as_user("usr_reviewer")
    await ok(await client.post(f"/v1/items/{task['id']}/approve", json={}))
    as_user("usr_recruiter")
    assessment = await ok(
        await client.post("/v1/assessments", json={"title": "کدنویسی", "test_ids": []}), 201
    )
    await ok(
        await client.patch(
            f"/v1/assessments/{assessment['id']}",
            json={
                "components": [
                    {
                        "id": "c1",
                        "kind": "code",
                        "item_id": task["id"],
                        "title": "جمع",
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
                "candidates": [
                    {"name": "الف", "email": "a@example.com", "external_ref": "c:1"},
                    {"name": "ب", "email": "b@example.com", "external_ref": "c:2"},
                    {"name": "ج", "email": "c@example.com", "external_ref": "c:3"},
                ],
            },
        ),
        201,
    )
    code_a = "import sys\nvalues = [int(x) for x in sys.stdin.read().split()]\ntotal = 0\nfor value in values:\n    total += value\nprint(total)\n"
    code_b = "import sys\nnumbers = [int(y) for y in sys.stdin.read().split()]\nacc = 0\nfor n in numbers:\n    acc += n\nprint(acc)\n"  # a renamed copy
    code_c = "print(sum(map(int, open(0).read().split())))\n"
    attempts = []
    for invitation, code in zip(out["items"], (code_a, code_b, code_c), strict=True):
        started = await start_as_candidate(anon, invitation["link"], device=f"d-{invitation['id']}")
        attempt_id, token = started["attempt"]["id"], started["token"]
        dev = f"d-{invitation['id']}"
        item = (
            await ok(
                await anon.get(f"/v1/attempts/{attempt_id}/sections/0", headers=bearer(token, dev))
            )
        )["items"][0]
        run = await ok(
            await anon.post(
                f"/v1/attempts/{attempt_id}/runs",
                json={"item_id": item["id"], "language": "python", "source": code},
                headers=bearer(token, dev),
            ),
            202,
        )
        finished = {}
        for _ in range(100):
            finished = await ok(
                await anon.get(
                    f"/v1/attempts/{attempt_id}/runs/{run['id']}", headers=bearer(token, dev)
                )
            )
            if finished["status"] != "queued":
                break
        assert (
            finished["verdict"] == "AC" and finished["cases"][0]["stdout"].strip() == "3"
        )  # samples show output
        await ok(
            await anon.put(
                f"/v1/attempts/{attempt_id}/responses/{item['id']}",
                json={"code": code, "language": "python"},
                headers={**bearer(token, dev), "If-Match": '"0"'},
            )
        )
        await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(token, dev)))
        attempts.append(attempt_id)
    for attempt_id in attempts:
        graded = await grading.grade(attempt_id)
        assert graded is not None and graded.score.scaled >= 0
    batch = [
        await grading.grade(a) for a in attempts
    ]  # the batch pass after the deadline (idempotent)
    assert batch
    as_user("usr_recruiter")
    table = await ok(await client.get(f"/v1/assessments/{assessment['id']}/results?sort=recent"))
    by_ref = {r["external_ref"]: r for r in table["items"]}
    assert by_ref["c:3"]["integrity"] == "clear"
    assert (
        by_ref["c:2"]["integrity"] == "in_review"
    )  # a renamed copy of c:1 is flagged for a person, not rejected
    assert all(r["scaled"] is not None for r in table["items"])  # nothing is zeroed by a flag
    from sqlalchemy import select

    from tavan_api.db import system_session
    from tavan_api.models.attempts import Run

    async with system_session(app.state.sessionmaker) as session:
        hidden = (await session.scalars(select(Run).where(Run.kind == "hidden"))).all()
        assert hidden and all(
            r.output is None
            and all(
                set(v) <= {"id", "verdict", "time_ms", "memory_kb", "weight"} for v in r.verdicts
            )
            for r in hidden
        )
        assert all(r.passed_weight == 3 for r in hidden if r.attempt_id in attempts[:1])
    _ = (published, pump)
