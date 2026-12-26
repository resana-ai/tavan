"""Shared fixtures: a real PostgreSQL 18 (Testcontainers), both schemas migrated, a non-superuser app
role (so Row-Level Security is actually enforced), the fake Platform, a scripted sandbox and
authenticated HTTP clients."""

import asyncio
import base64
import os
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
)
os.environ.setdefault("TAVAN_DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:1/x")
os.environ.setdefault("TAVAN_OIDC_ISSUER", "https://id.test/resana")
os.environ.setdefault("TAVAN_OIDC_JWKS_URL", "https://id.test/resana/jwks")
os.environ.setdefault("TAVAN_SECRET_KEY", "test-secret-key-test-secret-key-0000")
os.environ.setdefault("TAVAN_ANSWER_KEY_SECRET", "test-answer-key-secret-test-answer-0000")
os.environ.setdefault("TAVAN_BADGE_SIGNING_KEY", base64.b64encode(_KEY).decode())
os.environ.setdefault("TAVAN_BADGE_ISSUER_DID", "did:web:tavan.test")
os.environ.setdefault("TAVAN_PUBLIC_URL", "https://tavan.test")
os.environ.setdefault("TAVAN_PLAYER_URL", "https://play.tavan.test")
os.environ.setdefault("TAVAN_INTERNAL_TOKEN", "internal-token-for-tests")
os.environ.setdefault("TAVAN_PLATFORM_MODE", "fake")
os.environ.setdefault("TAVAN_SANDBOX_MODE", "inline")  # ScriptedSandbox; test_code_off: "off"
os.environ.setdefault("TAVAN_ENV", "test")
os.environ.setdefault("TAVAN_SOHBAT_ENABLED", "true")

from tavan_api.platform.fake import FakePlatform
from tavan_api.platform.personas import ENTITLEMENTS, NAMES, ORGS, PERSONAS
from tavan_api.security import Principal, current_principal
from tavan_api.services.sandbox import ScriptedSandbox
from tavan_api.settings import get_settings

POSTGRES_IMAGE = os.environ.get("TEST_POSTGRES_IMAGE", "postgres:18-alpine")
APP_ROLE, APP_PASSWORD = "tavan_app", "tavan_app"
ALL_SCOPES = frozenset(
    {
        "tavan.attempts:write",
        "tavan.badges:read",
        "tavan.badges:write",
        "tavan.assessments:read",
        "tavan.assessments:write",
        "tavan.invitations:write",
        "tavan.results:read",
        "tavan.items:write",
        "tavan.reviews:write",
        "tavan.org:admin",
        "tavan.sandbox:write",
    }
)
OPS_SCOPES = ALL_SCOPES | {"tavan.ops"}
# 2026-11-01 10:00 Tehran, a Sunday: far from quiet hours
FROZEN_AT = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def _create_app_role(owner_url: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(owner_url)
    async with engine.begin() as conn:
        await conn.execute(
            text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS")
        )
        for schema in ("tavan_api", "tavan_grader"):
            await conn.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {APP_ROLE}"))
            await conn.execute(
                text(
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO {APP_ROLE}"
                )
            )
            await conn.execute(
                text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {APP_ROLE}")
            )
    await engine.dispose()


@contextmanager
def _test_postgres() -> Iterator[str]:
    """Use an isolated loopback test cluster in OpenSandbox, or Testcontainers by default."""
    if url := os.getenv("TEST_DISPOSABLE_POSTGRES"):
        from sqlalchemy.engine import make_url

        db = make_url(url)
        if (
            db.drivername != "postgresql+asyncpg"
            or db.host != "127.0.0.1"
            or db.query
            or not (db.database or "").startswith("test_tavan_")
        ):
            raise ValueError(
                "Expected a disposable loopback test_tavan_ database without connection overrides"
            )
        yield url
        return

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def database_urls() -> Iterator[tuple[str, str]]:
    """(owner url, app-role url). Owner runs migrations; the app role is subject to RLS."""
    from alembic import command

    from tavan_api.migrate import config
    from tavan_grader.migrate import config as grader_config

    with _test_postgres() as owner_url:
        command.upgrade(config(owner_url), "head")
        command.upgrade(grader_config(owner_url), "head")
        asyncio.run(_create_app_role(owner_url))
        user_part, host_part = owner_url.split("@", 1)
        scheme = user_part.split("://", 1)[0]
        yield owner_url, f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{host_part}"


@pytest.fixture(autouse=True)
def frozen_clock() -> Iterator[datetime]:
    from tavan_api import clock

    clock.freeze(FROZEN_AT)
    yield FROZEN_AT
    clock.reset()


@pytest.fixture
def platform() -> FakePlatform:
    return FakePlatform(PERSONAS, NAMES, ORGS, ENTITLEMENTS)


@pytest.fixture
def sandbox() -> ScriptedSandbox:
    return ScriptedSandbox()


@pytest.fixture
async def app(
    database_urls: tuple[str, str],
    platform: FakePlatform,
    sandbox: ScriptedSandbox,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("TAVAN_DATABASE_URL", database_urls[1])
    get_settings.cache_clear()
    from tavan_api.badges.keys import issuer_key
    from tavan_api.main import create_app

    issuer_key.cache_clear()
    application = create_app(platform=platform, sandbox=sandbox)
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


type AsUser = Callable[..., Principal]


@pytest.fixture
def as_user(app: FastAPI) -> AsUser:
    """Switch the authenticated caller: ``as_user("usr_recruiter", scopes={...})``."""

    def switch(
        sub: str = "usr_admin",
        org: str | None = "org_acme",
        scopes: frozenset[str] = ALL_SCOPES,
        agent: str | None = None,
        kind: str = "user",
    ) -> Principal:
        principal = Principal(
            sub=sub,
            scopes=frozenset(scopes),
            org_id=org,
            token="test-token",
            agent=agent,
            kind="agent" if agent else kind,
        )
        app.dependency_overrides[current_principal] = lambda: principal
        return principal

    return switch


@pytest.fixture
async def client(app: FastAPI, as_user: AsUser) -> AsyncIterator[AsyncClient]:
    as_user()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Resana-Org": "org_acme", "Accept-Language": "fa"},
    ) as http:
        yield http


@pytest.fixture
async def anon(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """No sign-in at all: public pages, invitation links and attempt tokens."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Accept-Language": "fa"}
    ) as http:
        yield http
