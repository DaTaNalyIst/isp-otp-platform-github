#!/bin/bash
# ──────────────────────────────────────────────────────────────
# ISP OTP Platform — PostgreSQL Restore Script
# Usage: ./restore-db.sh /opt/backups/postgres/isp_otp_20250101_020000.dump
# ──────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [ -z "${1:-}" ]; then
  echo "Usage: $0 <path-to-backup.dump>"
  exit 1
fi

DUMP_FILE="$1"
if [ ! -f "$DUMP_FILE" ]; then
  echo "Error: backup file not found: $DUMP_FILE"
  exit 1
fi

if [ -f "$REPO_ROOT/.env" ]; then
  set -o allexport
  source "$REPO_ROOT/.env"
  set +o allexport
fi

echo "⚠️  This will REPLACE all data in database '${POSTGRES_DB:-isp_otp}'."
read -p "Type 'yes' to continue: " CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Aborted."
  exit 1
fi

cd "$REPO_ROOT"
docker compose exec -T postgres pg_restore \
  -U "${POSTGRES_USER:-isp_user}" \
  -d "${POSTGRES_DB:-isp_otp}" \
  --clean \
  --if-exists \
  < "$DUMP_FILE"

echo "[$(date -Iseconds)] Restore complete from: $DUMP_FILE"
echo "Recommend running: docker compose restart api"
