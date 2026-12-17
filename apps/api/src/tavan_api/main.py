import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from tavan_api import __version__
from tavan_api.api.internal import router as internal
from tavan_api.api.v1 import router as v1
from tavan_api.api.wellknown import router as wellknown
from tavan_api.core_registration import register_until_done
from tavan_api.db import create_sessionmaker
from tavan_api.errors import install_problem_handlers, problem_only_openapi
from tavan_api.health import router as health
from tavan_api.idempotency import MemoryStore, RedisStore
from tavan_api.mcp import ToolDeps, build_mcp
from tavan_api.observability import setup_telemetry
from tavan_api.platform import Platform
from tavan_api.prompt_registry import register_prompts
from tavan_api.ratelimit import Limiter, PgLimiter, RedisLimiter, WithoutRateLimits
from tavan_api.services.sandbox import Sandbox, build_sandbox
from tavan_api.settings import Settings, get_settings
from tavan_api.textguard import TextGuard


def build_platform(settings: Settings) -> Platform:
    if settings.platform_mode == "fake":
        from tavan_api.platform.fake import FakePlatform
        from tavan_api.platform.personas import ENTITLEMENTS, NAMES, ORGS, PERSONAS

        return FakePlatform(PERSONAS, NAMES, ORGS, ENTITLEMENTS)
    from tavan_api.platform.http import HttpPlatform

    return HttpPlatform(settings)


def create_app(platform: Platform | None = None, sandbox: Sandbox | None = None) -> FastAPI:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = platform or build_platform(settings)
    holder: dict[str, Sandbox] = {}
    tool_deps = ToolDeps(
        sessionmaker=sessionmaker, platform=platform, sandbox=lambda: holder["sandbox"]
    )
    mcp_server, mcp_app = build_mcp(
        settings,
        tool_deps,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        redis = Redis.from_url(str(settings.redis_url)) if settings.redis_url else None
        queue_url = settings.sandbox_redis_url or settings.redis_url
        queue_redis = (
            Redis.from_url(str(queue_url))
            if queue_url and settings.sandbox_mode == "queue"
            else None
        )
        app.state.sandbox = holder["sandbox"] = sandbox or build_sandbox(
            settings.sandbox_mode, queue_redis, settings.sandbox_queue_max
        )
        app.state.redis = redis
        app.state.idempotency = RedisStore(redis) if redis else MemoryStore()
        limiter: Limiter = RedisLimiter(redis) if redis else PgLimiter(sessionmaker)
        app.state.limiter = limiter if settings.rate_limits else WithoutRateLimits(limiter)
        registration = (
            asyncio.create_task(register_until_done(settings))
            if settings.platform_mode == "http" and settings.core_register
            else None
        )
        # Core can load the product manifest itself. Prompts always belong to the API.
        prompt_task = (
            asyncio.create_task(register_prompts(platform))
            if settings.platform_mode == "http" and settings.platform_token_url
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
                await app.state.sandbox.aclose()
                if redis is not None:
                    await redis.aclose()
                await platform.aclose()
                await engine.dispose()

    app = FastAPI(
        title="Tavan API",
        version=__version__,
        description="Tavan — skill tests, secure coding tests and verifiable badges. Part of Resana AI.",
        lifespan=lifespan,
        openapi_tags=[
            {"name": "catalog", "description": "Public tests, role templates and languages"},
            {"name": "attempts", "description": "Taking a test: the paper, answers, timer, runs"},
            {
                "name": "badges",
                "description": "Open Badges 3.0 credentials, verification, revocation",
            },
            {"name": "assessments", "description": "Employer assessments, invitations, results"},
            {"name": "review", "description": "Essay grades, integrity decisions, appeals"},
            {"name": "ops", "description": "Tavan's own staff"},
        ],
        generate_unique_id_function=lambda route: route.name,  # operationId = function name
    )
    app.state.sessionmaker = sessionmaker
    tool_deps.app = app
    app.state.platform = platform
    app.state.settings = settings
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
    app.include_router(wellknown)  # /.well-known/did.json (outside /v1 and /api)
    app.include_router(v1, prefix="/v1")
    app.include_router(internal, prefix="/internal/v1")
    app.mount("/mcp", mcp_app)  # MCP server (Streamable HTTP) for the Core MCP gateway
    setup_telemetry(
        app, service_name="tavan-api", endpoint=settings.otel_endpoint, log_level=settings.log_level
    )
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn tavan_api.main:app` builds the app lazily, so importing this module needs no env.
    if name == "app":
        return create_app()
    raise AttributeError(name)
