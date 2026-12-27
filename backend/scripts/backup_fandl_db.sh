#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="/opt/fandl-backups"
FILES_DIR="$BACKUP_ROOT/files"
mkdir -p "$FILES_DIR"

if ! command -v pg_dump >/dev/null 2>&1; then
    echo "[$(date -u +%FT%TZ)] ERROR: native pg_dump not found in PATH" >&2
    exit 1
fi

# Load PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD (or PGPASSFILE)
# safely from chmod 600 .db_env so credentials never appear in ps arguments.
set -a
# shellcheck disable=SC1091
source "$BACKUP_ROOT/.db_env"
set +a

STAMP="$(date -u +%Y%m%d-%H%M%S)"
OUT_FILE="$FILES_DIR/fandl-${STAMP}.sql.gz"
TMP_FILE="${OUT_FILE}.tmp"

trap 'rm -f "$TMP_FILE"' EXIT

echo "[$(date -u +%FT%TZ)] Starting native F&L Postgres backup..."
pg_dump --schema=public --no-owner --no-privileges | gzip -c > "$TMP_FILE"

if [[ ! -s "$TMP_FILE" ]] || [[ "$(gzip -dc "$TMP_FILE" | wc -c)" -eq 0 ]]; then
    echo "[$(date -u +%FT%TZ)] ERROR: backup output is empty or corrupted" >&2
    exit 1
fi

mv "$TMP_FILE" "$OUT_FILE"

SIZE_BYTES="$(wc -c < "$OUT_FILE")"
echo "[$(date -u +%FT%TZ)] Saved $OUT_FILE ($SIZE_BYTES bytes)"

# Delete backups older than 7 days
DELETED="$(find "$FILES_DIR" -type f -name 'fandl-*.sql.gz' -mtime +7 -print -delete | wc -l)"
echo "[$(date -u +%FT%TZ)] Pruned $DELETED backup(s) older than 7 days"
