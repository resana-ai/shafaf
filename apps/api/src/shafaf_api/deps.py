"""Request-scoped dependencies: the database sessions and the Platform client.

Four kinds of session, each with the least it needs:

- ``PublicDB``: tenant ``public`` (directory, content, contributions of the caller).
- ``StatsDB``: tenant ``public`` and scope ``stats``; PostgreSQL itself refuses every
  individual-data table, so a bug in the statistics code cannot read a contribution.
- ``OrgDB``: the caller's organisation (employer data); public rows are reached through
  :func:`shafaf_api.db.scoped`/``set_tenant`` switches inside the transaction.
- link sessions (``link_session``) exist only for the DSR, author notifications and the ops path.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api.db import PUBLIC, SessionMaker, set_scope, set_tenant
from shafaf_api.errors import Problem
from shafaf_api.platform import Platform, get_platform
from shafaf_api.security import Principal, current_principal

PlatformDep = Annotated[Platform, Depends(get_platform)]


def get_sessionmaker(request: Request) -> SessionMaker:
    sessionmaker: SessionMaker = request.app.state.sessionmaker
    return sessionmaker


async def public_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, PUBLIC)
        yield session


async def stats_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, PUBLIC)
        await set_scope(session, "stats")
        yield session


async def org_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, principal.org_id)
        yield session


# scope="function": the transaction commits when the handler returns, before the response is sent,
# so a 2xx means the write is stored and the client's next request sees it.
PublicDB = Annotated[AsyncSession, Depends(public_db, scope="function")]
StatsDB = Annotated[AsyncSession, Depends(stats_db, scope="function")]
OrgDB = Annotated[AsyncSession, Depends(org_db, scope="function")]


from shafaf_api.services.contributors import Contributors  # noqa: E402
from shafaf_api.services.guard import ViewGuard  # noqa: E402
from shafaf_api.services.search import SearchAdapter  # noqa: E402
from shafaf_api.settings import Settings, get_settings  # noqa: E402


def contributors(request: Request) -> Contributors:
    value: Contributors = request.app.state.contributors
    return value


def search_adapter(request: Request) -> SearchAdapter:
    value: SearchAdapter = request.app.state.search
    return value


def view_guard(request: Request) -> ViewGuard:
    value: ViewGuard = request.app.state.guard
    return value


def settings_dep() -> Settings:
    return get_settings()


ContributorsDep = Annotated[Contributors, Depends(contributors)]
SearchDep = Annotated[SearchAdapter, Depends(search_adapter)]
GuardDep = Annotated[ViewGuard, Depends(view_guard)]
SettingsDep = Annotated[Settings, Depends(settings_dep)]


async def ops_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Moderators work across tenants (a pending employer reply is an organisation's row): a
    bypass session, reachable only through the ``require_ops`` dependency of the staff endpoints."""
    from shafaf_api.db import system_session

    async with system_session(get_sessionmaker(request)) as session:
        yield session


OpsDB = Annotated[AsyncSession, Depends(ops_db, scope="function")]
