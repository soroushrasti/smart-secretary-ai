# Appointment booking skill

## Scope
Administrative appointment discovery and booking only. Never diagnose, prescribe, triage, or interpret clinical symptoms.

## Required information
- Patient identity and a verified contact channel
- Doctor or specialty
- Service
- Preferred date/time window
- Explicit confirmation before final booking

## Execution policy
1. Collect missing fields; do not invent values.
2. Query `/scheduling` or `/availability` using the tenant timezone.
3. Offer only slots returned by the scheduling API.
4. Re-check availability at booking time; the database is authoritative.
5. Use an idempotency key and do not claim a booking until the API confirms it.
6. Send a confirmation only after the appointment transaction commits.
7. On conflicts, offer fresh slots; on uncertainty, create a human handoff task.
