import secrets, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
example=ROOT/".env.example"; target=ROOT/".env"
if target.exists(): raise SystemExit(".env already exists; refusing to overwrite it")

def ask(label, default):
    try:
        value=input(f"{label} [{default}]: ").strip()
    except EOFError:
        value=""
    return value or default

app_domain=ask("Frontend domain (hostname only)", "app.example.com").replace("https://","").replace("http://","").strip("/")
api_domain=ask("API domain (hostname only)", "api.example.com").replace("https://","").replace("http://","").strip("/")
acme_email=ask("TLS certificate email", "ops@example.com")
admin_email=ask("Initial admin email", "admin@example.com")
clinic_name=ask("Initial clinic name", "Demo Clinic")
values={
 "ENVIRONMENT":"production",
 "SECRET_KEY":secrets.token_urlsafe(48),
 "POSTGRES_PASSWORD":secrets.token_urlsafe(32),
 "MINIO_ACCESS_KEY":"ssa-"+secrets.token_hex(8),
 "MINIO_SECRET_KEY":secrets.token_urlsafe(32),
 "TELEGRAM_WEBHOOK_SECRET":secrets.token_urlsafe(32),
 "BOOTSTRAP_ADMIN_PASSWORD":secrets.token_urlsafe(20),
 "BOOTSTRAP_ADMIN_EMAIL":admin_email,
 "BOOTSTRAP_TENANT_NAME":clinic_name,
 "APP_DOMAIN":app_domain,
 "API_DOMAIN":api_domain,
 "ACME_EMAIL":acme_email,
 "CORS_ORIGINS":"https://"+app_domain,
 "PUBLIC_WEBHOOK_BASE_URL":"https://"+api_domain,
}
text=example.read_text(encoding="utf-8")
lines=[]
for line in text.splitlines():
    if "=" in line:
        key=line.split("=",1)[0]
        if key in values: line=f"{key}={values[key]}"
    lines.append(line)
target.write_text("\n".join(lines)+"\n",encoding="utf-8")
print("Created production backend/.env with fresh secrets.")
slug=re.sub(r"[^a-z0-9]+","-",clinic_name.lower()).strip("-") or "clinic"
print("Initial tenant slug: "+slug)
print("Initial admin email: "+admin_email)
print("Initial admin password (copy and store securely):")
print(values["BOOTSTRAP_ADMIN_PASSWORD"])
print("Still required: TELEGRAM_BOT_TOKEN, KAVENEGAR_API_KEY, SMTP credentials and approved LLM endpoint/model/API key.")
