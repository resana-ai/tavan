"""Async SQLAlchemy for the ``tavan_grader`` schema, with the same tenant Row-Level Security as the API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from tavan_common.graderdb import SCHEMA

type SessionMaker = async_sessionmaker[AsyncSession]


def create_sessionmaker(url: str) -> tuple[AsyncEngine, SessionMaker]:
    engine = create_async_engine(
        url,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        connect_args={"server_settings": {"search_path": f"{SCHEMA},public"}},
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def system_session(sessionmaker: SessionMaker) -> AsyncIterator[AsyncSession]:
    """The grader scores every organisation's attempts; its writes are system work by nature."""
    async with sessionmaker() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        yield session
