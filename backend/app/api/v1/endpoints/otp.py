"""
OTP Endpoints.

POST /api/v1/otp/generate   — generate and send OTP
POST /api/v1/otp/verify     — verify OTP
POST /api/v1/otp/resend     — resend OTP
GET  /api/v1/otp/{id}       — get OTP request status
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.middleware.auth_middleware import get_current_user
from app.models.models import OTPChannel, OTPType, User
from app.schemas.otp import (
    OTPGenerateRequest,
    OTPGenerateResponse,
    OTPResendRequest,
    OTPResendResponse,
    OTPStatusResponse,
    OTPVerifyRequest,
    OTPVerifyResponse,
)
from app.services.otp_service import OTPService
from app.services.audit_service import AuditService
from app.repositories.otp_repository import OTPRepository
from app.providers.sms.sms_service import SMSService
from app.providers.email.email_service import EmailService
from app.core.exceptions import OTPInvalidError

router = APIRouter()


def get_otp_service(db: AsyncSession = Depends(get_db)) -> OTPService:
    otp_repo = OTPRepository(db)
    audit_service = AuditService(db)
    return OTPService(db, otp_repo, audit_service)


@router.post(
    "/generate",
    response_model=OTPGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and deliver an OTP",
)
async def generate_otp(
    payload: OTPGenerateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    otp_service: OTPService = Depends(get_otp_service),
    db: AsyncSession = Depends(get_db),
) -> OTPGenerateResponse:
    ip = request.client.host if request.client else "unknown"
    otp_request, plaintext = await otp_service.generate(
        user=current_user,
        channel=OTPChannel(payload.channel),
        purpose=payload.purpose,
        otp_type=OTPType(payload.otp_type) if payload.otp_type else OTPType.NUMERIC_6,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
        device_fingerprint=request.headers.get("X-Device-Fingerprint"),
    )

    # Deliver OTP
    if payload.channel == "sms":
        sms = SMSService(db=db)
        await sms.send_otp(
            to=current_user.phone,
            otp=plaintext,
            purpose=payload.purpose,
            otp_request_id=otp_request.id,
            user_id=current_user.id,
        )
    else:
        email = EmailService(db=db)
        await email.send_otp_email(
            to=current_user.email,
            otp=plaintext,
            purpose=payload.purpose,
            user_name=current_user.first_name,
            otp_request_id=otp_request.id,
            user_id=current_user.id,
        )

    return OTPGenerateResponse(
        otp_request_id=str(otp_request.id),
        channel=payload.channel,
        destination=_mask(otp_request.destination, payload.channel),
        expires_at=otp_request.expires_at.isoformat(),
        expires_in_seconds=int((otp_request.expires_at - otp_request.created_at).total_seconds()),
    )


@router.post(
    "/verify",
    response_model=OTPVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify a submitted OTP",
)
async def verify_otp(
    payload: OTPVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    otp_service: OTPService = Depends(get_otp_service),
) -> OTPVerifyResponse:
    ip = request.client.host if request.client else "unknown"
    otp_request = await otp_service.verify(
        otp_request_id=uuid.UUID(payload.otp_request_id),
        plaintext=payload.otp_code,
        user_id=current_user.id,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
        device_fingerprint=request.headers.get("X-Device-Fingerprint"),
    )
    return OTPVerifyResponse(
        verified=True,
        otp_request_id=str(otp_request.id),
        purpose=otp_request.purpose,
        verified_at=otp_request.verified_at.isoformat(),
    )


@router.post(
    "/resend",
    response_model=OTPResendResponse,
    status_code=status.HTTP_200_OK,
    summary="Resend an OTP",
)
async def resend_otp(
    payload: OTPResendRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    otp_service: OTPService = Depends(get_otp_service),
    db: AsyncSession = Depends(get_db),
) -> OTPResendResponse:
    ip = request.client.host if request.client else "unknown"
    otp_request, plaintext = await otp_service.resend(
        otp_request_id=uuid.UUID(payload.otp_request_id),
        user_id=current_user.id,
        ip_address=ip,
    )

    # Re-deliver
    if otp_request.channel == OTPChannel.SMS:
        sms = SMSService(db=db)
        await sms.send_otp(
            to=current_user.phone,
            otp=plaintext,
            purpose=otp_request.purpose,
            otp_request_id=otp_request.id,
            user_id=current_user.id,
        )
    else:
        email = EmailService(db=db)
        await email.send_otp_email(
            to=current_user.email,
            otp=plaintext,
            purpose=otp_request.purpose,
            user_name=current_user.first_name,
            otp_request_id=otp_request.id,
            user_id=current_user.id,
        )

    return OTPResendResponse(
        otp_request_id=str(otp_request.id),
        resend_count=otp_request.resend_count,
        resends_remaining=otp_request.max_resends - otp_request.resend_count,
        expires_at=otp_request.expires_at.isoformat(),
    )


@router.get(
    "/{otp_request_id}",
    response_model=OTPStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get OTP request status",
)
async def get_otp_status(
    otp_request_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OTPStatusResponse:
    otp_repo = OTPRepository(db)
    otp_request = await otp_repo.get_by_id(otp_request_id)

    if not otp_request or otp_request.user_id != current_user.id:
        raise OTPInvalidError("OTP request not found.")

    return OTPStatusResponse(
        otp_request_id=str(otp_request.id),
        status=otp_request.status.value,
        channel=otp_request.channel.value,
        purpose=otp_request.purpose,
        created_at=otp_request.created_at.isoformat(),
        expires_at=otp_request.expires_at.isoformat(),
        attempt_count=otp_request.attempt_count,
        max_attempts=otp_request.max_attempts,
        resend_count=otp_request.resend_count,
        max_resends=otp_request.max_resends,
        verified_at=otp_request.verified_at.isoformat() if otp_request.verified_at else None,
    )


def _mask(destination: str, channel: str) -> str:
    if channel == "sms" and len(destination) > 6:
        return f"{destination[:3]}***{destination[-3:]}"
    if channel == "email":
        parts = destination.split("@")
        if len(parts) == 2:
            n = parts[0]
            return f"{n[:2]}{'*'*(len(n)-2)}@{parts[1]}"
    return "***"
