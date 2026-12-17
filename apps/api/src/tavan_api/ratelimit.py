"""Fixed-window rate limits (spec §6 "rate limits"): Valkey when configured, else PostgreSQL.

Counters live outside the request transaction, so a request that fails after counting (e.g. a
429 itself, or an invalid OTP) still counts. Responses carry ``RateLimit-*`` headers; exceeding a
limit is ``429 rate-limited`` (or ``otp-rate-limited``) with ``Retry-After``.
"""

import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Protocol

from fastapi import Request, Response
from redis.asyncio import Redis
from sqlalchemy import text

from tavan_api.db import SessionMaker
from tavan_api.domain.tokens import keyed_hash
from tavan_api.errors import Problem
from tavan_api.settings import get_settings

# category → (limit, window seconds)
LIMITS: dict[str, tuple[int, int]] = {
    "catalog": (120, 60),  # catalog and badge pages, per IP
    "verify": (60, 60),  # POST /v1/badges/verify, per IP or API key
    "save": (300, 60),  # answers, per attempt
    "signals": (60, 60),  # integrity signals, per attempt
    "heartbeat": (6, 60),  # one every 10 s, per attempt
    "run": (6, 60),  # sample runs, per attempt (and 60 in total, counted on the attempt)
    "otp_phone": (3, 600),  # public-link OTP, per phone
    "otp_ip": (20, 3600),
    "org_api": (600, 60),  # the organisation's API, per organisation
    "bulk_invite": (10, 60),  # bulk invitations, per organisation
    "ai_draft": (20, 3600),  # AI question drafts, per organisation
    "exports": (5, 3600),  # result exports, per organisation
    "user": (600, 60),
    "sohbat_run": (12, 60),  # code runs on behalf of a Sohbat interview room
    "mcp": (60, 60),
}


class Limiter(Protocol):
    async def hit(self, key: str, window: int) -> int: ...


class PgLimiter:
    def __init__(self, sessionmaker: SessionMaker) -> None:
        self._sessionmaker = sessionmaker

    async def hit(self, key: str, window: int) -> int:
        start = datetime.fromtimestamp(int(time.time()) // window * window, UTC)
        async with self._sessionmaker() as session, session.begin():
            count = await session.scalar(
                text(
                    "INSERT INTO rate_counters (key, window_start, count, data) "
                    "VALUES (:k, :w, 1, '{}') ON CONFLICT (key, window_start) "
                    "DO UPDATE SET count = rate_counters.count + 1 RETURNING count"
                ),
                {"k": key[:160], "w": start},
            )
        return int(count or 0)


class RedisLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, window: int) -> int:
        bucket = f"rl:{key}:{int(time.time()) // window}"
        count = int(await self._redis.incr(bucket))
        if count == 1:
            await self._redis.expire(bucket, window + 5)
        return count


class WithoutRateLimits:
    """A limiter on which no rate limit in LIMITS trips (``TAVAN_RATE_LIMITS=false``); the daily
    quotas :func:`check` is given (``quota=``) still count on the real one."""

    def __init__(self, inner: Limiter) -> None:
        self._inner = inner

    async def hit(self, key: str, window: int) -> int:
        return 0 if key.split(":", 1)[0] in LIMITS else await self._inner.hit(key, window)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def ip_hash(request: Request) -> str:
    return keyed_hash(get_settings().secret_bytes, f"ip:{client_ip(request)}")[:32]


async def check(
    request: Request,
    response: Response | None,
    category: str,
    subject: str,
    *,
    slug: str = "rate-limited",
    silent: bool = False,
    quota: tuple[int, int] | None = None,
) -> bool:
    """Count one hit; False (silent) or 429 when over the limit (``quota`` overrides LIMITS)."""
    limit, window = quota or LIMITS[category]
    limiter: Limiter = request.app.state.limiter
    count = await limiter.hit(f"{category}:{subject}", window)
    reset = window - int(time.time()) % window
    if response is not None:
        response.headers["RateLimit-Limit"] = str(limit)
        response.headers["RateLimit-Remaining"] = str(max(0, limit - count))
        response.headers["RateLimit-Reset"] = str(reset)
    if count <= limit:
        return True
    if silent:
        return False
    title = "Too many code requests" if slug == "otp-rate-limited" else "Too many requests"
    raise Problem(429, slug, title, retry_after=reset, category=category)


def limit(category: str) -> Callable[[Request, Response], Awaitable[None]]:
    """Dependency for a whole route, keyed by client IP (public routes)."""

    async def dependency(request: Request, response: Response) -> None:
        await check(request, response, category, ip_hash(request))

    return dependency
