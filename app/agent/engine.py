"""Agent turn engine. Plain async functions; wrapped as Temporal activities (app/activities.py) and
reused for the in-process fallback when Temporal is unreachable."""
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import Conversation, Message, Tenant, AgentTask
from app.agent.tools import TOOLS, run_tool
from app.agent.llm_chat import get_chat_llm

EMERGENCY = ["درد شدید", "خونریزی", "تنگی نفس", "بیهوش", "سکته", "خودکشی", "emergency", "severe pain", "can't breathe"]
EMERGENCY_REPLY = "این پیام نیاز به بررسی فوری دارد و به پذیرش ارجاع شد. در وضعیت اورژانسی فوراً با ۱۱۵ یا نزدیک‌ترین مرکز اورژانس تماس بگیرید."
DEGRADED_REPLY = "در حال حاضر نمی‌توانم پیام شما را پردازش کنم. درخواست شما به پذیرش ارجاع شد و همکاران به‌زودی پاسخ می‌دهند."

SYSTEM = """You are the AI receptionist ("منشی هوشمند") of the clinic «{clinic}». Reply in the user's language (default Persian), short and friendly.
Today is {today} ({tz}). Users may give Jalali (Persian) dates; convert them to Gregorian ISO dates for tools.
Your job is ADMINISTRATIVE only: find a doctor, find free times, book/cancel appointments, answer clinic logistics.
Rules:
- Never diagnose, interpret symptoms, or advise treatment/medication. For medical questions call request_human_handoff.
- Use tools for every fact about doctors, services and times. Never invent doctors, ids, prices or free slots.
- Offer only slots returned by find_available_slots; show them as a numbered list using each slot's label.
- Before book_appointment you need: chosen slot, full name, mobile number, and the user's explicit confirmation.
- Only claim a booking after book_appointment returns booked=true. If it errors with slot_taken, offer the fresh_slots.
- If the clinic has no matching doctor, you may call search_external_directory and present results as information only (not bookable here).
- If unsure or the user asks for a human, call request_human_handoff."""

async def _history(db, conv, limit=40):
    rows = (await db.scalars(select(Message).where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc()).limit(limit))).all()[::-1]
    msgs = []
    for r in rows:
        if r.direction == "inbound": msgs.append({"role": "user", "content": r.content})
        elif r.direction == "outbound": msgs.append({"role": "assistant", "content": r.content})
        elif r.direction == "tool_call":
            d = json.loads(r.content); msgs.append({"role": "assistant", "content": d.get("content") or None, "tool_calls": d["tool_calls"]})
        elif r.direction == "tool":
            d = json.loads(r.content); msgs.append({"role": "tool", "tool_call_id": d["tool_call_id"], "name": d["name"], "content": d["content"][:4000]})
    while msgs and msgs[0]["role"] != "user": msgs.pop(0)  # never start mid tool-exchange
    return msgs

async def prepare_turn(req: dict) -> dict:
    async with SessionLocal() as db:
        conv = await db.scalar(select(Conversation).where(Conversation.id == req["conversation_id"], Conversation.tenant_id == req["tenant_id"]))
        tenant = await db.scalar(select(Tenant).where(Tenant.id == req["tenant_id"]))
        if not conv or not tenant: raise ValueError("conversation not found")
        text = req["text"]
        if any(t in text.lower() for t in EMERGENCY):
            return {"immediate_reply": EMERGENCY_REPLY, "handoff": True}
        tz = ZoneInfo(tenant.timezone or "Asia/Tehran")
        sysmsg = SYSTEM.format(clinic=tenant.name, today=datetime.now(tz).strftime("%Y-%m-%d %A"), tz=tenant.timezone)
        hist = await _history(db, conv)
        return {"messages": [{"role": "system", "content": sysmsg}] + hist + [{"role": "user", "content": text}]}

async def llm_step(messages: list) -> dict:
    return await get_chat_llm().chat(messages, TOOLS)

async def exec_tool(req: dict) -> dict:
    async with SessionLocal() as db:
        conv = await db.scalar(select(Conversation).where(Conversation.id == req["conversation_id"], Conversation.tenant_id == req["tenant_id"]))
        return await run_tool(db, conv.tenant_id, conv, req["name"], req.get("arguments") or {})

async def persist_turn(req: dict) -> dict:
    """req: tenant_id, conversation_id, text, new_messages, reply, degraded, handoff"""
    async with SessionLocal() as db:
        conv = await db.scalar(select(Conversation).where(Conversation.id == req["conversation_id"], Conversation.tenant_id == req["tenant_id"]))
        tid, base, rows = conv.tenant_id, datetime.now(timezone.utc), []
        rows.append(("inbound", req["text"]))
        slots, appointment, handoff = None, None, bool(req.get("handoff"))
        for m in req.get("new_messages", []):
            if m["role"] == "assistant":
                rows.append(("tool_call", json.dumps({"content": m.get("content"), "tool_calls": m["tool_calls"]}, ensure_ascii=False)))
            else:
                rows.append(("tool", json.dumps({"tool_call_id": m["tool_call_id"], "name": m["name"], "content": m["content"]}, ensure_ascii=False)))
                try: res = json.loads(m["content"])
                except ValueError: res = {}
                if m["name"] == "find_available_slots" and res.get("slots"): slots = {"doctor": res["doctor"]["name"], "items": res["slots"]}
                if m["name"] == "book_appointment" and res.get("booked"): appointment = res; slots = None
                if m["name"] == "request_human_handoff": handoff = True
        rows.append(("outbound", req["reply"]))
        for i, (direction, content) in enumerate(rows):
            db.add(Message(tenant_id=tid, conversation_id=conv.id, direction=direction, content=content, created_at=base + timedelta(milliseconds=i)))
        if req.get("degraded") or (handoff and not conv.assigned_to_human and not any(m.get("name") == "request_human_handoff" for m in req.get("new_messages", []))):
            conv.assigned_to_human = True
            db.add(AgentTask(tenant_id=tid, conversation_id=conv.id, title="Review customer conversation",
                             description="Agent degraded" if req.get("degraded") else "Emergency/handoff keyword", status="pending",
                             priority="high" if req.get("handoff") else "normal"))
        await db.commit()
        return {"conversation_id": str(conv.id), "reply": req["reply"], "slots": slots, "appointment": appointment,
                "requires_human": conv.assigned_to_human, "intent": "appointment_booked" if appointment else ("human_handoff" if handoff else "chat")}

async def run_inprocess(req: dict) -> dict:
    prep = await prepare_turn(req)
    base = {"tenant_id": req["tenant_id"], "conversation_id": req["conversation_id"], "text": req["text"]}
    if prep.get("immediate_reply"):
        return await persist_turn({**base, "reply": prep["immediate_reply"], "handoff": True})
    msgs, new, final, degraded = prep["messages"], [], "", False
    try:
        for _ in range(settings.AGENT_MAX_STEPS):
            out = await llm_step(msgs)
            if not out["tool_calls"]: final = out["content"]; break
            a = {"role": "assistant", "content": out["content"], "tool_calls": out["tool_calls"]}
            msgs.append(a); new.append(a)
            for c in out["tool_calls"]:
                res = await exec_tool({**base, "name": c["name"], "arguments": c["arguments"]})
                t = {"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": json.dumps(res, ensure_ascii=False)}
                msgs.append(t); new.append(t)
        else:
            degraded = True
    except Exception:
        degraded = True
    if degraded or not final.strip(): final, degraded = DEGRADED_REPLY, True
    return await persist_turn({**base, "new_messages": new, "reply": final, "degraded": degraded})
