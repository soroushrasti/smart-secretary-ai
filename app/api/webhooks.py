from fastapi import APIRouter, Request, HTTPException, Header
from sqlalchemy import select
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import Tenant, Conversation, Integration
from app.services.agent import process_inbound
from app.services.notifications import send_telegram, send_whatsapp
import hmac, hashlib
from fastapi import Query, Response
router=APIRouter(prefix="/webhooks",tags=["webhooks"])
@router.post("/telegram")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if not settings.TELEGRAM_BOT_TOKEN: raise HTTPException(503,"Telegram integration is not configured")
    if settings.TELEGRAM_WEBHOOK_SECRET and x_telegram_bot_api_secret_token != settings.TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(403,"Invalid Telegram webhook secret")
    payload=await request.json(); message=payload.get("message") or payload.get("edited_message") or {}
    chat=message.get("chat") or {}; chat_id=str(chat.get("id","")); text=(message.get("text") or "").strip()
    if not chat_id or not text: return {"accepted":True,"ignored":True}
    async with SessionLocal() as db:
        conv=await db.scalar(select(Conversation).where(Conversation.channel=="telegram",Conversation.external_id==chat_id,Conversation.status=="open"))
        if text.startswith("/start"):
            parts=text.split(maxsplit=1); slug=parts[1].strip() if len(parts)>1 else ""
            tenant=await db.scalar(select(Tenant).where(Tenant.slug==slug,Tenant.is_active.is_(True))) if slug else None
            if not tenant:
                reply="برای اتصال به کلینیک، از لینک اختصاصی دریافت‌شده از کلینیک استفاده کنید."
                await send_telegram(chat_id,reply); return {"accepted":True,"linked":False}
            if conv and conv.tenant_id!=tenant.id:
                conv.status="closed"
                conv=None
            if not conv:
                conv=Conversation(tenant_id=tenant.id,channel="telegram",external_id=chat_id); db.add(conv); await db.flush()
            integration=await db.scalar(select(Integration).where(Integration.tenant_id==tenant.id,Integration.provider=="telegram"))
            if not integration:
                db.add(Integration(tenant_id=tenant.id,provider="telegram",config={"mode":"shared_bot"},is_active=True))
            else: integration.is_active=True
            await db.commit()
            reply=f"سلام، به سامانه نوبت‌دهی {tenant.name} خوش آمدید. چطور می‌توانیم کمک کنیم؟"
            await send_telegram(chat_id,reply)
            return {"accepted":True,"linked":True}
        if not conv:
            await send_telegram(chat_id,"برای شروع، لطفاً از لینک اختصاصی کلینیک خود وارد ربات شوید.")
            return {"accepted":True,"linked":False}
        result=await process_inbound(db,conv.tenant_id,conv,text)
    await send_telegram(chat_id,result["reply"])
    return {"accepted":True,"intent":result["intent"],"requires_human":result["requires_human"]}
@router.get("/whatsapp")
async def whatsapp_verify(mode: str = Query(alias="hub.mode", default=""), token: str = Query(alias="hub.verify_token", default=""),
                          challenge: str = Query(alias="hub.challenge", default="")):
    if settings.WHATSAPP_VERIFY_TOKEN and mode == "subscribe" and hmac.compare_digest(token, settings.WHATSAPP_VERIFY_TOKEN):
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(403, "Verification failed")

@router.post("/whatsapp")
async def whatsapp_webhook(request: Request):
    """WhatsApp Cloud API. Tenant is resolved from an active Integration(provider=whatsapp, config.phone_number_id)."""
    if not settings.WHATSAPP_ACCESS_TOKEN: raise HTTPException(503, "WhatsApp integration is not configured")
    raw = await request.body()
    if settings.WHATSAPP_APP_SECRET:
        expected = "sha256=" + hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, request.headers.get("x-hub-signature-256", "")):
            raise HTTPException(403, "Invalid signature")
    payload = await request.json()
    handled = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            pnid = (value.get("metadata") or {}).get("phone_number_id", "")
            for msg in value.get("messages", []):
                text = ((msg.get("text") or {}).get("body") or "").strip(); sender = str(msg.get("from", ""))
                if not text or not sender: continue
                async with SessionLocal() as db:
                    tenant = None
                    integ = await db.scalar(select(Integration).where(Integration.provider == "whatsapp", Integration.is_active.is_(True),
                                                                     Integration.config["phone_number_id"].astext == pnid))
                    if integ: tenant = await db.scalar(select(Tenant).where(Tenant.id == integ.tenant_id, Tenant.is_active.is_(True)))
                    if not tenant and settings.WHATSAPP_DEFAULT_TENANT_SLUG:
                        tenant = await db.scalar(select(Tenant).where(Tenant.slug == settings.WHATSAPP_DEFAULT_TENANT_SLUG, Tenant.is_active.is_(True)))
                    if not tenant: continue
                    conv = await db.scalar(select(Conversation).where(Conversation.tenant_id == tenant.id, Conversation.channel == "whatsapp",
                                                                      Conversation.external_id == sender, Conversation.status == "open"))
                    if not conv:
                        conv = Conversation(tenant_id=tenant.id, channel="whatsapp", external_id=sender); db.add(conv); await db.flush()
                    result = await process_inbound(db, tenant.id, conv, text)
                await send_whatsapp(pnid, sender, result["reply"]); handled += 1
    return {"accepted": True, "handled": handled}

@router.post("/{provider}")
async def generic_webhook(provider: str, request: Request):
    raise HTTPException(501,f"Webhook adapter for {provider} is not implemented")
