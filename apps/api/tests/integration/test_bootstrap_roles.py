"""The migration job must provision public job titles without demonstration data."""

import pytest
from sqlalchemy import delete, func, select

from shafaf_api.db import create_sessionmaker
from shafaf_api.migrate import initialize_role_directory
from shafaf_api.models.public import Company, RoleRef
from shafaf_api.services.reference import resolve_role
from shafaf_common.taxonomy import ROLES

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_role_bootstrap_preserves_custom_taxonomies(database_urls: tuple[str, str]) -> None:
    url = database_urls[0]
    assert await initialize_role_directory(url) == len(ROLES)
    assert await initialize_role_directory(url) == 0
    engine, sessions = create_sessionmaker(url)
    try:
        async with sessions.begin() as db:
            assert not await db.scalar(select(func.count()).select_from(Company))
            role = await resolve_role(db, "backend-developer")
            assert role is not None
            assert await resolve_role(db, role.title_fa) is role
            # A deployment can replace the shipped list with a narrower curated directory.
            await db.execute(delete(RoleRef).where(RoleRef.id != role.id))
            role.title_en = "Curated role"
        assert await initialize_role_directory(url) == 0
        async with sessions.begin() as db:
            roles = (await db.scalars(select(RoleRef))).all()
            assert [(r.id, r.title_en) for r in roles] == [(role.id, "Curated role")]
    finally:
        await engine.dispose()
