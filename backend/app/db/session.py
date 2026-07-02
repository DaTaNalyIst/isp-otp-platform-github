"""
Database engine, session factory, and dependency injection.
Uses async SQLAlchemy for non-blocking I/O with FastAPI.
"""
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings


# ──────────────────────────────────────────────────────────────
# ENGINE
# ──────────────────────────────────────────────────────────────

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DB_ECHO,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_pre_ping=True,          # detect stale connections
    pool_recycle=3600,           # recycle connections every hour
    connect_args={
        "server_settings": {
            "jit": "off",        # disable JIT for OLTP workloads
            "application_name": "isp-otp-platform",
        },
        "command_timeout": 30,
    },
)

# ──────────────────────────────────────────────────────────────
# SESSION FACTORY
# ──────────────────────────────────────────────────────────────

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,      # keep objects usable after commit
    autocommit=False,
    autoflush=False,
)


# ──────────────────────────────────────────────────────────────
# DEPENDENCY — FastAPI `Depends(get_db)`
# ──────────────────────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Yield a database session per request.
    Commits on success, rolls back on any exception.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
