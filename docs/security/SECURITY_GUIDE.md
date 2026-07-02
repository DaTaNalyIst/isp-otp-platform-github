# Security Guide — ISP OTP Platform

## Threat Model

```
                    THREAT ACTORS
          External Attacker ──────────────────┐
          Malicious Insider ──────────────────┤
          Compromised Device ─────────────────┤
          SIM Swap Attacker ─────────────────►│
                                             ASSETS
                                        ┌────────────────┐
                                        │ User Accounts  │
                                        │ OTP Codes      │
                                        │ Session Tokens │
                                        │ PII Data       │
                                        │ SMS/Email Cred │
                                        └────────────────┘
```

---

## OWASP Top 10 Controls

### A01 — Broken Access Control
- **RBAC** with 5 role levels (customer → super_admin)
- Every endpoint guarded by `require_role()` dependency
- Users can only access their own resources
- Admin endpoints behind separate NGINX subdomain + optional IP allowlist
- Session revocation via JWT blacklist in Redis

### A02 — Cryptographic Failures
| Data | Algorithm | Storage |
|---|---|---|
| Passwords | bcrypt (12 rounds) | `password_hash` column |
| OTP codes | bcrypt (10 rounds) | `otp_codes.code_hash` |
| Refresh tokens | SHA-256 (HMAC-safe) | `refresh_tokens.token_hash` |
| API keys | SHA-256 | `api_keys.key_hash` |
| Trust tokens | SHA-256 | `trusted_devices.trust_token_hash` |
| TOTP secrets | AES-256-GCM (at-rest encryption) | `users.totp_secret` |

**Transport:** TLS 1.2+ enforced at NGINX. HSTS with 1-year max-age + preload.

### A03 — Injection
- All database queries via SQLAlchemy ORM with parameterized queries
- Input validation via Pydantic v2 with strict type coercion
- No raw SQL strings anywhere in the codebase
- Email/phone validation with regex + external validator library

### A04 — Insecure Design
- OTP context-binding prevents replay across purposes (login OTP can't be used for password reset)
- Refresh token rotation — each use invalidates the old token
- Token family tracking — reuse triggers family-wide revocation (theft detection)
- Separate Redis databases for different data domains (sessions, OTP, rate limits)

### A05 — Security Misconfiguration
- All secrets loaded from environment variables — never hardcoded
- Production Docker: non-root user (`appuser:appgroup`)
- NGINX security headers on every response
- Server version hidden in NGINX (`server_tokens off`)
- PostgreSQL `protected-mode yes` on Redis
- Internal Docker network — only NGINX exposed externally

### A06 — Vulnerable and Outdated Components
- Trivy filesystem scan in CI/CD pipeline
- `safety check` on Python dependencies
- Dependabot-compatible `requirements.txt` (pinned versions)
- GitHub Security Advisories monitoring

### A07 — Identification and Authentication Failures
- 2-Factor Authentication mandatory for all logins
- Progressive account lockout (exponential backoff on repeated lockouts)
- Per-IP + per-user rate limiting via Redis sliding window
- Device fingerprinting to detect new device logins
- Geo-anomaly detection ready (GeoIP2 integration)

### A08 — Software and Data Integrity Failures
- JWT signed with HMAC-SHA256; `none` algorithm explicitly rejected
- Refresh token rotation detects token theft
- Docker images built from pinned base images
- CI/CD pipeline runs tests before any deployment

### A09 — Security Logging and Monitoring Failures
- **Immutable audit log** — append-only `audit_logs` table
- Every OTP lifecycle event logged (generate, verify, fail, expire, revoke)
- Every auth attempt logged (success and failure)
- Structured JSON logging to stdout (CloudWatch/ELK compatible)
- Prometheus alerts for anomalous failure rates
- Grafana dashboard with real-time security metrics

### A10 — Server-Side Request Forgery (SSRF)
- `TrustedHostMiddleware` validates `Host` header
- No user-controlled URLs fetched server-side
- SMS/Email providers called with fixed, configured endpoints only

---

## Rate Limiting Strategy

| Endpoint | Limit | Window | Scope |
|---|---|---|---|
| `POST /auth/login/initiate` | 5 requests | 1 minute | Per IP |
| `POST /auth/login/verify` | 10 requests | 1 minute | Per IP |
| `POST /otp/generate` | 10 requests | 1 hour | Per user+purpose |
| `POST /otp/verify` | 5 attempts | Per OTP request | Per OTP |
| `POST /otp/resend` | 3 resends | Per OTP request | Per OTP |
| `GET /api/*` | 60 requests | 1 minute | Per API key |
| NGINX (global) | 60 req/min | 1 minute | Per IP |
| NGINX (auth) | 10 req/min | 1 minute | Per IP |
| NGINX (OTP) | 5 req/min | 1 minute | Per IP |

---

## Account Lockout Policy

```
Attempt 1-4: Normal
Attempt 5:   → LOCKED for 30 minutes (progressive: 30 × 2^n minutes on repeat lockouts)
Attempt 6+:  → Blocked until manually unlocked by admin
```

Lockouts are stored in the database and enforced at the service layer (not just Redis), ensuring they survive restarts and are auditable.

---

## JWT Security Configuration

```python
# Settings
JWT_ALGORITHM     = "HS256"         # Never "none"
ACCESS_TOKEN_TTL  = 15 minutes      # Short-lived
REFRESH_TOKEN_TTL = 7 days          # Long-lived, rotating

# Claims
{
  "sub": "<user_uuid>",
  "jti": "<unique_token_id>",       # For blacklisting
  "iat": <issued_at>,
  "exp": <expires_at>,
  "iss": "isp-otp-platform",        # Issuer validation
  "aud": "isp-otp-clients",         # Audience validation
  "role": "<role_slug>",
  "type": "access"
}
```

**Blacklist:** On logout, the `jti` is stored in Redis with TTL = remaining token lifetime. All requests check the blacklist before processing.

---

## Secrets Management

### Development
`.env` file (excluded from version control via `.gitignore`)

### Production
Recommended hierarchy (in order of preference):
1. **AWS Secrets Manager** — rotate secrets without redeployment
2. **HashiCorp Vault** — enterprise secrets management
3. **Docker Swarm Secrets** — for Docker Swarm deployments
4. **Environment variables** — minimum viable option

### Secret Rotation Schedule
| Secret | Rotation | Method |
|---|---|---|
| JWT_SECRET_KEY | Every 90 days | Rotate + 15min overlap window |
| POSTGRES_PASSWORD | Every 180 days | Blue-green credential rotation |
| SMS provider API keys | Every 90 days | Via provider dashboard |
| Email provider API keys | Every 90 days | Via provider dashboard |

---

## Data Privacy

### PII Data in Logs
Logs **never** contain:
- OTP plaintext values
- Passwords
- Full phone numbers (masked: `+254712***678`)
- Full email addresses (masked: `us***@example.com`)
- Payment information

### Data Retention
| Data | Retention |
|---|---|
| OTP codes (hashed) | Deleted after verification or 24h post-expiry |
| Audit logs | 2 years (regulatory requirement) |
| SMS/Email logs | 90 days |
| Failed attempts | 30 days |
| Login history | 1 year |
| Sessions (expired) | 7 days |

---

## Security Incident Response

### High Failed OTP Rate (>50/hour)
1. Check Grafana `auth_attempts_total{outcome='failure'}` spike
2. Identify source IPs via audit logs
3. Add temporary NGINX IP block or increase rate limit
4. Alert security team via Slack webhook

### Token Theft Detected (Refresh Token Reuse)
1. System automatically revokes entire token family
2. User forced to re-authenticate
3. System event logged with `severity=critical`
4. Notify user via email of potential account compromise

### Account Compromise Suspected
1. Admin manually locks account via `/admin/users/{id}/lock`
2. All active sessions revoked
3. Password reset OTP sent to verified email
4. Audit trail reviewed for suspicious activity

---

## Penetration Testing Checklist

- [ ] SQL injection on all input fields
- [ ] OTP replay attack (submit same OTP twice)
- [ ] OTP brute force (exceed max_attempts)
- [ ] JWT algorithm confusion attack (`alg: none`)
- [ ] JWT secret brute force
- [ ] Refresh token reuse (theft simulation)
- [ ] Rate limit bypass (X-Forwarded-For spoofing)
- [ ] CSRF on state-changing endpoints
- [ ] IDOR (access another user's OTP request by ID)
- [ ] Admin endpoint access without admin role
- [ ] Session fixation
- [ ] Concurrent OTP request abuse
- [ ] SIM swap simulation (OTP delivered to attacker)
- [ ] Mass assignment via PATCH /users/me
