"""Exercise replay and Core delivery contracts without contacting a real recipient."""

import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from pydantic import AnyHttpUrl

from tavan_api import core_registration
from tavan_api.errors import Problem, install_problem_handlers
from tavan_api.idempotency import TTL_SECONDS, IdempotentRoute, MemoryStore, RedisStore
from tavan_api.platform.http import HttpPlatform
from tavan_api.platform.models import Notification, Recipient
from tavan_api.settings import Settings

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("backend", ["memory", "valkey"])
async def test_while_the_first_post_is_running_a_second_copy_cannot_create_another_record(backend):
    app = FastAPI()
    install_problem_handlers(app)
    router = APIRouter(route_class=IdempotentRoute)
    if backend == "valkey":
        # Minimal SET NX / GET / DEL stand-in, including the reservation's time to live.
        rows = {}

        async def store(key, value, *, ex, nx=False):
            assert ex == TTL_SECONDS and key.startswith("idem:")
            if nx and key in rows:
                return False
            rows[key] = value
            return True

        cache = AsyncMock()
        cache.set.side_effect = store
        cache.get.side_effect = rows.get
        cache.delete.side_effect = rows.pop
        app.state.idempotency = RedisStore(cache)
    else:
        app.state.idempotency = MemoryStore()
    entered = asyncio.Event()
    proceed = asyncio.Event()
    saved = []
    faults = [Problem(409, "not-ready", "Invitation not ready"), JSONResponse({}, 503)]

    @router.post("/invitations/{batch}")
    async def create(batch: str, data: dict[str, str]):
        if batch == "retry" and faults:
            fault = faults.pop(0)
            if isinstance(fault, Problem):
                raise fault
            return fault
        entered.set()
        await proceed.wait()
        saved.append(data)
        return JSONResponse(
            {"id": len(saved), "title": data["title"]},
            201,
            headers={
                "Location": f"/invitations/{len(saved)}",
                "ETag": '"v1"',
                "X-Request-ID": "first",
            },
        )

    app.include_router(router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:

        async def send(
            title: str = "نمونه", org: str = "acme", key: str | None = "click", batch: str = "week"
        ):
            headers = {"X-Resana-Org": org}
            if key:
                headers["Idempotency-Key"] = key
            return await client.post(
                f"/invitations/{batch}", json={"title": title}, headers=headers
            )

        first = asyncio.create_task(send())
        try:
            await asyncio.wait_for(entered.wait(), 2)
            duplicate = await send()
            assert (
                duplicate.status_code == 409
                and duplicate.json()["code"] == "idempotency_in_progress"
            )
            assert not saved
        finally:
            proceed.set()
            original = await first
        replay = await send()
        assert original.status_code == replay.status_code == 201
        assert replay.content == original.content and replay.json() == {"id": 1, "title": "نمونه"}
        assert replay.headers["location"] == "/invitations/1" and replay.headers["etag"] == '"v1"'
        assert (
            replay.headers["idempotent-replayed"] == "true" and "x-request-id" not in replay.headers
        )
        assert (await send("Different")).status_code == 422
        assert (await send(batch="other")).status_code == 422
        assert (await send(key="i" * 256)).status_code == 400
        assert (await send(org="other")).json()["id"] == 2
        assert (await send(key=None)).json()["id"] == 3
        for expected in [409, 503, 201, 201]:
            assert (await send(batch="retry", key="retry")).status_code == expected
        assert len(saved) == 4


@pytest.fixture
def core_settings():
    return Settings(
        platform_api_url=AnyHttpUrl("http://core.test/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core.test/token"),
    )


async def test_registration_describes_the_installed_product_and_recovers_when_core_is_late(
    core_settings, monkeypatch
):
    attempts = []
    sent = []

    def reply(request):
        if request.url.path == "/token":
            attempts.append(request.method)
            if len(attempts) == 1:
                return httpx.Response(503)
            return httpx.Response(200, json={"access_token": "synthetic"})
        assert request.method == "PUT" and request.url.path == "/platform/v1/products/tavan"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"scopes": sent[-1]["scopes"]})

    settings = core_settings.model_copy(
        update={"gateway_base_url": AnyHttpUrl("http://gateway.test/")}
    )
    register = core_registration.register

    async def attempt(config):
        return await register(config, httpx.AsyncClient(transport=httpx.MockTransport(reply)))

    monkeypatch.setattr(core_registration, "register", attempt)
    assert await core_registration.register_until_done(settings, attempts=2, delay=0)
    (manifest,) = sent
    assert attempts == ["POST", "POST"]
    assert manifest["gateway"] == {"base_url": "http://gateway.test"}
    assert "gateway" not in core_registration.manifest(core_settings)
    assert {s["name"] for s in manifest["scopes"] if s["staff_only"]} == {"tavan.ops"}
    assert not set(manifest["agent_scopes"]) & {"tavan.ops", "tavan.org:admin"}
    missing = settings.model_copy(update={"platform_token_url": None})
    assert not await core_registration.register_until_done(missing, attempts=2, delay=0)
    assert len(sent) == 1


async def test_member_lookup_and_recipient_delivery_are_bound_to_the_named_workspace(core_settings):
    requests = []
    paths = []

    def core(request):
        path = request.url.path.removeprefix("/platform/v1")
        paths.append(path)
        if path == "/token":
            return httpx.Response(200, json={"access_token": "synthetic"})
        requests.append(request)
        if path == "/authz/check":
            return httpx.Response(
                200, json={"allowed": json.loads(request.content)["object"] == "org_a"}
            )
        if path == "/orgs/org_a":
            return httpx.Response(200, json={"name": "North", "company_verified": True})
        if path == "/orgs/org_a/members":
            return httpx.Response(
                200, json={"items": [{"user_id": "usr_a", "name": "Tutor", "role": "reviewer"}]}
            )
        if path == "/orgs/org_a/products":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {"product": "tik", "org_id": "org_b"},
                        {"product": "sohbat", "org_id": "org_a"},
                    ]
                },
            )
        if path == "/notifications":
            if paths.count(path) == 1:
                return httpx.Response(503)
            return httpx.Response(201, json={"id": "not_1"})
        if path == "/messages":
            return httpx.Response(201, json={"id": "msg_1"})
        return httpx.Response(404)

    client = HttpPlatform(core_settings, transport=httpx.MockTransport(core))
    try:
        for org, expected in [("org_a", True), ("org_b", False)] * 2:
            assert (
                await client.authz_check(subject="usr_a", relation="member", object=org) is expected
            )
        assert paths.count("/authz/check") == 2
        assert await client.org_profile("org_a") == {"name": "North", "verified": True}
        (member,) = await client.org_members("org_a")
        assert member.user_id == "usr_a" and member.role == "reviewer"
        assert await client.partner_installed("org_a", "sohbat")
        assert not await client.partner_installed("org_a", "tik")
        with pytest.raises(Problem) as unknown:
            await client.get_user("usr_missing")
        assert unknown.value.status == 404
        event = Notification(
            template="tavan.appeal_decision",
            org_id="org_a",
            recipient=Recipient(user_id=member.user_id, locale="en"),
            idempotency_key="appeal-1",
        )
        assert await client.notify(event) == "not_1"
        assert paths.count("/notifications") == 2
        for sent in requests[-2:]:
            assert sent.headers["Idempotency-Key"] == "appeal-1"
            payload = json.loads(sent.content)
            assert payload["respect_quiet_hours"] and payload["channels"] == ["in_app"]
            assert payload["recipient"]["user_id"] == "usr_a" and "idempotency_key" not in payload
        assert (
            await client.send_message(
                channel="email",
                to="reader@example.invalid",
                locale="en",
                org_id="org_a",
                subject="Invitation",
                body="A practice invitation",
                ref="inv_a",
                idempotency_key="invite-1",
            )
            == "msg_1"
        )
        notice = json.loads(requests[-1].content)
        assert (
            not notice["retain_recipient"]
            and notice["org_id"] == "org_a"
            and notice["ref"] == "inv_a"
        )
        assert requests[-1].headers["Idempotency-Key"] == "invite-1"
        assert paths.count("/token") == 1
    finally:
        await client.aclose()


async def test_usage_retries_keep_the_same_record_and_optional_features_can_be_absent(
    core_settings,
):
    usage = []

    def reply(request):
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "synthetic"})
        if request.url.path.endswith("/usage"):
            usage.append(request)
            if len(usage) == 1:
                raise httpx.ReadTimeout("late")
            return httpx.Response(204)
        if request.url.path.endswith("/entitlements"):
            assert request.url.params["org_id"] == "org_a"
            return httpx.Response(200, json={"plan": "enterprise", "limits": {"members": None}})
        if request.url.path.endswith("/skills/normalize"):
            return httpx.Response(501)
        if request.url.path.endswith("/skills/extract"):
            assert json.loads(request.content)["locale"] == "fa"
            return httpx.Response(200, json={"skills": ["SQL"]})
        raise AssertionError(request.url.path)

    api = HttpPlatform(core_settings, transport=httpx.MockTransport(reply))
    try:
        await api.report_usage(
            org_id="org_a", metric="attempt", quantity=2, idempotency_key="attempts_one_hour"
        )
        assert len(usage) == 2 and usage[0].content == usage[1].content
        assert all(x.headers["Idempotency-Key"] == "attempts_one_hour" for x in usage)
        assert json.loads(usage[0].content) == {"org_id": "org_a", "quantity": 2, "unit": "attempt"}
        assert (await api.entitlements("org_a")).limit("members") == -1
        assert await api.skills_normalize(["sql"]) is None
        assert await api.skills_extract("SQL", "fa") == ["SQL"]
    finally:
        await api.aclose()
