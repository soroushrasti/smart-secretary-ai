# Provider decisions and configuration

The project uses provider adapters rather than binding core business logic to one vendor.

## Language model
- Default: deterministic mock classifier (`LLM_MODE=mock`) so the service boots without an API account.
- Production option: any OpenAI-compatible chat-completions endpoint (`LLM_MODE=openai_compatible`).
- Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` only after confirming the provider is available to your company, its terms permit your use case, and its privacy/data-processing terms meet your obligations.
- Do not send identifiable patient data or medical records to an unvetted API. Prefer redaction/minimization and explicit consent where required.
- The LLM only classifies/summarizes administrative requests. It must not diagnose, prescribe, triage or decide emergency care.

## Messaging
- Telegram: official Bot API via one shared bot token; webhook secret validation is supported. Each clinic gets a deep link `https://t.me/<bot_username>?start=<tenant_slug>` to bind its chat to the correct tenant. A Telegram bot must be created and webhook registered against a public HTTPS endpoint.
- SMS: Kavenegar is the default Iranian SMS adapter. API key and approved sender-line setup are external prerequisites; other Iranian SMS gateways can be added behind the same adapter contract.
- Email: SMTP adapter is included; configure SMTP host, credentials, sender, TLS and SPF/DKIM/DMARC before use.
- WhatsApp: intentionally not included in the initial build. Add only through an official WhatsApp Business Platform provider and an approved business account; do not rely on unofficial session automation.

## Storage and operations
- MinIO is the S3-compatible object store starter.
- PostgreSQL stores business data; Redis is cache/ephemeral coordination, not the system of record.
- Temporal persists durable workflow state. Do not expose its gRPC endpoint publicly.
- Prometheus/Grafana can be added to the deployment profile; application health and container logs are available in this baseline.

## Telegram setup
1. Create a bot with BotFather and set `TELEGRAM_BOT_TOKEN`.
2. Generate a random webhook secret and set `TELEGRAM_WEBHOOK_SECRET`.
3. Set `PUBLIC_WEBHOOK_BASE_URL` to the public HTTPS API base URL.
4. Run `python scripts/set_telegram_webhook.py` with the backend environment loaded.
5. Give each clinic a deep link: `https://t.me/<bot_username>?start=<tenant_slug>`.

## Documents
Private MinIO storage is provisioned automatically. The API accepts PDF/JPEG/PNG up to 10 MB and proxies authenticated downloads. Add malware scanning and retention/deletion controls before accepting real medical records.
