"""
ISP OTP Platform — Core Database Models
Domain: Identity & Access Management
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, ForeignKey,
    Index, Integer, Numeric, String, Text, UniqueConstraint,
    func, text
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, INET
from sqlalchemy.orm import relationship, Mapped

from app.db.base import Base


# ──────────────────────────────────────────────────────────────
# ENUMERATIONS
# ──────────────────────────────────────────────────────────────

import enum as py_enum


class UserRole(str, py_enum.Enum):
    CUSTOMER = "customer"
    TECHNICIAN = "technician"
    STAFF = "staff"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


class UserStatus(str, py_enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"
    LOCKED = "locked"


class OTPType(str, py_enum.Enum):
    NUMERIC_4 = "numeric_4"
    NUMERIC_6 = "numeric_6"
    NUMERIC_8 = "numeric_8"
    ALPHANUMERIC_6 = "alphanumeric_6"
    ALPHANUMERIC_8 = "alphanumeric_8"


class OTPChannel(str, py_enum.Enum):
    SMS = "sms"
    EMAIL = "email"
    AUTHENTICATOR = "authenticator"


class OTPStatus(str, py_enum.Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    EXPIRED = "expired"
    REVOKED = "revoked"
    FAILED = "failed"


class DeviceStatus(str, py_enum.Enum):
    TRUSTED = "trusted"
    UNTRUSTED = "untrusted"
    BLOCKED = "blocked"


class SMSStatus(str, py_enum.Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    UNDELIVERED = "undelivered"


class EmailStatus(str, py_enum.Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    BOUNCED = "bounced"
    FAILED = "failed"
    SPAM = "spam"


class AuditAction(str, py_enum.Enum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    OTP_GENERATE = "otp_generate"
    OTP_VERIFY = "otp_verify"
    OTP_FAIL = "otp_fail"
    LOCKOUT = "lockout"
    UNLOCK = "unlock"
    PERMISSION_CHANGE = "permission_change"
    SETTINGS_CHANGE = "settings_change"
    API_KEY_CREATE = "api_key_create"
    API_KEY_REVOKE = "api_key_revoke"


# ──────────────────────────────────────────────────────────────
# MIXIN: timestamps + soft delete
# ──────────────────────────────────────────────────────────────

class TimestampMixin:
    created_at: Mapped[datetime] = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


class SoftDeleteMixin:
    deleted_at: Mapped[Optional[datetime]] = Column(
        DateTime(timezone=True), nullable=True, index=True
    )
    is_deleted: Mapped[bool] = Column(Boolean, default=False, nullable=False, index=True)


# ──────────────────────────────────────────────────────────────
# ROLES & PERMISSIONS
# ──────────────────────────────────────────────────────────────

class Role(Base, TimestampMixin, SoftDeleteMixin):
    """RBAC role definition."""
    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = Column(String(64), nullable=False, unique=True)
    slug: Mapped[str] = Column(String(64), nullable=False, unique=True)
    description: Mapped[Optional[str]] = Column(Text)
    is_system: Mapped[bool] = Column(Boolean, default=False)  # system roles can't be deleted

    # Relationships
    permissions: Mapped[List["Permission"]] = relationship(
        "Permission", secondary="role_permissions", back_populates="roles"
    )
    users: Mapped[List["User"]] = relationship("User", back_populates="role")

    def __repr__(self) -> str:
        return f"<Role {self.slug}>"


class Permission(Base, TimestampMixin):
    """Fine-grained permission definition."""
    __tablename__ = "permissions"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    resource: Mapped[str] = Column(String(64), nullable=False)   # e.g. "users"
    action: Mapped[str] = Column(String(64), nullable=False)     # e.g. "read", "write"
    description: Mapped[Optional[str]] = Column(Text)

    roles: Mapped[List["Role"]] = relationship(
        "Role", secondary="role_permissions", back_populates="permissions"
    )

    __table_args__ = (
        UniqueConstraint("resource", "action", name="uq_permission_resource_action"),
        Index("ix_permissions_resource", "resource"),
    )


class RolePermission(Base):
    """M2M: Role ↔ Permission."""
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)
    granted_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now())
    granted_by: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


# ──────────────────────────────────────────────────────────────
# USERS
# ──────────────────────────────────────────────────────────────

class User(Base, TimestampMixin, SoftDeleteMixin):
    """
    Unified user model for all principals:
    customers, technicians, staff, admins.
    """
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = Column(String(255), nullable=False, unique=True, index=True)
    phone: Mapped[Optional[str]] = Column(String(20), nullable=True, index=True)
    username: Mapped[Optional[str]] = Column(String(64), nullable=True, unique=True, index=True)

    # Identity
    first_name: Mapped[str] = Column(String(128), nullable=False)
    last_name: Mapped[str] = Column(String(128), nullable=False)
    display_name: Mapped[Optional[str]] = Column(String(256))

    # Auth
    password_hash: Mapped[Optional[str]] = Column(String(256))  # null for SSO-only
    role_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[UserStatus] = Column(Enum(UserStatus), default=UserStatus.PENDING_VERIFICATION, nullable=False, index=True)

    # Verification
    email_verified: Mapped[bool] = Column(Boolean, default=False)
    phone_verified: Mapped[bool] = Column(Boolean, default=False)
    email_verified_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    phone_verified_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    # Security
    totp_secret: Mapped[Optional[str]] = Column(String(64))  # encrypted TOTP secret
    totp_enabled: Mapped[bool] = Column(Boolean, default=False)
    password_changed_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    force_password_change: Mapped[bool] = Column(Boolean, default=False)
    last_login_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    last_login_ip: Mapped[Optional[str]] = Column(String(45))  # IPv6 ready

    # ISP-specific
    customer_id: Mapped[Optional[str]] = Column(String(64), unique=True, index=True)  # ISP account number
    service_plan: Mapped[Optional[str]] = Column(String(64))
    service_area: Mapped[Optional[str]] = Column(String(128))

    # Metadata
    metadata: Mapped[Optional[dict]] = Column(JSONB, default=dict)
    avatar_url: Mapped[Optional[str]] = Column(Text)
    timezone: Mapped[str] = Column(String(64), default="UTC")
    language: Mapped[str] = Column(String(10), default="en")
    notification_prefs: Mapped[dict] = Column(JSONB, default=dict)

    # Relationships
    role: Mapped[Optional["Role"]] = relationship("Role", back_populates="users")
    otp_requests: Mapped[List["OTPRequest"]] = relationship("OTPRequest", back_populates="user")
    sessions: Mapped[List["Session"]] = relationship("Session", back_populates="user")
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship("RefreshToken", back_populates="user")
    devices: Mapped[List["Device"]] = relationship("Device", back_populates="user")
    trusted_devices: Mapped[List["TrustedDevice"]] = relationship("TrustedDevice", back_populates="user")
    api_keys: Mapped[List["APIKey"]] = relationship("APIKey", back_populates="user")
    audit_logs: Mapped[List["AuditLog"]] = relationship("AuditLog", back_populates="user")
    login_history: Mapped[List["LoginHistory"]] = relationship("LoginHistory", back_populates="user")
    failed_attempts: Mapped[List["FailedAttempt"]] = relationship("FailedAttempt", back_populates="user")
    lockouts: Mapped[List["Lockout"]] = relationship("Lockout", back_populates="user")
    notifications: Mapped[List["Notification"]] = relationship("Notification", back_populates="user")

    __table_args__ = (
        Index("ix_users_email_status", "email", "status"),
        Index("ix_users_phone_status", "phone", "status"),
        Index("ix_users_role_id_status", "role_id", "status"),
        Index("ix_users_customer_id", "customer_id"),
    )

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.status})>"


# ──────────────────────────────────────────────────────────────
# OTP CORE
# ──────────────────────────────────────────────────────────────

class OTPRequest(Base, TimestampMixin):
    """
    Tracks an OTP issuance event.
    One OTPRequest → one OTPCode (the actual hashed value).
    Separation allows analytics without exposing OTP data.
    """
    __tablename__ = "otp_requests"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)

    # OTP configuration
    otp_type: Mapped[OTPType] = Column(Enum(OTPType), nullable=False)
    channel: Mapped[OTPChannel] = Column(Enum(OTPChannel), nullable=False, index=True)
    status: Mapped[OTPStatus] = Column(Enum(OTPStatus), default=OTPStatus.PENDING, nullable=False, index=True)

    # Delivery target (stored, not hashed — needed for resend)
    destination: Mapped[str] = Column(String(255), nullable=False)  # masked in API responses

    # Context binding (prevents replay across contexts)
    purpose: Mapped[str] = Column(String(64), nullable=False)       # "login", "password_reset", "verify_email"
    context_hash: Mapped[Optional[str]] = Column(String(256))       # hash of (user_id+purpose+device_fp)

    # Security metadata
    ip_address: Mapped[Optional[str]] = Column(INET)
    user_agent: Mapped[Optional[str]] = Column(Text)
    device_fingerprint: Mapped[Optional[str]] = Column(String(256))

    # Lifecycle
    expires_at: Mapped[datetime] = Column(DateTime(timezone=True), nullable=False, index=True)
    verified_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    # Attempt tracking
    attempt_count: Mapped[int] = Column(Integer, default=0)
    max_attempts: Mapped[int] = Column(Integer, default=5)

    # Resend tracking
    resend_count: Mapped[int] = Column(Integer, default=0)
    max_resends: Mapped[int] = Column(Integer, default=3)
    last_resent_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    # Provider tracking
    provider_name: Mapped[Optional[str]] = Column(String(64))
    provider_message_id: Mapped[Optional[str]] = Column(String(256))

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="otp_requests")
    otp_code: Mapped[Optional["OTPCode"]] = relationship("OTPCode", back_populates="otp_request", uselist=False)
    sms_log: Mapped[Optional["SMSLog"]] = relationship("SMSLog", back_populates="otp_request", uselist=False)
    email_log: Mapped[Optional["EmailLog"]] = relationship("EmailLog", back_populates="otp_request", uselist=False)

    __table_args__ = (
        Index("ix_otp_requests_user_status", "user_id", "status"),
        Index("ix_otp_requests_expires_at", "expires_at"),
        Index("ix_otp_requests_purpose", "purpose"),
        Index("ix_otp_requests_user_purpose", "user_id", "purpose"),
    )


class OTPCode(Base):
    """
    Stores the hashed OTP value.
    NEVER stores plaintext.
    Separated from OTPRequest for clean data partitioning.
    """
    __tablename__ = "otp_codes"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    otp_request_id: Mapped[uuid.UUID] = Column(
        UUID(as_uuid=True),
        ForeignKey("otp_requests.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True
    )
    # Bcrypt hash of the OTP — bcrypt for timing-attack resistance
    code_hash: Mapped[str] = Column(String(256), nullable=False)
    created_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now())

    otp_request: Mapped["OTPRequest"] = relationship("OTPRequest", back_populates="otp_code")


# ──────────────────────────────────────────────────────────────
# SESSIONS & TOKENS
# ──────────────────────────────────────────────────────────────

class Session(Base, TimestampMixin):
    """
    Active user session backed by JWT.
    Sessions stored here for revocation capability.
    """
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)

    # JWT tracking
    jti: Mapped[str] = Column(String(256), unique=True, nullable=False, index=True)  # JWT ID claim

    # Context
    ip_address: Mapped[Optional[str]] = Column(INET)
    user_agent: Mapped[Optional[str]] = Column(Text)
    device_fingerprint: Mapped[Optional[str]] = Column(String(256))

    # Geo
    country_code: Mapped[Optional[str]] = Column(String(2))
    city: Mapped[Optional[str]] = Column(String(128))
    latitude: Mapped[Optional[float]] = Column(Numeric(10, 7))
    longitude: Mapped[Optional[float]] = Column(Numeric(10, 7))

    # Lifecycle
    expires_at: Mapped[datetime] = Column(DateTime(timezone=True), nullable=False, index=True)
    last_activity_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    is_active: Mapped[bool] = Column(Boolean, default=True, index=True)

    user: Mapped["User"] = relationship("User", back_populates="sessions")
    refresh_token: Mapped[Optional["RefreshToken"]] = relationship("RefreshToken", back_populates="session", uselist=False)

    __table_args__ = (
        Index("ix_sessions_user_active", "user_id", "is_active"),
        Index("ix_sessions_expires_at", "expires_at"),
        Index("ix_sessions_jti", "jti"),
    )


class RefreshToken(Base, TimestampMixin):
    """Rotating refresh tokens — each use invalidates and issues a new one."""
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=True)

    token_hash: Mapped[str] = Column(String(256), nullable=False, unique=True, index=True)
    family: Mapped[str] = Column(String(256), nullable=False, index=True)  # token rotation family
    generation: Mapped[int] = Column(Integer, default=1)  # increments on each rotation

    ip_address: Mapped[Optional[str]] = Column(INET)
    user_agent: Mapped[Optional[str]] = Column(Text)

    expires_at: Mapped[datetime] = Column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    is_revoked: Mapped[bool] = Column(Boolean, default=False, index=True)

    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")
    session: Mapped[Optional["Session"]] = relationship("Session", back_populates="refresh_token")


# ──────────────────────────────────────────────────────────────
# DEVICES
# ──────────────────────────────────────────────────────────────

class Device(Base, TimestampMixin):
    """Registered device with fingerprint for device binding."""
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # Identity
    device_name: Mapped[Optional[str]] = Column(String(256))
    device_type: Mapped[Optional[str]] = Column(String(64))     # "mobile", "desktop", "tablet"
    os: Mapped[Optional[str]] = Column(String(64))
    os_version: Mapped[Optional[str]] = Column(String(32))
    browser: Mapped[Optional[str]] = Column(String(64))
    browser_version: Mapped[Optional[str]] = Column(String(32))
    app_version: Mapped[Optional[str]] = Column(String(32))

    # Fingerprint (deterministic composite of stable device attributes)
    fingerprint: Mapped[str] = Column(String(256), nullable=False, index=True)
    fingerprint_components: Mapped[Optional[dict]] = Column(JSONB)  # raw components for analysis

    # Status
    status: Mapped[DeviceStatus] = Column(Enum(DeviceStatus), default=DeviceStatus.UNTRUSTED, nullable=False)
    last_seen_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    last_seen_ip: Mapped[Optional[str]] = Column(INET)

    # Push notifications
    push_token: Mapped[Optional[str]] = Column(Text)
    push_platform: Mapped[Optional[str]] = Column(String(16))  # "fcm", "apns"

    user: Mapped["User"] = relationship("User", back_populates="devices")
    trusted: Mapped[Optional["TrustedDevice"]] = relationship("TrustedDevice", back_populates="device", uselist=False)
    otp_requests: Mapped[List["OTPRequest"]] = relationship("OTPRequest", back_populates=None)

    __table_args__ = (
        UniqueConstraint("user_id", "fingerprint", name="uq_device_user_fingerprint"),
        Index("ix_devices_fingerprint", "fingerprint"),
    )


class TrustedDevice(Base, TimestampMixin):
    """Explicitly trusted devices that skip OTP for a configurable window."""
    __tablename__ = "trusted_devices"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)

    trust_token_hash: Mapped[str] = Column(String(256), unique=True, nullable=False)
    trusted_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now())
    trusted_until: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    trusted_by_ip: Mapped[Optional[str]] = Column(INET)
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    user: Mapped["User"] = relationship("User", back_populates="trusted_devices")
    device: Mapped["Device"] = relationship("Device", back_populates="trusted")

    __table_args__ = (
        UniqueConstraint("user_id", "device_id", name="uq_trusted_user_device"),
    )


# ──────────────────────────────────────────────────────────────
# API KEYS
# ──────────────────────────────────────────────────────────────

class APIKey(Base, TimestampMixin, SoftDeleteMixin):
    """API keys for service-to-service authentication."""
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    name: Mapped[str] = Column(String(128), nullable=False)
    key_prefix: Mapped[str] = Column(String(16), nullable=False)    # first 8 chars for display
    key_hash: Mapped[str] = Column(String(256), unique=True, nullable=False, index=True)

    scopes: Mapped[list] = Column(JSONB, default=list)             # ["otp:generate", "otp:verify"]
    allowed_ips: Mapped[list] = Column(JSONB, default=list)        # IP allowlist, empty = all
    rate_limit_per_minute: Mapped[int] = Column(Integer, default=60)

    expires_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    last_used_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    last_used_ip: Mapped[Optional[str]] = Column(INET)
    use_count: Mapped[int] = Column(Integer, default=0)

    is_active: Mapped[bool] = Column(Boolean, default=True, index=True)
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    user: Mapped["User"] = relationship("User", back_populates="api_keys")


# ──────────────────────────────────────────────────────────────
# LOGS & AUDIT
# ──────────────────────────────────────────────────────────────

class AuditLog(Base):
    """
    Immutable audit trail. Append-only.
    No updates or deletes allowed on this table.
    """
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # who performed the action

    action: Mapped[AuditAction] = Column(Enum(AuditAction), nullable=False, index=True)
    resource: Mapped[Optional[str]] = Column(String(64))           # "user", "otp", "session"
    resource_id: Mapped[Optional[str]] = Column(String(256))       # ID of affected resource

    # Context
    ip_address: Mapped[Optional[str]] = Column(INET)
    user_agent: Mapped[Optional[str]] = Column(Text)
    session_id: Mapped[Optional[str]] = Column(String(256))

    # Payload (diff for updates, request params for creates)
    changes: Mapped[Optional[dict]] = Column(JSONB)
    metadata: Mapped[Optional[dict]] = Column(JSONB)

    outcome: Mapped[str] = Column(String(16), nullable=False, index=True)  # "success", "failure"
    failure_reason: Mapped[Optional[str]] = Column(Text)

    created_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id], back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_logs_action_created", "action", "created_at"),
        Index("ix_audit_logs_resource", "resource", "resource_id"),
        Index("ix_audit_logs_user_action", "user_id", "action"),
    )


class SMSLog(Base, TimestampMixin):
    """Track every SMS delivery attempt."""
    __tablename__ = "sms_logs"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    otp_request_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("otp_requests.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    provider: Mapped[str] = Column(String(64), nullable=False, index=True)
    to_number: Mapped[str] = Column(String(20), nullable=False, index=True)
    from_number: Mapped[Optional[str]] = Column(String(20))

    message_preview: Mapped[Optional[str]] = Column(String(50))  # "Your OTP is: [REDACTED]"
    message_length: Mapped[Optional[int]] = Column(Integer)
    segment_count: Mapped[int] = Column(Integer, default=1)

    status: Mapped[SMSStatus] = Column(Enum(SMSStatus), nullable=False, index=True)
    provider_message_id: Mapped[Optional[str]] = Column(String(256))
    provider_status: Mapped[Optional[str]] = Column(String(64))
    provider_error: Mapped[Optional[str]] = Column(Text)

    sent_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    delivered_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    failed_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    cost_units: Mapped[Optional[float]] = Column(Numeric(10, 6))  # provider cost units
    cost_currency: Mapped[Optional[str]] = Column(String(8))

    otp_request: Mapped[Optional["OTPRequest"]] = relationship("OTPRequest", back_populates="sms_log")

    __table_args__ = (
        Index("ix_sms_logs_status_created", "status", "created_at"),
    )


class EmailLog(Base, TimestampMixin):
    """Track every email delivery attempt."""
    __tablename__ = "email_logs"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    otp_request_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("otp_requests.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    provider: Mapped[str] = Column(String(64), nullable=False, index=True)
    to_address: Mapped[str] = Column(String(255), nullable=False, index=True)
    from_address: Mapped[str] = Column(String(255), nullable=False)
    subject: Mapped[str] = Column(String(512), nullable=False)
    template_name: Mapped[Optional[str]] = Column(String(128))

    status: Mapped[EmailStatus] = Column(Enum(EmailStatus), nullable=False, index=True)
    provider_message_id: Mapped[Optional[str]] = Column(String(256))
    provider_status: Mapped[Optional[str]] = Column(String(64))
    provider_error: Mapped[Optional[str]] = Column(Text)

    sent_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    delivered_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    opened_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    bounced_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    otp_request: Mapped[Optional["OTPRequest"]] = relationship("OTPRequest", back_populates="email_log")

    __table_args__ = (
        Index("ix_email_logs_status_created", "status", "created_at"),
    )


class LoginHistory(Base):
    """Track every login event for anomaly detection."""
    __tablename__ = "login_history"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    login_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    ip_address: Mapped[Optional[str]] = Column(INET)
    user_agent: Mapped[Optional[str]] = Column(Text)
    device_fingerprint: Mapped[Optional[str]] = Column(String(256))

    country_code: Mapped[Optional[str]] = Column(String(2))
    city: Mapped[Optional[str]] = Column(String(128))

    method: Mapped[str] = Column(String(32))   # "otp_sms", "otp_email", "totp", "api_key"
    success: Mapped[bool] = Column(Boolean, nullable=False, index=True)
    failure_reason: Mapped[Optional[str]] = Column(String(256))

    session_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="login_history")

    __table_args__ = (
        Index("ix_login_history_user_login_at", "user_id", "login_at"),
        Index("ix_login_history_ip", "ip_address"),
    )


class FailedAttempt(Base):
    """Track failed auth attempts for rate limiting and lockout."""
    __tablename__ = "failed_attempts"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)

    attempt_type: Mapped[str] = Column(String(32), nullable=False)  # "otp", "password", "api_key"
    identifier: Mapped[str] = Column(String(256), nullable=False, index=True)  # email or phone
    ip_address: Mapped[Optional[str]] = Column(INET, index=True)
    user_agent: Mapped[Optional[str]] = Column(Text)
    device_fingerprint: Mapped[Optional[str]] = Column(String(256))

    attempted_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    reason: Mapped[Optional[str]] = Column(String(256))

    user: Mapped[Optional["User"]] = relationship("User", back_populates="failed_attempts")

    __table_args__ = (
        Index("ix_failed_attempts_user_type", "user_id", "attempt_type"),
        Index("ix_failed_attempts_ip_type", "ip_address", "attempt_type"),
        Index("ix_failed_attempts_attempted_at", "attempted_at"),
    )


class Lockout(Base, TimestampMixin):
    """Account lockout record with unlock mechanism."""
    __tablename__ = "lockouts"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    reason: Mapped[str] = Column(String(256), nullable=False)
    lockout_type: Mapped[str] = Column(String(32), nullable=False)  # "otp_failure", "password_failure", "suspicious"

    locked_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    unlocked_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    unlocked_by: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    is_active: Mapped[bool] = Column(Boolean, default=True, index=True)
    trigger_ip: Mapped[Optional[str]] = Column(INET)

    user: Mapped["User"] = relationship("User", back_populates="lockouts")

    __table_args__ = (
        Index("ix_lockouts_user_active", "user_id", "is_active"),
    )


# ──────────────────────────────────────────────────────────────
# SETTINGS & NOTIFICATIONS
# ──────────────────────────────────────────────────────────────

class SystemSetting(Base, TimestampMixin):
    """Key-value system configuration with typed values."""
    __tablename__ = "system_settings"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = Column(String(128), unique=True, nullable=False, index=True)
    value: Mapped[Optional[str]] = Column(Text)
    value_type: Mapped[str] = Column(String(16), default="string")  # "string", "int", "bool", "json"
    description: Mapped[Optional[str]] = Column(Text)
    is_sensitive: Mapped[bool] = Column(Boolean, default=False)  # mask in API responses
    category: Mapped[Optional[str]] = Column(String(64), index=True)

    updated_by: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class Notification(Base, TimestampMixin):
    """In-app notifications for users."""
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    title: Mapped[str] = Column(String(256), nullable=False)
    body: Mapped[str] = Column(Text, nullable=False)
    category: Mapped[str] = Column(String(64), nullable=False)  # "security", "system", "otp", "account"
    data: Mapped[Optional[dict]] = Column(JSONB)

    read_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    sent_via_push: Mapped[bool] = Column(Boolean, default=False)
    push_sent_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    is_read: Mapped[bool] = Column(Boolean, default=False, index=True)

    user: Mapped["User"] = relationship("User", back_populates="notifications")

    __table_args__ = (
        Index("ix_notifications_user_unread", "user_id", "is_read"),
    )


class SupportTicket(Base, TimestampMixin):
    """Customer support ticket system."""
    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    ticket_number: Mapped[str] = Column(String(32), unique=True, nullable=False)
    subject: Mapped[str] = Column(String(512), nullable=False)
    description: Mapped[str] = Column(Text, nullable=False)
    category: Mapped[str] = Column(String(64), nullable=False)

    status: Mapped[str] = Column(String(32), default="open", index=True)  # "open", "in_progress", "resolved", "closed"
    priority: Mapped[str] = Column(String(16), default="medium")  # "low", "medium", "high", "critical"

    resolved_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    closed_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))

    metadata: Mapped[Optional[dict]] = Column(JSONB)


class SystemEvent(Base):
    """Platform-level events for monitoring and alerting."""
    __tablename__ = "system_events"

    id: Mapped[uuid.UUID] = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = Column(String(64), nullable=False, index=True)
    severity: Mapped[str] = Column(String(16), nullable=False, index=True)  # "info", "warning", "error", "critical"
    source: Mapped[str] = Column(String(128), nullable=False)     # service or component name
    message: Mapped[str] = Column(Text, nullable=False)
    data: Mapped[Optional[dict]] = Column(JSONB)

    created_at: Mapped[datetime] = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    acknowledged_at: Mapped[Optional[datetime]] = Column(DateTime(timezone=True))
    acknowledged_by: Mapped[Optional[uuid.UUID]] = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (
        Index("ix_system_events_type_severity", "event_type", "severity"),
        Index("ix_system_events_created_at", "created_at"),
    )
