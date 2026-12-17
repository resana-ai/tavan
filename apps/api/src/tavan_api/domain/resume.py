"""One-time six-digit codes to continue an attempt on another device (spec §3)."""

import secrets
from datetime import datetime, timedelta

CODE_TTL = timedelta(minutes=10)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def expired(expires_at: datetime | None, now: datetime) -> bool:
    return expires_at is None or now >= expires_at
