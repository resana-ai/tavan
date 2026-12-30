"""The suggested marks must be supported by the response visible to a human reader."""

import json

import httpx
import pytest

from tavan_grader.ai import PROMPT, CoreAi, EssayAi, NoAi, build
from tavan_grader.settings import Settings

RUBRIC = {"criteria": [{"id": "topic", "max": 2}, {"id": "example", "max": 1}]}
ANSWER = "برنامه را تغییر می‌دهم. جلسه به شنبه منتقل شد."
TOPIC = {"id": "topic", "score": 2, "quote": "برنامه را تغییر می‌دهم."}
EXAMPLE = {"id": "example", "score": 1, "quote": "جلسه به شنبه منتقل شد."}


@pytest.mark.anyio
async def test_a_suggestion_contains_only_exact_evidence_for_each_criterion():
    calls = []
    replies = iter(
        [
            {"output": {"criteria": [TOPIC, EXAMPLE], "comment": "unverified extra observation"}},
            {"criteria": [TOPIC, {**EXAMPLE, "quote": "جلسه از دوشنبه منتقل شد."}]},
            {"criteria": [TOPIC, TOPIC]},
            {"criteria": [TOPIC, {**EXAMPLE, "id": "elsewhere"}]},
            {"criteria": [TOPIC, {**EXAMPLE, "score": True}]},
            {"criteria": [TOPIC, {**EXAMPLE, "score": 2}]},
            {"criteria": [TOPIC, {**EXAMPLE, "quote": ""}]},
            {"output": "no scores"},
            httpx.Response(503),
            httpx.Response(200, text="incomplete"),
        ]
    )

    def recorded(request):
        calls.append(request)
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-grader"})
        assert request.url.path == "/platform/v1/ai/chat/completions"
        result = next(replies)
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)

    settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://localhost:1/unused",
        internal_token="synthetic",
        platform_api_url="http://core.test/platform/v1",
        platform_token_url="http://core.test/token",
    )
    student = "personal:learner"
    question = "Explain the change and give an example."

    async def ask(service: EssayAi, org_id: str):
        return await service.suggest(
            body=question, rubric=RUBRIC, answer=ANSWER, locale="fa", org_id=org_id
        )

    disabled = build(settings.model_copy(update={"ai_enabled": False}))
    assert isinstance(disabled, NoAi) and await ask(disabled, student) is None
    ai = CoreAi(settings, httpx.MockTransport(recorded))
    try:
        suggestion = await ask(ai, student)
        assert suggestion is not None
        assert suggestion["total"] == suggestion["max"] == 3
        assert suggestion["criteria"] == [TOPIC, EXAMPLE] and "comment" not in suggestion
        assert "x-resana-org" not in calls[-1].headers
        for _ in range(9):
            assert await ask(ai, "org_acme") is None
    finally:
        await ai._http.aclose()

    auth, *requests = calls
    assert auth.url.path == "/token" and len(requests) == 10
    assert len({req.headers["Idempotency-Key"] for req in requests}) == len(requests)
    for index, request in enumerate(requests):
        if index:
            assert request.headers["x-resana-org"] == "org_acme"
        assert json.loads(request.content) == {
            "prompt_id": PROMPT,
            "locale": "fa",
            "input": {"question": question, "answer": ANSWER, "rubric": RUBRIC},
        }
