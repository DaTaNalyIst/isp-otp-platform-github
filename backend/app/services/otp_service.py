"""
OTP Service — core business logic.

Responsibilities:
- Generate cryptographically secure OTPs
- Hash before storage (never store plaintext)
- Enforce expiry, max-attempts, resend limits
- Context-bind OTPs to prevent replay
- Coordinate SMS/Email delivery
- Audit every OTP lifecycle event
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis import get_otp_redis, get_rate_limiter
from app.core.security import (
    compute_context_hash,
    generate_otp,
    hash_otp,
    verify_otp_hash,
)
from app.models.models import (
    AuditAction,
    Device,
    OTPChannel,
    OTPCode,
    OTPRequest,
    OTPStatus,
    OTPType,
    User,
)
from app.repositories.otp_repository import OTPRepository
from app.repositories.audit_repository import AuditRepository
from app.services.audit_service import AuditService
from app.core.exceptions import (
    OTPExpiredError,
    OTPInvalidError,
    OTPMaxAttemptsError,
    OTPRateLimitError,
    OTPResendLimitError,
    UserLockedOutError,
)


class OTPService:
    """
    Encapsulates all OTP business logic.
    Injected with repositories; coordinates providers.
    """

    def __init__(
        self,
        db: AsyncSession,
        otp_repo: OTPRepository,
        audit_service: AuditService,
    ) -> None:
        self.db = db
        self.otp_repo = otp_repo
        self.audit_service = audit_service
        self.redis = get_otp_redis()
        self.rate_limiter = get_rate_limiter()

    # ──────────────────────────────────────────────────────────
    # GENERATE
    # ──────────────────────────────────────────────────────────

    async def generate(
        self,
        user: User,
        channel: OTPChannel,
        purpose: str,
        otp_type: OTPType = OTPType.NUMERIC_6,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
        device_id: Optional[uuid.UUID] = None,
    ) -> tuple[OTPRequest, str]:
        """
        Generate an OTP and persist a hashed copy.

        Returns: (otp_request, plaintext_otp)
        The plaintext_otp is returned ONCE to the caller for delivery.
        It is NEVER stored.
        """
        # 1. Rate limit check: per-user per-purpose
        rl_key = f"otp:gen:{user.id}:{purpose}"
        allowed, count, retry_after = await self.rate_limiter.is_allowed(
            rl_key,
            limit=settings.RATE_LIMIT_OTP_GENERATE_PER_HOUR,
            window_seconds=3600,
        )
        if not allowed:
            raise OTPRateLimitError(
                f"OTP generation rate limit exceeded. Retry after {retry_after}s.",
                retry_after=retry_after,
            )

        # 2. Revoke any existing pending OTPs for this user+purpose
        await self.otp_repo.revoke_pending(user.id, purpose)

        # 3. Generate plaintext OTP (CSPRNG)
        plaintext = generate_otp(otp_type.value)

        # 4. Hash it (bcrypt)
        code_hash = hash_otp(plaintext)

        # 5. Compute context hash for replay prevention
        fp = device_fingerprint or "unknown"
        context_hash = compute_context_hash(str(user.id), purpose, fp)

        # 6. Determine delivery destination
        destination = self._resolve_destination(user, channel)

        # 7. Persist OTPRequest
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)
        otp_request = OTPRequest(
            user_id=user.id,
            device_id=device_id,
            otp_type=otp_type,
            channel=channel,
            status=OTPStatus.PENDING,
            destination=destination,
            purpose=purpose,
            context_hash=context_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=fp,
            expires_at=expires_at,
            max_attempts=settings.OTP_MAX_ATTEMPTS,
            max_resends=settings.OTP_MAX_RESENDS,
        )
        self.db.add(otp_request)
        await self.db.flush()  # get ID without full commit

        # 8. Persist hashed OTP code (separate table)
        otp_code = OTPCode(
            otp_request_id=otp_request.id,
            code_hash=code_hash,
        )
        self.db.add(otp_code)

        # 9. Cache in Redis for fast lookup (secondary store)
        redis_key = f"otp:{otp_request.id}"
        await self.redis.setex(
            redis_key,
            settings.OTP_EXPIRY_MINUTES * 60,
            code_hash,
        )

        # 10. Audit
        await self.audit_service.log(
            action=AuditAction.OTP_GENERATE,
            user_id=user.id,
            resource="otp_request",
            resource_id=str(otp_request.id),
            outcome="success",
            metadata={
                "channel": channel.value,
                "purpose": purpose,
                "otp_type": otp_type.value,
                "ip_address": ip_address,
            },
        )

        return otp_request, plaintext

    # ──────────────────────────────────────────────────────────
    # VERIFY
    # ──────────────────────────────────────────────────────────

    async def verify(
        self,
        otp_request_id: uuid.UUID,
        plaintext: str,
        user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
    ) -> OTPRequest:
        """
        Verify a submitted OTP against the stored hash.

        Raises specific exceptions for each failure mode.
        Returns the OTPRequest on success.
        """
        # 1. Per-request attempt rate limiting
        rl_key = f"otp:verify:{otp_request_id}"
        allowed, count, retry_after = await self.rate_limiter.is_allowed(
            rl_key,
            limit=settings.OTP_MAX_ATTEMPTS,
            window_seconds=settings.OTP_EXPIRY_MINUTES * 60,
        )
        if not allowed:
            raise OTPMaxAttemptsError("Too many verification attempts.")

        # 2. Load OTPRequest
        otp_request = await self.otp_repo.get_by_id(otp_request_id)

        if not otp_request or otp_request.user_id != user_id:
            await self._record_failed_verify(
                otp_request_id, user_id, ip_address, "not_found"
            )
            raise OTPInvalidError("OTP request not found.")

        # 3. Status checks
        now = datetime.now(timezone.utc)

        if otp_request.status == OTPStatus.VERIFIED:
            raise OTPInvalidError("OTP already used.")

        if otp_request.status in (OTPStatus.REVOKED, OTPStatus.FAILED):
            raise OTPInvalidError("OTP is no longer valid.")

        if otp_request.status == OTPStatus.EXPIRED or otp_request.expires_at < now:
            await self.otp_repo.mark_expired(otp_request)
            raise OTPExpiredError("OTP has expired.")

        # 4. Max attempt guard (DB-level)
        if otp_request.attempt_count >= otp_request.max_attempts:
            await self.otp_repo.mark_failed(otp_request)
            raise OTPMaxAttemptsError("Maximum OTP attempts reached.")

        # 5. Increment attempt counter
        otp_request.attempt_count += 1

        # 6. Try Redis cache first (fast path)
        redis_key = f"otp:{otp_request_id}"
        cached_hash = await self.redis.get(redis_key)

        if cached_hash:
            code_hash = cached_hash
        else:
            # Fall back to DB
            otp_code = await self.otp_repo.get_code(otp_request_id)
            if not otp_code:
                raise OTPInvalidError("OTP data not found.")
            code_hash = otp_code.code_hash

        # 7. Verify hash (constant-time bcrypt compare)
        if not verify_otp_hash(plaintext, code_hash):
            remaining = otp_request.max_attempts - otp_request.attempt_count
            await self._record_failed_verify(
                otp_request_id, user_id, ip_address, "wrong_code"
            )
            await self.audit_service.log(
                action=AuditAction.OTP_FAIL,
                user_id=user_id,
                resource="otp_request",
                resource_id=str(otp_request_id),
                outcome="failure",
                metadata={"reason": "wrong_code", "remaining_attempts": remaining, "ip": ip_address},
            )
            raise OTPInvalidError(
                f"Invalid OTP. {remaining} attempt(s) remaining."
            )

        # 8. Mark verified
        otp_request.status = OTPStatus.VERIFIED
        otp_request.verified_at = now

        # 9. Invalidate Redis cache immediately (prevent replay)
        await self.redis.delete(redis_key)

        # 10. Audit success
        await self.audit_service.log(
            action=AuditAction.OTP_VERIFY,
            user_id=user_id,
            resource="otp_request",
            resource_id=str(otp_request_id),
            outcome="success",
            metadata={
                "channel": otp_request.channel.value,
                "purpose": otp_request.purpose,
                "ip": ip_address,
            },
        )

        return otp_request

    # ──────────────────────────────────────────────────────────
    # RESEND
    # ──────────────────────────────────────────────────────────

    async def resend(
        self,
        otp_request_id: uuid.UUID,
        user_id: uuid.UUID,
        ip_address: Optional[str] = None,
    ) -> tuple[OTPRequest, str]:
        """
        Resend an existing OTP or generate a new one.
        Enforces resend cooldown and max resend limits.
        """
        otp_request = await self.otp_repo.get_by_id(otp_request_id)

        if not otp_request or otp_request.user_id != user_id:
            raise OTPInvalidError("OTP request not found.")

        if otp_request.status != OTPStatus.PENDING:
            raise OTPInvalidError("Cannot resend a non-pending OTP.")

        if otp_request.resend_count >= otp_request.max_resends:
            raise OTPResendLimitError("Maximum resend limit reached.")

        # Cooldown check
        if otp_request.last_resent_at:
            elapsed = (datetime.now(timezone.utc) - otp_request.last_resent_at).total_seconds()
            if elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
                wait = int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed)
                raise OTPRateLimitError(
                    f"Resend cooldown active. Wait {wait}s.",
                    retry_after=wait,
                )

        # Generate a fresh OTP (don't reuse old one)
        plaintext = generate_otp(otp_request.otp_type.value)
        code_hash = hash_otp(plaintext)

        # Update existing OTP code record
        otp_code = await self.otp_repo.get_code(otp_request_id)
        if otp_code:
            otp_code.code_hash = code_hash

        # Update request metadata
        otp_request.resend_count += 1
        otp_request.last_resent_at = datetime.now(timezone.utc)
        otp_request.attempt_count = 0  # reset attempts on resend

        # Refresh Redis cache
        redis_key = f"otp:{otp_request_id}"
        await self.redis.setex(
            redis_key,
            settings.OTP_EXPIRY_MINUTES * 60,
            code_hash,
        )

        return otp_request, plaintext

    # ──────────────────────────────────────────────────────────
    # HELPERS
    # ──────────────────────────────────────────────────────────

    def _resolve_destination(self, user: User, channel: OTPChannel) -> str:
        """Get delivery destination based on channel."""
        if channel == OTPChannel.SMS:
            if not user.phone:
                raise ValueError("User has no phone number registered.")
            return user.phone
        elif channel == OTPChannel.EMAIL:
            return user.email
        elif channel == OTPChannel.AUTHENTICATOR:
            return "authenticator_app"
        raise ValueError(f"Unknown channel: {channel}")

    async def _record_failed_verify(
        self,
        otp_request_id: uuid.UUID,
        user_id: uuid.UUID,
        ip_address: Optional[str],
        reason: str,
    ) -> None:
        """Record a failed OTP verification attempt."""
        from app.models.models import FailedAttempt
        attempt = FailedAttempt(
            user_id=user_id,
            attempt_type="otp",
            identifier=str(otp_request_id),
            ip_address=ip_address,
            reason=reason,
        )
        self.db.add(attempt)
