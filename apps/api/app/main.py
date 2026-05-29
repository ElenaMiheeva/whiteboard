"""Точка входа FastAPI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from sentry_sdk.integrations.fastapi import FastApiIntegration

from app.auth.router import router as auth_router
from app.boards.router import router as boards_router
from app.config import get_settings
from app.members.router import router as members_router
from app.realtime.router import router as realtime_router
from app.shared.errors import AppError, ValidationFailed
from app.shared.logging import configure_logging, get_logger
from app.shared.middleware import RequestIdMiddleware, SecurityHeadersMiddleware
from app.shared.redis import close_redis

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    if settings.sentry_dsn:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.app_env,
            integrations=[FastApiIntegration()],
            traces_sample_rate=0.1,
        )
    logger.info("api.startup", env=settings.app_env, debug=settings.app_debug)
    yield
    await close_redis()
    logger.info("api.shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Whiteboard API",
        version="0.1.0",
        default_response_class=ORJSONResponse,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )

    # --- middleware ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id", "Idempotency-Key"],
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    # --- error handlers ---
    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError) -> ORJSONResponse:
        logger.warning(
            "api.app_error",
            code=exc.code,
            path=request.url.path,
            method=request.method,
        )
        return ORJSONResponse(
            status_code=exc.http_status,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_: Request, exc: RequestValidationError) -> ORJSONResponse:
        wrapped = ValidationFailed(details={"errors": exc.errors()})
        return ORJSONResponse(
            status_code=wrapped.http_status,
            content={
                "error": {
                    "code": wrapped.code,
                    "message": wrapped.message,
                    "details": wrapped.details,
                }
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> ORJSONResponse:
        logger.error(
            "api.unhandled",
            exc_type=type(exc).__name__,
            path=request.url.path,
            exc_info=exc,
        )
        return ORJSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Internal server error",
                    "details": {},
                }
            },
        )

    # --- routes ---
    app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(boards_router, prefix="/api/v1/boards", tags=["boards"])
    app.include_router(members_router, prefix="/api/v1/boards", tags=["members"])
    app.include_router(realtime_router)  # /ws/...

    @app.get("/healthz", tags=["meta"])
    async def healthz() -> dict[str, Any]:
        return {"status": "ok", "env": settings.app_env}

    return app


app = create_app()
