"""
Pydantic v2 schemas — Auth & OTP request/response models.
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator
import re


# ──────────────────────────────────────────────────────────────
# AUTH SCHEMAS
# ──────────────────────────────────────────────────────────────

class LoginInitiateRequest(BaseModel):
    identifier: str = Field(
        ...,
        description="Email address or phone number",
        examples=["user@example.com", "+254712345678"],
    )
    password: str = Field(..., min_length=1, max_length=256)
    channel: str = Field(
        default="sms",
        description="OTP delivery channel",
        pattern="^(sms|email)$",
    )

    @field_validator("identifier")
    @classmethod
    def validate_identifier(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            raise ValueError("Identifier cannot be empty.")
        return v


class LoginInitiateResponse(BaseModel):
    otp_request_id: str
    channel: str
    destination: str = Field(..., description="Masked delivery destination")
    expires_in_seconds: int
    max_attempts: int
    message: str = "OTP sent successfully."


class LoginVerifyRequest(BaseModel):
    otp_request_id: str = Field(..., description="ID from login initiate response")
    otp_code: str = Field(..., min_length=4, max_length=8, description="OTP received via SMS/Email")
    user_id: str = Field(..., description="User ID")

    @field_validator("otp_code")
    @classmethod
    def validate_otp_code(cls, v: str) -> str:
        v = v.strip()
        if not v.isalnum():
            raise ValueError("OTP must be alphanumeric.")
        return v.upper()


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int = Field(..., description="Access token lifetime in seconds")
    user_id: str
    role: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class LogoutRequest(BaseModel):
    jti: str = Field(..., description="JWT ID claim from access token")
    refresh_token: Optional[str] = None


# ──────────────────────────────────────────────────────────────
# OTP SCHEMAS
# ──────────────────────────────────────────────────────────────

class OTPGenerateRequest(BaseModel):
    channel: str = Field(..., pattern="^(sms|email|authenticator)$")
    purpose: str = Field(..., min_length=1, max_length=64, description="e.g. 'login', 'password_reset'")
    otp_type: Optional[str] = Field(
        default="numeric_6",
        pattern="^(numeric_4|numeric_6|numeric_8|alphanumeric_6|alphanumeric_8)$",
    )


class OTPGenerateResponse(BaseModel):
    otp_request_id: str
    channel: str
    destination: str
    expires_at: str
    expires_in_seconds: int
    message: str = "OTP generated and sent."


class OTPVerifyRequest(BaseModel):
    otp_request_id: str
    otp_code: str = Field(..., min_length=4, max_length=8)

    @field_validator("otp_code")
    @classmethod
    def strip_otp(cls, v: str) -> str:
        return v.strip().upper()


class OTPVerifyResponse(BaseModel):
    verified: bool
    otp_request_id: str
    purpose: str
    verified_at: str


class OTPResendRequest(BaseModel):
    otp_request_id: str


class OTPResendResponse(BaseModel):
    otp_request_id: str
    resend_count: int
    resends_remaining: int
    expires_at: str
    message: str = "OTP resent."


class OTPStatusResponse(BaseModel):
    otp_request_id: str
    status: str
    channel: str
    purpose: str
    created_at: str
    expires_at: str
    attempt_count: int
    max_attempts: int
    resend_count: int
    max_resends: int
    verified_at: Optional[str] = None


# ──────────────────────────────────────────────────────────────
# USER SCHEMAS
# ──────────────────────────────────────────────────────────────

class UserBase(BaseModel):
    email: str = Field(..., description="Email address")
    phone: Optional[str] = Field(None, description="E.164 phone number")
    first_name: str = Field(..., min_length=1, max_length=128)
    last_name: str = Field(..., min_length=1, max_length=128)
    timezone: str = Field(default="UTC")
    language: str = Field(default="en")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$", v):
            raise ValueError("Invalid email address.")
        return v

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not re.match(r"^\+[1-9]\d{6,14}$", v):
            raise ValueError("Phone must be in E.164 format, e.g. +254712345678")
        return v


class UserCreateRequest(UserBase):
    password: str = Field(..., min_length=12, max_length=256)
    role_slug: Optional[str] = Field(default="customer")

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter.")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter.")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit.")
        if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", v):
            raise ValueError("Password must contain at least one special character.")
        return v


class UserResponse(UserBase):
    id: str
    status: str
    role: Optional[str] = None
    email_verified: bool
    phone_verified: bool
    customer_id: Optional[str] = None
    created_at: str
    last_login_at: Optional[str] = None

    model_config = {"from_attributes": True}


class UserUpdateRequest(BaseModel):
    first_name: Optional[str] = Field(None, min_length=1, max_length=128)
    last_name: Optional[str] = Field(None, min_length=1, max_length=128)
    phone: Optional[str] = None
    timezone: Optional[str] = None
    language: Optional[str] = None
    notification_prefs: Optional[dict] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=12)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self) -> "ChangePasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    pages: int


class ErrorResponse(BaseModel):
    error: dict = Field(..., description="Structured error object")
