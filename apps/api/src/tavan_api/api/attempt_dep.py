"""Who is calling an attempt endpoint: the player with its attempt token, or the candidate with
their own Resana sign-in. Either way the caller reaches exactly one attempt, in that attempt's
own tenant, on the device the server knows."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.deps import get_sessionmaker
from tavan_api.errors import CommittedProblem, Problem
from tavan_api.models.attempts import Attempt
from tavan_api.security import decode_token, principal_from_claims
from tavan_api.services import attempts as attempts_service
from tavan_api.services.common import bind_tenant, find_across_tenants
from tavan_api.services.tokens import decode_attempt_token

bearer = HTTPBearer(
    auto_error=False, description="Attempt token (player) or access token (candidate)"
)


@dataclass
class AttemptCtx:
    session: AsyncSession
    attempt: Attempt
    device: str
    via: str  # "attempt_token" | "user"


async def attempt_ctx(
    request: Request,
    attempt_id: str,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_tavan_device: Annotated[
        str | None, Header(description="Random id of this browser; only its hash is stored")
    ] = None,
) -> AsyncIterator[AttemptCtx]:
    if creds is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    failure: CommittedProblem | None = None
    async with get_sessionmaker(request)() as session, session.begin():
        attempt = await find_across_tenants(
            session, select(Attempt).where(Attempt.id == attempt_id)
        )
        if attempt is None:
            raise Problem(404, "not-found", "Not found")
        via = "attempt_token"
        token = creds.credentials
        if token.count(".") == 2 and _is_attempt_token(token):
            claims = decode_attempt_token(token)
            if claims["sub"] != attempt_id or claims["tid"] != attempt.tenant_id:
                raise Problem(403, "forbidden", "This token is for another attempt")
        else:
            principal = principal_from_claims(await decode_token(token), token, None)
            if "tavan.attempts:write" not in principal.scopes:
                raise Problem(
                    403,
                    "insufficient-scope",
                    "Missing scope",
                    required_scope="tavan.attempts:write",
                )
            if attempt.user_id != principal.sub or principal.agent is not None:
                raise Problem(404, "not-found", "Not found")
            via = "user"
        await bind_tenant(session, attempt.tenant_id)
        attempt = await session.get(
            Attempt, attempt_id, with_for_update=True
        )  # one writer at a time
        assert attempt is not None  # noqa: S101
        try:
            yield AttemptCtx(session, attempt, attempts_service.device_of(x_tavan_device), via)
        except CommittedProblem as exc:  # keep what was done, then answer the problem
            failure = exc
    if failure is not None:
        raise failure


def _is_attempt_token(token: str) -> bool:
    import jwt

    try:
        return jwt.decode(token, options={"verify_signature": False}).get("aud") == "tavan-attempt"
    except jwt.PyJWTError:
        return False


Ctx = Annotated[AttemptCtx, Depends(attempt_ctx, scope="function")]
