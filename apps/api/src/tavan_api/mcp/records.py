"""``search_records``: this product's part of Resana's search over everything a company uses.

Each kind of record is found through the list route of its page, as the person who asks: the route
decides what they may see, searches the whole stock and counts it. A kind the person has no right or
the token no scope for is simply not there; only a fault of the server is an error, so that Core can say
that this product did not answer.

Results of candidates are not a kind here: a name is stored encrypted and is searched in one
assessment at a time.
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

import httpx
from mcp.server.mcpserver import Context

from tavan_api import mcp as gateway
from tavan_api.access import CORE_ROLES
from tavan_api.errors import Problem
from tavan_api.listing import fold
from tavan_api.mcp import ToolDeps, ToolError, count_call
from tavan_api.mcp.actions import OURS
from tavan_api.security import CLEARED, ensure_relation, principal_from_claims
from tavan_api.settings import get_settings


@dataclass(frozen=True)
class Kind:
    name: str
    scope: str  # one the person's assistant already holds; this tool brings none of its own
    route: str
    params: dict[str, str]
    view: Callable[[dict[str, Any], str], tuple[str, str, str]]  # title, note, page


def _test(item: dict[str, Any], lang: str) -> tuple[str, str, str]:
    other = "fa" if lang == "en" else "en"
    return item[f"title_{lang}"], item[f"title_{other}"], f"/tests/{item['slug']}"


KINDS = (
    Kind(
        "assessment",
        "tavan.assessments:read",
        "/assessments",
        {},
        lambda item, _: (
            item["title"],
            ", ".join(map(str, item["skills"][:4])),
            f"/org/assessments/{item['id']}",
        ),
    ),
    Kind("test", "tavan.assessments:read", "/tests", {}, _test),
)


async def _found(
    http: httpx.AsyncClient, kind: Kind, q: str, limit: int, headers: dict[str, str]
) -> tuple[int, list[dict[str, Any]]]:
    params = {**kind.params, "q": q, "limit": str(limit)}
    response = await http.get(f"/v1{kind.route}", params=params, headers=headers)
    if response.status_code in {
        400,
        401,
        403,
        404,
        422,
    }:  # no right here, or words nothing can match
        return 0, []
    if response.status_code != 200:
        raise ToolError("search-unavailable", "The search did not answer; try again")
    page = response.json()
    lang = "en" if headers["accept-language"].startswith("en") else "fa"
    rows = []
    for item in page["items"]:
        title, note, path = kind.view(item, lang)
        rows.append(
            {"id": item["id"], "kind": kind.name, "title": title, "note": note, "url": path}
        )
    return page["total"], rows


async def search(ctx: Context, deps: ToolDeps, q: str, limit: int) -> dict[str, Any]:
    request = ctx.request_context.request
    auth = request.headers.get("authorization", "") if request is not None else ""
    if request is None or not auth.lower().startswith("bearer "):
        raise ToolError("unauthenticated", "Authentication required")
    token, org = auth[7:], request.headers.get("x-resana-org")
    try:
        principal = principal_from_claims(await gateway.decode_token(token), token, org)
        await count_call(deps, principal)
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc
    outside = principal.is_agent and not principal.assistant
    kinds = [k for k in KINDS if k.scope in principal.scopes and not (outside and k.scope in OURS)]
    if not fold(q) or not kinds:
        return {"total": 0, "items": []}
    # The catalogue is public on its own site. A workspace search still
    # requires a current relationship with the requested organization.
    try:
        await ensure_relation(deps.platform, principal, *CORE_ROLES)
    except Problem as exc:
        if exc.slug in {"org-required", "forbidden"}:
            return {"total": 0, "items": []}
        raise ToolError(exc.slug, exc.detail or exc.title) from exc
    headers = {
        "Authorization": f"Bearer {token}",
        "accept-language": request.headers.get("accept-language", "fa"),
    } | ({"x-resana-org": org} if org else {})
    mark = CLEARED.set(principal)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=deps.app, raise_app_exceptions=False),
            base_url="http://localhost",
            timeout=5,
        ) as http:
            found = [await _found(http, kind, q, limit, headers) for kind in kinds]
    finally:
        CLEARED.reset(mark)
    # the newest of each kind in turn, so that many of one kind do not hide the other
    turns = zip_longest(*(rows for _, rows in found))
    items = [row for turn in turns for row in turn if row is not None][:limit]
    base = str(get_settings().public_url).rstrip("/")
    return {
        "total": sum(total for total, _ in found),
        "items": [{**row, "url": base + row["url"]} for row in items],
    }
