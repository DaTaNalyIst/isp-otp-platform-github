"""
Security utilities — hashing, JWT, token generation, device fingerprinting.
All cryptographic operations centralised here.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# ──────────────────────────────────────────────────────────────
# PASSWORD HASHING
# ──────────────────────────────────────────────────────────────

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=settings.BCRYPT_ROUNDS,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password against its bcrypt hash (constant-time)."""
    return pwd_context.verify(plain, hashed)


# ──────────────────────────────────────────────────────────────
# OTP HASHING  (bcrypt — timing-attack resistant)
# ──────────────────────────────────────────────────────────────

def hash_otp(otp: str) -> str:
    """
    Hash an OTP using bcrypt.
    We use a lower round count than passwords because:
    - OTPs are already short-lived (10 min)
    - Verification must be fast (<100ms) for good UX
    """
    rounds = settings.OTP_BCRYPT_ROUNDS
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(otp.encode(), salt).decode()


def verify_otp_hash(plain: str, hashed: str) -> bool:
    """Verify an OTP against its bcrypt hash (constant-time)."""
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except Exception:
        return False


# ──────────────────────────────────────────────────────────────
# SECURE TOKEN HASHING  (SHA-256 for fast tokens like API keys)
# ──────────────────────────────────────────────────────────────

def hash_token(token: str) -> str:
    """
    SHA-256 hash of a token for DB storage.
    Used for: refresh tokens, API keys, trust tokens.
    NOT for passwords or OTPs (use bcrypt for those).
    """
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    """Timing-safe string comparison."""
    return hmac.compare_digest(a.encode(), b.encode())


# ──────────────────────────────────────────────────────────────
# OTP GENERATION
# ──────────────────────────────────────────────────────────────

NUMERIC_CHARS = string.digits
ALPHANUMERIC_CHARS = string.ascii_uppercase + string.digits


def generate_otp(otp_type: str) -> str:
    """
    Cryptographically secure OTP generation.
    Uses secrets module (OS-level CSPRNG).
    """
    config = {
        "numeric_4":      (4,  NUMERIC_CHARS),
        "numeric_6":      (6,  NUMERIC_CHARS),
        "numeric_8":      (8,  NUMERIC_CHARS),
        "alphanumeric_6": (6,  ALPHANUMERIC_CHARS),
        "alphanumeric_8": (8,  ALPHANUMERIC_CHARS),
    }
    length, charset = config.get(otp_type, (6, NUMERIC_CHARS))
    return "".join(secrets.choice(charset) for _ in range(length))


# ──────────────────────────────────────────────────────────────
# JWT
# ──────────────────────────────────────────────────────────────

def create_access_token(
    subject: str,
    role: str,
    extra_claims: Optional[Dict[str, Any]] = None,
    expires_delta: Optional[timedelta] = None,
) -> tuple[str, str, datetime]:
    """
    Create a signed JWT access token.

    Returns: (token, jti, expires_at)
    """
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    jti = str(uuid.uuid4())

    claims = {
        "sub": subject,
        "jti": jti,
        "iat": now,
        "exp": expire,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "role": role,
        "type": "access",
    }
    if extra_claims:
        claims.update(extra_claims)

    token = jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def create_refresh_token() -> tuple[str, str]:
    """
    Generate a cryptographically secure refresh token.
    Returns: (plaintext_token, token_hash)
    The plaintext is sent to client; hash is stored in DB.
    """
    token = secrets.token_urlsafe(64)
    return token, hash_token(token)


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decode and validate a JWT access token.
    Raises JWTError on invalid/expired tokens.
    """
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        audience=settings.JWT_AUDIENCE,
        issuer=settings.JWT_ISSUER,
    )


# ──────────────────────────────────────────────────────────────
# API KEY GENERATION
# ──────────────────────────────────────────────────────────────

def generate_api_key() -> tuple[str, str, str]:
    """
    Generate a prefixed API key.
    Format: isp_<random_64_chars>
    Returns: (full_key, prefix_for_display, hash_for_storage)
    """
    raw = secrets.token_urlsafe(48)
    full_key = f"isp_{raw}"
    prefix = full_key[:12]  # "isp_XXXXXXXX"
    return full_key, prefix, hash_token(full_key)


# ──────────────────────────────────────────────────────────────
# DEVICE FINGERPRINTING
# ──────────────────────────────────────────────────────────────

def compute_device_fingerprint(components: Dict[str, str]) -> str:
    """
    Deterministic device fingerprint from stable browser/device attributes.
    Components should include: user_agent, screen_resolution, timezone,
    language, platform, canvas_hash (for web).
    """
    # Sort keys for determinism
    canonical = "|".join(
        f"{k}:{v}" for k, v in sorted(components.items()) if v
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def compute_context_hash(user_id: str, purpose: str, device_fingerprint: str) -> str:
    """
    Bind an OTP to a specific context — prevents replay across
    different purposes or devices.
    """
    raw = f"{user_id}:{purpose}:{device_fingerprint}"
    return hashlib.sha256(raw.encode()).hexdigest()


# ──────────────────────────────────────────────────────────────
# TRUST TOKEN
# ──────────────────────────────────────────────────────────────

def generate_trust_token() -> tuple[str, str]:
    """
    Generate a device trust token (like 'remember this device').
    Returns: (plaintext, hash)
    """
    token = secrets.token_urlsafe(48)
    return token, hash_token(token)


# ──────────────────────────────────────────────────────────────
# TICKET / ID GENERATION
# ──────────────────────────────────────────────────────────────

def generate_ticket_number() -> str:
    """Human-readable support ticket number: TKT-YYYYMM-XXXXX"""
    now = datetime.now(timezone.utc)
    suffix = secrets.token_hex(3).upper()
    return f"TKT-{now.year}{now.month:02d}-{suffix}"


def generate_customer_id() -> str:
    """Generate ISP customer account number: ISP-XXXXXXXX"""
    return f"ISP-{secrets.token_hex(4).upper()}"
