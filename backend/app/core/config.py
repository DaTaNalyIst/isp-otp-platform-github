"""
Application configuration — all settings from environment variables.
Uses Pydantic v2 BaseSettings for validation and type safety.
"""
from __future__ import annotations

import secrets
from functools import lru_cache
from typing import List, Optional

from pydantic import AnyHttpUrl, EmailStr, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────
    APP_NAME: str = "ISP OTP Platform"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "production"           # "development" | "staging" | "production"
    DEBUG: bool = False
    SECRET_KEY: str = secrets.token_urlsafe(64)
    ALLOWED_HOSTS: List[str] = ["*"]

    # ── Database ──────────────────────────────────────────────
    DATABASE_URL: str                     # postgresql+asyncpg://user:pass@host/db
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 40

    # ── Redis ─────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_OTP_DB: int = 1                 # separate DB for OTP data
    REDIS_RATE_LIMIT_DB: int = 2          # separate DB for rate limits
    REDIS_SESSION_DB: int = 3             # separate DB for sessions

    # ── JWT ───────────────────────────────────────────────────
    JWT_SECRET_KEY: str = secrets.token_urlsafe(64)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "isp-otp-platform"
    JWT_AUDIENCE: str = "isp-otp-clients"

    # ── OTP ───────────────────────────────────────────────────
    OTP_DEFAULT_LENGTH: int = 6
    OTP_EXPIRY_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5
    OTP_MAX_RESENDS: int = 3
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_BCRYPT_ROUNDS: int = 12

    # ── Rate Limiting ─────────────────────────────────────────
    RATE_LIMIT_OTP_GENERATE_PER_HOUR: int = 10
    RATE_LIMIT_OTP_VERIFY_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 5
    RATE_LIMIT_API_PER_MINUTE: int = 60

    # ── Account Lockout ───────────────────────────────────────
    LOCKOUT_THRESHOLD: int = 5            # failed attempts before lockout
    LOCKOUT_DURATION_MINUTES: int = 30
    LOCKOUT_PROGRESSIVE: bool = True      # exponential backoff on repeated lockouts

    # ── Security ─────────────────────────────────────────────
    BCRYPT_ROUNDS: int = 12
    MIN_PASSWORD_LENGTH: int = 12
    REQUIRE_SPECIAL_CHARS: bool = True
    SESSION_COOKIE_SECURE: bool = True
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Strict"
    CORS_ORIGINS: List[str] = []
    CORS_ALLOW_CREDENTIALS: bool = True
    TRUSTED_DEVICE_DAYS: int = 30

    # ── SMS Providers ─────────────────────────────────────────
    SMS_PROVIDER: str = "twilio"          # "twilio" | "africas_talking" | "infobip" | "vonage"

    # Twilio
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_FROM_NUMBER: Optional[str] = None
    TWILIO_MESSAGING_SERVICE_SID: Optional[str] = None

    # Africa's Talking
    AT_API_KEY: Optional[str] = None
    AT_USERNAME: Optional[str] = None
    AT_FROM_NUMBER: Optional[str] = None
    AT_SANDBOX: bool = False

    # Infobip
    INFOBIP_API_KEY: Optional[str] = None
    INFOBIP_BASE_URL: Optional[str] = None
    INFOBIP_FROM_NUMBER: Optional[str] = None

    # Vonage
    VONAGE_API_KEY: Optional[str] = None
    VONAGE_API_SECRET: Optional[str] = None
    VONAGE_FROM_NUMBER: Optional[str] = None

    # ── Email Providers ───────────────────────────────────────
    EMAIL_PROVIDER: str = "ses"           # "smtp" | "ses" | "sendgrid" | "mailgun"
    EMAIL_FROM_ADDRESS: EmailStr = "noreply@ispotp.com"
    EMAIL_FROM_NAME: str = "ISP OTP Platform"

    # SMTP
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_TLS: bool = True

    # Amazon SES
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: str = "us-east-1"
    SES_CONFIGURATION_SET: Optional[str] = None

    # SendGrid
    SENDGRID_API_KEY: Optional[str] = None

    # Mailgun
    MAILGUN_API_KEY: Optional[str] = None
    MAILGUN_DOMAIN: Optional[str] = None

    # ── AWS ───────────────────────────────────────────────────
    AWS_S3_BUCKET: Optional[str] = None
    AWS_CLOUDWATCH_LOG_GROUP: Optional[str] = None

    # ── Monitoring ────────────────────────────────────────────
    PROMETHEUS_ENABLED: bool = True
    SENTRY_DSN: Optional[str] = None
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"             # "json" | "text"

    # ── GeoIP ────────────────────────────────────────────────
    GEOIP_DB_PATH: Optional[str] = None  # MaxMind GeoLite2-City.mmdb
    GEOIP_ENABLED: bool = False

    # ── Feature Flags ─────────────────────────────────────────
    FEATURE_TOTP_ENABLED: bool = True
    FEATURE_BIOMETRIC_ENABLED: bool = True
    FEATURE_TRUSTED_DEVICES_ENABLED: bool = True
    FEATURE_GEO_TRACKING_ENABLED: bool = False

    # ── Frontend ──────────────────────────────────────────────
    FRONTEND_URL: str = "https://portal.ispotp.com"
    ADMIN_URL: str = "https://admin.ispotp.com"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
