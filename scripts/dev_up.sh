#!/usr/bin/env bash
# Rebuild + start the backend stack (run inside WSL from repo root): bash scripts/dev_up.sh [services...]
cd "$(dirname "$0")/.." || exit 1
docker compose up -d --build "$@" 2>&1 | tail -5
for i in $(seq 40); do curl -sf localhost:8000/health >/dev/null && echo "API healthy" && break; sleep 2; done
docker compose ps --format '{{.Service}} {{.Status}}'
