"""The employer's path: build an assessment from library tests, publish, invite with the ATS's own
id, the candidate's consent and attempt, scoring by the grader, the ranked results and who may see
them (spec §2 scenario 2, §11 acceptance)."""

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api import clock
from tavan_api.security import optional_principal
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all, published

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def make_assessment(client: AsyncClient, as_user: Any, tests: list[str]) -> dict[str, Any]:
    as_user("usr_recruiter")
    ids = []
    for slug in tests:
        ids.append((await ok(await client.get(f"/v1/tests/{slug}")))["id"])
    created = await ok(
        await client.post("/v1/assessments", json={"title": "استخدام حسابدار", "test_ids": ids}),
        201,
    )
    return await ok(await client.post(f"/v1/assessments/{created['id']}/publish"))


async def start_as_candidate(
    anon: AsyncClient, invitation_link: str, *, device: str = "dev-a"
) -> dict[str, Any]:
    token = invitation_link.rsplit("/", 1)[-1]
    await ok(await anon.get(f"/v1/invitations/{token}/landing"))
    await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    return await ok(
        await anon.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": device}
        ),
        201,
    )


async def invite(
    client: AsyncClient, assessment_id: str, candidates: list[dict[str, Any]], channel: str = "link"
) -> dict[str, Any]:
    return await ok(
        await client.post(
            f"/v1/assessments/{assessment_id}/invitations",
            json={"channel": channel, "candidates": candidates},
        ),
        201,
    )


async def test_assessment_lifecycle_and_locking(
    client: AsyncClient, as_user: Any, library: dict[str, int]
) -> None:
    as_user("usr_recruiter")
    ids = [
        (await ok(await client.get(f"/v1/tests/{s}")))["id"]
        for s in ("excel-basic", "accounting-basic")
    ]
    created = await ok(
        await client.post("/v1/assessments", json={"title": "حسابدار", "test_ids": ids}), 201
    )
    assert (
        created["status"] == "draft"
        and created["total_minutes"] == 75
        and len(created["components"]) == 2
    )
    etag = (await client.get(f"/v1/assessments/{created['id']}")).headers["etag"]
    stale = await client.patch(
        f"/v1/assessments/{created['id']}",
        json={"title": "عنوان تازه"},
        headers={"If-Match": '"99"'},
    )
    assert stale.status_code == 412
    missing = await client.patch(f"/v1/assessments/{created['id']}", json={"title": "عنوان تازه"})
    assert missing.status_code == 428
    edited = await ok(
        await client.patch(
            f"/v1/assessments/{created['id']}",
            json={"title": "حسابدار ارشد"},
            headers={"If-Match": etag},
        )
    )
    assert edited["title"] == "حسابدار ارشد"
    active = await ok(await client.post(f"/v1/assessments/{created['id']}/publish"))
    assert active["status"] == "active"
    tag = (await client.get(f"/v1/assessments/{created['id']}")).headers["etag"]
    locked = await client.patch(
        f"/v1/assessments/{created['id']}", json={"title": "تغییر محتوا"}, headers={"If-Match": tag}
    )
    assert locked.status_code == 409 and locked.json()["type"].endswith("/assessment-locked")
    still = await ok(
        await client.patch(
            f"/v1/assessments/{created['id']}",
            json={"settings": {"deadline_days": 10}},
            headers={"If-Match": tag},
        )
    )
    assert still["settings"]["deadline_days"] == 10  # the default deadline stays editable
    copy = await ok(await client.post(f"/v1/assessments/{created['id']}/duplicate"), 201)
    assert copy["status"] == "draft" and copy["parent_id"] == created["id"]
    listed = await ok(await client.get("/v1/assessments?status=active"))
    assert [a["id"] for a in listed["items"]] == [created["id"]]


async def test_invitations_dedupe_skip_and_carry_the_ats_reference(
    client: AsyncClient, as_user: Any, library: dict[str, int], platform: Any
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [
            {"name": "سارا احمدی", "phone": "۰۹۱۲۱۲۳۴۵۶۷", "external_ref": "kadr:app_01"},
            {"name": "رضا کریمی", "email": "reza@example.com", "external_ref": "kadr:app_02"},
            {"name": "تکراری", "phone": "+989121234567"},
            {"name": "نامعتبر", "phone": "123"},
            {"name": "بدون تماس"},
        ],
        channel="sms",
    )
    assert [i["external_ref"] for i in out["items"]] == [
        "kadr:app_01"
    ]  # the email-only person has no phone for SMS
    reasons = {s["reason"] for s in out["skipped"]}
    assert {"phone-required", "duplicate", "invalid-phone", "no-contact"} <= reasons
    assert (
        len(platform.messages) == 1
        and platform.messages[0]["channel"] == "sms"
        and "https://play.tavan.test/t/" in platform.messages[0]["body"]
    )
    assert out["quota"]["employer_attempts_remaining"] == 150
    again = await invite(
        client, assessment["id"], [{"name": "سارا", "phone": "09121234567"}], channel="sms"
    )
    assert again["items"] == [] and again["skipped"][0]["reason"] == "duplicate"


async def test_candidate_consent_attempt_scoring_and_the_ranked_table(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic", "accounting-basic"])
    out = await invite(
        client,
        assessment["id"],
        [
            {"name": "الف", "email": "a@example.com", "external_ref": "ats:1"},
            {"name": "ب", "email": "b@example.com", "external_ref": "ats:2"},
        ],
        channel="link",
    )
    links = [i["link"] for i in out["items"]]
    token = links[0].rsplit("/", 1)[-1]
    # no consent, no attempt (and the landing page says what is recorded and who sees it)
    landing = await ok(await anon.get(f"/v1/invitations/{token}/landing"))
    assert (
        landing["organization"] == "دیجی‌نو"
        and "camera" in landing["never_recorded"]
        and landing["minutes"] == 75
    )
    refused = await anon.post(
        f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
    )
    assert refused.status_code == 403 and refused.json()["type"].endswith("/consent-required")
    started_a = await start_as_candidate(anon, links[0])
    started_b = await start_as_candidate(anon, links[1], device="dev-b")
    ida, ta = started_a["attempt"]["id"], started_a["token"]
    idb, tb = started_b["attempt"]["id"], started_b["token"]
    await answer_all(anon, app, ida, ta, right=True)
    await answer_all(anon, app, idb, tb, right=False, device="dev-b")
    for attempt_id, tok, dev in ((ida, ta, "dev-a"), (idb, tb, "dev-b")):
        done = await ok(
            await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(tok, dev))
        )
        assert done["status"] == "submitted"
    completed = await published(app, "tavan.attempt.completed")
    assert {e["data"]["external_ref"] for e in completed} == {"ats:1", "ats:2"}
    assert all(
        set(e["data"])
        <= {
            "attempt_id",
            "mode",
            "assessment_id",
            "invitation_id",
            "tenant_id",
            "external_ref",
            "completion",
            "completed_at",
        }
        for e in completed
    )
    for attempt_id in (ida, idb):
        graded = await grading.grade(attempt_id)
        assert graded is not None and graded.score.status == "final"
    scored = await published(app, "tavan.attempt.scored", grader=grading)
    assert {e["data"]["external_ref"] for e in scored} == {"ats:1", "ats:2"}
    assert all(
        "scaled" not in e["data"] and "score" not in str(e["data"]) for e in scored
    )  # thin events: no score
    # the recruiter's ranked table
    as_user("usr_recruiter")
    table = await ok(await client.get(f"/v1/assessments/{assessment['id']}/results"))
    assert [r["external_ref"] for r in table["items"]] == ["ats:1", "ats:2"]
    assert table["items"][0]["scaled"] > 80 and table["items"][1]["scaled"] < 30
    assert (
        table["items"][0]["interval"][0]
        <= table["items"][0]["scaled"]
        <= table["items"][0]["interval"][1]
    )
    assert table["items"][0]["integrity"] == "clear" and len(table["items"][0]["sections"]) == 2
    by_ref = await ok(
        await client.get(f"/v1/attempts/by-ref?external_ref=ats:1&assessment_id={assessment['id']}")
    )
    assert by_ref["attempt_id"] == ida
    report = await ok(await client.get(f"/v1/attempts/{ida}/report"))
    assert (
        report["own_questions"] == []
    )  # library questions: section performance only, never the bank
    stats = await ok(await client.get(f"/v1/assessments/{assessment['id']}/stats"))
    assert stats["invited"] == 2 and stats["started"] == 2 and stats["completed"] == 2
    export = await client.post(
        f"/v1/assessments/{assessment['id']}/results/exports", json={"format": "csv"}
    )
    assert (
        export.status_code == 200 and "ats:1" in export.text and "completed_jalali" in export.text
    )
    cmp = await ok(
        await client.post(
            f"/v1/assessments/{assessment['id']}/comparisons", json={"attempt_ids": [ida, idb]}
        )
    )
    assert len(cmp["rows"]) == 2
    # the candidate sees their own level/section scores, not the other candidate's
    mine = await ok(await anon.get(f"/v1/attempts/{ida}/result", headers=bearer(ta)))
    assert mine["status"] == "scored" and mine["scaled"] > 80
    other = await anon.get(f"/v1/attempts/{idb}/result", headers=bearer(ta))
    assert other.status_code == 403


async def test_another_organisation_sees_nothing(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    grading: Any,
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [{"name": "الف", "email": "a@example.com", "external_ref": "ats:9"}],
        channel="link",
    )
    started = await start_as_candidate(anon, out["items"][0]["link"])
    await answer_all(anon, app, started["attempt"]["id"], started["token"])
    await ok(
        await anon.post(
            f"/v1/attempts/{started['attempt']['id']}/submit", headers=bearer(started["token"])
        )
    )
    await grading.grade(started["attempt"]["id"])
    as_user("usr_other_admin", org="org_other")
    assert (
        await client.get(
            f"/v1/assessments/{assessment['id']}", headers={"X-Resana-Org": "org_other"}
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/v1/attempts/{started['attempt']['id']}/report", headers={"X-Resana-Org": "org_other"}
        )
    ).status_code == 404
    listing = await ok(await client.get("/v1/assessments", headers={"X-Resana-Org": "org_other"}))
    assert listing["items"] == []
    as_user("usr_ali", org="org_acme")  # a person of no role in the organisation
    assert (await client.get(f"/v1/attempts/{started['attempt']['id']}/report")).status_code == 403


async def test_withdrawal_cuts_the_organisation_off_at_once(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    grading: Any,
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [
            {
                "name": "الف",
                "email": "a@example.com",
                "external_ref": "kadr:app_01J2P2TWHQF7E060CZNQWZ4CHV",
            }
        ],
        channel="link",
    )
    link = out["items"][0]["link"]
    started = await start_as_candidate(anon, link)
    attempt_id = started["attempt"]["id"]
    await answer_all(anon, app, attempt_id, started["token"])
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(started["token"])))
    await grading.grade(attempt_id)
    as_user("usr_recruiter")
    assert (await ok(await client.get(f"/v1/assessments/{assessment['id']}/results")))["items"]
    report_path = f"/v1/attempts/{attempt_id}/report"
    requested = {"kadr_application": "app_01J2P2TWHQF7E060CZNQWZ4CHV"}
    shared = await client.get(report_path, params=requested)
    assert shared.status_code == 200 and "no-store" in shared.headers["cache-control"]
    assert (
        await client.get(report_path, params={"kadr_application": "app_01J2P2TWHQF7E060CZNQWZ4CHA"})
    ).status_code == 404
    token = link.rsplit("/", 1)[-1]
    assert (await anon.post(f"/v1/invitations/{token}/withdraw")).status_code == 204
    assert (await client.get(report_path, params=requested)).status_code == 403
    after = await ok(await client.get(f"/v1/assessments/{assessment['id']}/results"))
    assert after["items"] == []
    report = await client.get(f"/v1/attempts/{attempt_id}/report")
    assert report.status_code == 403 and report.json()["type"].endswith("/results-not-shared")
    events = await published(app, "tavan.invitation.status_changed")
    assert [e["data"]["status"] for e in events][-1] == "withdrawn" and events[-1]["data"][
        "external_ref"
    ] == "kadr:app_01J2P2TWHQF7E060CZNQWZ4CHV"


async def test_invitations_expire_remind_in_daylight_and_can_be_extended(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    platform: Any,
) -> None:
    from tavan_api.jobs import registry

    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client,
        assessment["id"],
        [{"name": "الف", "email": "a@example.com", "external_ref": "ats:5"}],
        channel="email",
    )
    invitation_id = out["items"][0]["id"]
    sent_before = len(platform.messages)
    clock.travel(
        timedelta(days=6, hours=13, minutes=30)
    )  # 23:30 Tehran the evening before the deadline: quiet hours
    assert (await registry.send_reminders(app.state.sessionmaker, platform))["sent"] == 0
    clock.travel(
        timedelta(hours=9)
    )  # 08:30 Tehran: quiet hours are over and the deadline (10:00) has not passed
    assert (await registry.send_reminders(app.state.sessionmaker, platform))["sent"] == 1
    assert len(platform.messages) == sent_before + 1 and "یادآوری" in (
        platform.messages[-1]["subject"] or ""
    )
    extended = await ok(
        await client.post(f"/v1/invitations/{invitation_id}/extend", json={"days": 5})
    )
    assert extended["deadline_at"] > out["items"][0]["deadline_at"]
    clock.travel(timedelta(days=12))
    assert (await registry.expire_invitations(app.state.sessionmaker, platform))["expired"] == 1
    events = await published(app, "tavan.invitation.status_changed")
    assert events[-1]["data"]["status"] == "expired"


async def test_a_reminder_that_cannot_be_sent_leaves_the_earlier_link_working(
    client: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    anon: AsyncClient,
    app: Any,
    platform: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tavan_api.errors import Problem
    from tavan_api.jobs import registry

    assessment = await make_assessment(client, as_user, ["excel-basic"])
    people = [{"name": n, "email": f"{n}@example.com"} for n in ("one", "two")]
    await invite(client, assessment["id"], people, channel="email")

    def links() -> list[str]:
        return [
            m["body"].split("ورود: ")[1].split()[0].rsplit("/", 1)[-1] for m in platform.messages
        ]

    first = links()[-2:]
    clock.travel(timedelta(days=6, hours=2))
    works, calls = platform.send_message, 0

    async def refused(**_: Any) -> str:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")

    monkeypatch.setattr(platform, "send_message", refused)
    assert (await registry.send_reminders(app.state.sessionmaker, platform))["sent"] == 0
    for token in first:  # the only link each person has
        await ok(await anon.get(f"/v1/invitations/{token}/landing"))

    async def second_breaks(**message: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("a broken row")
        return await works(**message)

    monkeypatch.setattr(platform, "send_message", second_breaks)
    assert (await registry.send_reminders(app.state.sessionmaker, platform))["sent"] == 1
    await ok(
        await anon.get(f"/v1/invitations/{links()[-1]}/landing")
    )  # the reminder that went out works
    monkeypatch.setattr(platform, "send_message", works)
    assert (await registry.send_reminders(app.state.sessionmaker, platform))["sent"] == 1


async def test_the_candidate_finds_the_tests_organisations_sent_in_their_own_history(
    client: AsyncClient, as_user: Any, library: dict[str, int], app: Any
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    out = await invite(
        client, assessment["id"], [{"name": "علی", "email": "ali@example.com"}], channel="link"
    )
    token = out["items"][0]["link"].rsplit("/", 1)[-1]
    ali = as_user("usr_ali")
    app.dependency_overrides[optional_principal] = lambda: (
        ali
    )  # the invitation routes read the sign-in optionally
    await ok(await client.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))
    started = await ok(
        await client.post(
            f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    mine = await ok(await client.get("/v1/me/attempts"))
    assert [(a["id"], a["mode"]) for a in mine] == [(started["attempt"]["id"], "employer")]
    assert mine[0]["title"] == assessment["title"] and mine[0]["status"] == "in_progress"
    assert await ok(await client.get("/v1/me/attempts?mode=practice")) == []
    assert len(await ok(await client.get("/v1/me/attempts?mode=employer"))) == 1
    as_user("usr_maryam")  # somebody else's history stays theirs
    assert await ok(await client.get("/v1/me/attempts")) == []


async def test_two_open_tabs_start_one_attempt_and_a_whole_class_starts_together(
    client: AsyncClient, as_user: Any, library: dict[str, int], anon: AsyncClient
) -> None:
    """A double click, two tabs, or everybody at nine o'clock: one attempt per person, no error."""
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    sent = await invite(
        client,
        assessment["id"],
        [{"name": f"نامزد {i}", "email": f"class{i}@example.com"} for i in range(10)],
    )
    tokens = [row["link"].rsplit("/", 1)[-1] for row in sent["items"]]
    assert len(tokens) == 10
    for token in tokens:
        await ok(await anon.post(f"/v1/invitations/{token}/consent", json={"share_result": True}))

    async def start(token: str) -> Any:
        return await ok(
            await anon.post(
                f"/v1/invitations/{token}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
            ),
            201,
        )

    tabs = await asyncio.gather(*(start(tokens[0]) for _ in range(4)))
    assert len({t["attempt"]["id"] for t in tabs}) == 1
    everyone = await asyncio.gather(*(start(token) for token in tokens))
    assert len({t["attempt"]["id"] for t in everyone}) == 10
