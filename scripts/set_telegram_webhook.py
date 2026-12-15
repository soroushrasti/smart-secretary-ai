import os, httpx
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
TOKEN=os.environ.get("TELEGRAM_BOT_TOKEN","")
BASE=os.environ.get("PUBLIC_WEBHOOK_BASE_URL","").rstrip("/")
SECRET=os.environ.get("TELEGRAM_WEBHOOK_SECRET","")
if not TOKEN or not BASE.startswith("https://") or not SECRET:
    raise SystemExit("Set TELEGRAM_BOT_TOKEN, HTTPS PUBLIC_WEBHOOK_BASE_URL and TELEGRAM_WEBHOOK_SECRET")
url=BASE+"/api/v1/webhooks/telegram"
r=httpx.post(f"https://api.telegram.org/bot{TOKEN}/setWebhook",json={"url":url,"secret_token":SECRET,"allowed_updates":["message"]},timeout=20)
r.raise_for_status(); print(r.json())
