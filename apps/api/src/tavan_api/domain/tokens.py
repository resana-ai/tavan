"""One-purpose candidate tokens for SMS links (/c, /w, /d, /o, /me): 16 base62 characters
(≈ 95 bits), stored only as a SHA-256 hash, bound to one application and one purpose, expiring
(spec §4 tavan-apply "short links").
"""

import hashlib
import hmac
import secrets
import string
from typing import Literal

type Purpose = Literal["portal", "confirm", "waitlist", "documents", "offer", "hold", "device"]

ALPHABET = string.ascii_letters + string.digits
LENGTH = 16


def new_token(length: int = LENGTH) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def checkin_code() -> str:
    """Four digits read out or typed at the branch; only its hash is stored."""
    return f"{secrets.randbelow(10_000):04d}"


def keyed_hash(secret: bytes, value: str) -> str:
    return hmac.new(secret, value.encode(), hashlib.sha256).hexdigest()
