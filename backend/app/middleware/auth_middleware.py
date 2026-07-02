"""
Authentication & Authorization middleware.

Provides:
- get_current_user: decode JWT, load user
- require_role(*roles): RBAC decorator
- require_verified: enforce email verification
- get_api_key_user: API key auth
"""
from __future__ import annotations

import functools
from typing import Optional, List

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    TokenExpiredError,
    TokenInvalidError,
    TokenRevokedError,
    UserLockedOutError,
    UserSuspendedError,
)
from app.core.redis import get_session_redis
from app.core.security import decode_access_token, hash_token
from app.db.session import get_db
from app.models.models import User, UserStatus
from app.repositories.user_repository import UserRepository
from app.repositories.session_repository import SessionRepository

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Extracts and validates the Bearer JWT token.
    1. Decode and validate JWT signature + claims
    2. Check JTI blacklist in Redis (logout detection)
    3. Load user from DB
    4. Verify user is active
    """
    if not credentials:
        raise AuthenticationError("Authentication required.")

    token = credentials.credentials

    # Decode JWT
    try:
        claims = decode_access_token(token)
    except JWTError as exc:
        msg = str(exc).lower()
        if "expired" in msg:
            raise TokenExpiredError("Access token has expired.")
        raise TokenInvalidError("Invalid access token.")

    # Check blacklist (JTI)
    jti = claims.get("jti")
    if jti:
        redis = get_session_redis()
        is_blacklisted = await redis.exists(f"blacklist:{jti}")
        if is_blacklisted:
            raise TokenRevokedError("Token has been revoked.")

    # Load user
    user_id = claims.get("sub")
    if not user_id:
        raise TokenInvalidError("Token missing subject claim.")

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(user_id)

    if not user:
        raise AuthenticationError("User not found.")

    # Status checks
    if user.status == UserStatus.SUSPENDED:
        raise UserSuspendedError("Account suspended.")

    if user.status == UserStatus.LOCKED:
        raise UserLockedOutError("Account is locked.")

    # Attach JWT claims to request state (for later use)
    request.state.user_id = str(user.id)
    request.state.role = claims.get("role")
    request.state.jti = jti

    return user


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Like get_current_user but returns None instead of raising on missing token."""
    if not credentials:
        return None
    try:
        return await get_current_user(request, credentials, db)
    except Exception:
        return None


def require_role(*roles: str):
    """
    RBAC dependency factory.
    Usage: Depends(require_role("admin", "super_admin"))
    """
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        user_role = current_user.role.slug if current_user.role else "customer"
        if user_role not in roles:
            raise AuthorizationError(
                f"This action requires one of: {', '.join(roles)}. "
                f"Your role: {user_role}."
            )
        return current_user
    return _check


async def require_verified(current_user: User = Depends(get_current_user)) -> User:
    """Require the user's email to be verified."""
    if not current_user.email_verified:
        from app.core.exceptions import UserNotVerifiedError
        raise UserNotVerifiedError("Please verify your email address before continuing.")
    return current_user


async def get_api_key_user(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    API key authentication for service-to-service calls.
    Key format: isp_<random>
    """
    if not x_api_key:
        raise AuthenticationError("API key required.")

    if not x_api_key.startswith("isp_"):
        raise AuthenticationError("Invalid API key format.")

    key_hash = hash_token(x_api_key)
    user_repo = UserRepository(db)
    api_key = await user_repo.get_api_key_by_hash(key_hash)

    if not api_key:
        raise AuthenticationError("Invalid API key.")

    if not api_key.is_active:
        raise AuthenticationError("API key is inactive.")

    from datetime import datetime, timezone
    if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
        raise AuthenticationError("API key has expired.")

    # IP allowlist check
    if api_key.allowed_ips:
        client_ip = request.client.host if request.client else None
        if client_ip not in api_key.allowed_ips:
            raise AuthorizationError("IP address not allowed for this API key.")

    # Rate limit per API key
    from app.core.redis import get_rate_limiter
    rate_limiter = get_rate_limiter()
    allowed, _, retry_after = await rate_limiter.is_allowed(
        key=f"api_key:{api_key.id}",
        limit=api_key.rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        from app.core.exceptions import RateLimitExceededError
        raise RateLimitExceededError("API key rate limit exceeded.", retry_after=retry_after)

    # Update usage metadata
    from datetime import datetime, timezone
    api_key.last_used_at = datetime.now(timezone.utc)
    api_key.last_used_ip = request.client.host if request.client else None
    api_key.use_count += 1

    return api_key.user


def get_token_jti(request: Request) -> Optional[str]:
    """Extract JTI from request state (set by get_current_user)."""
    return getattr(request.state, "jti", None)
