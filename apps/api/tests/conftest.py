"""Shared fixtures: a real PostgreSQL 18 (Testcontainers), the migrations, a non-superuser app role (so
Row-Level Security is actually enforced), the fake Core and authenticated HTTP clients."""

import asyncio
import os
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
os.environ.setdefault("SHAFAF_DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:1/x")
os.environ.setdefault("SHAFAF_OIDC_ISSUER", "https://id.test/resana")
os.environ.setdefault("SHAFAF_OIDC_JWKS_URL", "https://id.test/resana/jwks")
os.environ.setdefault("SHAFAF_SECRET_KEY", "test-secret-key-test-secret-key-0000")
os.environ.setdefault("SHAFAF_PLATFORM_MODE", "fake")
os.environ.setdefault("SHAFAF_ENV", "test")
os.environ.setdefault("SHAFAF_INTERNAL_TOKEN", "internal-test-token")
os.environ.setdefault("SHAFAF_OPS_USER_IDS", '["usr_mod1","usr_mod2","usr_mod3"]')
os.environ.setdefault("SHAFAF_BILLING_MODE", "dev")

from shafaf_api.platform.fake import FakePlatform
from shafaf_api.security import Principal, optional_principal
from shafaf_api.settings import get_settings

POSTGRES_IMAGE = os.environ.get("TEST_POSTGRES_IMAGE", "postgres:18-alpine")
APP_ROLE, APP_PASSWORD, SCHEMA = "shafaf_app", "shafaf_app", "shafaf_api"
INTERNAL = {"Authorization": "Bearer internal-test-token"}

ALL_SCOPES = frozenset(
    {
        "shafaf.salaries:read",
        "shafaf.contributions:read",
        "shafaf.contributions:write",
        "shafaf.companies:read",
        "shafaf.reviews:write",
        "shafaf.employer:read",
        "shafaf.employer:write",
        "shafaf.benchmarks:read",
        "shafaf.benchmarks:write",
    }
)
OPS_SCOPES = frozenset({"shafaf.moderation:write", "shafaf.reference:write"})
# 2026-12-07 10:00 Tehran = 1405-09-16
FROZEN_AT = datetime(2026, 12, 7, 6, 30, tzinfo=UTC)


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
        await conn.execute(text(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {APP_ROLE}"))
        await conn.execute(
            text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {SCHEMA} TO {APP_ROLE}"
            )
        )
        await conn.execute(
            text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {SCHEMA} TO {APP_ROLE}")
        )
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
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
            or not (db.database or "").startswith("test_shafaf_")
        ):
            raise ValueError(
                "Expected a disposable loopback test_shafaf_ database without connection overrides"
            )
        yield url
        return

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def database_urls() -> Iterator[tuple[str, str]]:
    """(owner url, app-role url). The owner runs migrations; the app role is subject to RLS."""

    from shafaf_api.migrate import config

    with _test_postgres() as owner_url:
        from alembic import command

        command.upgrade(config(owner_url), "head")
        asyncio.run(_create_app_role(owner_url))
        user_part, host_part = owner_url.split("@", 1)
        scheme = user_part.split("://", 1)[0]
        yield owner_url, f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{host_part}"


@pytest.fixture(autouse=True)
def frozen_clock() -> Iterator[datetime]:
    from shafaf_api import clock

    clock.freeze(FROZEN_AT)
    yield FROZEN_AT
    clock.reset()


@pytest.fixture
def platform() -> FakePlatform:
    fake = FakePlatform()
    fake.members = {"org_acme": {"usr_hr", "usr_hr2"}, "org_rival": {"usr_rival"}}
    fake.orgs = {"org_acme": {"id": "org_acme", "name": "شرکت آزمایشی آکمه", "verified": False}}
    return fake


@pytest.fixture
async def app(
    database_urls: tuple[str, str], platform: FakePlatform, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("SHAFAF_DATABASE_URL", database_urls[1])
    get_settings.cache_clear()
    from shafaf_api.main import create_app

    application = create_app(platform=platform)
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


type AsUser = Callable[..., Principal | None]


@pytest.fixture
def as_user(app: FastAPI) -> AsUser:
    """Switch the caller: ``as_user("usr_sara")``, ``as_user(None)`` for an anonymous visitor."""

    def switch(
        sub: str | None = "usr_sara",
        org: str | None = None,
        scopes: frozenset[str] = ALL_SCOPES,
        agent: str | None = None,
        kind: str = "user",
        client_id: str | None = None,
    ) -> Principal | None:
        if sub is None:
            app.dependency_overrides[optional_principal] = lambda: None
            return None
        principal = Principal(
            sub=sub,
            scopes=frozenset(scopes),
            org_id=org,
            token="test-token",
            agent=agent,
            kind="agent" if agent else kind,
            client_id=client_id,
        )
        app.dependency_overrides[optional_principal] = lambda: principal
        return principal

    return switch


@pytest.fixture
async def client(app: FastAPI, as_user: AsUser) -> AsyncIterator[AsyncClient]:
    as_user()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Accept-Language": "fa"}
    ) as http:
        yield http


@pytest.fixture
def sessionmaker(app: FastAPI):  # type: ignore[no-untyped-def]
    return app.state.sessionmaker
