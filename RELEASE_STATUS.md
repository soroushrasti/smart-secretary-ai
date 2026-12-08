# Release status and boundaries

This delivery is an expanded MVP codebase, not a certified production SaaS release.

## Implemented in this codebase
- FastAPI backend with PostgreSQL migrations and tenant-scoped queries
- JWT login with clinic slug, initial clinic/admin bootstrap
- Doctors, services, patients and appointment CRUD foundations
- Doctor weekly schedules, slot availability, clinic holidays
- Appointment conflict checks, idempotency key and PostgreSQL advisory lock
- Confirm/cancel/reschedule operations
- Temporal reminder workflow and Kavenegar SMS activity
- OpenAI-compatible LLM gateway with deterministic fallback and clinical-language handoff
- Telegram shared-bot onboarding through per-clinic `/start <tenant_slug>` links
- Telegram inbound message persistence and bot replies
- SMTP, Kavenegar SMS and Telegram outbound notification adapters
- Conversation inbox, human handoff tasks and audit log views
- Private MinIO document storage with tenant-scoped metadata/download endpoint
- Angular RTL admin panel, Docker, Caddy HTTPS overlay, CI workflows and backup scripts

## Still required before accepting real patient data
1. Add and verify tenant onboarding, user invitations, role/permission administration and MFA.
2. Add refresh-token/session revocation, password reset, login/API rate limits and security headers.
3. Complete end-to-end appointment booking from chat. The current agent classifies requests, asks for missing information and hands uncertain cases to staff; it does not autonomously book a chat request.
4. Implement official inbound SMS provider webhooks and any additional messaging channels. WhatsApp is not included.
5. Add document malware scanning, consent capture, retention/deletion/export and restore procedures.
6. Review privacy, health-data, data-residency and processor contracts for the country of operation.
7. Perform dependency audit, penetration test, load test, PostgreSQL migration test, browser E2E test and disaster-recovery drill.
8. Configure real domain names, DNS, server firewall, backups, Telegram bot, Kavenegar sender/API key, SMTP account and an approved LLM endpoint/model/API key.

## Verification performed in this workspace
- Python syntax compilation: passed
- Backend unit tests: 3 passed
- Alembic migration graph: 3 revisions, one head
- SQLAlchemy model registry: loaded successfully
- Docker Compose YAML parsing: passed
- Angular TypeScript parser syntax check: passed
- Full Angular `npm install` / production build and Docker end-to-end startup were not run in this workspace because package registry / Docker execution was unavailable.

Do not treat passing unit tests or syntax checks as a production security certification.
