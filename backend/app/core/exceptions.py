"""
Domain-specific exceptions.
Structured hierarchy for clean error handling across layers.
"""
from typing import Optional


class ISPOTPBaseError(Exception):
    """Base exception for all platform errors."""
    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, **kwargs):
        super().__init__(message)
        self.message = message
        self.details = kwargs


# ── Authentication ────────────────────────────────────────────

class AuthenticationError(ISPOTPBaseError):
    status_code = 401
    error_code = "AUTHENTICATION_FAILED"


class AuthorizationError(ISPOTPBaseError):
    status_code = 403
    error_code = "FORBIDDEN"


class TokenExpiredError(AuthenticationError):
    error_code = "TOKEN_EXPIRED"


class TokenInvalidError(AuthenticationError):
    error_code = "TOKEN_INVALID"


class TokenRevokedError(AuthenticationError):
    error_code = "TOKEN_REVOKED"


# ── OTP ───────────────────────────────────────────────────────

class OTPBaseError(ISPOTPBaseError):
    status_code = 422
    error_code = "OTP_ERROR"


class OTPInvalidError(OTPBaseError):
    error_code = "OTP_INVALID"


class OTPExpiredError(OTPBaseError):
    error_code = "OTP_EXPIRED"
    status_code = 410


class OTPMaxAttemptsError(OTPBaseError):
    error_code = "OTP_MAX_ATTEMPTS"
    status_code = 429


class OTPResendLimitError(OTPBaseError):
    error_code = "OTP_RESEND_LIMIT"
    status_code = 429


class OTPRateLimitError(OTPBaseError):
    error_code = "OTP_RATE_LIMIT"
    status_code = 429

    def __init__(self, message: str, retry_after: int = 60, **kwargs):
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


# ── User ──────────────────────────────────────────────────────

class UserNotFoundError(ISPOTPBaseError):
    status_code = 404
    error_code = "USER_NOT_FOUND"


class UserAlreadyExistsError(ISPOTPBaseError):
    status_code = 409
    error_code = "USER_EXISTS"


class UserLockedOutError(ISPOTPBaseError):
    status_code = 423
    error_code = "USER_LOCKED_OUT"

    def __init__(self, message: str, locked_until: Optional[str] = None, **kwargs):
        super().__init__(message, **kwargs)
        self.locked_until = locked_until


class UserSuspendedError(ISPOTPBaseError):
    status_code = 403
    error_code = "USER_SUSPENDED"


class UserNotVerifiedError(ISPOTPBaseError):
    status_code = 403
    error_code = "USER_NOT_VERIFIED"


# ── Validation ────────────────────────────────────────────────

class ValidationError(ISPOTPBaseError):
    status_code = 422
    error_code = "VALIDATION_ERROR"


class PhoneNumberInvalidError(ValidationError):
    error_code = "PHONE_INVALID"


class PasswordPolicyError(ValidationError):
    error_code = "PASSWORD_POLICY_VIOLATION"


# ── Rate Limiting ─────────────────────────────────────────────

class RateLimitExceededError(ISPOTPBaseError):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"

    def __init__(self, message: str, retry_after: int = 60, **kwargs):
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


# ── Provider ──────────────────────────────────────────────────

class SMSProviderError(ISPOTPBaseError):
    status_code = 503
    error_code = "SMS_PROVIDER_ERROR"


class EmailProviderError(ISPOTPBaseError):
    status_code = 503
    error_code = "EMAIL_PROVIDER_ERROR"


class ProviderUnavailableError(ISPOTPBaseError):
    status_code = 503
    error_code = "PROVIDER_UNAVAILABLE"


# ── Device ────────────────────────────────────────────────────

class DeviceNotTrustedError(ISPOTPBaseError):
    status_code = 403
    error_code = "DEVICE_NOT_TRUSTED"


class DeviceBlockedError(ISPOTPBaseError):
    status_code = 403
    error_code = "DEVICE_BLOCKED"
