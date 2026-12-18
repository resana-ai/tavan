"""The grader's way to tavan-api: grading bundles and hidden-test judging, over the internal token."""

from typing import Any, Protocol

import httpx

from tavan_grader.settings import Settings


class SandboxBusy(Exception):  # noqa: N818 — the judge is not available yet; try again later
    """The sandbox cannot judge now (queue down or full); the attempt stays provisional."""


class Api(Protocol):
    async def bundle(self, attempt_id: str) -> dict[str, Any]: ...
    async def judge(self, attempt_id: str, item_id: str) -> dict[str, Any]: ...
    async def unscored(self, older_than_s: int) -> list[str]: ...
    async def aclose(self) -> None: ...


class HttpApi:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=str(settings.api_url).rstrip("/") + "/internal/v1",
            timeout=60.0,
            transport=transport,
            headers={
                "Authorization": f"Bearer {settings.internal_token.get_secret_value()}",
                "User-Agent": "tavan-grader",
            },
        )

    async def bundle(self, attempt_id: str) -> dict[str, Any]:
        response = await self._http.get(f"/attempts/{attempt_id}/grading-bundle")
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    async def judge(self, attempt_id: str, item_id: str) -> dict[str, Any]:
        response = await self._http.post(
            "/judge-jobs", json={"attempt_id": attempt_id, "item_id": item_id}
        )
        if response.status_code == 503:
            raise SandboxBusy
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    async def unscored(self, older_than_s: int) -> list[str]:
        response = await self._http.get("/attempts/unscored", params={"older_than_s": older_than_s})
        response.raise_for_status()
        return list(response.json())

    async def aclose(self) -> None:
        await self._http.aclose()
