"""The two kinds of bearer tokens that are not Core's: invitation links and attempt tokens.

- An *invitation token* is 32 random base62 characters in a link; only its SHA-256 is stored.
- An *attempt token* is a short-lived HS256 JWT that tavan-player holds for exactly one attempt
  (spec §6): it cannot read another attempt, an answer key or the organisation's data.
"""

import secrets
import string
from datetime import datetime, timedelta
from typing import Any

import jwt

from tavan_api import clock
from tavan_api.errors import Problem
from tavan_api.settings import get_settings
from tavan_common.crypto import derive_key, token_hash

__all__ = ["decode_attempt_token", "issue_attempt_token", "new_link_token", "token_hash"]

AUDIENCE = "tavan-attempt"
_ALPHABET = string.ascii_letters + string.digits


def new_link_token(length: int = 32) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def _key() -> bytes:
    return derive_key(get_settings().secret_bytes, "attempt-token")


def issue_attempt_token(
    *, attempt_id: str, tenant_id: str, mode: str, device: str, valid_until: datetime | None
) -> str:
    now = clock.now()
    expires = (valid_until or now + timedelta(days=8)) + timedelta(hours=2)
    return jwt.encode(
        {
            "sub": attempt_id,
            "tid": tenant_id,
            "mode": mode,
            "dev": device,
            "aud": AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int(expires.timestamp()),
        },
        _key(),
        algorithm="HS256",
    )


def decode_attempt_token(token: str) -> dict[str, Any]:
    try:  # expiry is checked against the product clock (frozen in tests), not the wall clock
        claims: dict[str, Any] = jwt.decode(
            token,
            _key(),
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp", "sub"], "verify_exp": False},
        )
    except jwt.PyJWTError as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    if clock.now().timestamp() > float(claims["exp"]):
        raise Problem(401, "invalid-token", "Invalid or expired token")
    return claims
