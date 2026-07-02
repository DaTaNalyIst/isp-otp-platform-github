# Changelog

All notable changes to this project are documented here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Initial public scaffolding for community contributions (`CONTRIBUTING.md`, issue/PR templates, `CODEOWNERS`)

## [1.0.0] — 2025-01-01

### Added
- Complete enterprise OTP authentication platform: backend (FastAPI), web frontend (React + TypeScript), mobile app (Flutter)
- 2-Factor Authentication flow with SMS, Email, and Authenticator App channels
- Provider abstraction for SMS (Twilio, Africa's Talking, Infobip, Vonage) and Email (SMTP, SES, SendGrid, Mailgun)
- JWT access tokens with rotating refresh tokens and theft-detection (token family revocation)
- Role-based access control (customer, technician, staff, admin, super_admin)
- Progressive account lockout with exponential backoff
- Device fingerprinting and trusted-device management
- Immutable audit logging across all OTP and auth lifecycle events
- Admin dashboard with real-time analytics (Chart.js) and audit log viewer
- Customer and technician mobile portals with biometric login support
- Prometheus metrics + pre-built Grafana dashboard
- Full Docker Compose production stack with hardened NGINX (TLS, rate limiting, security headers)
- GitHub Actions CI/CD pipeline (lint → test → security scan → build → deploy)
- Kubernetes manifests and Terraform starter for AWS ECS Fargate
- Comprehensive test suite: unit, integration, security (OWASP Top 10), and load tests (Locust)
- Full documentation set: architecture, API guide, deployment guide, security guide, development setup

### Security
- OTPs hashed with bcrypt — never stored in plaintext
- Constant-time comparison throughout the auth flow
- Context-bound OTPs preventing replay across purposes/devices
- Redis-backed distributed rate limiting

[Unreleased]: https://github.com/your-org/isp-otp-platform/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/your-org/isp-otp-platform/releases/tag/v1.0.0
