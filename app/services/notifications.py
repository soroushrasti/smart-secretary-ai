import httpx
from app.core.config import settings

class NotificationResult:
    def __init__(self, ok: bool, provider_id: str = "", error: str = ""):
        self.ok, self.provider_id, self.error = ok, provider_id, error

async def send_telegram(chat_id: str, text: str) -> NotificationResult:
    token=settings.TELEGRAM_BOT_TOKEN
    if not token:
        return NotificationResult(False,error="Telegram bot token is not configured")
    url=f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r=await client.post(url,json={"chat_id":chat_id,"text":text})
            r.raise_for_status()
            data=r.json()
            return NotificationResult(bool(data.get("ok")),str(data.get("result",{}).get("message_id","")))
    except Exception as exc:
        return NotificationResult(False,error=type(exc).__name__)

async def send_sms_kavenegar(receptor: str, message: str) -> NotificationResult:
    # Kavenegar adapter is enabled only after a real API key is supplied.
    if not settings.KAVENEGAR_API_KEY:
        return NotificationResult(False,error="Kavenegar API key is not configured")
    url=f"https://api.kavenegar.com/v1/{settings.KAVENEGAR_API_KEY}/sms/send.json"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r=await client.post(url,data={"receptor":receptor,"message":message})
            r.raise_for_status()
            data=r.json()
            entries=data.get("entries") or []
            return NotificationResult(bool(entries),str(entries[0].get("messageid","")) if entries else "")
    except Exception as exc:
        return NotificationResult(False,error=type(exc).__name__)


def smtp_sender() -> str:
    """Sender address; falls back to the SMTP login (Gmail requires they match)."""
    return settings.SMTP_FROM or settings.SMTP_USERNAME

def smtp_configured() -> bool:
    return bool(settings.SMTP_HOST and smtp_sender() and settings.SMTP_USERNAME and settings.SMTP_PASSWORD)

def _send_email_sync(recipient: str, subject: str, body: str):
    import smtplib
    from email.message import EmailMessage
    msg=EmailMessage(); msg["From"]=smtp_sender(); msg["To"]=recipient; msg["Subject"]=subject; msg.set_content(body)
    with smtplib.SMTP(settings.SMTP_HOST,settings.SMTP_PORT,timeout=20) as server:
        server.ehlo()
        if settings.SMTP_USE_TLS: server.starttls(); server.ehlo()
        if settings.SMTP_USERNAME: server.login(settings.SMTP_USERNAME,settings.SMTP_PASSWORD)
        server.send_message(msg)

async def send_email(recipient: str, subject: str, body: str) -> NotificationResult:
    import asyncio, logging
    if not smtp_configured():
        return NotificationResult(False,error="SMTP is not configured")
    try:
        await asyncio.to_thread(_send_email_sync,recipient,subject,body)
        return NotificationResult(True)
    except Exception as exc:
        logging.getLogger(__name__).error("SMTP send failed via %s:%s: %s", settings.SMTP_HOST, settings.SMTP_PORT, type(exc).__name__)
        return NotificationResult(False,error=type(exc).__name__)

async def send_whatsapp(phone_number_id: str, to: str, text: str) -> NotificationResult:
    if not settings.WHATSAPP_ACCESS_TOKEN:
        return NotificationResult(False, error="WhatsApp access token is not configured")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"https://graph.facebook.com/v20.0/{phone_number_id}/messages",
                headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"},
                json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}})
            r.raise_for_status()
            return NotificationResult(True, str((r.json().get("messages") or [{}])[0].get("id", "")))
    except Exception as exc:
        return NotificationResult(False, error=type(exc).__name__)
