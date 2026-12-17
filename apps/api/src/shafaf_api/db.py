"""Async SQLAlchemy 2.1 + PostgreSQL Row-Level Security (handbook §6.6) and the data boundaries.

Two kinds of policy protect the data, both enforced by PostgreSQL and forced on the table owner:

- **tenant isolation** on ``tenant_id``: ``public`` for public content and contributions, the
  managing organisation's id for employer data. Request sessions run ``set_config('app.tenant_id')``.
- **scopes** (``app.scope``): a session that serves statistics (``stats``) is refused every
  individual-data table by a RESTRICTIVE policy, and ``contributor_links`` can only be read in a
  ``link`` session. So "the public path never reads individual data" holds in the database too, not
  just in code review. Cross-tenant system work opts in with :func:`system_session`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, String, func, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

type SessionMaker = async_sessionmaker[AsyncSession]

PUBLIC = "public"  # tenant of public content and contributions


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


def utcnow() -> datetime:
    """Model defaults follow :mod:`shafaf_api.clock`, so frozen test time is consistent."""
    from shafaf_api import clock

    return clock.now()


class TenantMixin:
    """Row belongs to one tenant (``public`` or an organisation); RLS enforces it in PostgreSQL."""

    tenant_id: Mapped[str] = mapped_column(String(40), index=True, default=PUBLIC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), default=utcnow, onupdate=utcnow
    )


class VersionMixin:
    """Optimistic concurrency: the ETag is the version; PATCH/PUT need ``If-Match`` (README §7)."""

    version: Mapped[int] = mapped_column(default=1, server_default="1")


def create_sessionmaker(
    url: str, schema: str = "shafaf_api", *, pool_size: int = 5, max_overflow: int = 5
) -> tuple[AsyncEngine, SessionMaker]:
    engine = create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"server_settings": {"search_path": f"{schema},public"}},
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def set_tenant(session: AsyncSession, tenant_id: str) -> None:
    await session.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})


async def set_scope(session: AsyncSession, scope: str) -> None:
    await session.execute(text("SELECT set_config('app.scope', :s, true)"), {"s": scope})


@asynccontextmanager
async def tenant_session(
    sessionmaker: SessionMaker, tenant_id: str = PUBLIC, *, scope: str = ""
) -> AsyncIterator[AsyncSession]:
    """One transaction scoped to a tenant: committed on success, rolled back on error."""
    async with sessionmaker() as session, session.begin():
        await set_tenant(session, tenant_id)
        if scope:
            await set_scope(session, scope)
        yield session


@asynccontextmanager
async def system_session(sessionmaker: SessionMaker) -> AsyncIterator[AsyncSession]:
    """Cross-tenant transaction for system work; every use must be justified in code review."""
    async with sessionmaker() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        yield session


@asynccontextmanager
async def scoped(session: AsyncSession, scope: str) -> AsyncIterator[AsyncSession]:
    """Run a block of queries under a data-boundary scope inside the open transaction."""
    previous = (
        await session.execute(text("SELECT coalesce(current_setting('app.scope', true), '')"))
    ).scalar_one()
    await set_scope(session, scope)
    try:
        yield session
    finally:
        await set_scope(session, previous)


@asynccontextmanager
async def tenant_as(session: AsyncSession, tenant_id: str) -> AsyncIterator[AsyncSession]:
    """Switch the transaction to another tenant for a block (an employer reading public content),
    then back: RLS keeps applying in both."""
    previous = (
        await session.execute(text("SELECT coalesce(current_setting('app.tenant_id', true), '')"))
    ).scalar_one()
    await set_tenant(session, tenant_id)
    try:
        yield session
    finally:
        await set_tenant(session, previous)
