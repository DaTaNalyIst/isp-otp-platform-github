"""OTP Pydantic schemas — re-exported from auth module."""
from app.schemas.auth import (
    OTPGenerateRequest,
    OTPGenerateResponse,
    OTPResendRequest,
    OTPResendResponse,
    OTPStatusResponse,
    OTPVerifyRequest,
    OTPVerifyResponse,
)
__all__ = [
    "OTPGenerateRequest", "OTPGenerateResponse",
    "OTPResendRequest", "OTPResendResponse",
    "OTPStatusResponse", "OTPVerifyRequest", "OTPVerifyResponse",
]
