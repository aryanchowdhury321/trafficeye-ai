"""FastAPI application factory, middleware, lifespan, and global exception handling."""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import correlation_id_ctx, setup_logging
from app.db.seed import seed_defaults
from app.db.session import AsyncSessionLocal
from app.events.ws_manager import create_event_bus, set_event_bus
from app.services.retention_service import run_retention_cleanup
from app.workers.manager import worker_manager

logger = logging.getLogger(__name__)


async def _daily_retention_loop(session_factory: object, settings: Settings) -> None:
    while True:
        try:
            await asyncio.sleep(86400)
            async with session_factory() as db:  # type: ignore[operator]
                await run_retention_cleanup(db, settings=settings)
        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("Scheduled retention cleanup failed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Run startup seeding, EventBus, worker watchdog, retention scheduler, and shutdown."""
    settings: Settings = getattr(app.state, "settings", None) or get_settings()
    bus = create_event_bus(settings)
    set_event_bus(bus)
    await bus.start()

    session_factory = getattr(app.state, "session_factory", AsyncSessionLocal)
    try:
        async with session_factory() as session:
            await seed_defaults(session, settings=settings)
    except Exception as exc:
        logger.warning(
            "Startup seed skipped (run migrations first if schema absent): %s", exc
        )

    await worker_manager.start_watchdog()
    retention_task = asyncio.create_task(
        _daily_retention_loop(session_factory, settings)
    )
    try:
        yield
    finally:
        retention_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await retention_task
        await worker_manager.stop_watchdog()
        worker_manager.stop_all()
        await bus.stop()


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings_override or get_settings()
    setup_logging(cfg.log_level)

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_correlation_id(request: Request, call_next: object) -> object:
        cid = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
        token = correlation_id_ctx.set(cid)
        try:
            response = await call_next(request)  # type: ignore[operator]
            response.headers["X-Correlation-ID"] = cid
            return response
        finally:
            correlation_id_ctx.reset(token)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    app.include_router(api_router, prefix=cfg.api_v1_prefix)
    return app


app = create_app()
