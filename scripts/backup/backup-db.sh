#!/bin/bash
# ──────────────────────────────────────────────────────────────
# ISP OTP Platform — PostgreSQL Backup Script
# Run via cron: 0 2 * * * /opt/isp-otp-platform/scripts/backup/backup-db.sh
# ──────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

# Load environment
if [ -f "$REPO_ROOT/.env" ]; then
  set -o allexport
  source "$REPO_ROOT/.env"
  set +o allexport
fi

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${BACKUP_DIR:-/opt/backups/postgres}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
S3_BUCKET="${BACKUP_S3_BUCKET:-}"

mkdir -p "$BACKUP_DIR"

echo "[$(date -Iseconds)] Starting backup..."

cd "$REPO_ROOT"
docker compose exec -T postgres pg_dump \
  -U "${POSTGRES_USER:-isp_user}" \
  -d "${POSTGRES_DB:-isp_otp}" \
  --format=custom \
  --compress=9 \
  > "$BACKUP_DIR/isp_otp_${TIMESTAMP}.dump"

BACKUP_SIZE=$(du -h "$BACKUP_DIR/isp_otp_${TIMESTAMP}.dump" | cut -f1)
echo "[$(date -Iseconds)] Backup created: isp_otp_${TIMESTAMP}.dump (${BACKUP_SIZE})"

# Optional: upload to S3
if [ -n "$S3_BUCKET" ]; then
  aws s3 cp "$BACKUP_DIR/isp_otp_${TIMESTAMP}.dump" \
    "s3://${S3_BUCKET}/postgres/isp_otp_${TIMESTAMP}.dump" \
    --storage-class STANDARD_IA
  echo "[$(date -Iseconds)] Uploaded to s3://${S3_BUCKET}/postgres/"
fi

# Retain only the last N days locally
find "$BACKUP_DIR" -name "*.dump" -mtime "+${RETENTION_DAYS}" -delete
echo "[$(date -Iseconds)] Pruned backups older than ${RETENTION_DAYS} days."

echo "[$(date -Iseconds)] Backup complete."
