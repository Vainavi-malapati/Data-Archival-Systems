"""FastAPI application factory. Run with: uvicorn --factory app.main:create_app"""

from __future__ import annotations

import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import APP_NAME, __version__
from app.api.errors import error_response, install_error_handlers
from app.api.v1 import router as v1_router
from app.auth import LoginRateLimiter
from app.config import Settings, get_settings
from app.db.migrations import head_revision
from app.db.session import create_db_engine, create_session_factory
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.observability.logging import configure_logging

_log = logging.getLogger("archivaliq.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    engine = create_db_engine(
        settings.database_url.get_secret_value(),
        connect_timeout=settings.db_connect_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        _log.info(
            "api started",
            extra={
                "environment": settings.app_env.value,
                "operating_mode": settings.operating_mode.value,
                "cloud_mutations_enabled": settings.cloud_mutations_enabled,
            },
        )
        yield
        engine.dispose()

    docs_enabled = settings.is_dev_like
    app = FastAPI(
        title=APP_NAME,
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json" if docs_enabled else None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.head_revision = head_revision()
    configured = settings.session_secret.get_secret_value().encode()
    app.state.session_secret = configured if len(configured) >= 32 else secrets.token_bytes(32)
    app.state.login_limiter = LoginRateLimiter()
    app.state.register_limiter = LoginRateLimiter(limit=5, window=3600)
    app.state.demo_limiter = LoginRateLimiter(limit=30, window=3600)
    app.state.forgot_limiter = LoginRateLimiter(limit=5, window=3600)

    install_error_handlers(app)
    app.include_router(v1_router)

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def api_not_found(path: str):
        return error_response(404, "API endpoint not found")

    if settings.frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    else:
        _log.warning("frontend directory not found; static console disabled")

    # Middleware order: the last added runs first (outermost).
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-Request-ID", "X-CSRF-Token"],
            allow_credentials=True,
        )
    app.add_middleware(SecurityHeadersMiddleware, enforce_https=settings.enforce_https)
    app.add_middleware(RequestIdMiddleware)
    return app
