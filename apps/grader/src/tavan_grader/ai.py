"""Essay suggestions through Core's AI API, with the rubric and exact quotes from the answer.

A suggestion is only a suggestion (labelled "AI suggestion" and always confirmed or corrected by a
reviewer). No model, no answer: the essay goes straight to the human queue. The model only ever sees
the question, the rubric and the anonymous answer (spec §7)."""

import time
import uuid
from typing import Any, Protocol

import httpx
import structlog

from tavan_grader.settings import Settings

log = structlog.get_logger()
PROMPT = "prompts/tavan/grade-essay"


class EssayAi(Protocol):
    async def suggest(
        self, *, body: str, rubric: dict[str, Any], answer: str, locale: str, org_id: str | None
    ) -> dict[str, Any] | None: ...


class NoAi:
    async def suggest(
        self, *, body: str, rubric: dict[str, Any], answer: str, locale: str, org_id: str | None
    ) -> dict[str, Any] | None:
        return None


def validate(raw: dict[str, Any], rubric: dict[str, Any], answer: str) -> dict[str, Any] | None:
    """Keep only a suggestion whose scores are in range and whose quotes occur *exactly* in the
    answer (the evaluation requires ≥ 98 % exact quotes): anything else is thrown away."""
    spec = {c["id"]: c for c in rubric.get("criteria", [])}
    criteria = []
    rows = raw.get("criteria")
    if not spec or not isinstance(rows, list) or len(rows) != len(spec):
        return None
    for row in rows:
        if not isinstance(row, dict) or type(row.get("score")) not in (int, float):
            return None
        crit = spec.get(str(row.get("id")))
        if crit is None:
            return None
        score = float(row.get("score", -1))
        if not 0 <= score <= float(crit["max"]):
            return None
        quote = row.get("quote")
        if not isinstance(quote, str) or (score > 0 and not quote.strip()) or quote not in answer:
            return None
        criteria.append({"id": crit["id"], "score": score, "quote": quote})
    if {c["id"] for c in criteria} != set(spec):
        return None
    return {
        "criteria": criteria,
        "total": sum(c["score"] for c in criteria),
        "max": sum(float(c["max"]) for c in spec.values()),
        "label": "پیشنهاد AI",
    }


class CoreAi:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(timeout=30.0, transport=transport)
        self._token: str | None = None
        self._expires = 0.0

    async def _bearer(self) -> str:
        if self._token and time.monotonic() < self._expires - 60:
            return self._token
        assert self._settings.platform_token_url is not None  # noqa: S101
        response = await self._http.post(
            str(self._settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "platform"},
            auth=(
                self._settings.platform_client_id,
                self._settings.platform_client_secret.get_secret_value(),
            ),
        )
        response.raise_for_status()
        body = response.json()
        self._token, self._expires = (
            str(body["access_token"]),
            time.monotonic() + float(body.get("expires_in", 300)),
        )
        return self._token

    async def suggest(
        self, *, body: str, rubric: dict[str, Any], answer: str, locale: str, org_id: str | None
    ) -> dict[str, Any] | None:
        if self._settings.platform_api_url is None or self._settings.platform_token_url is None:
            return None
        try:
            headers = {
                "Authorization": f"Bearer {await self._bearer()}",
                "Idempotency-Key": uuid.uuid4().hex,
                **(
                    {"X-Resana-Org": org_id}
                    if org_id and not org_id.startswith("personal:")
                    else {}
                ),
            }
            response = await self._http.post(
                str(self._settings.platform_api_url).rstrip("/") + "/ai/chat/completions",
                headers=headers,
                json={
                    "prompt_id": PROMPT,
                    "input": {"question": body[:4000], "rubric": rubric, "answer": answer[:8000]},
                    "locale": locale,
                },
            )
            if response.status_code >= 400:
                return None
            raw = response.json()
        except httpx.HTTPError, ValueError:
            log.warning("ai_unavailable")
            return None
        output = raw.get("output", raw) if isinstance(raw, dict) else None
        return validate(output, rubric, answer) if isinstance(output, dict) else None


def build(settings: Settings) -> EssayAi:
    return CoreAi(settings) if settings.ai_enabled and settings.platform_api_url else NoAi()
