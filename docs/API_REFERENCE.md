# API reference (prefix `/api/v1`)

All endpoints require `Authorization: Bearer <access_token>` except `/health`, `/auth/login`, and inbound Telegram webhook. Tenant scope is derived from the verified JWT, never from a client-supplied tenant id.

## Authentication
- `POST /auth/login` — `{email, password, tenant_slug}`
- `GET /auth/me`

## Clinic resources
- `GET/POST /doctors`
- `GET/POST /services`
- `GET/POST /patients`
- `GET/POST /appointments` — send `Idempotency-Key` header when retrying a create request
- `PATCH /appointments/{id}/cancel`
- `POST /appointments/{id}/confirm`
- `POST /appointments/{id}/reschedule` — `{start_at}` with timezone offset

## Scheduling
- `GET/POST /schedules` — weekday 0=Monday through 6=Sunday; local clinic times
- `DELETE /schedules/{id}`
- `GET /availability?doctor_id=...&service_id=...&day=YYYY-MM-DD`
- `GET/POST /holidays`

## Conversations and agent
- `GET/POST /conversations`
- `GET /conversations/{id}/messages`
- `POST /conversations/{id}/messages`
- `POST /conversations/{id}/handoff`
- `POST /agent/classify`
- `POST /agent/message` — `{message, conversation_id?, channel?}`
- `GET/PATCH /tasks`

## Administration, notifications and files
- `GET /admin/tenant`
- `GET/POST /admin/integrations`
- `GET/POST /notifications`
- `GET /audit-logs`
- `POST /documents` multipart file; PDF/JPEG/PNG, 10 MB max
- `GET /documents`
- `GET /documents/{id}/download`

## Webhooks
- `POST /webhooks/telegram` — Telegram secret-token header supported
- Other provider webhooks return 501 until their signature-verified adapter is implemented.

Interactive API docs are served at `/docs` in the API container. Disable or protect public docs in production if required by your threat model.
