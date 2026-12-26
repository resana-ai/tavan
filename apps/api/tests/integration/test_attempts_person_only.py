"""An agent never reaches a route of a person's own test, even with the scope in its token."""

import re
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.mcp.registry import _dependants, routes

pytestmark = pytest.mark.anyio


def own_test_routes() -> list[str]:
    found = []
    for name, route in routes().items():
        for dependant in _dependants(route.dependant):
            cells = getattr(dependant.call, "__closure__", None) or ()
            if any(cell.cell_contents == "tavan.attempts:write" for cell in cells):
                found.append(name)
                break
    return sorted(found)


def test_the_routes_that_start_a_test_are_among_them() -> None:
    assert {
        "POST /practice-attempts",
        "POST /badge-exams/{test_id}/attempts",
        "GET /me/attempts",
    } <= set(own_test_routes())


@pytest.mark.parametrize("name", own_test_routes())
async def test_an_agent_with_the_scope_is_refused(client: AsyncClient, as_user, name: str) -> None:
    method, path = name.split(" ")
    url = "/v1" + re.sub(r"{\w+}", "x_1", path)
    as_user("usr_candidate", agent="resana-copilot")
    body: dict[str, Any] | None = {} if method in {"POST", "PATCH", "PUT"} else None
    answer = await client.request(method, url, json=body)
    assert answer.status_code == 403, answer.text
    assert "human-only" in answer.text


async def test_the_person_still_gets_them(client: AsyncClient, as_user) -> None:
    as_user("usr_candidate")
    assert (await client.get("/v1/me/attempts")).status_code == 200
