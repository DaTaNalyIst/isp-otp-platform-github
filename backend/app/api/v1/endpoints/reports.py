"""Reports endpoint."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.middleware.auth_middleware import require_role
from app.models.models import (
    AuditLog, EmailLog, FailedAttempt, LoginHistory,
    OTPRequest, OTPStatus, SMSLog, SMSStatus, EmailStatus,
)
from datetime import datetime, timedelta, timezone

router = APIRouter()
RequireAdmin = Depends(require_role("admin", "super_admin"))

@router.get("/otp-analytics", summary="OTP delivery and verification analytics")
async def otp_analytics(
    days: int = Query(7, ge=1, le=90),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    total = await db.scalar(select(func.count(OTPRequest.id)).where(OTPRequest.created_at >= since))
    verified = await db.scalar(
        select(func.count(OTPRequest.id)).where(
            OTPRequest.created_at >= since, OTPRequest.status == OTPStatus.VERIFIED
        )
    )
    expired = await db.scalar(
        select(func.count(OTPRequest.id)).where(
            OTPRequest.created_at >= since, OTPRequest.status == OTPStatus.EXPIRED
        )
    )
    failed = await db.scalar(
        select(func.count(OTPRequest.id)).where(
            OTPRequest.created_at >= since, OTPRequest.status == OTPStatus.FAILED
        )
    )
    sms_total = await db.scalar(select(func.count(SMSLog.id)).where(SMSLog.created_at >= since))
    sms_delivered = await db.scalar(
        select(func.count(SMSLog.id)).where(
            SMSLog.created_at >= since, SMSLog.status == SMSStatus.DELIVERED
        )
    )
    email_total = await db.scalar(select(func.count(EmailLog.id)).where(EmailLog.created_at >= since))
    email_delivered = await db.scalar(
        select(func.count(EmailLog.id)).where(
            EmailLog.created_at >= since, EmailLog.status == EmailStatus.DELIVERED
        )
    )
    return {
        "period_days": days,
        "otp": {
            "total": total or 0,
            "verified": verified or 0,
            "expired": expired or 0,
            "failed": failed or 0,
            "success_rate": round((verified / total * 100) if total else 0, 2),
        },
        "sms": {
            "total": sms_total or 0,
            "delivered": sms_delivered or 0,
            "delivery_rate": round((sms_delivered / sms_total * 100) if sms_total else 0, 2),
        },
        "email": {
            "total": email_total or 0,
            "delivered": email_delivered or 0,
            "delivery_rate": round((email_delivered / email_total * 100) if email_total else 0, 2),
        },
    }

@router.get("/security", summary="Security analytics report")
async def security_report(
    days: int = Query(7, ge=1, le=90),
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    failed_attempts = await db.scalar(
        select(func.count(FailedAttempt.id)).where(FailedAttempt.attempted_at >= since)
    )
    logins_total = await db.scalar(
        select(func.count(LoginHistory.id)).where(LoginHistory.login_at >= since)
    )
    logins_failed = await db.scalar(
        select(func.count(LoginHistory.id)).where(
            LoginHistory.login_at >= since, LoginHistory.success == False
        )
    )
    return {
        "period_days": days,
        "failed_otp_attempts": failed_attempts or 0,
        "login_attempts": logins_total or 0,
        "failed_logins": logins_failed or 0,
        "login_failure_rate": round((logins_failed / logins_total * 100) if logins_total else 0, 2),
    }
