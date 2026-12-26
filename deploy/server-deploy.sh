#!/usr/bin/env bash
# Smart Secretary AI — one-file server deploy (backend + frontend) for a Linux server.
#
# Usage (as root, or a user with sudo):
#   scp server-deploy.sh user@server:~ && ssh user@server 'sudo bash server-deploy.sh'
# Re-run the same command any time to pull the latest changes and redeploy.
#
# What it does (idempotent):
#   1. installs git/curl/openssl/docker (+compose plugin) if missing
#   2. clones both repos, or fetches and resets them to the latest origin/<branch>
#   3. creates the backend .env ONCE with random secrets (never overwritten afterwards)
#   4. builds and starts everything with docker compose: postgres, redis, object store,
#      temporal, api, worker and the frontend (nginx)
#   5. waits for the API to be healthy and prints the URLs
#
# Optional environment variables:
#   BASE_DIR      install dir                 (default /opt/smart-secretary)
#   BRANCH        git branch to deploy        (default main)
#   PUBLIC_HOST   domain or public IP users open in the browser (default: auto-detected)
#   FE_PORT       public frontend port        (default 80)
#   API_PORT      public API port             (default 8000)
#   GITHUB_TOKEN  token for private repos (read access)
#   BACKEND_REPO / FRONTEND_REPO  override clone URLs
#   SMTP_USERNAME / SMTP_PASSWORD  mail login for password-reset emails (Gmail address + app password).
#                 Saved in .env; later runs may omit them. Optional: SMTP_HOST (default smtp.gmail.com),
#                 SMTP_PORT (587), SMTP_FROM (default = SMTP_USERNAME), SMTP_USE_TLS (true)
#
# NOTE: deploy clones are for deployment only. Local edits inside them are discarded on update
# (git reset --hard). The .env file and docker volumes (database, files) are kept.
set -euo pipefail

BASE_DIR="${BASE_DIR:-/opt/smart-secretary}"
BRANCH="${BRANCH:-main}"
FE_PORT="${FE_PORT:-80}"
API_PORT="${API_PORT:-8000}"
BACKEND_REPO="${BACKEND_REPO:-https://github.com/soroushrasti/smart-secretary-ai.git}"
FRONTEND_REPO="${FRONTEND_REPO:-https://github.com/soroushrasti/smart-secretary-ai-fe.git}"
BACKEND_DIR="$BASE_DIR/smart-secretary-ai"
FRONTEND_DIR="$BASE_DIR/smart-secretary-ai-fe"
OVERRIDE="$BASE_DIR/docker-compose.server.yml"

log()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ---- privileges -------------------------------------------------------------
if [ "$(id -u)" -ne 0 ]; then
  command -v sudo >/dev/null || die "Run as root or install sudo."
  exec sudo -E bash "$0" "$@"
fi

# ---- prerequisites ----------------------------------------------------------
install_pkgs() {
  if   command -v apt-get >/dev/null; then apt-get update -y && DEBIAN_FRONTEND=noninteractive apt-get install -y "$@"
  elif command -v dnf     >/dev/null; then dnf install -y "$@"
  elif command -v yum     >/dev/null; then yum install -y "$@"
  else die "Unsupported package manager; install: $*"; fi
}
log "Checking prerequisites"
for bin in git curl openssl; do command -v "$bin" >/dev/null || install_pkgs "$bin"; done
if ! command -v docker >/dev/null; then
  log "Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker >/dev/null 2>&1 || true
docker compose version >/dev/null 2>&1 || install_pkgs docker-compose-plugin \
  || die "Docker Compose v2 plugin is required."
cv="$(docker compose version --short 2>/dev/null | sed "s/^v//")"
if [ "$(printf "%s\n2.24.0\n" "$cv" | sort -V | head -1)" != "2.24.0" ]; then
  die "Docker Compose >= 2.24 required (found $cv). Upgrade Docker: curl -fsSL https://get.docker.com | sh"
fi

# ---- clone / update repos ---------------------------------------------------
auth_url() {  # inject token for private repos without storing it in .git/config
  if [ -n "${GITHUB_TOKEN:-}" ]; then echo "$1" | sed "s#https://#https://x-access-token:${GITHUB_TOKEN}@#"; else echo "$1"; fi
}
sync_repo() {  # <url> <dir>
  local url="$1" dir="$2"
  if [ -d "$dir/.git" ]; then
    log "Updating $(basename "$dir")"
    git -C "$dir" fetch --prune "$(auth_url "$url")" "$BRANCH"
    git -C "$dir" checkout -q -B "$BRANCH" FETCH_HEAD
    git -C "$dir" reset --hard -q FETCH_HEAD
  else
    log "Cloning $(basename "$dir")"
    git clone --branch "$BRANCH" "$(auth_url "$url")" "$dir"
    git -C "$dir" remote set-url origin "$url"
  fi
  echo "   at $(git -C "$dir" log --oneline -1)"
}
mkdir -p "$BASE_DIR"
sync_repo "$BACKEND_REPO"  "$BACKEND_DIR"
sync_repo "$FRONTEND_REPO" "$FRONTEND_DIR"

# ---- public host ------------------------------------------------------------
if [ -z "${PUBLIC_HOST:-}" ]; then
  PUBLIC_HOST="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
  [ -n "$PUBLIC_HOST" ] || PUBLIC_HOST="$(hostname -I 2>/dev/null | awk '{print $1}')"
  [ -n "$PUBLIC_HOST" ] || die "Could not detect the server address; set PUBLIC_HOST=<domain-or-ip>."
fi
FE_ORIGIN="http://$PUBLIC_HOST"; [ "$FE_PORT" = "80" ] || FE_ORIGIN="$FE_ORIGIN:$FE_PORT"
API_ORIGIN="http://$PUBLIC_HOST:$API_PORT"

# ---- backend .env (created once) -------------------------------------------
ENV_FILE="$BACKEND_DIR/.env"
rand() { openssl rand -hex "${1:-16}"; }
if [ ! -f "$ENV_FILE" ]; then
  log "Creating $ENV_FILE with generated secrets"
  ADMIN_PASSWORD="$(rand 12)"   # 24 chars
  sed -e "s|^ENVIRONMENT=.*|ENVIRONMENT=production|" \
      -e "s|^SECRET_KEY=.*|SECRET_KEY=$(rand 32)|" \
      -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 16)|" \
      -e "s|^MINIO_ACCESS_KEY=.*|MINIO_ACCESS_KEY=$(rand 8)|" \
      -e "s|^MINIO_SECRET_KEY=.*|MINIO_SECRET_KEY=$(rand 16)|" \
      -e "s|^TELEGRAM_WEBHOOK_SECRET=.*|TELEGRAM_WEBHOOK_SECRET=$(rand 16)|" \
      -e "s|^BOOTSTRAP_ADMIN_PASSWORD=.*|BOOTSTRAP_ADMIN_PASSWORD=$ADMIN_PASSWORD|" \
      "$BACKEND_DIR/.env.example" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  NEW_ENV=1
else
  NEW_ENV=0
fi
# Keep host-dependent values in sync on every run (safe to re-apply).
set_env() { # KEY VALUE (safe for any characters)
  local tmp; tmp="$(mktemp)"
  grep -v "^$1=" "$ENV_FILE" > "$tmp" || true
  printf "%s=%s\n" "$1" "$2" >> "$tmp"
  cat "$tmp" > "$ENV_FILE"; rm -f "$tmp"
}
set_env CORS_ORIGINS "$FE_ORIGIN"
set_env PUBLIC_WEBHOOK_BASE_URL "$API_ORIGIN"
set_env FRONTEND_BASE_URL "$FE_ORIGIN"   # base of the password-reset link in emails
# SMTP (Gmail-style, same as finder_home_electric_charger). Only overwritten when passed in.
for k in SMTP_HOST SMTP_PORT SMTP_USERNAME SMTP_PASSWORD SMTP_FROM SMTP_USE_TLS; do
  if [ -n "${!k:-}" ]; then set_env "$k" "${!k}"; fi
done
# older .env files have an empty SMTP_HOST; default to Gmail like the other project
if [ -z "$(grep "^SMTP_HOST=" "$ENV_FILE" | cut -d= -f2-)" ]; then set_env SMTP_HOST smtp.gmail.com; fi
if [ -z "$(grep "^SMTP_USERNAME=" "$ENV_FILE" | cut -d= -f2-)" ] || [ -z "$(grep "^SMTP_PASSWORD=" "$ENV_FILE" | cut -d= -f2-)" ]; then
  SMTP_WARN=1
else
  SMTP_WARN=0
fi

# ---- compose override: publish API + add frontend ---------------------------
cat > "$OVERRIDE" <<EOF
# Generated by server-deploy.sh — do not edit (regenerated on every deploy).
services:
  api:
    ports: !override ["0.0.0.0:${API_PORT}:8000"]
  frontend:
    build: ${FRONTEND_DIR}
    environment:
      API_URL: ${API_ORIGIN}/api/v1
    ports: ["0.0.0.0:${FE_PORT}:80"]
    depends_on: [api]
    restart: unless-stopped
EOF

# ---- build & start ----------------------------------------------------------
cd "$BACKEND_DIR"
COMPOSE=(docker compose -p smart-secretary -f docker-compose.yml -f "$OVERRIDE")
log "Building and starting services (first build can take several minutes)"
"${COMPOSE[@]}" up -d --build --remove-orphans

log "Waiting for the API to become healthy"
ok=0
for _ in $(seq 60); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 3
done
if [ "$ok" -ne 1 ]; then
  "${COMPOSE[@]}" ps; "${COMPOSE[@]}" logs --tail 60 api
  die "API did not become healthy. See logs above."
fi
docker image prune -f >/dev/null 2>&1 || true

# ---- summary ----------------------------------------------------------------
log "Deployed"
"${COMPOSE[@]}" ps --format 'table {{.Service}}\t{{.Status}}'
cat <<EOF

  Frontend : $FE_ORIGIN
  API docs : $API_ORIGIN/docs
  Health   : $API_ORIGIN/health
EOF
if [ "$NEW_ENV" -eq 1 ]; then
  cat <<EOF

  First-run admin login (change the password afterwards):
    clinic id : $(grep '^BOOTSTRAP_TENANT_NAME=' "$ENV_FILE" | cut -d= -f2- | tr 'A-Z ' 'a-z-')
    email     : $(grep '^BOOTSTRAP_ADMIN_EMAIL=' "$ENV_FILE" | cut -d= -f2-)
    password  : $(grep '^BOOTSTRAP_ADMIN_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
  Secrets are stored in $ENV_FILE (mode 600). Back this file up.
EOF
fi
if [ "${SMTP_WARN:-0}" -eq 1 ]; then
  echo; echo "  WARNING: SMTP_USERNAME/SMTP_PASSWORD not set - password-reset emails are disabled."
  echo "  Re-run with SMTP_USERNAME=... SMTP_PASSWORD=... (see script header)."
fi
cat <<EOF

  Open firewall/security-group ports: ${FE_PORT} (frontend) and ${API_PORT} (API).
  Temporal UI, Postgres, Redis and the object-store console stay bound to localhost only.
  For HTTPS put a reverse proxy (Caddy/nginx, see deploy/Caddyfile.example) in front and
  re-run with PUBLIC_HOST=<your-domain>; use https URLs for CORS/API_URL if you do.
EOF
