#!/usr/bin/env bash
# Like dev_up.sh but pins the compose project name, so it can be run from a git worktree
# while reusing the main checkout's containers/volumes. Usage: bash scripts/dev_up_project.sh [services...]
cd "$(dirname "$0")/.." || exit 1
docker compose -p smart-secretary-ai up -d --build "$@" 2>&1 | tail -6
for i in $(seq 40); do curl -sf localhost:8000/health >/dev/null && echo "API healthy" && break; sleep 2; done
docker compose -p smart-secretary-ai ps --format '{{.Service}} {{.Status}}'
