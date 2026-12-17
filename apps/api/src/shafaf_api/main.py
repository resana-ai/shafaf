import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from shafaf_api import __version__
from shafaf_api.api.v1 import router as v1
from shafaf_api.api.v1.internal import router as internal
from shafaf_api.core_registration import register_prompts, register_until_done
from shafaf_api.db import create_sessionmaker
from shafaf_api.errors import install_problem_handlers, problem_only_openapi
from shafaf_api.health import router as health
from shafaf_api.idempotency import MemoryStore, RedisStore
from shafaf_api.mcp import ToolDeps, build_mcp
from shafaf_api.observability import setup_telemetry
from shafaf_api.platform import Platform
from shafaf_api.ratelimit import Limiter, PgLimiter, RedisLimiter, WithoutRateLimits
from shafaf_api.services.contributors import Contributors
from shafaf_api.services.guard import MemoryKV, RedisKV, ViewGuard
from shafaf_api.services.search import build_search
from shafaf_api.settings import Settings, get_settings
from shafaf_api.textguard import TextGuard
from shafaf_common.platform import CoreClient, ServiceTokenProvider


def build_platform(settings: Settings) -> Platform:
    if settings.platform_mode == "fake":
        from shafaf_api.platform.fake import FakePlatform

        fake = FakePlatform()
        for org, users in settings.dev_org_members.items():
            fake.members[org] = set(users)
        return fake
    if settings.platform_token_url is None:
        raise RuntimeError("SHAFAF_PLATFORM_TOKEN_URL is required when SHAFAF_PLATFORM_MODE=http")
    tokens = ServiceTokenProvider(
        str(settings.platform_token_url),
        settings.platform_client_id,
        settings.platform_client_secret.get_secret_value(),
    )
    return CoreClient(
        str(settings.platform_api_url),
        tokens,
        timeout=settings.platform_timeout_seconds,
        ai_parallel=settings.ai_max_parallel,
    )


def create_app(platform: Platform | None = None) -> FastAPI:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        settings.db_schema,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = platform or build_platform(settings)
    tool_deps = ToolDeps(sessionmaker=sessionmaker, platform=platform, settings=settings)
    mcp_server, mcp_app = build_mcp(settings, tool_deps)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        redis = Redis.from_url(str(settings.redis_url)) if settings.redis_url else None
        app.state.idempotency = RedisStore(redis) if redis else MemoryStore()
        limiter: Limiter = RedisLimiter(redis) if redis else PgLimiter(sessionmaker)
        app.state.limiter = limiter if settings.rate_limits else WithoutRateLimits(limiter)
        app.state.guard = ViewGuard(
            RedisKV(redis) if redis else MemoryKV(),
            settings.secret_bytes,
            settings.daily_cell_views,
        )
        registration = (
            asyncio.create_task(register_until_done(settings))
            if settings.platform_mode == "http" and settings.core_register
            else None
        )
        prompt_task = (
            asyncio.create_task(register_prompts(platform))
            if settings.platform_mode == "http" and settings.ai_enabled
            else None
        )
        async with mcp_server.session_manager.run():
            try:
                yield
            finally:
                tasks = [task for task in (registration, prompt_task) if task is not None]
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                app.state.shutting_down = True
                if redis is not None:
                    await redis.aclose()
                await platform.aclose()
                await engine.dispose()

    app = FastAPI(
        title="shafaf API",
        version=__version__,
        description=(
            "shafaf — salaries, company reviews and interview experiences, part of Resana AI. "
            "Conventions: README §7 of the Resana docs."
        ),
        lifespan=lifespan,
        root_path=settings.root_path,
        generate_unique_id_function=lambda route: route.name,  # operationId = function name
    )
    app.state.sessionmaker = sessionmaker
    tool_deps.app = app
    app.state.platform = platform
    app.state.settings = settings
    app.state.contributors = Contributors(settings)
    app.state.search = build_search(
        settings.search_backend, str(settings.opensearch_url) if settings.opensearch_url else None
    )
    # the guard exists before the lifespan runs too, so a test client without lifespan works
    app.state.guard = ViewGuard(MemoryKV(), settings.secret_bytes, settings.daily_cell_views)
    app.state.idempotency = MemoryStore()
    install_problem_handlers(app)
    problem_only_openapi(app)
    app.add_middleware(TextGuard)  # inside CORS, so its 422 carries the CORS headers too
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "ETag",
            "Location",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
            "Retry-After",
        ],
    )
    app.include_router(health)
    app.include_router(v1, prefix="/v1")
    app.include_router(internal)
    app.mount("/mcp", mcp_app)  # MCP server (Streamable HTTP) for the Core MCP gateway
    setup_telemetry(
        app,
        service_name="shafaf-api",
        endpoint=settings.otel_endpoint,
        log_level=settings.log_level,
    )
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn shafaf_api.main:app` builds the app lazily, so importing this module needs no env.
    if name == "app":
        return create_app()
    raise AttributeError(name)
