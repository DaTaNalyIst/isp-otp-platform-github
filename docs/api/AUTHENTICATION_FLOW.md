# API Guide — Authentication Flow

This document walks through the full 2-Factor Authentication flow with request/response examples. For the auto-generated interactive reference, run the platform locally and visit `/api/docs` (Swagger) or `/api/redoc`.

## Base URL

```
Production:  https://portal.yourdomain.com/api/v1
Development: http://localhost:8000/api/v1
```

## Authentication Flow

### Step 1 — Initiate Login

```http
POST /api/v1/auth/login/initiate
Content-Type: application/json

{
  "identifier": "user@example.com",
  "password": "MySecureP@ssw0rd!",
  "channel": "sms"
}
```

**Response `200 OK`:**
```json
{
  "otp_request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "channel": "sms",
  "destination": "+254***678",
  "expires_in_seconds": 600,
  "max_attempts": 5,
  "message": "OTP sent successfully."
}
```

**Error — invalid credentials `401`:**
```json
{ "error": { "code": "AUTHENTICATION_FAILED", "message": "Invalid credentials." } }
```

**Error — account locked `423`:**
```json
{ "error": { "code": "USER_LOCKED_OUT", "message": "Account is temporarily locked.", "details": { "locked_until": "2025-01-01T12:30:00Z" } } }
```

**Error — rate limited `429`:**
```http
HTTP/1.1 429 Too Many Requests
Retry-After: 45
```
```json
{ "error": { "code": "RATE_LIMIT_EXCEEDED", "message": "Too many login attempts." } }
```

---

### Step 2 — Verify OTP

```http
POST /api/v1/auth/login/verify
Content-Type: application/json

{
  "otp_request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "otp_code": "482913",
  "user_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479"
}
```

**Response `200 OK`:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "k3J9pQ2mZ8...",
  "token_type": "Bearer",
  "expires_in": 900,
  "user_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "role": "customer"
}
```

**Error — wrong code `422`:**
```json
{ "error": { "code": "OTP_INVALID", "message": "Invalid OTP. 3 attempt(s) remaining." } }
```

**Error — expired `410`:**
```json
{ "error": { "code": "OTP_EXPIRED", "message": "OTP has expired." } }
```

---

### Authenticated Requests

Include the access token on every subsequent request:

```http
GET /api/v1/users/me
Authorization: Bearer eyJhbGciOiJIUzI1NiIs...
```

---

### Token Refresh

Access tokens expire after 15 minutes. Use the refresh token to get a new pair:

```http
POST /api/v1/auth/refresh
Content-Type: application/json

{ "refresh_token": "k3J9pQ2mZ8..." }
```

**Response `200 OK`:** same shape as login verify. The old refresh token is immediately invalidated (rotation) — reusing it triggers revocation of the entire token family as a theft-detection measure.

---

### Logout

```http
POST /api/v1/auth/logout
Authorization: Bearer <access_token>
Content-Type: application/json

{ "jti": "<jti-from-access-token>", "refresh_token": "k3J9pQ2mZ8..." }
```

`204 No Content` on success.

---

## OTP Resend

```http
POST /api/v1/otp/resend
Authorization: Bearer <access_token>
Content-Type: application/json

{ "otp_request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890" }
```

Subject to a 60-second cooldown and a maximum of 3 resends per OTP request. Returns `429` with `Retry-After` header if called too soon.

---

## Error Response Format

All errors follow a consistent shape:

```json
{
  "error": {
    "code": "MACHINE_READABLE_CODE",
    "message": "Human-readable message",
    "details": { }
  }
}
```

See [`docs/architecture/ARCHITECTURE.md`](../architecture/ARCHITECTURE.md) for the full exception hierarchy and corresponding HTTP status codes.

## Rate Limits

| Endpoint | Limit |
|---|---|
| `/auth/login/initiate` | 5/min per IP |
| `/otp/generate` | 10/hour per user+purpose |
| `/otp/verify` | 5 attempts per OTP request |
| `/otp/resend` | 3 per OTP request, 60s cooldown |

Rate-limited responses include a `Retry-After` header (seconds).
