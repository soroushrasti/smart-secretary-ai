from fastapi import APIRouter, Request, HTTPException, Header
from sqlalchemy import select
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import Tenant, Conversation, Integration
from app.services.agent import process_inbound
from app.services.notifications import send_telegram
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
@router.post("/{provider}")
async def generic_webhook(provider: str, request: Request):
    raise HTTPException(501,f"Webhook adapter for {provider} is not implemented")
