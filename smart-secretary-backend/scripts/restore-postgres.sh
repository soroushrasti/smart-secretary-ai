#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: $0 path/to/backup.dump" >&2; exit 2; fi
printf 'WARNING: this will replace the application database. Type RESTORE to continue: '
read answer
[ "$answer" = "RESTORE" ] || exit 1
docker compose exec -T postgres pg_restore --clean --if-exists -U smartsecretary -d smartsecretary < "$1"
