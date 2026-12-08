# Deployment checklist — read before exposing this service

## Before deployment
- [ ] Choose the production hostnames for frontend and API.
- [ ] Create a unique `.env`; do not commit it.
- [ ] Generate a long random `SECRET_KEY` and unique PostgreSQL/MinIO passwords.
- [ ] Change the bootstrap admin password and remove/disable bootstrap credentials after first creation.
- [ ] Set `CORS_ORIGINS` to the exact frontend origin.
- [ ] Set frontend `src/environments/environment.ts` `apiUrl` to the HTTPS API URL before building.
- [ ] Confirm the LLM provider contract, availability in the deployment country, privacy terms and data residency.
- [ ] Configure SMS/Telegram/email provider credentials and implement webhook signature verification.
- [ ] Configure domain DNS and TLS certificates.
- [ ] Firewall all data services; only expose 80/443 through a reverse proxy.

## Deploy
1. Clone backend and frontend repositories as sibling directories.
2. Run `python scripts/init_env.py` to generate secrets and create `.env`; update the email, clinic name, domains and provider credentials.
3. Set `ENVIRONMENT=production`, `CORS_ORIGINS=https://<app-domain>`, and correct `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL`, `PUBLIC_WEBHOOK_BASE_URL`.
4. Run `docker compose -f docker-compose.yml -f deploy/docker-compose.edge.yml up --build -d`.
4. Check `docker compose ps` and `docker compose logs -f api worker`.
5. Open `/health` and `/docs` through the API host.
6. Build and deploy frontend using its Dockerfile or a static hosting service.
7. Test login, tenant separation, patient creation, appointment overlap rejection, cancellation and backups.

## Important MVP gaps to close before real clinics
This package is an application foundation and local MVP scaffold. Before production use, complete:
- database migration review and automated integration tests against PostgreSQL;
- tenant onboarding and user/role/permission management;
- working availability search, recurring doctor schedules, holidays and room/resource constraints;
- full appointment reschedule, confirmation, cancellation policies and reminder scheduling;
- real SMS/email/Telegram provider adapters and webhook signature verification;
- patient consent, privacy policy, retention/deletion/export workflows and audit log;
- document upload/download authorization and malware scanning;
- rate limiting, brute-force protection, refresh-token/session revocation and password reset;
- monitoring/alerting, backup/restore drills, disaster recovery and load/security testing;
- frontend forms for all workflows and accessibility/mobile acceptance tests.

Do not use the system for diagnosis, triage or treatment advice. Clinical symptoms, medication questions,
urgent requests and uncertain cases must be routed to qualified human staff/emergency services.
