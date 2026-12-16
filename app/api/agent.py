from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.deps import current_user, staff_user
from app.db.session import get_db
from app.models.entities import Conversation
from app.services.llm import get_llm
from app.services.agent import process_inbound
router=APIRouter(prefix="/agent",tags=["agent"])
class AgentRequest(BaseModel):
    message: str
class AgentMessageRequest(BaseModel):
    message: str
    conversation_id: UUID | None = None
    channel: str = "web"
@router.post("/classify")
async def classify(data: AgentRequest, user=Depends(staff_user)):
    result=await get_llm().classify_intent(data.message)
    return {"tenant_id":str(user.tenant_id), **result}
@router.post("/message")
async def agent_message(data:AgentMessageRequest,db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    if not data.message.strip(): raise HTTPException(422,"Message cannot be empty")
    if data.channel not in {"web","telegram","sms","whatsapp"}: raise HTTPException(422,"Unsupported channel")
    conversation=None
    if data.conversation_id:
        conversation=await db.scalar(select(Conversation).where(Conversation.id==data.conversation_id,Conversation.tenant_id==user.tenant_id))
        if not conversation: raise HTTPException(404,"Conversation not found")
    else:
        conversation=Conversation(tenant_id=user.tenant_id,channel=data.channel)
        db.add(conversation); await db.flush()
    result=await process_inbound(db,user.tenant_id,conversation,data.message)
    return {"conversation_id":str(conversation.id),**result}
