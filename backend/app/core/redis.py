"""
Redis connection management.
Separate connection pools for different data domains:
- Default DB 0: general cache
- DB 1: OTP storage
- DB 2: rate limiting counters
- DB 3: session blacklist
"""
from __future__ import annotations

from typing import Optional

import redis.asyncio as aioredis
from redis.asyncio import ConnectionPool, Redis

from app.core.config import settings


class RedisManager:
    """Manages multiple Redis connection pools."""

    def __init__(self) -> None:
        self._pools: dict[int, ConnectionPool] = {}
        self._clients: dict[int, Redis] = {}

    def _get_pool(self, db: int) -> ConnectionPool:
        if db not in self._pools:
            base_url = settings.REDIS_URL.rstrip("/")
            self._pools[db] = ConnectionPool.from_url(
                f"{base_url}/{db}",
                max_connections=50,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
            )
        return self._pools[db]

    def get_client(self, db: int = 0) -> Redis:
        if db not in self._clients:
            self._clients[db] = Redis(connection_pool=self._get_pool(db))
        return self._clients[db]

    async def close_all(self) -> None:
        for client in self._clients.values():
            await client.aclose()
        for pool in self._pools.values():
            await pool.aclose()


redis_manager = RedisManager()


def get_redis(db: int = 0) -> Redis:
    return redis_manager.get_client(db)


def get_otp_redis() -> Redis:
    """Redis client for OTP storage (DB 1)."""
    return redis_manager.get_client(settings.REDIS_OTP_DB)


def get_rate_limit_redis() -> Redis:
    """Redis client for rate limiting (DB 2)."""
    return redis_manager.get_client(settings.REDIS_RATE_LIMIT_DB)


def get_session_redis() -> Redis:
    """Redis client for session blacklist (DB 3)."""
    return redis_manager.get_client(settings.REDIS_SESSION_DB)


# ──────────────────────────────────────────────────────────────
# CONVENIENCE HELPERS
# ──────────────────────────────────────────────────────────────

async def redis_health_check() -> bool:
    try:
        client = get_redis()
        await client.ping()
        return True
    except Exception:
        return False


class RateLimiter:
    """
    Sliding window rate limiter using Redis sorted sets.
    Thread-safe and distributed across multiple app instances.
    """

    def __init__(self, redis_client: Redis) -> None:
        self.redis = redis_client

    async def is_allowed(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int, int]:
        """
        Check if an action is allowed under the rate limit.

        Returns: (allowed, current_count, retry_after_seconds)
        """
        import time
        now = time.time()
        window_start = now - window_seconds

        pipe = self.redis.pipeline()
        # Remove expired entries
        pipe.zremrangebyscore(key, 0, window_start)
        # Count remaining
        pipe.zcard(key)
        # Add current request
        pipe.zadd(key, {str(now): now})
        # Set key expiry
        pipe.expire(key, window_seconds + 1)
        results = await pipe.execute()

        current_count = results[1]

        if current_count >= limit:
            # Get oldest entry to calculate retry_after
            oldest = await self.redis.zrange(key, 0, 0, withscores=True)
            if oldest:
                retry_after = int(oldest[0][1] + window_seconds - now) + 1
            else:
                retry_after = window_seconds
            return False, current_count, retry_after

        return True, current_count + 1, 0

    async def reset(self, key: str) -> None:
        """Reset a rate limit counter (e.g., after successful auth)."""
        await self.redis.delete(key)

    async def get_count(self, key: str, window_seconds: int) -> int:
        """Get current count without incrementing."""
        import time
        now = time.time()
        window_start = now - window_seconds
        await self.redis.zremrangebyscore(key, 0, window_start)
        return await self.redis.zcard(key)


def get_rate_limiter() -> RateLimiter:
    return RateLimiter(get_rate_limit_redis())
