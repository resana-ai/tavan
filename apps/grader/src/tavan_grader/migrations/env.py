"""Alembic environment for the ``tavan_grader`` schema (async)."""

import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from tavan_common.graderdb import SCHEMA, GraderBase

config = context.config
target_metadata = GraderBase.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or os.environ["TAVAN_GRADER_DATABASE_URL"]


def _run(connection: Connection) -> None:
    connection.exec_driver_sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_schemas=True,
        version_table_schema=SCHEMA,
        include_name=lambda name, kind, parents: (
            (kind != "schema" or name == SCHEMA)
            and (kind != "table" or (parents or {}).get("schema_name") in (None, SCHEMA))
        ),
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _url()
    engine = async_engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_migrations_online())
