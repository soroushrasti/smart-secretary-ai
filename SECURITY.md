# Security and privacy baseline

- TLS is required at the public reverse proxy.
- Never commit `.env`, provider credentials, patient exports or backups.
- Tenant identity comes from the verified JWT; never accept tenant_id from client payloads.
- Every tenant-owned query must filter by authenticated tenant.
- Do not log message bodies, medical notes, tokens or passwords.
- Configure backups, retention, access review and restore testing before production.
- Apply tenant-aware rate limits/WAF at the edge and monitor login failures.
- Use least-privilege DB credentials; do not expose database, Redis, Temporal or MinIO publicly.
- Clinical content, symptoms, medication and diagnosis requests are handed to qualified human staff.
- Document upload currently has MIME/signature checks but no antivirus scanner.
- This release does not provide MFA, refresh-token revocation, password reset, tenant self-service onboarding or a complete role/permission matrix.
- Review applicable privacy, medical-record and data-residency obligations with counsel.

This is a baseline checklist, not a penetration-test report or compliance certification.
