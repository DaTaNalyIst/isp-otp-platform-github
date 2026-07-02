# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 1.x.x | ✅ |
| < 1.0 | ❌ |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, email **security@yourdomain.com** with:
- A description of the vulnerability
- Steps to reproduce
- Potential impact
- Any suggested remediation

**Response timeline:**
- Acknowledgement within 24 hours
- Initial assessment within 72 hours
- Critical issues patched within 7 days; lower-severity issues within 30 days

We follow responsible disclosure and will credit reporters (with permission) once a fix ships.

## Scope

In scope:
- Authentication and OTP flows (`backend/app/services/auth_service.py`, `otp_service.py`)
- JWT and token handling (`backend/app/core/security.py`)
- API endpoints under `backend/app/api/`
- Infrastructure configuration (NGINX, Docker, CI/CD)

Out of scope:
- Third-party SMS/Email provider vulnerabilities (report to the provider directly)
- Issues requiring physical device access
- Social engineering

See [`docs/security/SECURITY_GUIDE.md`](docs/security/SECURITY_GUIDE.md) for our full threat model and OWASP Top 10 control mapping.
