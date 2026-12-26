"""Files between this server and Core go over Core's internal address, on a signed link."""

import httpx
import pytest
from pydantic import AnyHttpUrl

from tavan_api.errors import Problem
from tavan_api.platform.http import HttpPlatform
from tavan_api.settings import Settings


def _platform(seen: list[httpx.Request], *, store: int = 204) -> HttpPlatform:
    def core(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.startswith("/platform/v1/users/"):
            return httpx.Response(200, json={"id": "read:2026.a-b", "name": "Sam"})
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-service"})
        if request.url.host == "store":
            return httpx.Response(store, content=b"" if request.method == "PUT" else b"bytes")
        if request.method == "POST":
            return httpx.Response(
                201,
                json={"id": "fil_1", "upload_url": "http://store/f?sig=1"},
            )
        if request.url.path.endswith("/url"):
            return httpx.Response(200, json={"url": "http://store/f?sig=1"})
        return httpx.Response(200, json={"id": "fil_1", "scan_status": "clean"})

    settings = Settings(
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    return HttpPlatform(settings, transport=httpx.MockTransport(core))


async def _store(platform: HttpPlatform) -> object:
    return await platform.store_file(
        filename="a.pdf", content_type="application/pdf", data=b"x", purpose="t", org_id="org_1"
    )


@pytest.mark.anyio
async def test_a_file_goes_to_the_internal_link_and_the_store_never_sees_our_token() -> None:
    seen: list[httpx.Request] = []
    platform = _platform(seen)
    try:
        assert await _store(platform)
    finally:
        await platform._http.aclose()
    ticket = next(r for r in seen if r.url.path == "/platform/v1/files")
    assert ticket.url.params["for"] == "service"
    put = next(r for r in seen if r.method == "PUT")
    assert put.url.host == "store" and "authorization" not in put.headers


@pytest.mark.anyio
async def test_a_store_that_is_down_is_said_in_plain_words() -> None:
    platform = _platform([], store=500)
    try:
        with pytest.raises(Problem) as problem:
            await _store(platform)
    finally:
        await platform._http.aclose()
    assert problem.value.status == 503 and problem.value.slug == "upstream-unavailable"


@pytest.mark.anyio
async def test_an_id_never_leads_to_another_address_of_core() -> None:
    seen: list[httpx.Request] = []
    client = _platform(seen)
    for value in (
        "",
        ".",
        "..",
        "../",
        "%2e%2e%2f",
        "a/b",
        "a?b",
        "a#b",
        "a b",
        "a\nb",
        "۱۲",
        "{id}",
    ):
        with pytest.raises(Problem):
            await client.get_user(value)
        with pytest.raises(Problem):
            await client.org_profile(value)
        with pytest.raises(Problem):
            await client.org_members(value)
        with pytest.raises(Problem):
            await client.partner_installed(value, "tik")
        with pytest.raises(Problem):
            await client.verify_otp(otp_id=value, code="example", binding="example")
        with pytest.raises(Problem):
            await client.revoke_grant(value)
        with pytest.raises(Problem):
            await client.report_dsr_result(dsr_id=value, status="done")
        with pytest.raises(Problem):
            await client.ai_register_prompt(prompt_id=value, spec={})
        with pytest.raises(Problem):
            await client.ai_register_prompt(prompt_id="prompts/tavan/" + value, spec={})
        with pytest.raises(Problem):
            await client.webhook_delete(org_id="org_one", subscription_id=value)
        with pytest.raises(Problem):
            await client.webhook_test(org_id="org_one", subscription_id=value)
        with pytest.raises(Problem):
            await client.webhook_deliveries(org_id="org_one", subscription_id=value)
    assert seen == []
    await client.get_user("read:2026.a-b")
    asked = [r.url.raw_path for r in seen if not r.url.path.endswith("/token")]
    assert asked == [b"/platform/v1/users/read%3A2026.a-b"]
    await client.ai_register_prompt(prompt_id="prompts/tavan/review.v1", spec={})
    assert seen[-1].url.raw_path == b"/platform/v1/ai/prompts/prompts/tavan/review.v1"
