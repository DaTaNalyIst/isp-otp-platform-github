"""
Repository layer — data access objects.
Separates SQL queries from business logic.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    AuditAction, AuditLog, OTPCode, OTPRequest, OTPStatus,
    RefreshToken, Session, User,
)


# ──────────────────────────────────────────────────────────────
# OTP REPOSITORY
# ──────────────────────────────────────────────────────────────

class OTPRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, otp_request_id: uuid.UUID) -> Optional[OTPRequest]:
        return await self.db.get(OTPRequest, otp_request_id)

    async def get_code(self, otp_request_id: uuid.UUID) -> Optional[OTPCode]:
        result = await self.db.execute(
            select(OTPCode).where(OTPCode.otp_request_id == otp_request_id)
        )
        return result.scalar_one_or_none()

    async def revoke_pending(self, user_id: uuid.UUID, purpose: str) -> None:
        """Revoke all pending OTPs for a user+purpose combination."""
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(OTPRequest)
            .where(
                OTPRequest.user_id == user_id,
                OTPRequest.purpose == purpose,
                OTPRequest.status == OTPStatus.PENDING,
            )
            .values(status=OTPStatus.REVOKED, revoked_at=now)
        )

    async def mark_expired(self, otp_request: OTPRequest) -> None:
        otp_request.status = OTPStatus.EXPIRED

    async def mark_failed(self, otp_request: OTPRequest) -> None:
        otp_request.status = OTPStatus.FAILED

    async def get_pending_for_user(
        self, user_id: uuid.UUID, purpose: str
    ) -> Optional[OTPRequest]:
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(OTPRequest).where(
                OTPRequest.user_id == user_id,
                OTPRequest.purpose == purpose,
                OTPRequest.status == OTPStatus.PENDING,
                OTPRequest.expires_at > now,
            ).order_by(OTPRequest.created_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()


# ──────────────────────────────────────────────────────────────
# USER REPOSITORY
# ──────────────────────────────────────────────────────────────

class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id) -> Optional[User]:
        return await self.db.get(User, str(user_id) if not isinstance(user_id, uuid.UUID) else user_id)

    async def find_by_email(self, email: str) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(User.email == email.lower().strip(), User.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def find_by_phone(self, phone: str) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(User.phone == phone, User.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def find_by_identifier(self, identifier: str) -> Optional[User]:
        """Find by email or phone number."""
        identifier = identifier.strip()
        if "@" in identifier:
            return await self.find_by_email(identifier)
        return await self.find_by_phone(identifier)

    async def find_by_customer_id(self, customer_id: str) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(User.customer_id == customer_id, User.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def get_api_key_by_hash(self, key_hash: str):
        from app.models.models import APIKey
        result = await self.db.execute(
            select(APIKey).where(APIKey.key_hash == key_hash)
        )
        return result.scalar_one_or_none()


# ──────────────────────────────────────────────────────────────
# SESSION REPOSITORY
# ──────────────────────────────────────────────────────────────

class SessionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_refresh_token(self, token_hash: str) -> Optional[RefreshToken]:
        result = await self.db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def revoke_family(self, family: str) -> None:
        """Revoke all tokens in a family (theft detection response)."""
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.family == family)
            .values(is_revoked=True, revoked_at=now)
        )

    async def revoke_refresh_token(self, token_hash: str) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .values(is_revoked=True, revoked_at=now)
        )

    async def revoke_by_jti(self, jti: str) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(Session)
            .where(Session.jti == jti)
            .values(is_active=False, revoked_at=now)
        )

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(Session)
            .where(Session.user_id == user_id, Session.is_active == True)
            .values(is_active=False, revoked_at=now)
        )
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.is_revoked == False)
            .values(is_revoked=True, revoked_at=now)
        )


# ──────────────────────────────────────────────────────────────
# AUDIT REPOSITORY
# ──────────────────────────────────────────────────────────────

class AuditRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, log: AuditLog) -> AuditLog:
        self.db.add(log)
        return log

    async def get_by_user(
        self, user_id: uuid.UUID, limit: int = 50
    ) -> List[AuditLog]:
        result = await self.db.execute(
            select(AuditLog)
            .where(AuditLog.user_id == user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        return result.scalars().all()
