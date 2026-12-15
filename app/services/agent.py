from sqlalchemy import select
from app.models.entities import Conversation, Message, AgentTask
from app.services.llm import get_llm
async def process_inbound(db, tenant_id, conversation, message_text):
    db.add(Message(tenant_id=tenant_id,conversation_id=conversation.id,direction="inbound",content=message_text))
    result=await get_llm().classify_intent(message_text)
    intent=result.get("intent","human_handoff")
    requires_human=bool(result.get("requires_human",True)) or intent in {"human_handoff","general_question"}
    if requires_human:
        conversation.assigned_to_human=True
        db.add(AgentTask(tenant_id=tenant_id,conversation_id=conversation.id,
            title="Review customer conversation",description=f"Intent: {intent}. Human review required.",
            status="pending",priority="high" if intent=="human_handoff" else "normal"))
        reply=result.get("reply") or "درخواست شما برای بررسی به پذیرش ارجاع شد."
    elif intent=="appointment":
        reply="برای بررسی زمان‌های خالی، لطفاً نام و نام خانوادگی، پزشک یا تخصص موردنظر، نوع خدمت و تاریخ/ساعت پیشنهادی را ارسال کنید. ثبت نهایی پس از تأیید شما انجام می‌شود."
    elif intent in {"cancel_appointment","reschedule_appointment"}:
        reply="برای پیدا کردن نوبت، لطفاً نام و شماره تماس ثبت‌شده و تاریخ نوبت فعلی را ارسال کنید. درخواست برای تأیید به پذیرش ارجاع می‌شود."
        conversation.assigned_to_human=True
        db.add(AgentTask(tenant_id=tenant_id,conversation_id=conversation.id,
            title="Review appointment change request",description=f"Intent: {intent}",status="pending",priority="normal"))
    else:
        reply="پیام شما دریافت شد. اگر موضوع مربوط به علائم، دارو یا درمان است، آن را با پزشک یا پذیرش مطرح می‌کنیم."
        conversation.assigned_to_human=True
    db.add(Message(tenant_id=tenant_id,conversation_id=conversation.id,direction="outbound",content=reply))
    await db.commit()
    return {"intent":intent,"reply":reply,"requires_human":conversation.assigned_to_human}
