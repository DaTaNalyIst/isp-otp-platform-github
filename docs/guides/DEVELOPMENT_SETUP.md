# Development Guide — Local Setup

This guide gets you running the full stack (backend, frontend, mobile) on your machine.

## 1. Backend (FastAPI)

### Prerequisites
- Python 3.12+
- Docker (for PostgreSQL + Redis)

### Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

### Start dependencies

```bash
# From repo root
docker compose up -d postgres redis
```

### Configure environment

```bash
cp ../.env.example ../.env
# Edit .env — at minimum set DATABASE_URL, REDIS_URL, SECRET_KEY, JWT_SECRET_KEY
```

### Run migrations and seed data

```bash
alembic upgrade head
python scripts/migration/seed_roles.py
```

This creates default roles (`customer`, `technician`, `staff`, `admin`, `super_admin`) and a default super admin (`admin@ispotp.com` / printed temp password — change immediately).

### Start the API

```bash
uvicorn app.main:app --reload --port 8000
```

Visit `http://localhost:8000/api/docs` for interactive Swagger docs (only available outside production).

### Run tests

```bash
pytest                          # all tests with coverage
pytest tests/unit/ -v           # unit only, fast
pytest tests/security/ -v       # OWASP / security tests
pytest --cov=app --cov-report=html   # HTML coverage report in htmlcov/
```

### Lint & format

```bash
ruff check app tests
black app tests
mypy app --ignore-missing-imports
```

---

## 2. Frontend (React + TypeScript)

### Prerequisites
- Node.js 20+

### Setup

```bash
cd frontend
npm install
```

### Configure environment

Create `frontend/.env.local`:
```
VITE_API_URL=http://localhost:8000/api/v1
```

### Run dev server

```bash
npm run dev
```

Visit `http://localhost:5173`.

### Build & verify

```bash
npm run typecheck
npm run lint
npm run build
npm test
```

---

## 3. Mobile (Flutter)

### Prerequisites
- Flutter SDK 3.13+
- Android Studio / Xcode (for emulators)

### Setup

```bash
cd mobile
flutter pub get
```

### Configure API endpoint

The app reads `API_BASE_URL` via `--dart-define`:

```bash
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1   # Android emulator
flutter run --dart-define=API_BASE_URL=http://localhost:8000/api/v1  # iOS simulator
```

### Firebase (push notifications)

Push notifications require Firebase project setup:
1. Create a Firebase project
2. Add Android (`google-services.json` → `mobile/android/app/`) and iOS (`GoogleService-Info.plist` → `mobile/ios/Runner/`) apps
3. Re-run `flutter pub get`

The app degrades gracefully if Firebase isn't configured (see `main.dart` — Firebase init is wrapped in try/catch).

### Run tests

```bash
flutter test
flutter analyze
```

---

## 4. Running Everything Together

```bash
# Terminal 1 — infrastructure
docker compose up -d postgres redis

# Terminal 2 — backend
cd backend && uvicorn app.main:app --reload

# Terminal 3 — frontend
cd frontend && npm run dev

# Terminal 4 — mobile (optional)
cd mobile && flutter run --dart-define=API_BASE_URL=http://localhost:8000/api/v1
```

Or use the full Docker Compose stack (closer to production, but slower iteration):

```bash
docker compose up -d
docker compose exec api alembic upgrade head
docker compose exec api python scripts/migration/seed_roles.py
```

---

## Common Issues

**`alembic upgrade head` fails with connection refused**
Postgres container isn't healthy yet — wait a few seconds or check `docker compose ps`.

**Frontend gets 401 on every request**
Check `VITE_API_URL` matches your backend port, and that you registered + logged in (tokens are stored in `sessionStorage`, cleared on tab close by design).

**OTP not arriving in dev**
By default no real SMS/Email provider is configured. Check backend logs — the OTP plaintext is never logged, but you can temporarily add a debug print in `otp_service.generate()` for local testing only (never commit this).

**Flutter can't reach `localhost`**
Android emulators need `10.0.2.2` instead of `localhost` to reach your host machine.
