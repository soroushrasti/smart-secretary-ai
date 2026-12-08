# Smart Secretary AI — Backend

Backend foundation for a multi-tenant AI receptionist SaaS.

## Included
- FastAPI REST API, JWT authentication, tenant isolation
- PostgreSQL + SQLAlchemy 2 async models
- Alembic migration scaffold
- Patient, doctor, service, appointment, conversation, message and task APIs
- Appointment conflict protection and idempotency key support
- Temporal workflow starter for appointment reminders / follow-ups
- LLM gateway abstraction with OpenAI-compatible provider and deterministic fallback
- Telegram webhook starter, generic webhook endpoint
- Redis, MinIO, Temporal server/UI in Docker Compose
- Health checks, structured logging, tests and deployment templates

## Quick start
1. Copy `.env.example` to `.env` and change every secret.
2. `docker compose up --build -d`
3. API docs: `http://localhost:8000/docs`
4. Temporal UI: `http://localhost:8088`
5. MinIO console: `http://localhost:9001`

Default bootstrap admin is created only when `BOOTSTRAP_ADMIN_EMAIL` and
`BOOTSTRAP_ADMIN_PASSWORD` are set. Change these before first launch.

## Important deployment steps
- Put API behind HTTPS reverse proxy; never expose PostgreSQL, Redis, MinIO or Temporal gRPC publicly.
- Set `CORS_ORIGINS` to the real frontend origin.
- Set strong unique secrets and provider credentials.
- Configure SMTP/SMS/Telegram credentials and LLM endpoint only after checking provider terms,
  data processing, residency and privacy obligations. Do not send sensitive patient data to
  an unvetted provider.
- Run migrations: `docker compose exec api alembic upgrade head`.
- Back up PostgreSQL and MinIO and test restore.
- Configure monitoring, firewall, log retention and alerting.
- Review legal/medical privacy requirements in the country where the clinic operates.

This is a deployable MVP foundation, not a certified medical system or a substitute for
security review, load testing, operational runbooks and clinic acceptance testing.

## Production with a domain (two repositories side by side)
1. Clone `smart-secretary-ai` and `smart-secretary-frontend` into sibling directories.
2. In backend, copy `.env.example` to `.env`; set unique passwords, `SECRET_KEY`, bootstrap admin, domains and provider credentials.
3. Set `ENVIRONMENT=production`, `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL`, and `PUBLIC_WEBHOOK_BASE_URL=https://API_DOMAIN`.
4. From the backend directory run:
   `docker compose -f docker-compose.yml -f deploy/docker-compose.edge.yml up --build -d`
5. Set up Telegram webhook with `python scripts/set_telegram_webhook.py` after DNS and HTTPS work.
6. Configure Kavenegar and/or SMTP credentials. Configure an approved LLM endpoint only after privacy/provider review.
7. Back up PostgreSQL and MinIO off-server and test restore.

Do not expose demo data or accept real patient files until security, privacy, retention and malware-scanning reviews are complete.

## Default integration choices
- Scheduling and durable reminders: Temporal.
- Database: PostgreSQL; cache: Redis; private file storage: MinIO.
- Reverse proxy and automatic TLS: Caddy.
- Iranian SMS: Kavenegar adapter.
- Chat: official Telegram Bot API using a shared bot and per-clinic `/start` deep links.
- Email: SMTP adapter.
- AI: OpenAI-compatible provider interface; no vendor or API key is hard-coded.
