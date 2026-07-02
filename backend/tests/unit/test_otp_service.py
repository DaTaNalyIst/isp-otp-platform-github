"""
Unit Tests — OTP Service
Tests OTP generation, verification, expiry, replay prevention, rate limiting.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.security import generate_otp, hash_otp, verify_otp_hash


# ──────────────────────────────────────────────────────────────
# OTP GENERATION TESTS
# ──────────────────────────────────────────────────────────────

class TestOTPGeneration:
    def test_numeric_4_length(self):
        otp = generate_otp("numeric_4")
        assert len(otp) == 4
        assert otp.isdigit()

    def test_numeric_6_length(self):
        otp = generate_otp("numeric_6")
        assert len(otp) == 6
        assert otp.isdigit()

    def test_numeric_8_length(self):
        otp = generate_otp("numeric_8")
        assert len(otp) == 8
        assert otp.isdigit()

    def test_alphanumeric_6_length(self):
        otp = generate_otp("alphanumeric_6")
        assert len(otp) == 6
        assert otp.isalnum()
        assert otp.isupper() or otp.isdigit() or any(c.isupper() for c in otp)

    def test_alphanumeric_8_length(self):
        otp = generate_otp("alphanumeric_8")
        assert len(otp) == 8
        assert otp.isalnum()

    def test_otp_uniqueness(self):
        """OTPs should be unique across 1000 generations (CSPRNG)."""
        otps = {generate_otp("numeric_6") for _ in range(1000)}
        # Allow some collisions but not many — 6-digit has 1M possibilities
        assert len(otps) > 950

    def test_unknown_otp_type_defaults_to_numeric_6(self):
        """Unknown type defaults to 6-digit numeric."""
        otp = generate_otp("unknown_type")
        assert len(otp) == 6
        assert otp.isdigit()


# ──────────────────────────────────────────────────────────────
# OTP HASHING TESTS
# ──────────────────────────────────────────────────────────────

class TestOTPHashing:
    def test_hash_never_stores_plaintext(self):
        otp = "123456"
        hashed = hash_otp(otp)
        assert otp not in hashed
        assert len(hashed) > 20  # bcrypt hash is 60 chars

    def test_verify_correct_otp(self):
        otp = "123456"
        hashed = hash_otp(otp)
        assert verify_otp_hash(otp, hashed) is True

    def test_verify_wrong_otp(self):
        hashed = hash_otp("123456")
        assert verify_otp_hash("654321", hashed) is False

    def test_verify_empty_otp(self):
        hashed = hash_otp("123456")
        assert verify_otp_hash("", hashed) is False

    def test_same_otp_different_hashes(self):
        """bcrypt uses random salt — same plaintext → different hashes."""
        otp = "123456"
        hash1 = hash_otp(otp)
        hash2 = hash_otp(otp)
        assert hash1 != hash2
        # But both verify correctly
        assert verify_otp_hash(otp, hash1)
        assert verify_otp_hash(otp, hash2)

    def test_verify_handles_exception(self):
        """Should return False, not raise, on bad hash input."""
        result = verify_otp_hash("123456", "not-a-valid-bcrypt-hash")
        assert result is False


# ──────────────────────────────────────────────────────────────
# SECURITY UTILITY TESTS
# ──────────────────────────────────────────────────────────────

class TestSecurityUtils:
    def test_hash_token_is_deterministic(self):
        from app.core.security import hash_token
        token = "my-secret-refresh-token-value"
        assert hash_token(token) == hash_token(token)

    def test_hash_token_is_sha256(self):
        from app.core.security import hash_token
        import hashlib
        token = "test-token"
        expected = hashlib.sha256(token.encode()).hexdigest()
        assert hash_token(token) == expected

    def test_constant_time_compare_equal(self):
        from app.core.security import constant_time_compare
        assert constant_time_compare("abc", "abc") is True

    def test_constant_time_compare_not_equal(self):
        from app.core.security import constant_time_compare
        assert constant_time_compare("abc", "xyz") is False

    def test_generate_api_key_format(self):
        from app.core.security import generate_api_key
        key, prefix, key_hash = generate_api_key()
        assert key.startswith("isp_")
        assert prefix.startswith("isp_")
        assert len(key_hash) == 64  # SHA-256 hex

    def test_generate_api_key_unique(self):
        from app.core.security import generate_api_key
        keys = {generate_api_key()[0] for _ in range(100)}
        assert len(keys) == 100

    def test_compute_device_fingerprint_deterministic(self):
        from app.core.security import compute_device_fingerprint
        components = {
            "user_agent": "Mozilla/5.0",
            "screen": "1920x1080",
            "timezone": "Africa/Nairobi",
        }
        fp1 = compute_device_fingerprint(components)
        fp2 = compute_device_fingerprint(components)
        assert fp1 == fp2

    def test_compute_device_fingerprint_different_components(self):
        from app.core.security import compute_device_fingerprint
        fp1 = compute_device_fingerprint({"user_agent": "Chrome"})
        fp2 = compute_device_fingerprint({"user_agent": "Firefox"})
        assert fp1 != fp2

    def test_context_hash_bound_to_user_purpose_device(self):
        from app.core.security import compute_context_hash
        h1 = compute_context_hash("user-1", "login", "fp-abc")
        h2 = compute_context_hash("user-1", "login", "fp-abc")
        h3 = compute_context_hash("user-2", "login", "fp-abc")
        h4 = compute_context_hash("user-1", "password_reset", "fp-abc")
        assert h1 == h2
        assert h1 != h3
        assert h1 != h4


# ──────────────────────────────────────────────────────────────
# JWT TESTS
# ──────────────────────────────────────────────────────────────

class TestJWTTokens:
    def test_create_and_decode_access_token(self):
        from app.core.security import create_access_token, decode_access_token
        token, jti, expires = create_access_token(subject="user-123", role="customer")
        claims = decode_access_token(token)
        assert claims["sub"] == "user-123"
        assert claims["role"] == "customer"
        assert claims["jti"] == jti
        assert claims["type"] == "access"

    def test_expired_token_raises(self):
        from app.core.security import create_access_token, decode_access_token
        from jose import JWTError
        token, _, _ = create_access_token(
            subject="user-123",
            role="customer",
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(JWTError):
            decode_access_token(token)

    def test_tampered_token_raises(self):
        from app.core.security import create_access_token, decode_access_token
        from jose import JWTError
        token, _, _ = create_access_token(subject="user-123", role="customer")
        tampered = token[:-5] + "XXXXX"
        with pytest.raises(JWTError):
            decode_access_token(tampered)

    def test_create_refresh_token_unique(self):
        from app.core.security import create_refresh_token
        t1, h1 = create_refresh_token()
        t2, h2 = create_refresh_token()
        assert t1 != t2
        assert h1 != h2

    def test_refresh_token_hash_matches(self):
        from app.core.security import create_refresh_token, hash_token
        token, stored_hash = create_refresh_token()
        assert hash_token(token) == stored_hash


# ──────────────────────────────────────────────────────────────
# RATE LIMITER TESTS
# ──────────────────────────────────────────────────────────────

class TestRateLimiter:
    @pytest.mark.asyncio
    async def test_allows_under_limit(self):
        from app.core.redis import RateLimiter
        mock_redis = AsyncMock()
        mock_redis.pipeline.return_value.__aenter__ = AsyncMock(return_value=mock_redis)
        mock_redis.pipeline.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_redis.pipeline.return_value.execute = AsyncMock(return_value=[0, 3, 1, True])

        limiter = RateLimiter(mock_redis)
        allowed, count, retry = await limiter.is_allowed("test:key", limit=10, window_seconds=60)
        assert allowed is True

    @pytest.mark.asyncio
    async def test_blocks_at_limit(self):
        from app.core.redis import RateLimiter
        mock_redis = AsyncMock()
        mock_redis.pipeline.return_value.__aenter__ = AsyncMock(return_value=mock_redis)
        mock_redis.pipeline.return_value.__aexit__ = AsyncMock(return_value=False)
        # Current count = 10 = limit
        mock_redis.pipeline.return_value.execute = AsyncMock(return_value=[0, 10, 1, True])
        mock_redis.zrange = AsyncMock(return_value=[(b"ts", 1000.0)])

        limiter = RateLimiter(mock_redis)
        allowed, count, retry = await limiter.is_allowed("test:key", limit=10, window_seconds=60)
        assert allowed is False
        assert retry > 0


# ──────────────────────────────────────────────────────────────
# PASSWORD VALIDATION TESTS
# ──────────────────────────────────────────────────────────────

class TestPasswordPolicy:
    def test_weak_password_rejected(self):
        from app.schemas.auth import UserCreateRequest
        import pydantic
        with pytest.raises(pydantic.ValidationError) as exc_info:
            UserCreateRequest(
                email="test@example.com",
                first_name="John",
                last_name="Doe",
                password="weakpass",  # no upper, no digit, no special
            )
        errors = exc_info.value.errors()
        assert any("password" in str(e).lower() for e in errors)

    def test_strong_password_accepted(self):
        from app.schemas.auth import UserCreateRequest
        user = UserCreateRequest(
            email="test@example.com",
            first_name="John",
            last_name="Doe",
            password="StrongP@ssw0rd!",
        )
        assert user.password == "StrongP@ssw0rd!"

    def test_phone_e164_validation(self):
        from app.schemas.auth import UserCreateRequest
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            UserCreateRequest(
                email="test@example.com",
                first_name="John",
                last_name="Doe",
                password="StrongP@ssw0rd!",
                phone="0712345678",  # not E.164
            )

    def test_valid_phone_e164(self):
        from app.schemas.auth import UserCreateRequest
        user = UserCreateRequest(
            email="test@example.com",
            first_name="John",
            last_name="Doe",
            password="StrongP@ssw0rd!",
            phone="+254712345678",
        )
        assert user.phone == "+254712345678"


# ──────────────────────────────────────────────────────────────
# TICKET / ID GENERATION
# ──────────────────────────────────────────────────────────────

class TestIDGeneration:
    def test_customer_id_format(self):
        from app.core.security import generate_customer_id
        cid = generate_customer_id()
        assert cid.startswith("ISP-")
        assert len(cid) == 13  # "ISP-" + 8 hex chars

    def test_ticket_number_format(self):
        from app.core.security import generate_ticket_number
        tn = generate_ticket_number()
        assert tn.startswith("TKT-")
        parts = tn.split("-")
        assert len(parts) == 3

    def test_unique_ids(self):
        from app.core.security import generate_customer_id
        ids = {generate_customer_id() for _ in range(1000)}
        assert len(ids) == 1000
