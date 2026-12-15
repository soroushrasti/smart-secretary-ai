# Smart Secretary AI — SDLC Documentation

Single source of truth for requirements, design, build/run, test, deploy and roadmap. Keep it updated with every change (commit on `main`).

## 1. Vision & scope
AI receptionist for service businesses; first market = clinics (medical, dental, skin, physio). Not a chatbot: an executing agent that books, cancels, reschedules, reminds and escalates to a human secretary. Generic engine, first product specialised for clinics. UI language: Persian (RTL).
Team (from kickoff): Soroush (tech lead: backend/architecture/Temporal/deploy), Fereshteh (Angular frontend), Yasaman (AI skills, LLM, Telegram/SMS integrations). Target: 6-week MVP for one pilot clinic. Budget ≈ $650–750/month infra (cap $1000), Iran-hosted, API-based LLM, no GPU.

## 2. Requirements
### Functional (MVP)
| Area | Requirement | Status |
|---|---|---|
| Clinic mgmt | tenants, doctors, services, working hours/schedules, holidays, staff users | Done (staff API + UI) |
| Registration | clinic signup (creates tenant+admin), doctor signup (needs approval), patient signup; register icon/link on login page | **Done** |
| Patients | create/list, history, contact info | Done (staff); patient self-profile minimal |
| Appointments | availability, book, cancel, reschedule, confirm, double-booking protection, idempotency | Done; patients book/cancel via portal |
| AI agent | Persian NL, intent, tool calling, handoff | Starter (LLM gateway + mock mode); needs real-LLM evaluation |
| Workflows | Temporal reminders, retry, human approval, survive restarts | Reminder workflow done; approval flow partial |
| Channels | Telegram webhook, SMS (Kavenegar), email | Starter code; needs real credentials/testing |
| Secretary panel | patients, appointments, conversations, tasks, approve/reject, workflows | Partial (see UI pages) |
| Documents | private upload/download (S3) | Done |
### Non-functional
Tenant isolation on every query · role-based access · audit log · idempotent booking · secrets only via env · production startup checks for weak secrets (`main.py` lifespan) · RTL/responsive UI.

## 3. Architecture
Modular monolith. Clients (Angular, Telegram, SMS, later Flutter) → FastAPI (`/api/v1`) → PostgreSQL (state), Redis (cache), S3-compatible store (RustFS, was MinIO) for files, Temporal (durable workflows; business state stays in Postgres).
Compose services: `postgres, redis, minio(rustfs), temporal, temporal-ui, api, worker`. API container runs `alembic upgrade head` then uvicorn.
Planned prod layout: app server (nginx+API+static FE), AI/workflow server (worker), DB server (Postgres/Redis/backups), private network for internal services.

## 4. Data model (PostgreSQL)
`tenants` · `users(role)` · `doctors(user_id?, is_active)` · `services` · `patients(user_id?, unique(tenant,phone))` · `appointments` · `conversations/messages` · `agent_tasks` · `integrations` · `doctor_schedules` · `working_hours` · `clinic_holidays` · `audit_logs/audit_events` · `notifications/notification_logs` · `documents`.
Migrations: `migrations/versions/0001_initial` → `0002_scheduling_audit` → `0003_documents` → `0004_registration` (adds `doctors.user_id`, `patients.user_id`).

## 5. API summary (`/api/v1`, see `docs/API_REFERENCE.md` and `/docs`)
- Public: `POST /auth/login`, `POST /auth/register/{clinic|doctor|patient}`, `GET /auth/clinics`, `GET /health` (no prefix).
- Any user: `GET /auth/me`.
- Staff (admin/secretary): doctors (+`POST /doctors/{id}/approve`), services, patients, appointments (+cancel/confirm/reschedule), availability, schedules, holidays, conversations, tasks, notifications, audit-logs, documents, admin/integrations, agent.
- Portal (doctor/patient): `GET /portal/me`, `GET /portal/appointments`; patient only: `GET /portal/doctors|services|availability`, `POST /portal/appointments`, `PATCH /portal/appointments/{id}/cancel`.
Register payloads: clinic `{clinic_name, full_name, email, password}` · doctor `{tenant_slug, full_name, email, password, specialty}` · patient `{tenant_slug, full_name, email, password, phone}`. Response `{access_token, token_type, role, tenant_slug}`. Password 8–72 chars. Email unique per tenant (stored lowercase).

## 6. Security
JWT (HS256, 60 min, no refresh yet) · bcrypt · tenant filter everywhere · `staff_user` dependency blocks doctor/patient from clinic-management data · doctors unbookable until approved · patient phone-claim protection · CORS limited to `CORS_ORIGINS` · prod refuses weak secrets. Gaps: no rate limiting/captcha on public signup, no email/phone verification, no password reset, uploads lack malware scan (see `SECURITY.md`, `DEPLOYMENT_CHECKLIST.md`).

## 7. Development environment
See `CLAUDE.md` (WSL docker quirks, commands, gotchas). Dev loop: edit → `dev_up.sh` → exercise via curl/`/docs`/FE → commit on `main`.
Frontend: `npm start` (hot reload), `npx ng build` to type-check.

## 8. Testing
Existing: `tests/test_llm.py` (pytest). Manual E2E done for registration: clinic→doctor→patient signup, duplicate phone 409, staff routes 403 for doctor/patient, doctor approval → bookable, case-insensitive login. TODO: pytest suite against a test DB for registration/portal/booking, Persian conversation test set, LLM-outage tests, Playwright for FE.

## 9. Build, release, operations
Docker images built from `Dockerfile` (backend) and FE `Dockerfile` (node build → nginx, runtime `API_URL` via `docker-entrypoint.d/40-env-config.sh`). CI in `.github/`. Deploy templates in `deploy/`; checklist in `DEPLOYMENT_CHECKLIST.md`. Back up Postgres + object store; monitoring (Prometheus/Grafana) not yet built.

## 10. Roadmap (6-week plan status)
1. Foundation ✔ · 2. Core business ✔ (+registration) · 3. AI agent (orchestrator/tools: starter) · 4. Temporal approval flows (partial) · 5. Integrations (Telegram/SMS real creds, reminders) · 6. Prod/pilot (backup, monitoring, security review).
Next up: `.venv`; pytest for new code; signup rate limiting + verification; password reset; refresh tokens; doctor portal (own schedule editing); secretary UI for linking existing patient records to signups; real LLM provider eval; Prometheus/Grafana.

## 11. Change log
- Replaced MinIO with RustFS in compose; fixed Temporal config path; fixed duplicate tables in migration 0002.
- Added clinic/doctor/patient registration, role guards, portal API (BE) and register/portal pages with role-based routing (FE).
- Added `deploy/server-deploy.sh` (one-file Linux server deploy); FE auth calls now honour runtime `API_URL`.
