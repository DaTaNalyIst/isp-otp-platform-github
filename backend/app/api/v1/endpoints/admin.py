"""
Admin Endpoints — /api/v1/admin
Requires admin or super_admin role.
"""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth_middleware import require_role
from app.models.models import (
    AuditLog, EmailLog, FailedAttempt, LoginHistory,
    Lockout, OTPRequest, SMSLog, SystemEvent, User, UserStatus,
)

router = APIRouter()
RequireAdmin = Depends(require_role("admin", "super_admin"))


@router.get("/dashboard", summary="Admin dashboard statistics")
async def dashboard(
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    since_24h = now - timedelta(hours=24)
    since_7d = now - timedelta(days=7)

    # User counts by status
    total_users = await db.scalar(select(func.count(User.id)))
    active_users = await db.scalar(
        select(func.count(User.id)).where(User.status == UserStatus.ACTIVE)
    )
    locked_users = await db.scalar(
        select(func.count(User.id)).where(User.status == UserStatus.LOCKED)
    )

    # OTP stats last 24h
    otp_last_24h = await db.scalar(
        select(func.count(OTPRequest.id)).where(OTPRequest.created_at >= since_24h)
    )
    from app.models.models import OTPStatus
    otp_verified_24h = await db.scalar(
        select(func.count(OTPRequest.id)).where(
            OTPRequest.created_at >= since_24h,
            OTPRequest.status == OTPStatus.VERIFIED,
        )
    )

    # Failed attempts last 24h
    failed_24h = await db.scalar(
        select(func.count(FailedAttempt.id)).where(FailedAttempt.attempted_at >= since_24h)
    )

    # SMS/Email sent last 24h
    sms_sent_24h = await db.scalar(
        select(func.count(SMSLog.id)).where(SMSLog.created_at >= since_24h)
    )
    email_sent_24h = await db.scalar(
        select(func.count(EmailLog.id)).where(EmailLog.created_at >= since_24h)
    )

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "locked": locked_users,
        },
        "otp": {
            "generated_24h": otp_last_24h,
            "verified_24h": otp_verified_24h,
            "success_rate_24h": round((otp_verified_24h / otp_last_24h * 100) if otp_last_24h else 0, 1),
        },
        "security": {
            "failed_attempts_24h": failed_24h,
        },
        "delivery": {
            "sms_sent_24h": sms_sent_24h,
            "email_sent_24h": email_sent_24h,
        },
    }


@router.get("/users", summary="List all users (paginated)")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str = Query(None),
    search: str = Query(None),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = select(User).where(User.is_deleted == False)
    if status_filter:
        query = query.where(User.status == status_filter)
    if search:
        query = query.where(
            User.email.ilike(f"%{search}%") | User.first_name.ilike(f"%{search}%")
        )

    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    users = (await db.execute(
        query.offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    return {
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "phone": u.phone,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "status": u.status.value,
                "customer_id": u.customer_id,
                "created_at": u.created_at.isoformat(),
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in users
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": -(-total // page_size),
    }


@router.post("/users/{user_id}/lock", status_code=204, summary="Lock a user account")
async def lock_user(
    user_id: str,
    reason: str = Query(..., min_length=1),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> None:
    from datetime import datetime, timezone
    user = await db.get(User, user_id)
    if user:
        user.status = UserStatus.LOCKED
        lock = Lockout(
            user_id=user.id,
            reason=reason,
            lockout_type="admin_manual",
        )
        db.add(lock)


@router.post("/users/{user_id}/unlock", status_code=204, summary="Unlock a user account")
async def unlock_user(
    user_id: str,
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> None:
    from datetime import datetime, timezone
    user = await db.get(User, user_id)
    if user:
        user.status = UserStatus.ACTIVE
        lockouts = (await db.execute(
            select(Lockout).where(Lockout.user_id == user.id, Lockout.is_active == True)
        )).scalars().all()
        for l in lockouts:
            l.is_active = False
            l.unlocked_at = datetime.now(timezone.utc)


@router.get("/audit-logs", summary="Get audit logs")
async def get_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: str = Query(None),
    user_id: str = Query(None),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        query = query.where(AuditLog.action == action)
    if user_id:
        query = query.where(AuditLog.user_id == user_id)

    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    logs = (await db.execute(
        query.offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    return {
        "items": [
            {
                "id": str(l.id),
                "user_id": str(l.user_id) if l.user_id else None,
                "action": l.action.value,
                "resource": l.resource,
                "resource_id": l.resource_id,
                "outcome": l.outcome,
                "ip_address": str(l.ip_address) if l.ip_address else None,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
        "total": total,
        "page": page,
        "pages": -(-total // page_size),
    }


@router.get("/sms-logs", summary="Get SMS delivery logs")
async def get_sms_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status_filter: str = Query(None),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = select(SMSLog).order_by(SMSLog.created_at.desc())
    if status_filter:
        query = query.where(SMSLog.status == status_filter)

    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    logs = (await db.execute(query.offset((page - 1) * page_size).limit(page_size))).scalars().all()

    return {
        "items": [
            {
                "id": str(l.id),
                "to_number": l.to_number[-4:].rjust(len(l.to_number), "*"),  # mask
                "provider": l.provider,
                "status": l.status.value,
                "message_id": l.provider_message_id,
                "created_at": l.created_at.isoformat(),
                "cost_units": str(l.cost_units) if l.cost_units else None,
            }
            for l in logs
        ],
        "total": total,
        "page": page,
        "pages": -(-total // page_size),
    }
