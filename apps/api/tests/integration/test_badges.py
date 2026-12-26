"""Badges: a purchase, the exam, Open Badges 3.0 issuance, an *independent* verification of the
credential and the Status List, revocation visible at once (and in at most five minutes to a
verifier that caches), holder removal, expiry and renewal (spec §2 scenarios 1, 5; §11)."""

import base64
import gzip
from datetime import timedelta
from typing import Any

import jwt
import pytest
from httpx import AsyncClient

from tavan_api import clock
from tests.conftest import ALL_SCOPES, OPS_SCOPES
from tests.integration.conftest import bearer, ok
from tests.integration.helpers import answer_all, pump

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def take_exam(
    client: AsyncClient,
    anon: AsyncClient,
    app: Any,
    as_user: Any,
    grading: Any,
    platform: Any,
    *,
    slug: str = "excel-basic",
    user: str = "usr_ali",
    right: bool = True,
) -> tuple[str, str, dict[str, Any]]:
    as_user(user, org=None, scopes=ALL_SCOPES)
    test = await ok(await client.get(f"/v1/tests/{slug}"))
    refused = await client.post(
        f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
    )
    assert refused.status_code == 402 and refused.json()["type"].endswith("/entitlement-required")
    await ok(await client.post(f"/v1/dev/credits?test_id={test['id']}"), 201)
    started = await ok(
        await client.post(
            f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    attempt_id, token = started["attempt"]["id"], started["token"]
    await answer_all(anon, app, attempt_id, token, right=right)
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(token)))
    await grading.grade(attempt_id)
    await pump(app, grading, platform)
    return attempt_id, token, test


def status_bit(encoded: str, index: int) -> bool:
    """An independent reader of the W3C Bitstring Status List: multibase 'u' + base64url(gzip(bits))."""
    assert encoded.startswith("u")
    raw = gzip.decompress(base64.urlsafe_b64decode(encoded[1:] + "=" * (-len(encoded[1:]) % 4)))
    assert len(raw) * 8 >= 131_072
    return bool(raw[index // 8] & (0x80 >> (index % 8)))


async def test_a_passed_exam_issues_a_badge_that_verifies_independently(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    _attempt_id, _token, _test = await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    wallet = await ok(await client.get("/v1/me/badges"))
    assert len(wallet["items"]) == 1
    mine = wallet["items"][0]
    assert mine["status"] == "active" and mine["visibility"] == "link" and mine["level"] == "basic"
    badge_id = mine["id"]
    # the public credential, fetched like any verifier would, with no sign-in at all
    document = await ok(await anon.get(f"/v1/badges/{badge_id}"))
    jws = (await anon.get(f"/v1/badges/{badge_id}", headers={"Accept": "application/vc+jwt"})).text
    assert document["proof"] == {"type": "JwtProof2020", "jwt": jws}
    # the did:web document and its key, read as a third party would
    did = await ok(await anon.get("/.well-known/did.json"))
    assert did["id"] == "did:web:tavan.test" and did["assertionMethod"] == [
        did["verificationMethod"][0]["id"]
    ]
    public = jwt.PyJWK(did["verificationMethod"][0]["publicKeyJwk"]).key
    header = jwt.get_unverified_header(jws)
    assert header["alg"] == "RS256" and header["kid"] == did["verificationMethod"][0]["id"]
    claims = jwt.decode(
        jws, public, algorithms=["RS256"], options={"verify_exp": False, "verify_nbf": False}
    )
    credential = claims["vc"]
    assert (
        credential["@context"][0] == "https://www.w3.org/ns/credentials/v2"
        and "https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json" in credential["@context"]
    )
    assert credential["type"] == ["VerifiableCredential", "OpenBadgeCredential"]
    assert (
        credential["issuer"]["id"] == "did:web:tavan.test"
        and claims["iss"] == credential["issuer"]["id"]
    )
    subject = credential["credentialSubject"]
    assert subject["type"] == ["AchievementSubject"] and subject["achievement"]["type"] == [
        "Achievement"
    ]
    assert subject["result"][0]["achievedLevel"] == "basic"
    assert credential["validFrom"] < credential["validUntil"]
    assert "answer" not in str(credential).lower() and "scaled" not in str(
        credential
    )  # never the answers or the exact score
    status = credential["credentialStatus"]
    assert status["type"] == "BitstringStatusListEntry" and status["statusPurpose"] == "revocation"
    # the Status List credential, decoded without our own helpers
    listing = await ok(
        await anon.get(status["statusListCredential"].removeprefix("https://tavan.test/api"))
    )
    list_jws = listing["proof"]["jwt"]
    list_claims = jwt.decode(
        list_jws, public, algorithms=["RS256"], options={"verify_exp": False, "verify_nbf": False}
    )
    assert list_claims["vc"]["type"] == ["VerifiableCredential", "BitstringStatusListCredential"]
    encoded = list_claims["vc"]["credentialSubject"]["encodedList"]
    assert status_bit(encoded, int(status["statusListIndex"])) is False
    # the baked image carries the same credential
    image = await client.get(f"/v1/me/badges/{badge_id}/image.png")
    from tavan_api.badges.service import read_baked

    assert image.headers["content-type"] == "image/png" and read_baked(image.content) == jws
    assert (await client.get(f"/v1/me/badges/{badge_id}/qr.svg")).text.startswith("<svg")
    assert (
        "linkedin.com/profile/add"
        in (await ok(await client.get(f"/v1/me/badges/{badge_id}/linkedin")))["url"]
    )
    # the machine check and the page
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert verified == {
        **verified,
        "valid": True,
        "status": "active",
        "issuer": "did:web:tavan.test",
        "checks": {"signature": "ok", "status_list": "not_revoked", "expiry": "ok"},
    }
    by_jws = await ok(await anon.post("/v1/badges/verify", json={"jws": jws}))
    assert by_jws["valid"] is True
    tampered = await ok(await anon.post("/v1/badges/verify", json={"jws": jws[:-4] + "AAAA"}))
    assert tampered["valid"] is False and tampered["checks"]["signature"] == "failed"
    page = await ok(await anon.get(f"/v1/badges/{badge_id}/page"))
    assert (
        page["valid"] is True
        and "گواهی‌نامه‌ی دولتی" in page["not_official_fa"]
        and page["achievement"]["name_en"] == "Excel — Basic"
    )
    assert "scaled" not in str(page) and "answer" not in str(page).lower()
    # events: personal, thin, no organisation
    from tests.integration.helpers import published

    issued = await published(app, "tavan.badge.issued")
    assert (
        len(issued) == 1
        and issued[0]["data"]["badge_id"] == badge_id
        and issued[0]["subject"] == "usr_ali"
        and issued[0]["tenantid"] == "personal:usr_ali"
    )
    assert set(issued[0]["data"]) == {
        "badge_id",
        "user_id",
        "achievement_id",
        "level",
        "visibility",
        "verify_url",
    }


async def test_revocation_shows_at_once_and_within_five_minutes_for_a_caching_verifier(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    badge_id = (await ok(await client.get("/v1/me/badges")))["items"][0]["id"]
    document = await ok(await anon.get(f"/v1/badges/{badge_id}"))
    status = document["credentialStatus"]
    path = status["statusListCredential"].removeprefix("https://tavan.test/api")
    before = await anon.get(path, headers={"Accept": "application/vc+jwt"})
    cache_seconds = int(before.headers["cache-control"].split("max-age=")[1].split(",")[0])
    assert cache_seconds <= 300  # a verifier never holds a list longer than five minutes
    as_user("usr_ops", org=None, scopes=OPS_SCOPES)
    revoked = await ok(
        await client.post(
            f"/v1/badges/{badge_id}/revoke",
            json={"reason": "key_error", "note": "کلید یک سؤال اشتباه بود"},
        )
    )
    assert revoked["status"] == "revoked" and revoked["reason"] == "key_error"
    after = await ok(await anon.get(path))
    jwk = (await ok(await anon.get("/.well-known/did.json")))["verificationMethod"][0][
        "publicKeyJwk"
    ]
    claims = jwt.decode(
        after["proof"]["jwt"],
        jwt.PyJWK(jwk).key,
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_nbf": False},
    )
    assert (
        status_bit(claims["vc"]["credentialSubject"]["encodedList"], int(status["statusListIndex"]))
        is True
    )  # the new list is served at once
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert (
        verified["valid"] is False
        and verified["status"] == "revoked"
        and verified["checks"]["status_list"] == "revoked"
    )
    page = await ok(await anon.get(f"/v1/badges/{badge_id}/page"))
    assert page["status"] == "revoked" and page["valid"] is False
    from tests.integration.helpers import published

    events = await published(app, "tavan.badge.revoked")
    assert events and events[-1]["data"]["reason_code"] == "key_error"
    assert events[-1]["subject"] == "usr_ali"
    assert events[-1]["tenantid"] == "personal:usr_ali"
    assert any(n.template == "tavan.badge_revoked" for n in platform.notifications)
    again = await ok(
        await client.post(
            f"/v1/badges/{badge_id}/revoke", json={"reason": "key_error", "note": "دوباره"}
        )
    )
    assert again["status"] == "revoked"  # idempotent


async def test_the_holder_can_hide_and_delete_and_deleting_revokes(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    badge_id = (await ok(await client.get("/v1/me/badges")))["items"][0]["id"]
    private = await ok(
        await client.patch(f"/v1/me/badges/{badge_id}", json={"visibility": "private"})
    )
    assert private["visibility"] == "private"
    assert (await anon.get(f"/v1/badges/{badge_id}/page")).status_code == 404
    public = await ok(
        await client.patch(f"/v1/me/badges/{badge_id}", json={"visibility": "public"})
    )
    page = await ok(await anon.get(f"/v1/badges/{badge_id}/page"))
    assert (
        public["visibility"] == "public" and page["holder"] and page["holder"].startswith("علی")
    )  # first name and last initial only
    as_user("usr_maryam", org=None, scopes=ALL_SCOPES)
    assert (
        await client.patch(f"/v1/me/badges/{badge_id}", json={"visibility": "private"})
    ).status_code == 404  # someone else's badge
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    assert (await client.delete(f"/v1/me/badges/{badge_id}")).status_code == 204
    assert (await anon.get(f"/v1/badges/{badge_id}/page")).status_code == 404
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert verified["valid"] is False and verified["status"] == "revoked"
    from tests.integration.helpers import published

    assert (await published(app, "tavan.badge.revoked"))[-1]["data"][
        "reason_code"
    ] == "holder_request"
    assert (
        await client.patch(f"/v1/me/badges/{badge_id}", json={"visibility": "link"})
    ).status_code in {404, 409}


async def test_failing_the_exam_issues_nothing_and_retaking_waits_thirty_days(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    attempt_id, token, test = await take_exam(
        client, anon, app, as_user, grading, platform, right=False
    )
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    assert (await ok(await client.get("/v1/me/badges")))["items"] == []
    result = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(token)))
    assert result["status"] == "scored" and result["passed"] is False
    await ok(await client.post(f"/v1/dev/credits?test_id={test['id']}"), 201)
    wait = await client.post(
        f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
    )
    assert wait.status_code == 409 and wait.json()["type"].endswith("/retake-cooldown")
    clock.travel(timedelta(days=31))
    again = await ok(
        await client.post(
            f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    assert again["attempt"]["mode"] == "badge_exam"
    entitlements = await ok(await client.get("/v1/me/entitlements"))
    assert entitlements["exam_credits"] == []


async def test_a_signal_makes_the_result_provisional_and_only_a_person_issues_the_badge(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    test = await ok(await client.get("/v1/tests/excel-basic"))
    await ok(await client.post(f"/v1/dev/credits?test_id={test['id']}"), 201)
    started = await ok(
        await client.post(
            f"/v1/badge-exams/{test['id']}/attempts", json={}, headers={"X-Tavan-Device": "dev-a"}
        ),
        201,
    )
    attempt_id, token = started["attempt"]["id"], started["token"]
    await answer_all(anon, app, attempt_id, token)
    await ok(
        await anon.post(
            f"/v1/attempts/{attempt_id}/events",
            json={
                "events": [{"kind": "paste", "value": 950}, {"kind": "tab_hidden", "value": 45000}]
            },
            headers=bearer(token),
        ),
        202,
    )
    await ok(await anon.post(f"/v1/attempts/{attempt_id}/submit", headers=bearer(token)))
    await grading.grade(attempt_id)
    await pump(app, grading, platform)
    # flagged: provisional, no badge, and the automatic score was not touched by the flag
    result = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(token)))
    assert (
        result["status"] == "provisional"
        and result["message"] == "نتیجه‌ی موقت — در انتظار بازبینی"
        and result["scaled"] is None
    )
    assert (await ok(await client.get("/v1/me/badges")))["items"] == []
    from tavan_api.db import system_session
    from tavan_common.graderdb import Score

    async with system_session(app.state.sessionmaker) as session:
        score = await session.get(Score, attempt_id)
        assert (
            score is not None and score.scaled > 80 and score.integrity_level == "needs_review"
        )  # unchanged by the flag
    # Tavan's reviewer reads the evidence and decides
    as_user("usr_ops", org=None, scopes=OPS_SCOPES)
    tasks = await ok(await client.get("/v1/review-tasks?kind=integrity"))
    assert len(tasks["items"]) == 1 and tasks["items"][0]["attempt_id"] == attempt_id
    report = await ok(await client.get(f"/v1/integrity-reports/{attempt_id}"))
    assert {s["type"] for s in report["signals"]} >= {"paste_large", "tab_away_long"}
    decided = await ok(
        await client.post(
            f"/v1/integrity-reports/{attempt_id}/decisions",
            json={
                "decision": "cleared",
                "reason": "چسباندن از یادداشت شخصی خود کاربر بود؛ توضیح پذیرفته شد",
            },
        ),
        201,
    )
    assert decided["decision"] == "cleared"
    await pump(app, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    wallet = await ok(await client.get("/v1/me/badges"))
    assert len(wallet["items"]) == 1
    final = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(token)))
    assert final["status"] == "scored" and final["integrity_level"] == "cleared"
    from tests.integration.helpers import published

    trail = await published(app, "core.audit.recorded")
    assert "integrity.decided" in [e["data"]["action"] for e in trail]
    scored = await published(app, "tavan.attempt.scored", grader=grading)
    assert [e["data"]["revision"] for e in scored if e["data"]["attempt_id"] == attempt_id] == [
        1,
        2,
    ]
    assert (
        scored[0]["data"]["human_review_pending"] is True
        and scored[-1]["data"]["human_review_pending"] is False
    )


async def test_a_violation_confirmed_after_issuing_revokes_the_badge(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    attempt_id, _, _ = await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    badge_id = (await ok(await client.get("/v1/me/badges")))["items"][0]["id"]
    as_user("usr_ops", org=None, scopes=OPS_SCOPES)
    decided = await ok(
        await client.post(
            f"/v1/integrity-reports/{attempt_id}/decisions",
            json={
                "decision": "confirmed_violation",
                "reason": "شواهد تازه پس از صدور رسید و تأیید شد",
            },
        ),
        201,
    )
    assert decided["decision"] == "confirmed_violation"
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert verified["valid"] is False and verified["status"] == "revoked"
    from tests.integration.helpers import published

    assert (await published(app, "tavan.badge.revoked"))[-1]["data"]["reason_code"] == "integrity"
    await pump(app, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    assert [b["status"] for b in (await ok(await client.get("/v1/me/badges")))["items"]] == [
        "revoked"
    ]


async def test_expiry_and_renewal_reminders(
    client: AsyncClient,
    anon: AsyncClient,
    as_user: Any,
    library: dict[str, int],
    app: Any,
    grading: Any,
    platform: Any,
) -> None:
    from tavan_api.jobs import registry

    await take_exam(client, anon, app, as_user, grading, platform)
    as_user("usr_ali", org=None, scopes=ALL_SCOPES)
    badge_id = (await ok(await client.get("/v1/me/badges")))["items"][0]["id"]
    clock.travel(timedelta(days=716))  # 15 days before the 24-month expiry (731 days)
    assert (await registry.badge_expiry(app.state.sessionmaker, platform))["reminded"] == 1
    assert any(n.template == "tavan.badge_expiring" for n in platform.notifications)
    assert (await registry.badge_expiry(app.state.sessionmaker, platform))[
        "reminded"
    ] == 0  # once per threshold
    clock.travel(timedelta(days=40))
    assert (await registry.badge_expiry(app.state.sessionmaker, platform))["expired"] == 1
    verified = await ok(await anon.post("/v1/badges/verify", json={"badge_id": badge_id}))
    assert verified["status"] == "expired" and verified["valid"] is False
    assert (
        verified["checks"]["status_list"] == "not_revoked"
    )  # expiry lives in the credential, not in the list
    renewal = await client.post(f"/v1/me/badges/{badge_id}/renewals")
    assert renewal.status_code == 201 and renewal.json()["amount_irr"] == round(1_490_000 * 0.7)
