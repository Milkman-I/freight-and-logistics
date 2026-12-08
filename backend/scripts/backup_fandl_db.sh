#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="/opt/fandl-backups"
FILES_DIR="$BACKUP_ROOT/files"
mkdir -p "$FILES_DIR"

# Load FANDL_DB_URL safely from chmod 600 .db_env
set -a
source "$BACKUP_ROOT/.db_env"
set +a

STAMP="$(date -u +%Y%m%d-%H%M%S)"
OUT_FILE="$FILES_DIR/fandl-${STAMP}.sql.gz"
TMP_FILE="${OUT_FILE}.tmp"

echo "[$(date -u +%FT%TZ)] Starting F&L Postgres backup..."
docker run --rm postgres:17-alpine pg_dump "$FANDL_DB_URL" --schema=public --no-owner --no-privileges | gzip -c > "$TMP_FILE"
mv "$TMP_FILE" "$OUT_FILE"

SIZE_BYTES="$(wc -c < "$OUT_FILE")"
echo "[$(date -u +%FT%TZ)] Saved $OUT_FILE ($SIZE_BYTES bytes)"

# Delete backups older than 7 days
DELETED="$(find "$FILES_DIR" -type f -name 'fandl-*.sql.gz' -mtime +7 -print -delete | wc -l)"
echo "[$(date -u +%FT%TZ)] Pruned $DELETED backup(s) older than 7 days"
