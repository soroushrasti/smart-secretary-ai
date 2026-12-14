#!/bin/sh
set -eu
BACKUP_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
docker compose exec -T postgres pg_dump -U smartsecretary -Fc smartsecretary > "$BACKUP_DIR/smartsecretary-$STAMP.dump"
echo "PostgreSQL backup written to $BACKUP_DIR/smartsecretary-$STAMP.dump"
echo "Back up the MinIO volume separately and copy backups off-server."
