"""Health check endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.db.session import get_db
from app.core.redis import redis_health_check
import time

router = APIRouter()

@router.get("/health", summary="Platform health check", tags=["Health"])
async def health(db: AsyncSession = Depends(get_db)) -> dict:
    start = time.perf_counter()
    db_ok = False
    redis_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass
    try:
        redis_ok = await redis_health_check()
    except Exception:
        pass

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    overall = "healthy" if db_ok and redis_ok else "degraded"
    return {
        "status": overall,
        "latency_ms": latency_ms,
        "components": {
            "database": "ok" if db_ok else "error",
            "redis": "ok" if redis_ok else "error",
        },
    }

@router.get("/health/live", summary="Liveness probe (k8s)")
async def liveness() -> dict:
    return {"status": "alive"}

@router.get("/health/ready", summary="Readiness probe (k8s)")
async def readiness(db: AsyncSession = Depends(get_db)) -> dict:
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
