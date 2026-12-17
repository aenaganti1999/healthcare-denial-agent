"""Async database access: pooled engine per DB role, sessions, tenant-scoped transactions, health.

Tenant isolation is layered:
1. Repositories always filter by tenant_id explicitly.
2. `tenant_transaction` sets `app.tenant_id` (transaction-local) so PostgreSQL row-level
   security policies hide every other tenant's rows from non-owner roles such as da_app.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from denial_agent.config import PROJECT_ROOT, DatabaseSettings, DbRole

MIGRATIONS_DIR = PROJECT_ROOT / "migrations"


@dataclass(frozen=True)
class DatabaseHealth:
    reachable: bool
    pgvector_version: str | None = None
    schema_revision: str | None = None
    expected_revision: str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return (
            self.reachable
            and self.pgvector_version is not None
            and self.schema_revision is not None
            and (self.expected_revision is None or self.schema_revision == self.expected_revision)
        )


def expected_schema_revision(migrations_dir: Path = MIGRATIONS_DIR) -> str | None:
    """Alembic head revision from the migration scripts (None if scripts are unavailable)."""
    if not (migrations_dir / "env.py").is_file():
        return None
    # Deferred: alembic is only needed for readiness checks, not on every import.
    from alembic.config import Config  # noqa: PLC0415
    from alembic.script import ScriptDirectory  # noqa: PLC0415

    config = Config()
    config.set_main_option("script_location", str(migrations_dir))
    return ScriptDirectory.from_config(config).get_current_head()


class Database:
    def __init__(
        self,
        settings: DatabaseSettings,
        *,
        role: DbRole = "app",
        database: str | None = None,
        application_name: str = "denial-agent",
    ) -> None:
        self.settings = settings
        self.role = role
        self.engine: AsyncEngine = create_async_engine(
            settings.url(role, database=database),
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            pool_timeout=settings.pool_timeout_s,
            pool_recycle=settings.pool_recycle_s,
            pool_pre_ping=True,
            connect_args={
                "connect_timeout": settings.connect_timeout_s,
                "application_name": application_name,
                "options": f"-c statement_timeout={settings.statement_timeout_ms}",
            },
        )
        self._sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """A session without tenant context (reference data, auth lookups)."""
        async with self._sessionmaker() as session:
            yield session

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """A session inside one transaction: committed on success, rolled back on error."""
        async with self._sessionmaker() as session, session.begin():
            yield session

    @asynccontextmanager
    async def tenant_transaction(self, tenant_id: uuid.UUID) -> AsyncIterator[AsyncSession]:
        """A transaction whose row-level security context is pinned to one tenant."""
        async with self._sessionmaker() as session, session.begin():
            await session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant_id)},
            )
            yield session

    async def health(self, expected_revision: str | None = None) -> DatabaseHealth:
        errors: list[str] = []
        timeout = self.settings.connect_timeout_s + 2
        try:
            async with asyncio.timeout(timeout), self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                vector = (
                    await conn.execute(
                        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                    )
                ).scalar_one_or_none()
                if vector is None:
                    errors.append("pgvector extension is not installed")
                revision = (
                    await conn.execute(text("SELECT version_num FROM public.alembic_version"))
                ).scalar_one_or_none()
        except Exception as exc:  # health must never raise
            return DatabaseHealth(reachable=False, errors=[f"{type(exc).__name__}"])
        if revision is None:
            errors.append("database schema is not migrated")
        elif expected_revision is not None and revision != expected_revision:
            errors.append("database schema revision does not match application")
        return DatabaseHealth(
            reachable=True,
            pgvector_version=vector,
            schema_revision=revision,
            expected_revision=expected_revision,
            errors=errors,
        )

    async def dispose(self) -> None:
        await self.engine.dispose()
