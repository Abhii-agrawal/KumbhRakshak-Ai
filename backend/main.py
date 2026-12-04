"""KumbhRakshak AI: FastAPI application entry point (``uvicorn backend.main:app``)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.responses import Response

from .api import routers
from .config import get_settings
from .db import SessionLocal
from .logging_config import configure_logging, request_id_var
from .migrate import upgrade
from .models import utcnow
from .services.seed import seed_all
from .services.simulator import run_simulator

VERSION = "3.0.0"

settings = get_settings()
configure_logging(settings.log_level, settings.log_json)
logger = logging.getLogger("kumbhrakshak")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        await asyncio.to_thread(upgrade)
    with SessionLocal() as db:
        seed_all(db, settings)

    stop = asyncio.Event()
    sim_task = asyncio.create_task(run_simulator(stop)) if settings.simulation_enabled else None
    logger.info("KumbhRakshak AI %s started (%s)", VERSION, settings.environment)
    try:
        yield
    finally:
        stop.set()
        if sim_task:
            await sim_task


app = FastAPI(
    title="KumbhRakshak AI Command Center API",
    version=VERSION,
    description="Crowd safety, public-health telemetry and green-corridor dispatch for the Prayagraj Kumbh Mela.",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )
app.add_middleware(GZipMiddleware, minimum_size=1024)

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https://server.arcgisonline.com https://*.basemaps.cartocdn.com "
        "https://tile.openstreetmap.org https://unpkg.com",
        "font-src 'self' data:",
        "connect-src 'self'",
        "media-src 'self' blob:",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
)


_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9\-_.]{1,64}")


@app.middleware("http")
async def request_context(request: Request, call_next) -> Response:
    incoming = request.headers.get("X-Request-ID", "")
    request_id = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex[:12]
    token = request_id_var.set(request_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        response = JSONResponse({"detail": "Internal server error", "request_id": request_id}, status_code=500)
    duration_ms = round((time.perf_counter() - start) * 1000, 1)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if not request.url.path.startswith(("/docs", "/openapi.json")):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"

    if request.url.path not in ("/health", "/ready"):
        logger.info(
            "%s %s -> %s (%sms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
            },
        )
    request_id_var.reset(token)
    return response


for router in routers:
    app.include_router(router)


@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness: the process is up."""
    return {"status": "HEALTHY", "system": "KumbhRakshak AI", "version": VERSION, "timestamp": utcnow().isoformat()}


@app.get("/ready", tags=["ops"])
def ready() -> JSONResponse:
    """Readiness: the database answers."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        return JSONResponse({"status": "UNAVAILABLE"}, status_code=503)
    return JSONResponse({"status": "READY"})


@app.api_route("/api/{_path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False)
def api_not_found(_path: str) -> JSONResponse:
    return JSONResponse({"detail": "Not found"}, status_code=404)


class SPAStaticFiles(StaticFiles):
    """Serves the built dashboard; hashed assets are cached for a year, index.html never."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        if path.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


if settings.frontend_dist.is_dir():
    app.mount("/", SPAStaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
else:
    logger.warning("Frontend build not found at %s; serving API only", settings.frontend_dist)

    @app.get("/", include_in_schema=False)
    def root() -> dict:
        return {"message": "KumbhRakshak AI API. Build the frontend (npm run build) to serve the dashboard."}
