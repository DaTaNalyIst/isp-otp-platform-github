# ISP OTP Authentication Platform

**Enterprise-grade 2-Factor Authentication for Internet Service Providers**

[![CI/CD](https://github.com/your-org/isp-otp-platform/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/your-org/isp-otp-platform/actions)
[![License](https://img.shields.io/badge/license-Proprietary-red.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12+-blue.svg)](backend/requirements.txt)
[![Node](https://img.shields.io/badge/node-20+-339933.svg)](frontend/package.json)
[![Flutter](https://img.shields.io/badge/flutter-3.13+-02569B.svg)](mobile/pubspec.yaml)

Contributing? See [`CONTRIBUTING.md`](CONTRIBUTING.md). Found a security issue? See [`SECURITY.md`](.github/SECURITY.md) — please don't open a public issue. Full version history in [`CHANGELOG.md`](CHANGELOG.md).

---

## Architecture

```
Clients (Web/Mobile) → NGINX (TLS + Rate Limiting) → FastAPI (3+ workers)
                                                            ↓
                                              PostgreSQL ←─→ Redis
                                              (ORM/SQLAlchemy)  (Cache/Sessions)
                                                            ↓
                                              SMS/Email Providers
                                              Prometheus + Grafana
```

**Key design decisions:**
- Clean Architecture with Domain-Driven Design
- OTPs hashed with bcrypt — never stored in plaintext
- JWT access tokens (15 min) + rotating refresh tokens (7 days)
- Redis-backed distributed rate limiting (works across multiple API workers)
- Provider abstraction — switch SMS/Email provider with a single env var change
- Immutable audit log — append-only, no updates/deletes

---

## Quick Start (Development)

### Prerequisites
- Docker & Docker Compose
- Python 3.12+
- Node.js 20+

### 1. Clone and configure

```bash
git clone https://github.com/your-org/isp-otp-platform.git
cd isp-otp-platform
cp .env.example .env
# Edit .env with your values
```

### 2. Start all services

```bash
docker compose up -d
```

### 3. Run migrations + seed

```bash
docker compose exec api alembic upgrade head
docker compose exec api python /app/scripts/migration/seed_roles.py
```

### 4. Access the platform

| Service | URL | Default Credentials |
|---|---|---|
| Customer Portal | http://localhost | admin@ispotp.com / ChangeMe@12345! |
| API Docs | http://localhost/api/docs | — |
| Grafana | http://localhost:3000 | admin / (from .env) |
| Prometheus | http://localhost:9090 | — |

---

## Project Structure

```
isp-otp-platform/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/   # FastAPI route handlers
│   │   ├── core/               # Config, security, exceptions, Redis
│   │   ├── db/                 # SQLAlchemy engine, session, migrations
│   │   ├── middleware/         # Auth middleware, JWT validation
│   │   ├── models/             # SQLAlchemy ORM models
│   │   ├── providers/          # SMS & Email provider abstractions
│   │   ├── repositories/       # Data access layer (DAO pattern)
│   │   ├── schemas/            # Pydantic request/response models
│   │   └── services/           # Business logic layer
│   ├── tests/
│   │   ├── unit/               # Unit tests (no I/O)
│   │   ├── integration/        # API integration tests
│   │   └── security/           # OWASP + security tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── pytest.ini
├── frontend/
│   ├── src/
│   │   ├── components/layout/  # AdminLayout, CustomerLayout, AuthLayout
│   │   ├── pages/auth/         # LoginPage, OTPVerifyPage, RegisterPage
│   │   ├── pages/admin/        # Dashboard, Users, Logs, Reports
│   │   ├── pages/customer/     # Dashboard, Devices, Sessions, Profile
│   │   ├── services/api.ts     # Axios + auto-refresh interceptors
│   │   ├── store/authStore.ts  # Zustand auth state management
│   │   └── types/index.ts      # TypeScript type definitions
│   └── Dockerfile
├── mobile/
│   ├── lib/
│   │   ├── screens/auth/        # LoginScreen, OTPVerifyScreen, BiometricScreen
│   │   ├── screens/customer/    # Home, Devices, Sessions, Profile, Notifications
│   │   ├── screens/technician/  # Field verification screens
│   │   ├── providers/           # Riverpod auth state
│   │   ├── services/            # Dio API client, push notifications
│   │   └── theme/               # Material 3 theme (light/dark)
│   └── pubspec.yaml
├── nginx/
│   ├── nginx.conf              # Main NGINX config (hardened)
│   ├── conf.d/isp-otp.conf    # Virtual host + TLS + rate limiting
│   └── certs/                  # TLS certs (gitignored — populate at deploy time)
├── infrastructure/
│   ├── k8s/                    # Kubernetes manifests (Deployment, HPA, Ingress)
│   └── terraform/              # AWS ECS Fargate starter (RDS, ElastiCache, ECS)
├── prometheus/prometheus.yml
├── grafana/
├── scripts/
│   ├── migration/               # init.sql, seed_roles.py
│   ├── backup/                  # backup-db.sh, restore-db.sh
│   └── monitoring/              # smoke_test.py
├── docs/
│   ├── architecture/            # ARCHITECTURE.md
│   ├── api/                     # AUTHENTICATION_FLOW.md
│   ├── deployment/               # DEPLOYMENT.md
│   ├── security/                 # SECURITY_GUIDE.md
│   └── guides/                   # DEVELOPMENT_SETUP.md
├── .github/
│   ├── workflows/ci-cd.yml
│   ├── ISSUE_TEMPLATE/
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── CODEOWNERS
│   └── SECURITY.md
├── docker-compose.yml
├── CONTRIBUTING.md
├── CHANGELOG.md
├── LICENSE
└── .env.example
```

---

## Documentation

| Guide | Description |
|---|---|
| [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md) | System design, architectural decisions |
| [`docs/api/AUTHENTICATION_FLOW.md`](docs/api/AUTHENTICATION_FLOW.md) | Request/response examples for the full auth flow |
| [`docs/guides/DEVELOPMENT_SETUP.md`](docs/guides/DEVELOPMENT_SETUP.md) | Local dev setup for backend, frontend, mobile |
| [`docs/deployment/DEPLOYMENT.md`](docs/deployment/DEPLOYMENT.md) | Server setup, TLS, backups, scaling, troubleshooting |
| [`docs/security/SECURITY_GUIDE.md`](docs/security/SECURITY_GUIDE.md) | Threat model, OWASP Top 10 mapping, incident response |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Branch strategy, commit conventions, PR checklist |

---

## Authentication Flow

```
1. POST /api/v1/auth/login/initiate
   { identifier, password, channel: "sms"|"email" }
   → validates credentials → generates OTP → delivers via SMS/Email
   ← { otp_request_id, destination: "***456", expires_in_seconds }

2. POST /api/v1/auth/login/verify
   { otp_request_id, otp_code, user_id }
   → verifies OTP hash → creates session → issues JWT
   ← { access_token, refresh_token, expires_in, role }

3. Subsequent requests: Bearer <access_token>

4. POST /api/v1/auth/refresh
   { refresh_token }
   → rotates token (old token immediately invalidated)
   ← { access_token, refresh_token }
```

---

## OTP Security Model

| Property | Implementation |
|---|---|
| Storage | bcrypt hash only — plaintext discarded immediately |
| Entropy | `secrets` module (OS CSPRNG) |
| Expiry | 10 minutes (configurable) |
| Max attempts | 5 per OTP request |
| Max resends | 3 per OTP request (60s cooldown) |
| Replay protection | Context hash binds OTP to user+purpose+device |
| Rate limiting | Redis sliding window per user+purpose |
| Brute force | Progressive account lockout |

---

## SMS Providers

Switch providers via `SMS_PROVIDER` env var — no code changes required.

| Provider | Config Vars | Best For |
|---|---|---|
| Africa's Talking | `AT_API_KEY`, `AT_USERNAME` | Kenya/Africa |
| Twilio | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | International |
| Infobip | `INFOBIP_API_KEY`, `INFOBIP_BASE_URL` | Enterprise |
| Vonage | `VONAGE_API_KEY`, `VONAGE_API_SECRET` | Europe/Global |

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/auth/login/initiate` | POST | Validate credentials, send OTP |
| `/api/v1/auth/login/verify` | POST | Verify OTP, receive JWT |
| `/api/v1/auth/refresh` | POST | Rotate refresh token |
| `/api/v1/auth/logout` | POST | Revoke current session |
| `/api/v1/auth/logout/all` | POST | Revoke all sessions |
| `/api/v1/otp/generate` | POST | Generate & send OTP |
| `/api/v1/otp/verify` | POST | Verify OTP code |
| `/api/v1/otp/resend` | POST | Resend OTP |
| `/api/v1/otp/{id}` | GET | Get OTP request status |
| `/api/v1/users/me` | GET | Current user profile |
| `/api/v1/users/register` | POST | Register new customer |
| `/api/v1/users/me` | PATCH | Update profile |
| `/api/v1/sessions/` | GET | List active sessions |
| `/api/v1/sessions/{id}` | DELETE | Revoke session |
| `/api/v1/devices/` | GET | List devices |
| `/api/v1/devices/register` | POST | Register device |
| `/api/v1/devices/{id}/trust` | POST | Trust a device |
| `/api/v1/admin/dashboard` | GET | Platform statistics |
| `/api/v1/admin/users` | GET | List all users |
| `/api/v1/admin/audit-logs` | GET | Audit trail |
| `/api/v1/reports/otp-analytics` | GET | OTP metrics |
| `/api/v1/reports/security` | GET | Security analytics |
| `/health` | GET | Health check |
| `/metrics` | GET | Prometheus metrics |

Full Swagger docs available at `/api/docs` in non-production environments.

---

## Running Tests

```bash
cd backend

# Unit tests only (fast, no I/O)
pytest tests/unit/ -v

# Integration tests (needs DB + Redis)
pytest tests/integration/ -v

# Security tests
pytest tests/security/ -v

# All tests with coverage
pytest --cov=app --cov-report=html

# Load test (requires locust)
locust -f tests/load/locustfile.py --host=http://localhost:8000
```

---

## Deployment Checklist

- [ ] Generate strong `SECRET_KEY` and `JWT_SECRET_KEY` (64+ chars)
- [ ] Set strong `POSTGRES_PASSWORD` and `REDIS_PASSWORD`
- [ ] Configure at least one SMS provider
- [ ] Configure email provider (SES recommended for production)
- [ ] Install TLS certificates in `nginx/certs/`
- [ ] Update `CORS_ORIGINS` to production domains
- [ ] IP-allowlist admin portal in NGINX config
- [ ] Run migrations: `alembic upgrade head`
- [ ] Run seed: `python scripts/migration/seed_roles.py`
- [ ] Change default admin password immediately
- [ ] Enable `SENTRY_DSN` for error tracking
- [ ] Verify Prometheus scraping metrics
- [ ] Set up Grafana alerts
- [ ] Configure automated DB backups
- [ ] Set up log aggregation (CloudWatch/ELK)

---

## Security Compliance

| Control | Implementation |
|---|---|
| OWASP A01 Broken Access Control | RBAC with role hierarchy |
| OWASP A02 Cryptographic Failures | bcrypt (passwords/OTPs), SHA-256 (tokens) |
| OWASP A03 Injection | Parameterized queries (SQLAlchemy ORM) |
| OWASP A04 Insecure Design | Threat-modelled 2FA flow |
| OWASP A05 Security Misconfiguration | Hardened NGINX, security headers |
| OWASP A06 Vulnerable Components | CI/CD Trivy scanning |
| OWASP A07 Auth Failures | Account lockout, rate limiting |
| OWASP A08 Integrity Failures | JWT signature, token rotation |
| OWASP A09 Logging Failures | Immutable audit log |
| OWASP A10 SSRF | TrustedHostMiddleware |

---

## License

Proprietary — All rights reserved. See [`LICENSE`](LICENSE) for full terms, or replace it with an open-source license if you're forking this for that purpose.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for branch strategy, commit conventions, and the pre-PR checklist.

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md) for release history.

