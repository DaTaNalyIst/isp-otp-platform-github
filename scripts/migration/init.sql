-- ──────────────────────────────────────────────────────────────
-- ISP OTP Platform — Database Initialization
-- Runs once when PostgreSQL container starts fresh.
-- Migrations handle schema; this sets up extensions and defaults.
-- ──────────────────────────────────────────────────────────────

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable pgcrypto for bcrypt (backup, app layer handles this)
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Enable pg_stat_statements for query analysis
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Set timezone
SET timezone = 'UTC';

-- ── Default roles (inserted after migrations via seed script) ──
-- Run: python scripts/seed_roles.py after first migration

-- ── Audit log partitioning (future: partition by month) ────────
-- ALTER TABLE audit_logs PARTITION BY RANGE (created_at);

-- ── Connection pool settings ──────────────────────────────────
ALTER SYSTEM SET max_connections = 200;
ALTER SYSTEM SET shared_buffers = '256MB';
ALTER SYSTEM SET effective_cache_size = '1GB';
ALTER SYSTEM SET work_mem = '4MB';
ALTER SYSTEM SET maintenance_work_mem = '64MB';

SELECT pg_reload_conf();
