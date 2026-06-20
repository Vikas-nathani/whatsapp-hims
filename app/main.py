"""FastAPI entrypoint with lifespan hooks, middleware, and routers."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.internal import router as internal_router
from app.api.webhook import router as webhook_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logger import configure_logger, get_logger
from app.scheduler.jobs import start_scheduler, stop_scheduler
from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client

configure_logger()
log = get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize and tear down external dependencies."""

    try:
        await redis_client.connect()
        await mysql_client.connect()
        await start_scheduler()
        log.info("Application startup completed")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Startup failure: {}", exc)
        raise

    yield

    try:
        stop_scheduler()
        await redis_client.close()
        await mysql_client.close()
        log.info("Application shutdown completed")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Shutdown failure: {}", exc)


app = FastAPI(
    title="WhatsApp HIMS Middleware",
    version="1.0.0",
    description="Standalone WhatsApp middleware for patient engagement and appointment workflows.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log each request path, method, and response timing."""

    start_time = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Request processing failed for {} {}: {}", request.method, request.url.path, exc)
        return JSONResponse(status_code=500, content={"error": "Internal Server Error"})

    duration_ms = (time.perf_counter() - start_time) * 1000
    log.info(
        "{} {} -> {} ({:.2f} ms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


# Register routers from API packages.
app.include_router(webhook_router, prefix="/webhook")
app.include_router(internal_router, prefix="/internal")

# Register all global exception handlers in one place.
register_exception_handlers(app)


@app.get("/")
async def root() -> dict:
    """Root endpoint for quick service identity checks."""

    return {
        "service": "whatsapp-hims-middleware",
        "environment": settings.app_env,
        "hospital": settings.hospital_name,
    }
