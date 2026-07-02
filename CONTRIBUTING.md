# Contributing to ISP OTP Platform

Thanks for your interest in improving the platform. This guide covers branch strategy, commit conventions, and the PR checklist.

## Branch Strategy

- `main` — production-ready, protected, deploys automatically via CI/CD
- `develop` — integration branch for upcoming release
- `feature/<short-description>` — new features, branched from `develop`
- `fix/<short-description>` — bug fixes
- `hotfix/<short-description>` — urgent production fixes, branched from `main`

## Commit Convention

This project follows [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <subject>

[optional body]
[optional footer]
```

**Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`, `security`

**Examples:**
```
feat(otp): add alphanumeric_8 OTP type support
fix(auth): correct refresh token rotation race condition
security(otp): enforce constant-time comparison on resend
docs(deployment): add ECS scaling guide
```

## Local Development Setup

```bash
git clone https://github.com/your-org/isp-otp-platform.git
cd isp-otp-platform
cp .env.example .env   # fill in local values
docker compose up -d postgres redis
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python scripts/migration/seed_roles.py
uvicorn app.main:app --reload
```

Frontend:
```bash
cd frontend
npm install
npm run dev
```

Mobile:
```bash
cd mobile
flutter pub get
flutter run
```

## Before Opening a PR

- [ ] `pytest` passes in `backend/` (unit + integration + security)
- [ ] `ruff check` and `black --check` pass
- [ ] `npm run typecheck` and `npm run lint` pass in `frontend/`
- [ ] `flutter analyze` passes in `mobile/`
- [ ] No secrets, API keys, or `.env` files included in the diff
- [ ] New endpoints documented in `docs/api/`
- [ ] Database changes include an Alembic migration
- [ ] Security-relevant changes reviewed against `docs/security/SECURITY_GUIDE.md`

## Code Review Expectations

- Two approvals required to merge into `main`
- CI must pass (tests, lint, security scan) before merge
- Squash-merge preferred to keep history clean

## Reporting Security Issues

Do **not** open a public issue for security vulnerabilities. Email **security@yourdomain.com** with details. We aim to acknowledge within 24 hours and patch critical issues within 72 hours.
