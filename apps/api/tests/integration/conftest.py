"""Helpers: an empty database per test, a seeded library, and the chain candidates go through."""

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import OPS_SCOPES


async def _truncate(owner_url: str) -> None:
    connection = await asyncpg.connect(owner_url.replace("+asyncpg", ""))
    try:
        tables = await connection.fetch(
            "SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('tavan_api', 'tavan_grader') AND tablename NOT LIKE 'alembic_version'"
        )
        names = ", ".join(f'"{r["schemaname"]}"."{r["tablename"]}"' for r in tables)
        await connection.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    finally:
        await connection.close()


@pytest.fixture(autouse=True)
def clean_database(database_urls: tuple[str, str]) -> None:
    asyncio.run(_truncate(database_urls[0]))


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


@pytest.fixture
async def library(app: Any) -> dict[str, int]:
    from tavan_api.seed.run import seed

    return await seed(app.state.sessionmaker)


def bearer(token: str, device: str = "dev-a") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Tavan-Device": device}


@pytest.fixture
def ops(as_user: Callable[..., Any]) -> Callable[[], None]:
    def switch() -> None:
        as_user("usr_ops", org=None, scopes=OPS_SCOPES)

    return switch


@pytest.fixture
async def grading(app: Any, database_urls: tuple[str, str]) -> Any:
    """The grader against this API: its pipeline reads bundles and judges through ASGI."""
    from tavan_grader.ai import NoAi
    from tavan_grader.api_client import HttpApi
    from tavan_grader.db import create_sessionmaker
    from tavan_grader.evidence import MemoryEvidence
    from tavan_grader.settings import Settings
    from tavan_grader.worker import Grader

    settings = Settings(
        database_url=database_urls[1],
        internal_token="internal-token-for-tests",
        api_url="http://test",
        public_url="https://tavan.test",
    )  # type: ignore[arg-type]
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    api = HttpApi(settings, transport=ASGITransport(app=app))
    grader = Grader(sessionmaker, api, NoAi(), MemoryEvidence(), settings)
    yield grader
    await api.aclose()
    await engine.dispose()


_ = AsyncClient
