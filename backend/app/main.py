"""
ISP OTP Platform — FastAPI Application Entry Point.
"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.exceptions import ISPOTPBaseError, OTPRateLimitError, RateLimitExceededError
from app.core.redis import redis_manager

# ──────────────────────────────────────────────────────────────
# STRUCTURED LOGGING SETUP
# ──────────────────────────────────────────────────────────────

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.dict_tracebacks,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)

log = structlog.get_logger(__name__)


# ──────────────────────────────────────────────────────────────
# PROMETHEUS METRICS
# ──────────────────────────────────────────────────────────────

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)
OTP_GENERATED = Counter("otp_generated_total", "OTPs generated", ["channel", "purpose"])
OTP_VERIFIED = Counter("otp_verified_total", "OTPs verified", ["channel", "outcome"])
AUTH_ATTEMPTS = Counter("auth_attempts_total", "Auth attempts", ["method", "outcome"])


# ──────────────────────────────────────────────────────────────
# LIFESPAN
# ──────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    log.info("Starting ISP OTP Platform", version=settings.APP_VERSION, env=settings.APP_ENV)

    # Verify DB connection
    from app.db.session import engine
    from sqlalchemy import text
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        log.info("Database connection verified")
    except Exception as exc:
        log.error("Database connection failed", error=str(exc))
        raise

    # Verify Redis
    from app.core.redis import redis_health_check
    if not await redis_health_check():
        log.error("Redis connection failed")
        raise RuntimeError("Redis is unavailable")
    log.info("Redis connection verified")

    yield

    # Shutdown
    log.info("Shutting down ISP OTP Platform")
    await redis_manager.close_all()
    await engine.dispose()


# ──────────────────────────────────────────────────────────────
# APPLICATION
# ──────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Enterprise OTP Authentication Platform for ISPs",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url="/api/redoc" if not settings.is_production else None,
    openapi_url="/api/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)


# ──────────────────────────────────────────────────────────────
# MIDDLEWARE STACK  (order matters — outermost applies last)
# ──────────────────────────────────────────────────────────────

# 1. Trusted hosts (SSRF protection)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.ALLOWED_HOSTS,
)

# 2. CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Device-Fingerprint"],
    expose_headers=["X-Request-ID", "Retry-After"],
)

# 3. GZip compression
app.add_middleware(GZipMiddleware, minimum_size=1024)


# 4. Security headers + request tracing middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # Inject request ID for tracing
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        structlog.contextvars.bind_contextvars(request_id=request_id)

        # Track latency
        start = time.perf_counter()
        response: Response = await call_next(request)
        duration = time.perf_counter() - start

        # Prometheus metrics
        endpoint = request.url.path
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status_code=response.status_code,
        ).inc()
        REQUEST_LATENCY.labels(
            method=request.method,
            endpoint=endpoint,
        ).observe(duration)

        # Security headers (OWASP recommendations)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "font-src 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none';"
        )
        # Remove server identification
        response.headers.pop("server", None)
        response.headers.pop("x-powered-by", None)

        structlog.contextvars.clear_contextvars()
        return response


app.add_middleware(SecurityHeadersMiddleware)


# ──────────────────────────────────────────────────────────────
# EXCEPTION HANDLERS
# ──────────────────────────────────────────────────────────────

@app.exception_handler(ISPOTPBaseError)
async def domain_exception_handler(request: Request, exc: ISPOTPBaseError) -> JSONResponse:
    headers = {}
    if isinstance(exc, (OTPRateLimitError, RateLimitExceededError)):
        headers["Retry-After"] = str(getattr(exc, "retry_after", 60))

    log.warning(
        "Domain error",
        error_code=exc.error_code,
        message=exc.message,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.error_code,
                "message": exc.message,
                "details": exc.details if not settings.is_production else {},
            }
        },
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed.",
                "details": {"errors": exc.errors()},
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.error("Unhandled exception", exc_info=exc, path=request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
            }
        },
    )


# ──────────────────────────────────────────────────────────────
# ROUTES
# ──────────────────────────────────────────────────────────────

from app.api.v1.endpoints import (
    auth,
    otp,
    users,
    admin,
    reports,
    sessions,
    devices,
    notifications,
    settings as settings_router,
    health,
)

API_PREFIX = "/api/v1"

app.include_router(health.router, tags=["Health"])
app.include_router(auth.router, prefix=f"{API_PREFIX}/auth", tags=["Authentication"])
app.include_router(otp.router, prefix=f"{API_PREFIX}/otp", tags=["OTP"])
app.include_router(users.router, prefix=f"{API_PREFIX}/users", tags=["Users"])
app.include_router(sessions.router, prefix=f"{API_PREFIX}/sessions", tags=["Sessions"])
app.include_router(devices.router, prefix=f"{API_PREFIX}/devices", tags=["Devices"])
app.include_router(notifications.router, prefix=f"{API_PREFIX}/notifications", tags=["Notifications"])
app.include_router(admin.router, prefix=f"{API_PREFIX}/admin", tags=["Admin"])
app.include_router(reports.router, prefix=f"{API_PREFIX}/reports", tags=["Reports"])
app.include_router(settings_router.router, prefix=f"{API_PREFIX}/settings", tags=["Settings"])


# ──────────────────────────────────────────────────────────────
# PROMETHEUS METRICS ENDPOINT
# ──────────────────────────────────────────────────────────────

@app.get("/metrics", include_in_schema=False)
async def metrics():
    """Prometheus scrape endpoint — protected by network policy in production."""
    from fastapi.responses import Response as FastAPIResponse
    return FastAPIResponse(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
