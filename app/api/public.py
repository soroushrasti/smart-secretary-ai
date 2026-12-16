"""Unauthenticated clinic chat: the public front door of the AI secretary."""
import secrets, time
from collections import defaultdict, deque
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import Tenant, Conversation, Message
from app.services.agent import run_agent_turn

router = APIRouter(prefix="/public", tags=["public"])
_hits: dict[str, deque] = defaultdict(deque)

def _limit(key: str, n=20, window=60):
    q, now = _hits[key], time.monotonic()
    while q and now - q[0] > window: q.popleft()
    if len(q) >= n: raise HTTPException(429, "Too many messages, please slow down")
    q.append(now)

class ChatIn(BaseModel):
    clinic_slug: str
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: UUID | None = None
    session_token: str | None = None

@router.get("/clinics")
async def clinics(db: AsyncSession = Depends(get_db)):
    if not settings.PUBLIC_CLINIC_DIRECTORY: return []
    rows = (await db.scalars(select(Tenant).where(Tenant.is_active.is_(True)).order_by(Tenant.name))).all()
    return [{"slug": t.slug, "name": t.name} for t in rows]

@router.post("/chat")
async def chat(data: ChatIn, request: Request, db: AsyncSession = Depends(get_db)):
    _limit(request.client.host if request.client else "unknown")
    tenant = await db.scalar(select(Tenant).where(Tenant.slug == data.clinic_slug, Tenant.is_active.is_(True)))
    if not tenant: raise HTTPException(404, "Clinic not found")
    if data.conversation_id:
        conv = await db.scalar(select(Conversation).where(Conversation.id == data.conversation_id, Conversation.tenant_id == tenant.id, Conversation.channel == "web"))
        if not conv or not data.session_token or not secrets.compare_digest(conv.external_id, data.session_token):
            raise HTTPException(403, "Invalid chat session")
    else:
        conv = Conversation(tenant_id=tenant.id, channel="web", external_id=secrets.token_urlsafe(24))
        db.add(conv); await db.flush()
    await db.commit()
    result = await run_agent_turn(tenant.id, conv.id, data.message.strip())
    return {**result, "session_token": conv.external_id, "clinic": tenant.name}

@router.get("/chat/{conversation_id}")
async def history(conversation_id: UUID, token: str = Query(...), db: AsyncSession = Depends(get_db)):
    conv = await db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.channel == "web"))
    if not conv or not secrets.compare_digest(conv.external_id, token): raise HTTPException(403, "Invalid chat session")
    rows = (await db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.direction.in_(["inbound", "outbound"])).order_by(Message.created_at))).all()
    return [{"role": "user" if r.direction == "inbound" else "assistant", "content": r.content} for r in rows]
