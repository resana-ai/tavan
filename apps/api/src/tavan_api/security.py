"""Sign in with Resana: OIDC bearer tokens, scopes, active organisation and product relations.

- Tokens are verified against Resana identity's JWKS (RS256/ES256, issuer, audience).
- ``X-Resana-Org`` selects the active organisation; membership and product relations
  (e.g. ``fori_admin``) come from Core's authorisation (OpenFGA) via the Platform API, briefly
  cached.
- Agent tokens carry an ``act`` claim (RFC 8693); "human-only" actions reject them with 403.
- Service tokens (client credentials of a product or a customer system) carry
  ``token_type=service`` (or Resana Core's ``resana_actor=service``); they never pass a
  human-only check either.
"""

import os
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from tavan_api.errors import Problem
from tavan_api.platform import Platform, get_platform
from tavan_api.settings import get_settings

bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False, default="")
    name: str | None = None
    agent: str | None = None  # set when an agent acts on behalf of `sub`
    kind: str = "user"  # user | service | agent
    run_id: str | None = (
        None  # the agent run of a delegated token (act.run), kept in what the tool did
    )
    client_id: str | None = None  # the OAuth client that obtained the token (azp / client_id)
    product: str | None = None
    token_org: str | None = None  # the org an exchanged (gateway) token is for
    assistant: bool = False  # the agent is Resana's own, not an outside app's

    @property
    def is_agent(self) -> bool:
        return self.agent is not None

    @property
    def is_human(self) -> bool:
        """A person acting for themselves — not an agent, not a service account."""
        return self.kind == "user" and self.agent is None

    @property
    def subject(self) -> str:
        return f"user:{self.sub}"


# Set by mcp/registry.py around the one route behind a tool, after the tool's approval gate let it
# pass, so that the token is not checked twice. A route for people only still refuses an agent.
CLEARED: ContextVar[Principal | None] = ContextVar("tavan_cleared", default=None)


def acts_as_person(principal: Principal) -> bool:
    """A person, or Resana's own assistant inside a tool whose gate was passed."""
    return principal.is_human or (principal.assistant and CLEARED.get() is principal)


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(str(get_settings().oidc_jwks_url), cache_keys=True, lifespan=300)


async def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        key = await anyio.to_thread.run_sync(_jwks().get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            audience=settings.oidc_audience,
            issuer=str(settings.oidc_issuer).rstrip("/"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    return claims


def actor_of(act: Any) -> tuple[str | None, str | None]:
    """(agent, run id) of an RFC 8693 ``act`` claim. Core's gateway sends ``{sub: resana-core, run, agent}``;
    a nested ``act`` (a chain of delegations) keeps the outermost actor and the first run id on the chain."""
    if not isinstance(act, dict) or not act.get("sub"):
        return None, None
    agent = str(act.get("agent") or act["sub"])
    chain: Any = act
    while isinstance(chain, dict):
        run = chain.get("run") or chain.get("run_id")
        if run:
            return agent, str(run)[:120]
        chain = chain.get("act")
    return agent, None


# What the owner of this Resana opened to its own assistant alone (Core's manifest: ``outside:
# false``). It works through a tool of ``mcp/`` and that tool's gate; an agent that calls the API
# itself does not hold these scopes.
ASSISTANT_SCOPES = frozenset(
    {
        "tavan.badges:write",
        "tavan.items:write",
        "tavan.org:admin",
    }
)
CORE = "resana-core"


def _is_ours(claims: dict[str, Any]) -> bool:
    """Whether Resana's own assistant is acting. Core's exchange keeps the client that asked first in
    ``azp``: Core itself for a run, or its chat. An outside app or an API key has its own there."""
    listed = os.environ.get("CORE_ASSISTANT_CLIENTS", "resana-copilot").replace(" ", "").split(",")
    act = claims.get("act")
    by_core = isinstance(act, dict) and act.get("sub") == CORE and not act.get("act")
    ours = {CORE, *listed} - {""}
    return by_core and claims.get("token_type") == "exchanged" and claims.get("azp") in ours


def without_tools(principal: Principal) -> Principal:
    """The caller of a route itself: an agent keeps no scope that is for tools only."""
    if not principal.is_agent:
        return principal
    return replace(principal, scopes=principal.scopes - ASSISTANT_SCOPES)


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    # A delegation is scoped by Core, even when this person belongs to several workspaces.
    if (
        claims.get("token_type") == "exchanged"
        and org_id is not None
        and org_id != claims.get("org_id")
    ):
        raise Problem(403, "org-mismatch", "Delegation is not valid for this organization")
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    agent, run_id = actor_of(claims.get("act"))
    client = claims.get("azp") or claims.get("client_id")
    exchanged_org = claims.get("org_id") if claims.get("token_type") == "exchanged" else None
    service = claims.get("token_type") == "service" or claims.get("resana_actor") == "service"
    kind = "agent" if agent else "service" if service else "user"
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org_id or (str(exchanged_org) if exchanged_org else None),
        token=token,
        name=claims.get("name"),
        agent=agent,
        kind=kind,
        run_id=run_id,
        client_id=str(client) if client else None,
        product=claims.get("product"),
        token_org=str(exchanged_org) if exchanged_org else None,
        assistant=agent is not None and _is_ours(claims),
    )


async def current_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[
        str | None, Header(description="Active organisation id (org_…)")
    ] = None,
) -> Principal:
    if creds is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    cleared = CLEARED.get()
    if cleared is not None and cleared.token == creds.credentials:
        return cleared  # the token was checked a moment ago, in the tool that calls this route
    claims = await decode_token(creds.credentials)
    return without_tools(principal_from_claims(claims, creds.credentials, x_resana_org))


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


# A person's own test: whoever holds this scope can start one, and starting gives the token that
# writes its answers. Never an agent, whatever its token says.
PERSON_SCOPES = frozenset({"tavan.attempts:write"})


def require_scope(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if scope in PERSON_SCOPES and principal.is_agent:
            raise Problem(403, "human-only", "Only a person can do this")
        return principal

    return dependency


async def ensure_relation(platform: Platform, principal: Principal, *relations: str) -> str:
    """Return the first relation the principal holds on its active org, or raise 403."""
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    for relation in relations:
        if await platform.authz_check(
            subject=principal.subject, relation=relation, object=f"org:{principal.org_id}"
        ):
            return relation
    raise Problem(403, "forbidden", "Not allowed", required_relation=list(relations))


def require(
    scope: str, *relations: str, human_only: bool = False
) -> Callable[..., Awaitable[Principal]]:
    """Scope + org membership/relation (+ optionally "a person, not an agent") in one dependency.

    ``require("fori.things:write", "fori_admin", "admin")`` passes if the token has the
    scope and the user holds any of the relations on the ``X-Resana-Org`` organisation
    (default: ``member``).
    """

    async def dependency(
        request: Request,
        principal: CurrentPrincipal,
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human_only and principal.is_agent:
            raise Problem(403, "human-only", "Only a person can do this")
        relation = await ensure_relation(platform, principal, *(relations or ("member",)))
        request.state.relation = relation
        return principal

    return dependency


async def optional_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal | None:
    """A candidate may arrive with a Resana sign-in or without one (invitation links)."""
    if creds is None:
        return None
    try:
        return without_tools(
            principal_from_claims(await decode_token(creds.credentials), creds.credentials, None)
        )
    except Problem:
        return None


OptionalPrincipal = Annotated[Principal | None, Depends(optional_principal)]
