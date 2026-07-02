"""
Users Endpoint — /api/v1/users
"""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth_middleware import get_current_user, require_role, require_verified
from app.models.models import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    PaginatedResponse,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.core.security import hash_password

router = APIRouter()


@router.get("/me", response_model=UserResponse, summary="Get current user profile")
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=str(current_user.id),
        email=current_user.email,
        phone=current_user.phone,
        first_name=current_user.first_name,
        last_name=current_user.last_name,
        status=current_user.status.value,
        role=current_user.role.slug if current_user.role else None,
        email_verified=current_user.email_verified,
        phone_verified=current_user.phone_verified,
        customer_id=current_user.customer_id,
        created_at=current_user.created_at.isoformat(),
        last_login_at=current_user.last_login_at.isoformat() if current_user.last_login_at else None,
        timezone=current_user.timezone,
        language=current_user.language,
    )


@router.patch("/me", response_model=UserResponse, summary="Update current user profile")
async def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    if payload.first_name:
        current_user.first_name = payload.first_name
    if payload.last_name:
        current_user.last_name = payload.last_name
    if payload.phone is not None:
        current_user.phone = payload.phone
    if payload.timezone:
        current_user.timezone = payload.timezone
    if payload.language:
        current_user.language = payload.language
    if payload.notification_prefs is not None:
        current_user.notification_prefs = payload.notification_prefs

    return await get_me(current_user)


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT, summary="Change password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    from app.core.security import verify_password
    from app.core.exceptions import AuthenticationError, PasswordPolicyError
    from datetime import datetime, timezone

    if not verify_password(payload.current_password, current_user.password_hash):
        raise AuthenticationError("Current password is incorrect.")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.password_changed_at = datetime.now(timezone.utc)
    current_user.force_password_change = False


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new customer account",
)
async def register(
    payload: UserCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    from app.core.security import generate_customer_id
    from app.core.exceptions import UserAlreadyExistsError
    from app.models.models import UserStatus

    user_repo = UserRepository(db)

    existing = await user_repo.find_by_email(payload.email)
    if existing:
        raise UserAlreadyExistsError("An account with this email already exists.")

    user = User(
        email=payload.email,
        phone=payload.phone,
        first_name=payload.first_name,
        last_name=payload.last_name,
        password_hash=hash_password(payload.password),
        status=UserStatus.PENDING_VERIFICATION,
        customer_id=generate_customer_id(),
        timezone=payload.timezone,
        language=payload.language,
    )
    db.add(user)
    await db.flush()

    return UserResponse(
        id=str(user.id),
        email=user.email,
        phone=user.phone,
        first_name=user.first_name,
        last_name=user.last_name,
        status=user.status.value,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        customer_id=user.customer_id,
        created_at=user.created_at.isoformat(),
        timezone=user.timezone,
        language=user.language,
    )
