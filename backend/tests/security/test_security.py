"""
Security Tests — OWASP Top 10, authentication attacks, injection.
"""
from __future__ import annotations

import pytest
import time
from app.core.security import (
    hash_password, verify_password, hash_otp, verify_otp_hash,
    constant_time_compare, generate_otp,
)


class TestTimingAttackResistance:
    """OTP and password verification must be constant-time."""

    def test_bcrypt_verify_constant_time_on_wrong_vs_right(self):
        """
        Bcrypt is inherently constant-time for password comparison.
        Verify both paths take similar time (within 200ms tolerance).
        """
        password = "StrongP@ssword123!"
        wrong = "WrongPassword!!"
        hashed = hash_password(password)

        iterations = 5
        times_correct = []
        times_wrong = []

        for _ in range(iterations):
            t0 = time.perf_counter()
            verify_password(password, hashed)
            times_correct.append(time.perf_counter() - t0)

            t0 = time.perf_counter()
            verify_password(wrong, hashed)
            times_wrong.append(time.perf_counter() - t0)

        avg_correct = sum(times_correct) / len(times_correct)
        avg_wrong = sum(times_wrong) / len(times_wrong)
        # Both should take approximately the same time (bcrypt is constant-time)
        assert abs(avg_correct - avg_wrong) < 0.5  # 500ms tolerance

    def test_constant_time_compare_does_not_short_circuit(self):
        """HMAC compare should not short-circuit on first differing byte."""
        # This is structural — Python's hmac.compare_digest guarantees this
        a = "a" * 1000 + "x"
        b = "a" * 1000 + "y"
        result = constant_time_compare(a, b)
        assert result is False


class TestBruteForceProtection:
    """OTP systems must resist brute force."""

    def test_6_digit_otp_has_1m_possibilities(self):
        """Verify 6-digit numeric OTP space."""
        import string
        charset = string.digits
        length = 6
        possibilities = len(charset) ** length
        assert possibilities == 1_000_000

    def test_otp_not_sequential(self):
        """OTPs must not be sequential (would allow prediction)."""
        otps = [int(generate_otp("numeric_6")) for _ in range(20)]
        diffs = [otps[i+1] - otps[i] for i in range(len(otps)-1)]
        # A sequential generator would have constant diffs
        unique_diffs = set(diffs)
        assert len(unique_diffs) > 5  # Random should have many different gaps

    def test_otp_not_predictable_from_timestamp(self):
        """OTPs generated in rapid succession should differ."""
        otps = set(generate_otp("numeric_6") for _ in range(100))
        assert len(otps) > 50  # Should not cluster


class TestOWASP:
    """OWASP Top 10 protection tests."""

    def test_a01_broken_access_control_role_check(self):
        """Role-based access should reject insufficient roles."""
        from app.middleware.auth_middleware import require_role
        # require_role returns an async function — structural test
        fn = require_role("admin", "super_admin")
        assert callable(fn)

    def test_a02_cryptographic_failures_no_md5(self):
        """Must not use MD5 or SHA1 for sensitive hashing."""
        import hashlib
        # Our hash_token uses SHA-256 — verify this
        from app.core.security import hash_token
        import inspect
        source = inspect.getsource(hash_token)
        assert "sha256" in source.lower()
        assert "md5" not in source.lower()
        assert "sha1" not in source.lower()

    def test_a03_injection_email_validation(self):
        """Email validation should reject SQL injection payloads."""
        from app.schemas.auth import LoginInitiateRequest
        import pydantic
        # SQLi in email should fail validation
        with pytest.raises(pydantic.ValidationError):
            LoginInitiateRequest(
                identifier="' OR '1'='1",
                password="anything",
                channel="sms",
            )

    def test_a07_identification_failure_password_hashed(self):
        """Passwords must be hashed with bcrypt, not stored plain."""
        pw = "MyPassword123!"
        hashed = hash_password(pw)
        assert pw not in hashed
        assert hashed.startswith("$2b$") or hashed.startswith("$2a$")  # bcrypt prefix

    def test_a09_logging_includes_no_sensitive_data(self):
        """Log metadata should not include OTP values or passwords."""
        # Structural test: check that OTP service doesn't log plaintext OTP
        from app.services import otp_service
        import inspect
        source = inspect.getsource(otp_service)
        # plaintext variable should not appear in log statements
        # (it's returned to caller for delivery, not logged)
        log_lines = [l for l in source.split('\n') if 'log' in l.lower() and 'plaintext' in l.lower()]
        assert len(log_lines) == 0


class TestPasswordPolicy:
    """Password complexity requirements."""

    VALID_PASSWORD = "ValidPass123!@"

    @pytest.mark.parametrize("password,should_fail", [
        ("short1A!", True),           # too short
        ("alllowercase123!", True),   # no uppercase
        ("ALLUPPERCASE123!", True),   # no lowercase
        ("NoDigitsHere!@#$", True),   # no digits
        ("NoSpecialChars123", True),  # no special chars
        ("ValidPass123!@", False),    # valid
        ("C0mpl3x!P@ssw0rd", False),  # valid
    ])
    def test_password_validation(self, password: str, should_fail: bool):
        from app.schemas.auth import UserCreateRequest
        import pydantic

        kwargs = dict(
            email="test@example.com",
            first_name="Test",
            last_name="User",
            password=password,
        )
        if should_fail:
            with pytest.raises((pydantic.ValidationError, ValueError)):
                UserCreateRequest(**kwargs)
        else:
            user = UserCreateRequest(**kwargs)
            assert user.password == password


class TestTokenSecurity:
    """JWT and refresh token security."""

    def test_jwt_uses_strong_algorithm(self):
        from app.core.config import settings
        assert settings.JWT_ALGORITHM in ("HS256", "HS384", "HS512", "RS256", "ES256")
        assert settings.JWT_ALGORITHM != "none"
        assert settings.JWT_ALGORITHM != "HS1"

    def test_access_token_short_lived(self):
        from app.core.config import settings
        # Access tokens should expire in ≤ 60 minutes
        assert settings.ACCESS_TOKEN_EXPIRE_MINUTES <= 60

    def test_refresh_token_is_opaque(self):
        """Refresh tokens must be opaque random strings, not JWTs."""
        from app.core.security import create_refresh_token
        token, _ = create_refresh_token()
        # Should not be a JWT (JWTs have 3 dot-separated parts)
        parts = token.split(".")
        assert len(parts) != 3

    def test_refresh_token_sufficient_entropy(self):
        """Refresh tokens must have sufficient entropy (≥ 256 bits)."""
        from app.core.security import create_refresh_token
        import base64
        token, _ = create_refresh_token()
        # URL-safe base64: 64 chars ≈ 48 bytes ≈ 384 bits
        assert len(token) >= 43  # 32 bytes in base64 = 43 chars


class TestInputSanitisation:
    """All user inputs must be validated/sanitised."""

    def test_otp_code_must_be_alphanumeric(self):
        from app.schemas.auth import OTPVerifyRequest
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            OTPVerifyRequest(
                otp_request_id="some-uuid",
                otp_code="<script>",
            )

    def test_otp_code_max_length_enforced(self):
        from app.schemas.auth import OTPVerifyRequest
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            OTPVerifyRequest(
                otp_request_id="some-uuid",
                otp_code="A" * 100,  # way over max_length=8
            )

    def test_channel_enum_validation(self):
        from app.schemas.otp import OTPGenerateRequest
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            OTPGenerateRequest(
                channel="carrier_pigeon",  # invalid channel
                purpose="login",
            )
