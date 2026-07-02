"""Lockout Service — manages account lockouts with progressive backoff."""
from __future__ import annotations
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.models import FailedAttempt, Lockout, User, UserStatus
from app.core.config import settings


class LockoutService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def is_locked(self, user_id: uuid.UUID) -> bool:
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(Lockout).where(
                Lockout.user_id == user_id,
                Lockout.is_active == True,
            )
        )
        lockout = result.scalar_one_or_none()
        if not lockout:
            return False
        if lockout.expires_at and lockout.expires_at < now:
            lockout.is_active = False
            user = await self.db.get(User, user_id)
            if user:
                user.status = UserStatus.ACTIVE
            return False
        return True

    async def get_active_lockout(self, user_id: uuid.UUID) -> Optional[Lockout]:
        result = await self.db.execute(
            select(Lockout).where(Lockout.user_id == user_id, Lockout.is_active == True)
        )
        return result.scalar_one_or_none()

    async def record_failure(
        self, user_id: uuid.UUID, attempt_type: str, ip_address: Optional[str] = None
    ) -> None:
        """Record a failed attempt and lock if threshold exceeded."""
        now = datetime.now(timezone.utc)
        window = now - timedelta(minutes=settings.LOCKOUT_DURATION_MINUTES)

        count = await self.db.scalar(
            select(func.count(FailedAttempt.id)).where(
                FailedAttempt.user_id == user_id,
                FailedAttempt.attempt_type == attempt_type,
                FailedAttempt.attempted_at >= window,
            )
        )

        attempt = FailedAttempt(
            user_id=user_id,
            attempt_type=attempt_type,
            identifier=str(user_id),
            ip_address=ip_address,
        )
        self.db.add(attempt)

        if (count or 0) + 1 >= settings.LOCKOUT_THRESHOLD:
            await self._lock_user(user_id, attempt_type, ip_address)

    async def _lock_user(
        self, user_id: uuid.UUID, reason_type: str, trigger_ip: Optional[str]
    ) -> None:
        now = datetime.now(timezone.utc)
        duration = timedelta(minutes=settings.LOCKOUT_DURATION_MINUTES)

        if settings.LOCKOUT_PROGRESSIVE:
            existing_count = await self.db.scalar(
                select(func.count(Lockout.id)).where(Lockout.user_id == user_id)
            )
            multiplier = min(2 ** (existing_count or 0), 16)
            duration = duration * multiplier

        lockout = Lockout(
            user_id=user_id,
            reason=f"Too many failed {reason_type} attempts.",
            lockout_type=f"{reason_type}_failure",
            expires_at=now + duration,
            trigger_ip=trigger_ip,
            is_active=True,
        )
        self.db.add(lockout)

        user = await self.db.get(User, user_id)
        if user:
            user.status = UserStatus.LOCKED

    async def unlock_user(self, user_id: uuid.UUID, unlocked_by: Optional[uuid.UUID] = None) -> None:
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(Lockout).where(Lockout.user_id == user_id, Lockout.is_active == True)
        )
        for lockout in result.scalars().all():
            lockout.is_active = False
            lockout.unlocked_at = now
            lockout.unlocked_by = unlocked_by

        user = await self.db.get(User, user_id)
        if user:
            user.status = UserStatus.ACTIVE
