#!/usr/bin/env bash
set -euo pipefail

# Quantivis Automated PostgreSQL Backup Script (F-08)
# Dumps primary database aeg8, compresses with gzip, validates integrity,
# and applies a 7-day retention policy.

BACKUP_DIR="${BACKUP_DIR:-/home/oluleke/backups/postgres}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/aeg8_backup_${TIMESTAMP}.sql.gz"
LOG_FILE="${BACKUP_DIR}/backup.log"

mkdir -p "${BACKUP_DIR}"

log() {
    echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] $1" | tee -a "${LOG_FILE}"
}

log "Starting automated backup for database 'aeg8'..."

# Dump from running container using docker compose exec
if ! docker compose -f /home/oluleke/aeg8-portal/docker-compose.yml exec -T db pg_dump -U aeg8 aeg8 | gzip > "${BACKUP_FILE}"; then
    log "ERROR: pg_dump failed!"
    rm -f "${BACKUP_FILE}"
    exit 1
fi

# Verify backup file exists and is non-empty
if [ ! -s "${BACKUP_FILE}" ]; then
    log "ERROR: Backup file is empty!"
    rm -f "${BACKUP_FILE}"
    exit 1
fi

# Test gzip integrity
if ! gzip -t "${BACKUP_FILE}"; then
    log "ERROR: Gzip integrity check failed!"
    rm -f "${BACKUP_FILE}"
    exit 1
fi

FILE_SIZE=$(du -h "${BACKUP_FILE}" | cut -f1)
log "Backup successful: ${BACKUP_FILE} (${FILE_SIZE})"

# Retention policy: remove backups older than 7 days
DELETED_COUNT=$(find "${BACKUP_DIR}" -name "aeg8_backup_*.sql.gz" -type f -mtime +7 -print -delete | wc -l)
if [ "${DELETED_COUNT}" -gt 0 ]; then
    log "Cleaned up ${DELETED_COUNT} backups older than 7 days."
fi

log "Backup completed successfully."
