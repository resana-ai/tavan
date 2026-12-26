"""Tavan's registered prompt contracts and the Core HTTP response envelope."""

import json
from typing import Any

import anyio
import httpx
import pytest
from jsonschema import Draft202012Validator, ValidationError
from pydantic import AnyHttpUrl

from tavan_api.platform.http import HttpPlatform
from tavan_api.prompt_registry import definitions, register_prompts
from tavan_api.settings import Settings
from tavan_grader.ai import validate

SUCCESS = {
    "grade-essay": {"criteria": [{"id": "c", "score": 1, "quote": "history"}]},
    "draft-item": {
        "items": [{"type": "numeric", "body": "3 + 4?", "explanation": "Addition", "value": 7}]
    },
    "bias-lint": {"findings": []},
    "suggest-components": {"components": [{"test_id": "py1", "reason": "Python is required"}]},
}


def test_packaged_prompts_fit_core_and_require_structured_output() -> None:
    prompts = definitions()
    assert set(prompts) == {f"prompts/tavan/{name}" for name in SUCCESS}
    for name, output in SUCCESS.items():
        spec = prompts[f"prompts/tavan/{name}"]
        assert spec["title"] and spec["system"] and "input | tojson" in spec["user"]
        assert spec["params"]["mask_pii"]
        schema = spec["output_schema"]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(output)
        with pytest.raises(ValidationError):
            validator.validate({})


@pytest.mark.anyio
async def test_retry_only_failed_prompt_and_unwrap_core_output() -> None:
    calls: list[str] = []

    def transport(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-service"})
        assert req.headers["Authorization"] == "Bearer test-service"
        if req.method == "PUT":
            name = req.url.path.rsplit("/", 1)[-1]
            calls.append(name)
            assert req.url.path == f"/platform/v1/ai/prompts/prompts/tavan/{name}"
            assert json.loads(req.content) == definitions()[f"prompts/tavan/{name}"]
            if name == "grade-essay" and calls.count(name) == 1:
                return httpx.Response(404)
            return httpx.Response(200, json={"version": 1})
        assert req.url.path == "/platform/v1/ai/chat/completions"
        assert req.headers["X-Resana-Org"] == "test-org"
        return httpx.Response(200, json={"output": SUCCESS["bias-lint"], "model": "example"})

    settings = Settings(
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    platform = HttpPlatform(settings, transport=httpx.MockTransport(transport))
    try:
        assert await register_prompts(platform, attempts=2, delay=0)
        assert calls == [
            "draft-item",
            "grade-essay",
            "bias-lint",
            "suggest-components",
            "grade-essay",
        ]
        result = await platform.ai_chat(
            prompt_id="prompts/tavan/bias-lint",
            input={"text": "3 + 4?"},
            locale="en",
            org_id="test-org",
        )
        assert result == {"findings": []}
    finally:
        await platform.aclose()


def test_grader_ignores_duplicate_unsupported_or_malformed_scores() -> None:
    rubric = {"criteria": [{"id": "c", "max": 2}]}
    answer = "The history of changes is stored."
    good: dict[str, Any] = {"id": "c", "score": 1, "quote": "history"}
    assert validate({"criteria": [good]}, rubric, answer) is not None
    for rows in (
        [good, good],
        [None],
        [{**good, "quote": ""}],
        [{**good, "score": True}],
        [{**good, "score": 3}],
        [{**good, "quote": "invented"}],
    ):
        assert validate({"criteria": rows}, rubric, answer) is None


@pytest.mark.anyio
async def test_startup_registers_even_when_core_owns_the_manifest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from tavan_api import main

    ready = asyncio.Event()
    seen: list[str] = []

    def transport(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-service"})
        assert req.method == "PUT"
        assert req.url.path.startswith("/platform/v1/ai/prompts/prompts/tavan/")
        seen.append(req.url.path.rsplit("/", 1)[-1])
        if len(seen) == len(SUCCESS):
            ready.set()
        return httpx.Response(200, json={"version": 1})

    settings = Settings(
        platform_mode="http",
        core_register=False,
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    platform = HttpPlatform(settings, transport=httpx.MockTransport(transport))
    app = main.create_app(platform=platform)
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(ready.wait(), 5)
        assert set(seen) == set(SUCCESS)


@pytest.mark.anyio
async def test_a_full_house_goes_on_by_hand_and_a_slow_model_gets_its_own_time() -> None:
    """Only so many callers wait for a model; the next one is told at once. A model call has a
    longer limit than other calls to Core, which were cutting every slow answer after 5 seconds."""
    release = anyio.Event()
    full = anyio.Event()
    waiting = 0
    limits: list[float] = []

    async def transport(req: httpx.Request) -> httpx.Response:
        nonlocal waiting
        if req.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-service"})
        limits.append(req.extensions["timeout"]["read"])
        waiting += 1
        if waiting == 2:
            full.set()
        await release.wait()
        return httpx.Response(200, json={"output": {"findings": []}})

    settings = Settings(
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
        ai_max_parallel=2,
    )
    platform = HttpPlatform(settings, transport=httpx.MockTransport(transport))
    answers: list[Any] = []

    async def ask() -> None:
        answers.append(
            await platform.ai_chat(
                prompt_id="prompts/tavan/bias-lint", input={}, locale="fa", org_id="test-org"
            )
        )

    try:
        async with anyio.create_task_group() as group:
            group.start_soon(ask)
            group.start_soon(ask)
            with anyio.fail_after(5):
                await full.wait()
                await ask()
            assert answers == [None]
            release.set()
        assert answers == [None, {"findings": []}, {"findings": []}]
        assert set(limits) == {settings.platform_ai_timeout_seconds}
    finally:
        await platform.aclose()
