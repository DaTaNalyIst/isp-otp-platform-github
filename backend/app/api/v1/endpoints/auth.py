"""
Authentication Endpoints — Phase 1 & 2 of 2FA Login.

POST /api/v1/auth/login/initiate   — validate credentials, issue OTP
POST /api/v1/auth/login/verify     — verify OTP, issue JWT
POST /api/v1/auth/refresh          — rotate refresh token
POST /api/v1/auth/logout           — revoke session
POST /api/v1/auth/logout/all       — revoke all sessions
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth_middleware import get_current_user, require_verified
from app.models.models import User
from app.schemas.auth import (
    LoginInitiateRequest,
    LoginInitiateResponse,
    LoginVerifyRequest,
    LogoutRequest,
    RefreshTokenRequest,
    TokenResponse,
)
from app.services.auth_service import AuthService
from app.services.audit_service import AuditService
from app.services.lockout_service import LockoutService
from app.services.otp_service import OTPService
from app.repositories.user_repository import UserRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.otp_repository import OTPRepository
from app.core.redis import get_rate_limiter
from app.core.config import settings
from app.core.exceptions import RateLimitExceededError

router = APIRouter()


# ──────────────────────────────────────────────────────────────
# DEPENDENCY WIRING
# ──────────────────────────────────────────────────────────────

def get_auth_service(db: AsyncSession = Depends(get_db)) -> AuthService:
    user_repo = UserRepository(db)
    session_repo = SessionRepository(db)
    otp_repo = OTPRepository(db)
    audit_service = AuditService(db)
    lockout_service = LockoutService(db)
    otp_service = OTPService(db, otp_repo, audit_service)
    return AuthService(db, user_repo, session_repo, otp_service, audit_service, lockout_service)


# ──────────────────────────────────────────────────────────────
# ENDPOINTS
# ──────────────────────────────────────────────────────────────

@router.post(
    "/login/initiate",
    response_model=LoginInitiateResponse,
    status_code=status.HTTP_200_OK,
    summary="Step 1: Validate credentials and send OTP",
    description=(
        "Accepts email/phone + password. Validates credentials, then sends a "
        "one-time password via the requested channel (SMS or Email). "
        "Returns an `otp_request_id` required for step 2."
    ),
)
async def login_initiate(
    payload: LoginInitiateRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> LoginInitiateResponse:
    # Per-IP rate limit
    ip = request.client.host if request.client else "unknown"
    rate_limiter = get_rate_limiter()
    allowed, _, retry_after = await rate_limiter.is_allowed(
        key=f"login:ip:{ip}",
        limit=settings.RATE_LIMIT_LOGIN_PER_MINUTE,
        window_seconds=60,
    )
    if not allowed:
        raise RateLimitExceededError(
            "Too many login attempts. Please wait before trying again.",
            retry_after=retry_after,
        )

    return await auth_service.initiate_login(
        identifier=payload.identifier,
        password=payload.password,
        channel=payload.channel,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
        device_fingerprint=request.headers.get("X-Device-Fingerprint"),
    )


@router.post(
    "/login/verify",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Step 2: Verify OTP and receive JWT tokens",
    description=(
        "Submit the OTP received via SMS/Email along with the `otp_request_id` "
        "from step 1. On success, returns access and refresh JWT tokens."
    ),
)
async def login_verify(
    payload: LoginVerifyRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    ip = request.client.host if request.client else "unknown"
    return await auth_service.complete_login(
        otp_request_id=uuid.UUID(payload.otp_request_id),
        otp_code=payload.otp_code,
        user_id=uuid.UUID(payload.user_id),
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
        device_fingerprint=request.headers.get("X-Device-Fingerprint"),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token",
    description=(
        "Exchange a valid refresh token for a new access token + refresh token pair. "
        "The old refresh token is immediately invalidated (rotation). "
        "Reuse of a consumed refresh token triggers family-wide revocation."
    ),
)
async def refresh_token(
    payload: RefreshTokenRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    ip = request.client.host if request.client else "unknown"
    return await auth_service.refresh_tokens(
        refresh_token=payload.refresh_token,
        ip_address=ip,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Logout — revoke current session",
)
async def logout(
    payload: LogoutRequest,
    current_user: User = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> None:
    from app.middleware.auth_middleware import get_token_jti
    await auth_service.logout(
        user_id=current_user.id,
        jti=payload.jti,
        refresh_token=payload.refresh_token,
    )


@router.post(
    "/logout/all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Logout all — revoke all active sessions",
)
async def logout_all(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    session_repo = SessionRepository(db)
    await session_repo.revoke_all_for_user(current_user.id)
