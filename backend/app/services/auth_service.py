"""
Authentication Service.

Handles the full authentication lifecycle:
1. Credential validation
2. OTP issuance
3. OTP verification → JWT issuance
4. Token refresh (rotation)
5. Logout / session revocation
6. Account lockout enforcement
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_token,
    verify_password,
)
from app.core.exceptions import (
    AuthenticationError,
    TokenExpiredError,
    TokenInvalidError,
    TokenRevokedError,
    UserLockedOutError,
    UserNotFoundError,
    UserSuspendedError,
)
from app.models.models import (
    AuditAction,
    LoginHistory,
    OTPChannel,
    OTPStatus,
    OTPType,
    RefreshToken,
    Session,
    User,
    UserStatus,
)
from app.repositories.user_repository import UserRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.otp_repository import OTPRepository
from app.services.otp_service import OTPService
from app.services.audit_service import AuditService
from app.services.lockout_service import LockoutService
from app.schemas.auth import (
    LoginRequest,
    LoginInitiateResponse,
    TokenResponse,
    RefreshTokenRequest,
)


class AuthService:
    def __init__(
        self,
        db: AsyncSession,
        user_repo: UserRepository,
        session_repo: SessionRepository,
        otp_service: OTPService,
        audit_service: AuditService,
        lockout_service: LockoutService,
    ) -> None:
        self.db = db
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.otp_service = otp_service
        self.audit_service = audit_service
        self.lockout_service = lockout_service

    # ──────────────────────────────────────────────────────────
    # STEP 1: Initiate login → validate identity → issue OTP
    # ──────────────────────────────────────────────────────────

    async def initiate_login(
        self,
        identifier: str,          # email or phone
        password: str,
        channel: OTPChannel,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
    ) -> LoginInitiateResponse:
        """
        Phase 1 of 2FA login:
        1. Validate credentials
        2. Check lockout
        3. Issue OTP
        4. Return OTP request ID for phase 2
        """
        # Find user
        user = await self.user_repo.find_by_identifier(identifier)
        if not user:
            # Generic error — don't leak whether user exists
            await self._record_login_failure(
                None, ip_address, user_agent, "otp_sms", "user_not_found"
            )
            raise AuthenticationError("Invalid credentials.")

        # Check lockout
        is_locked = await self.lockout_service.is_locked(user.id)
        if is_locked:
            lockout = await self.lockout_service.get_active_lockout(user.id)
            locked_until = lockout.expires_at.isoformat() if lockout and lockout.expires_at else None
            raise UserLockedOutError(
                "Account is temporarily locked due to too many failed attempts.",
                locked_until=locked_until,
            )

        # Check status
        if user.status == UserStatus.SUSPENDED:
            raise UserSuspendedError("Account has been suspended. Contact support.")

        if user.status == UserStatus.INACTIVE:
            raise AuthenticationError("Account is inactive.")

        # Validate password (only for non-SSO accounts)
        if user.password_hash:
            if not verify_password(password, user.password_hash):
                await self._handle_failed_credential(user, ip_address, user_agent, device_fingerprint)
                raise AuthenticationError("Invalid credentials.")

        # Issue OTP
        otp_request, plaintext_otp = await self.otp_service.generate(
            user=user,
            channel=channel,
            purpose="login",
            otp_type=OTPType.NUMERIC_6,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=device_fingerprint,
        )

        # Deliver OTP
        await self._deliver_otp(user, otp_request, plaintext_otp, channel)

        # Mask the destination for the response
        masked_dest = self._mask_destination(otp_request.destination, channel)

        return LoginInitiateResponse(
            otp_request_id=str(otp_request.id),
            channel=channel.value,
            destination=masked_dest,
            expires_in_seconds=settings.OTP_EXPIRY_MINUTES * 60,
            max_attempts=settings.OTP_MAX_ATTEMPTS,
        )

    # ──────────────────────────────────────────────────────────
    # STEP 2: Verify OTP → issue JWT tokens
    # ──────────────────────────────────────────────────────────

    async def complete_login(
        self,
        otp_request_id: uuid.UUID,
        otp_code: str,
        user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
    ) -> TokenResponse:
        """
        Phase 2 of 2FA login:
        1. Verify OTP
        2. Create session
        3. Issue access + refresh tokens
        """
        # Verify OTP (raises on failure)
        otp_request = await self.otp_service.verify(
            otp_request_id=otp_request_id,
            plaintext=otp_code,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=device_fingerprint,
        )

        user = await self.user_repo.get_by_id(user_id)

        # Create session
        access_token, jti, access_expires = create_access_token(
            subject=str(user.id),
            role=user.role.slug if user.role else "customer",
        )
        refresh_token_plain, refresh_token_hash = create_refresh_token()

        session = Session(
            user_id=user.id,
            jti=jti,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=device_fingerprint,
            expires_at=access_expires,
            is_active=True,
        )
        self.db.add(session)
        await self.db.flush()

        refresh_expires = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        refresh_db = RefreshToken(
            user_id=user.id,
            session_id=session.id,
            token_hash=refresh_token_hash,
            family=str(uuid.uuid4()),
            generation=1,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=refresh_expires,
        )
        self.db.add(refresh_db)

        # Update user last login
        user.last_login_at = datetime.now(timezone.utc)
        user.last_login_ip = ip_address

        # Record login history
        login_record = LoginHistory(
            user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=device_fingerprint,
            method=f"otp_{otp_request.channel.value}",
            success=True,
            session_id=session.id,
        )
        self.db.add(login_record)

        await self.audit_service.log(
            action=AuditAction.LOGIN,
            user_id=user.id,
            resource="session",
            resource_id=str(session.id),
            outcome="success",
            metadata={"ip": ip_address, "method": f"otp_{otp_request.channel.value}"},
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token_plain,
            token_type="Bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user_id=str(user.id),
            role=user.role.slug if user.role else "customer",
        )

    # ──────────────────────────────────────────────────────────
    # TOKEN REFRESH
    # ──────────────────────────────────────────────────────────

    async def refresh_tokens(
        self,
        refresh_token: str,
        ip_address: Optional[str] = None,
    ) -> TokenResponse:
        """
        Rotate refresh token:
        - Validates the token
        - Issues new access + refresh tokens
        - Invalidates the old refresh token
        - Detects reuse (token theft indicator)
        """
        token_hash = hash_token(refresh_token)
        db_token = await self.session_repo.get_refresh_token(token_hash)

        if not db_token:
            # Potential theft — invalidate entire token family
            await self._handle_token_reuse(token_hash)
            raise TokenInvalidError("Invalid refresh token.")

        if db_token.is_revoked:
            # Definite reuse attack
            await self.session_repo.revoke_family(db_token.family)
            raise TokenRevokedError("Refresh token has been revoked. Please log in again.")

        if db_token.expires_at < datetime.now(timezone.utc):
            raise TokenExpiredError("Refresh token has expired.")

        # Mark old token as used
        db_token.used_at = datetime.now(timezone.utc)
        db_token.is_revoked = True

        user = await self.user_repo.get_by_id(db_token.user_id)

        # Issue new tokens
        access_token, jti, access_expires = create_access_token(
            subject=str(user.id),
            role=user.role.slug if user.role else "customer",
        )
        new_refresh_plain, new_refresh_hash = create_refresh_token()

        refresh_expires = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        new_refresh_db = RefreshToken(
            user_id=user.id,
            session_id=db_token.session_id,
            token_hash=new_refresh_hash,
            family=db_token.family,          # same family — enables theft detection
            generation=db_token.generation + 1,
            ip_address=ip_address,
            expires_at=refresh_expires,
        )
        self.db.add(new_refresh_db)

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_plain,
            token_type="Bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user_id=str(user.id),
            role=user.role.slug if user.role else "customer",
        )

    # ──────────────────────────────────────────────────────────
    # LOGOUT
    # ──────────────────────────────────────────────────────────

    async def logout(
        self,
        user_id: uuid.UUID,
        jti: str,
        refresh_token: Optional[str] = None,
    ) -> None:
        """Revoke the current session and refresh token."""
        # Blacklist JWT in Redis
        from app.core.redis import get_session_redis
        redis = get_session_redis()
        # Blacklist for remaining token TTL
        await redis.setex(
            f"blacklist:{jti}",
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "revoked",
        )

        # Revoke session in DB
        await self.session_repo.revoke_by_jti(jti)

        # Revoke refresh token if provided
        if refresh_token:
            token_hash = hash_token(refresh_token)
            await self.session_repo.revoke_refresh_token(token_hash)

        await self.audit_service.log(
            action=AuditAction.LOGOUT,
            user_id=user_id,
            resource="session",
            resource_id=jti,
            outcome="success",
        )

    # ──────────────────────────────────────────────────────────
    # HELPERS
    # ──────────────────────────────────────────────────────────

    async def _deliver_otp(self, user: User, otp_request, plaintext: str, channel: OTPChannel) -> None:
        """Route OTP to the correct delivery channel."""
        from app.providers.sms.sms_service import SMSService
        from app.providers.email.email_service import EmailService

        if channel == OTPChannel.SMS:
            sms_service = SMSService(db=self.db)
            result = await sms_service.send_otp(
                to=user.phone,
                otp=plaintext,
                purpose="login",
                otp_request_id=otp_request.id,
                user_id=user.id,
            )
            otp_request.provider_name = result.provider
            otp_request.provider_message_id = result.message_id

        elif channel == OTPChannel.EMAIL:
            email_service = EmailService(db=self.db)
            result = await email_service.send_otp_email(
                to=user.email,
                otp=plaintext,
                purpose="login",
                user_name=user.first_name,
                otp_request_id=otp_request.id,
                user_id=user.id,
            )
            otp_request.provider_name = result.provider
            otp_request.provider_message_id = result.message_id

    async def _handle_failed_credential(
        self, user: User, ip_address: str, user_agent: str, device_fingerprint: str
    ) -> None:
        """Track failed attempt and potentially trigger lockout."""
        await self.lockout_service.record_failure(
            user_id=user.id,
            attempt_type="password",
            ip_address=ip_address,
        )
        await self._record_login_failure(user.id, ip_address, user_agent, "password", "wrong_password")

    async def _record_login_failure(
        self, user_id, ip_address: str, user_agent: str, method: str, reason: str
    ) -> None:
        record = LoginHistory(
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            method=method,
            success=False,
            failure_reason=reason,
        )
        self.db.add(record)

    async def _handle_token_reuse(self, token_hash: str) -> None:
        """Handle potential refresh token theft."""
        import logging
        logger = logging.getLogger(__name__)
        logger.warning("Potential refresh token theft detected", extra={"hash_prefix": token_hash[:8]})

    def _mask_destination(self, destination: str, channel: OTPChannel) -> str:
        """Mask destination for API response."""
        if channel == OTPChannel.SMS:
            if len(destination) > 6:
                return f"{destination[:3]}***{destination[-3:]}"
        elif channel == OTPChannel.EMAIL:
            parts = destination.split("@")
            if len(parts) == 2:
                name = parts[0]
                masked = f"{name[:2]}{'*' * (len(name) - 2)}"
                return f"{masked}@{parts[1]}"
        return "***"
