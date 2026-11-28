"""FastAPI app factory: settings, providers, middleware, error handlers, routes."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import API_PREFIX, Settings, get_settings
from app.errors import install_error_handlers
from app.middleware import REQUEST_ID_HEADER, BodyLimitMiddleware, RequestContextMiddleware
from app.observability import configure_logging
from app.ratelimit import limiter
from app.routers import catalog, conversation, speech
from app.services.container import Services, build_services

ServicesFactory = Callable[[Settings], AbstractAsyncContextManager[Services]]


def create_app(
    settings: Settings | None = None, services_factory: ServicesFactory = build_services
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with services_factory(settings) as services:
            app.state.services = services
            yield

    app = FastAPI(
        title="Ishara API",
        version=__version__,
        lifespan=lifespan,
        # contracts/openapi.json is the published contract; FastAPI's copy is for local use.
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.limiter = limiter
    install_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=[REQUEST_ID_HEADER.decode()],
        allow_credentials=False,
    )
    app.add_middleware(BodyLimitMiddleware)
    # Added last so it wraps everything: every response, even a 413 or a 500, gets an id.
    app.add_middleware(RequestContextMiddleware)

    for router in (catalog.router, conversation.router, speech.router):
        app.include_router(router, prefix=API_PREFIX)
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn app.main:app` resolves the app on first access, so importing this module (tests,
    # tooling) never reads the environment.
    if name == "app":
        return create_app()
    raise AttributeError(name)
