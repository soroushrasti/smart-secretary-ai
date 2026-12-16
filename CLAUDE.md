# CLAUDE.md — read this first

Smart Secretary AI: multi-tenant SaaS "AI receptionist" for clinics (FastAPI + PostgreSQL + Temporal + Angular).
Full SDLC docs live in `docs/` (start with `docs/SDLC.md`). This file is the quick orientation.

## Repos (siblings under `C:\Users\RASTIS\PycharmProjects\`)
- `smart-secretary-ai`    — backend (this repo), Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic.
- `smart-secretary-ai-fe` — frontend, Angular 17 standalone components, Persian/RTL UI.

## Workflow rules from the user
- **Commit every change on `main`** (no feature branches) once it works. Never commit `.env` (gitignored, holds secrets).
- Docker is installed **inside WSL**, not Windows. Run docker via `wsl bash -c "cd /mnt/c/Users/RASTIS/PycharmProjects/smart-secretary-ai && docker compose ..."`.
  - Git Bash rewrites `/mnt/...` paths when passed as plain args; keep them inside the `bash -c "..."` string.
  - **WSL shuts down when idle and kills Docker** (whole stack restarts, API returns 500 "connection closed"). Keep a session alive: run `wsl sleep infinity` in the background.
- No Python on Windows (only WSL has 3.12). No `.venv` yet — user asked for one; needs `winget install Python.Python.3.12` first (pending approval).
- Windows has Node 24 + npm: frontend runs natively (`npm start` in the fe repo → http://localhost:4200).

## Run it
```
# backend (WSL): rebuild + start everything, waits for /health
wsl bash -c "bash /mnt/c/Users/RASTIS/PycharmProjects/smart-secretary-ai/scripts/dev_up.sh"      # or: ... dev_up.sh api worker
# frontend (Windows)
cd ../smart-secretary-ai-fe && npm install && npm start
```
Rebuild (`--build`) is required after any backend code/migration change — code is baked into the image.
First time: copy `.env.example` → `.env` and fill secrets (BOOTSTRAP_ADMIN_PASSWORD must be ≥14 chars).

URLs: API http://localhost:8000 (`/docs`, `/health`) · FE http://localhost:4200 · Temporal UI :8088 · Object-store console :9001.

## Gotchas already solved (don't re-debug)
- **MinIO image is gone from Docker Hub/quay** → compose uses `rustfs/rustfs:1.0.7` (S3-compatible). Service is still named `minio`, env vars still `MINIO_*`; app uses plain boto3.
- Temporal `DYNAMIC_CONFIG_FILE_PATH` must be `config/dynamicconfig/docker.yaml` (the `development-sql.yaml` file doesn't exist in the image).
- Migration 0002 once duplicated tables from 0001 (fixed). Keep migrations additive; one revision per change (`000N_name.py`).
- pip downloads can time out inside `docker build`; just retry.
- bcrypt limits passwords to 72 bytes → schemas cap password at 72.

## Architecture map (backend `app/`)
- `main.py` wires routers under `/api/v1`; `core/` config, security (JWT HS256, bcrypt), bootstrap (seeds demo clinic + admin).
- `models/entities.py`, `models/extended.py` — SQLAlchemy models. `schemas.py` — Pydantic.
- `api/`: `auth` (login, me) · `registration` (public signup) · `portal` (doctor/patient self-service) · `resources`/`operations`/`admin`/`documents`/`agent` (staff) · `webhooks` (Telegram/SMS).
- `services/`: scheduling, llm (gateway), notifications, storage (S3), audit, workflow_client (Temporal). `workflows/` + `worker.py` = Temporal.
- `skills/` = markdown prompts for the AI agent.

## Auth & roles (important security model)
- JWT carries `sub` + `tenant_id`; every query must filter by `tenant_id`.
- Roles: `admin`, `secretary` (staff) · `doctor` · `patient`.
- `deps.staff_user` guards ALL clinic-management routers (patients, appointments, doctors, documents, …). `doctor`/`patient` users get 403 there and may only use `/api/v1/portal/*`.
- When adding a new router: use `staff_user` for staff features, or an explicit role check for portal features. Never use bare `current_user` for tenant data.
- Registration (`/auth/register/{clinic,doctor,patient}`) is public. Doctors start `is_active=False` until staff call `POST /doctors/{id}/approve`. Patient signup is rejected if the phone already exists in that clinic (prevents claiming someone's record).

## Frontend map (`smart-secretary-ai-fe/src/app`)
- `core/auth.service.ts` (token + role signals in localStorage `ssa_token`/`ssa_role`), `auth.guard.ts` (`authGuard` = staff only, `loggedInGuard`), `api.service.ts`.
- `pages/`: login, register (3 tabs: patient/doctor/clinic), portal (doctor/patient), dashboard, data-page (generic CRUD table used by most staff pages), schedules, documents, conversations.
- Staff → sidebar shell at `/`; doctor/patient → `/portal`. API URL from `src/environments/environment.ts` or runtime `assets/config.js`.

## Status / backlog
See `docs/SDLC.md` §Roadmap. Not yet done: `.venv`, automated tests for registration/portal, rate limiting on public signup, email/SMS verification, password reset, token refresh endpoint, doctor self-service schedule editing, Prometheus/Grafana.

## Server deployment
`deploy/server-deploy.sh` is a self-contained script for a Linux server: upload only that file and run `sudo bash server-deploy.sh` (re-run to update). It installs docker, clones/updates both repos from GitHub (`/opt/smart-secretary`), creates `.env` once with random secrets, writes a compose override (publishes API on 8000, builds FE nginx on 80, sets `API_URL`/CORS to `PUBLIC_HOST`) and starts everything. Options via env vars (see script header). It deploys what is **pushed to GitHub** — push `main` of both repos first. Untested on a real server so far (compose merge was validated locally).

## AI agent (the core product)
- Public chat `POST /api/v1/public/chat` (+ Telegram `/webhooks/telegram`, WhatsApp `/webhooks/whatsapp`) → `services/agent.run_agent_turn` → **`AgentTurnWorkflow`** (Temporal, `workflows/agent_turn.py`): activities `agent_prepare → (agent_llm_step → agent_run_tool)* → agent_persist` (wrappers over `agent/engine.py`). Falls back to in-process if Temporal is unreachable (`AGENT_USE_TEMPORAL=false` forces it).
- `agent/tools.py` = tool schemas + implementations (search doctors, slots, book with per-doctor advisory lock + idempotency key, list/cancel, external directory, human handoff). Appointment list/cancel is scoped to the creating conversation (no phone-only access).
- `agent/llm_chat.py`: `LLM_MODE=mock` (rule-based, no LLM) | `openai_compatible` | `ollama`. Local model: `docker compose --profile local-llm up -d ollama`, `docker compose exec ollama ollama pull qwen2.5:7b-instruct`, then `LLM_MODE=ollama LLM_BASE_URL=http://ollama:11434/v1 LLM_MODEL=qwen2.5:7b-instruct`. Local-model path is NOT yet tested here.
- Tool exchanges are stored as `Message` rows with direction `tool_call`/`tool` (staff message view filters to inbound/outbound).
- External directory (`services/directory.py`, `EXTERNAL_DIRECTORY_URL` template with `{query}`/`{city}`): informational only, disabled when empty; the real Paziresh24/other API endpoint is not verified.
- Worktrees: `scripts/dev_up_project.sh` pins compose project name; `scripts/seed_demo.py`, `chat_smoke.py`, `list_agent_workflows.py` run inside the api container (`docker compose exec -T api python - < scripts/x.py`).
- FE: `/` is now the public chat (`pages/chat.component.ts`); staff dashboard moved to `/dashboard`.
