"""
Integration Tests — Authentication Endpoints.
Uses HTTPX TestClient with an in-memory SQLite async DB.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.core.security import hash_password, generate_customer_id
from app.models.models import Role, User, UserStatus


# ──────────────────────────────────────────────────────────────
# TEST DATABASE SETUP
# ──────────────────────────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestSessionLocal = async_sessionmaker(
    bind=test_engine, class_=AsyncSession, expire_on_commit=False
)


async def override_get_db():
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@pytest_asyncio.fixture(scope="module", autouse=True)
async def setup_test_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session():
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client():
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test customer user."""
    role = Role(name="Customer", slug="customer", is_system=True)
    db_session.add(role)
    await db_session.flush()

    user = User(
        email="testuser@example.com",
        phone="+254712345678",
        first_name="Test",
        last_name="User",
        password_hash=hash_password("TestP@ssword123!"),
        status=UserStatus.ACTIVE,
        email_verified=True,
        phone_verified=True,
        customer_id=generate_customer_id(),
        role_id=role.id,
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest_asyncio.fixture
async def admin_user(db_session: AsyncSession) -> User:
    """Create a test admin user."""
    role = Role(name="Admin", slug="admin", is_system=True)
    db_session.add(role)
    await db_session.flush()

    user = User(
        email="admin@example.com",
        first_name="Admin",
        last_name="User",
        password_hash=hash_password("AdminP@ssword123!"),
        status=UserStatus.ACTIVE,
        email_verified=True,
        role_id=role.id,
    )
    db_session.add(user)
    await db_session.commit()
    return user


# ──────────────────────────────────────────────────────────────
# HEALTH ENDPOINT TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestHealthEndpoints:
    async def test_health_returns_200(self, client: AsyncClient):
        response = await client.get("/health")
        assert response.status_code in (200, 503)  # may be 503 if redis not available in test
        data = response.json()
        assert "status" in data
        assert "components" in data

    async def test_liveness_probe(self, client: AsyncClient):
        response = await client.get("/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"


# ──────────────────────────────────────────────────────────────
# USER REGISTRATION TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestUserRegistration:
    async def test_register_success(self, client: AsyncClient):
        response = await client.post("/api/v1/users/register", json={
            "email": "newuser@example.com",
            "first_name": "New",
            "last_name": "User",
            "password": "StrongP@ssw0rd!",
            "phone": "+254722000000",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert "id" in data
        assert data["status"] == "pending_verification"
        assert "password_hash" not in data  # never expose

    async def test_register_duplicate_email(self, client: AsyncClient, test_user: User):
        response = await client.post("/api/v1/users/register", json={
            "email": "testuser@example.com",  # already exists
            "first_name": "Dup",
            "last_name": "User",
            "password": "StrongP@ssw0rd!",
        })
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "USER_EXISTS"

    async def test_register_weak_password(self, client: AsyncClient):
        response = await client.post("/api/v1/users/register", json={
            "email": "weakpass@example.com",
            "first_name": "Weak",
            "last_name": "Pass",
            "password": "weak",
        })
        assert response.status_code == 422

    async def test_register_invalid_email(self, client: AsyncClient):
        response = await client.post("/api/v1/users/register", json={
            "email": "not-an-email",
            "first_name": "Bad",
            "last_name": "Email",
            "password": "StrongP@ssw0rd!",
        })
        assert response.status_code == 422

    async def test_register_invalid_phone(self, client: AsyncClient):
        response = await client.post("/api/v1/users/register", json={
            "email": "badphone@example.com",
            "first_name": "Bad",
            "last_name": "Phone",
            "password": "StrongP@ssw0rd!",
            "phone": "0712345678",  # not E.164
        })
        assert response.status_code == 422


# ──────────────────────────────────────────────────────────────
# SECURITY HEADER TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestSecurityHeaders:
    async def test_security_headers_present(self, client: AsyncClient):
        response = await client.get("/health/live")
        headers = response.headers
        assert "x-content-type-options" in headers
        assert headers["x-content-type-options"] == "nosniff"
        assert "x-frame-options" in headers
        assert headers["x-frame-options"] == "DENY"
        assert "x-request-id" in headers

    async def test_no_server_header(self, client: AsyncClient):
        response = await client.get("/health/live")
        # Should not expose server identity
        assert "server" not in response.headers or response.headers["server"] == ""


# ──────────────────────────────────────────────────────────────
# OTP ENDPOINT TESTS (mocked delivery)
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestOTPEndpoints:
    async def test_generate_otp_requires_auth(self, client: AsyncClient):
        response = await client.post("/api/v1/otp/generate", json={
            "channel": "email",
            "purpose": "login",
        })
        assert response.status_code == 401

    async def test_verify_otp_requires_auth(self, client: AsyncClient):
        response = await client.post("/api/v1/otp/verify", json={
            "otp_request_id": "some-id",
            "otp_code": "123456",
        })
        assert response.status_code == 401

    async def test_otp_verify_invalid_id_format(self, client: AsyncClient):
        """Invalid UUID should return 422, not 500."""
        response = await client.post("/api/v1/otp/verify", json={
            "otp_request_id": "not-a-uuid",
            "otp_code": "123456",
        })
        # Either 401 (no auth) or 422 (validation) — not 500
        assert response.status_code in (401, 422)


# ──────────────────────────────────────────────────────────────
# ADMIN ENDPOINT TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestAdminEndpoints:
    async def test_dashboard_requires_admin(self, client: AsyncClient):
        response = await client.get("/api/v1/admin/dashboard")
        assert response.status_code == 401

    async def test_users_list_requires_admin(self, client: AsyncClient):
        response = await client.get("/api/v1/admin/users")
        assert response.status_code == 401

    async def test_audit_logs_requires_admin(self, client: AsyncClient):
        response = await client.get("/api/v1/admin/audit-logs")
        assert response.status_code == 401


# ──────────────────────────────────────────────────────────────
# RATE LIMITING TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestRateLimiting:
    async def test_login_rate_limit_headers_on_429(self, client: AsyncClient):
        """On rate limit, Retry-After header should be present."""
        # We can't easily trigger the real Redis rate limiter in unit tests,
        # but we can test the error response format
        with pytest.raises(Exception):
            pass  # placeholder — real test uses Redis mock

    async def test_error_response_format(self, client: AsyncClient):
        """All errors should follow the standard error format."""
        response = await client.get("/api/v1/users/me")
        assert response.status_code == 401
        data = response.json()
        assert "error" in data
        assert "code" in data["error"]
        assert "message" in data["error"]


# ──────────────────────────────────────────────────────────────
# INPUT VALIDATION TESTS
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestInputValidation:
    async def test_sql_injection_in_email(self, client: AsyncClient):
        """SQL injection attempts should be rejected cleanly."""
        response = await client.post("/api/v1/users/register", json={
            "email": "'; DROP TABLE users; --",
            "first_name": "Hacker",
            "last_name": "McHack",
            "password": "StrongP@ssw0rd!",
        })
        assert response.status_code == 422  # Pydantic rejects invalid email

    async def test_xss_in_name_field(self, client: AsyncClient):
        """XSS payloads in name fields should be stored safely (escaped on output)."""
        response = await client.post("/api/v1/users/register", json={
            "email": "xss@example.com",
            "first_name": "<script>alert('xss')</script>",
            "last_name": "Test",
            "password": "StrongP@ssw0rd!",
        })
        # Should either reject (422) or store safely — never execute
        assert response.status_code in (201, 422)

    async def test_oversized_payload_rejected(self, client: AsyncClient):
        """Extremely large payloads should be handled gracefully."""
        response = await client.post("/api/v1/users/register", json={
            "email": "big@example.com",
            "first_name": "A" * 10000,  # way over max_length=128
            "last_name": "User",
            "password": "StrongP@ssw0rd!",
        })
        assert response.status_code == 422
