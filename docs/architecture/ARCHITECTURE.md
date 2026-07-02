# ISP OTP Authentication Platform — Architecture Overview

## System Context

```
┌──────────────────────────────────────────────────────────────────────┐
│                        CLIENTS                                        │
│  ┌───────────────┐  ┌────────────────┐  ┌───────────────────────┐   │
│  │  Web Browser  │  │  Flutter App   │  │  Admin Browser       │   │
│  │ (Customer/Tech│  │  (Android/iOS) │  │  (Staff/Admin)       │   │
│  └──────┬────────┘  └───────┬────────┘  └──────────┬────────────┘   │
└─────────│──────────────────│──────────────────────│─────────────────┘
          │                  │                       │
          ▼                  ▼                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     NGINX (TLS Termination + Reverse Proxy)           │
│                    Rate Limiting · Security Headers · CORS            │
└──────────────────────────────┬───────────────────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                     ▼
  ┌───────────────┐   ┌────────────────┐   ┌───────────────┐
  │  FastAPI App  │   │  FastAPI App   │   │  FastAPI App  │
  │  Instance 1   │   │  Instance 2    │   │  Instance N   │
  └──────┬────────┘   └───────┬────────┘   └──────┬────────┘
         │                    │                    │
         └────────────────────┼────────────────────┘
                              │
          ┌───────────────────┼───────────────────────┐
          ▼                   ▼                        ▼
  ┌──────────────┐   ┌─────────────────┐   ┌────────────────────┐
  │  PostgreSQL  │   │   Redis Cluster │   │  External Services │
  │  Primary     │   │  (Cache/OTP/    │   │  ┌─────────────┐   │
  │  + Replicas  │   │   Sessions/     │   │  │ SMS Gateway │   │
  └──────────────┘   │   Rate Limits)  │   │  ├─────────────┤   │
                     └─────────────────┘   │  │Email (SES)  │   │
                                           │  ├─────────────┤   │
                                           │  │ Prometheus  │   │
                                           │  ├─────────────┤   │
                                           │  │  Grafana    │   │
                                           │  └─────────────┘   │
                                           └────────────────────┘
```

## Architectural Decisions

### 1. Clean Architecture with Domain-Driven Design
- **Domain layer**: Models, business rules, OTP logic
- **Application layer**: Services, use cases, orchestration
- **Infrastructure layer**: Repositories, providers, external services
- **Interface layer**: API endpoints, schemas, middleware

### 2. CQRS-inspired Repository Pattern
- Read repositories separate from write repositories where needed
- Queries optimized with proper indexes
- Write operations use Unit of Work pattern via SQLAlchemy sessions

### 3. Provider Abstraction
- SMS and Email providers implement abstract base classes
- Runtime provider switching via environment config
- Fallback chain support (primary → secondary → tertiary)

### 4. Security-First Design
- OTPs are NEVER stored in plaintext — bcrypt hash stored
- JWT access tokens (15 min) + Refresh tokens (7 days)
- Every OTP bound to: user_id + device_fingerprint + IP
- Redis-backed rate limiting per user/IP/endpoint
- Cryptographically secure OTP generation (secrets module)

### 5. Observability
- Structured JSON logging (stdout → CloudWatch/ELK)
- Prometheus metrics on every endpoint
- Grafana dashboards pre-built
- Distributed tracing ready (OpenTelemetry)

### 6. Horizontal Scalability
- Stateless FastAPI workers
- Redis handles all shared state (sessions, rate limits)
- PostgreSQL connection pooling via PgBouncer
- Docker Compose (dev) → ECS/Kubernetes (prod)
