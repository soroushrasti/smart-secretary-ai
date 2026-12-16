"""Tools the secretary agent can call. All data access is scoped by tenant_id; appointment
lookup/cancel is scoped to the conversation that created them (no phone-number-only access)."""
import hashlib, re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select, text
from app.models.entities import Doctor, Service, Patient, Appointment, Tenant, AgentTask
from app.services.scheduling import compute_slots, validate_slot
from app.services.directory import search_external

def _fn(name, desc, props=None, required=None):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}

TOOLS = [
    _fn("search_doctors", "Find clinic doctors by name or specialty. Empty query lists all.",
        {"query": {"type": "string"}}),
    _fn("list_services", "List bookable services with duration and price."),
    _fn("find_available_slots", "Next free appointment slots of a doctor (looks up to 7 days ahead).",
        {"doctor_id": {"type": "string"}, "service_id": {"type": "string", "description": "optional"},
         "from_date": {"type": "string", "description": "ISO date YYYY-MM-DD, optional"}}, ["doctor_id"]),
    _fn("book_appointment", "Book a slot. Only call after the patient explicitly confirmed slot, name and phone.",
        {"doctor_id": {"type": "string"}, "service_id": {"type": "string"},
         "start_at": {"type": "string", "description": "start_at exactly as returned by find_available_slots"},
         "patient_name": {"type": "string"}, "patient_phone": {"type": "string"}},
        ["doctor_id", "service_id", "start_at", "patient_name", "patient_phone"]),
    _fn("my_appointments", "Appointments booked in this conversation."),
    _fn("cancel_appointment", "Cancel an appointment booked in this conversation.",
        {"appointment_id": {"type": "string"}}, ["appointment_id"]),
    _fn("search_external_directory", "Search an external Iranian doctor directory when the clinic has no matching doctor. Informational only.",
        {"query": {"type": "string"}, "city": {"type": "string"}}, ["query"]),
    _fn("request_human_handoff", "Hand the conversation to clinic staff (medical questions, complaints, anything you cannot do).",
        {"reason": {"type": "string"}}, ["reason"]),
]

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
def normalize_text(s: str) -> str:
    return (s or "").translate(_FA_DIGITS).replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ").lower().strip()

def normalize_phone(raw: str) -> str | None:
    d = re.sub(r"\D", "", normalize_text(raw))
    if d.startswith("0098"): d = "0" + d[4:]
    elif d.startswith("98") and len(d) == 12: d = "0" + d[2:]
    elif len(d) == 10 and d.startswith("9"): d = "0" + d
    return d if 8 <= len(d) <= 15 else None

def fa_label(dt: datetime) -> str:
    try:
        import jdatetime
        jdatetime.set_locale("fa_IR")
        return jdatetime.datetime.fromgregorian(datetime=dt.replace(tzinfo=None)).strftime("%A %d %B %Y ساعت %H:%M")
    except Exception:
        return dt.strftime("%Y-%m-%d %H:%M")

_STOP = {"دکتر", "پزشک", "دکترا", "وقت", "نوبت", "رزرو", "میخوام", "می", "خوام", "یه", "یک", "برای", "از", "با", "به", "و", "در", "لطفا", "سلام"}

async def _tenant(db, tenant_id):
    return await db.scalar(select(Tenant).where(Tenant.id == tenant_id))

async def _slots_for(db, tenant, doctor, service, start_day: date, days=7, limit=8):
    out = []
    for i in range(days):
        for s, e in await compute_slots(db, tenant, doctor.id, service.duration_minutes, start_day + timedelta(days=i)):
            out.append({"index": len(out) + 1, "start_at": s.isoformat(), "label": fa_label(s)})
            if len(out) >= limit:
                return out
    return out

async def run_tool(db, tenant_id, conversation, name: str, args: dict) -> dict:
    try:
        fn = _IMPL.get(name)
        if not fn:
            return {"error": f"unknown tool {name}"}
        return await fn(db, tenant_id, conversation, args or {})
    except Exception as exc:  # tool errors are data for the model, not workflow failures
        await db.rollback()
        return {"error": f"{type(exc).__name__}: {exc}"[:300]}

async def _search_doctors(db, tid, conv, a):
    docs = (await db.scalars(select(Doctor).where(Doctor.tenant_id == tid, Doctor.is_active.is_(True)))).all()
    tokens = [t for t in re.split(r"[\s،,.؟?!]+", normalize_text(a.get("query", ""))) if len(t) > 1 and t not in _STOP]
    def hit(d):
        hay = normalize_text(d.full_name + " " + d.specialty)
        return any(t in hay for t in tokens)
    found = [d for d in docs if hit(d)] if tokens else docs
    return {"doctors": [{"id": str(d.id), "name": d.full_name, "specialty": d.specialty} for d in found[:20]],
            "matched_query": bool(tokens) and bool(found)}

async def _list_services(db, tid, conv, a):
    rows = (await db.scalars(select(Service).where(Service.tenant_id == tid, Service.is_active.is_(True)))).all()
    return {"services": [{"id": str(s.id), "name": s.name, "duration_minutes": s.duration_minutes, "price": float(s.price)} for s in rows]}

async def _find_slots(db, tid, conv, a):
    tenant = await _tenant(db, tid)
    doctor = await db.scalar(select(Doctor).where(Doctor.id == a.get("doctor_id"), Doctor.tenant_id == tid, Doctor.is_active.is_(True)))
    if not doctor: return {"error": "doctor not found"}
    q = select(Service).where(Service.tenant_id == tid, Service.is_active.is_(True))
    if a.get("service_id"): q = q.where(Service.id == a["service_id"])
    service = await db.scalar(q.order_by(Service.name))
    if not service: return {"error": "service not found"}
    tz = ZoneInfo(tenant.timezone or "Asia/Tehran")
    start = date.fromisoformat(a["from_date"]) if a.get("from_date") else datetime.now(tz).date()
    slots = await _slots_for(db, tenant, doctor, service, max(start, datetime.now(tz).date()))
    return {"doctor": {"id": str(doctor.id), "name": doctor.full_name, "specialty": doctor.specialty},
            "service": {"id": str(service.id), "name": service.name, "duration_minutes": service.duration_minutes},
            "timezone": str(tz), "slots": slots}

async def _book(db, tid, conv, a):
    tenant = await _tenant(db, tid)
    doctor = await db.scalar(select(Doctor).where(Doctor.id == a.get("doctor_id"), Doctor.tenant_id == tid, Doctor.is_active.is_(True)))
    service = await db.scalar(select(Service).where(Service.id == a.get("service_id"), Service.tenant_id == tid, Service.is_active.is_(True)))
    if not doctor or not service: return {"error": "doctor or service not found"}
    phone = normalize_phone(a.get("patient_phone", ""))
    name = (a.get("patient_name") or "").strip()
    if not phone or len(name) < 3: return {"error": "valid patient_name and patient_phone are required"}
    start = datetime.fromisoformat(a["start_at"])
    if start.tzinfo is None: start = start.replace(tzinfo=ZoneInfo(tenant.timezone or "Asia/Tehran"))
    if start <= datetime.now(start.tzinfo): return {"error": "slot is in the past"}
    ok, why = await validate_slot(db, tid, doctor.id, start, service.duration_minutes)
    if not ok: return {"error": why}
    key = f"conv:{conv.id}:" + hashlib.sha1(f"{doctor.id}{start.isoformat()}".encode()).hexdigest()[:16]
    existing = await db.scalar(select(Appointment).where(Appointment.tenant_id == tid, Appointment.idempotency_key == key))
    if existing and existing.status != "cancelled":
        return _appt(existing, doctor, service, tenant, already=True)
    # serialise bookings per doctor so two chats cannot take the same slot
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": str(doctor.id)})
    end = start + timedelta(minutes=service.duration_minutes)
    clash = await db.scalar(select(Appointment.id).where(Appointment.tenant_id == tid, Appointment.doctor_id == doctor.id,
        Appointment.status.in_(["confirmed", "pending"]), Appointment.start_at < end, Appointment.end_at > start))
    if clash:
        return {"error": "slot_taken", "fresh_slots": (await _find_slots(db, tid, conv, {"doctor_id": str(doctor.id), "service_id": str(service.id)})).get("slots", [])}
    patient = await db.scalar(select(Patient).where(Patient.tenant_id == tid, Patient.phone == phone))
    if not patient:
        patient = Patient(tenant_id=tid, full_name=name, phone=phone); db.add(patient); await db.flush()
    if not conv.patient_id: conv.patient_id = patient.id
    appt = Appointment(tenant_id=tid, patient_id=patient.id, doctor_id=doctor.id, service_id=service.id,
                       start_at=start, end_at=end, status="confirmed", notes="Booked by AI secretary", idempotency_key=key)
    db.add(appt); await db.commit()
    try:
        from app.services.workflow_client import schedule_reminder
        if start - timedelta(hours=24) > datetime.now(start.tzinfo):
            await schedule_reminder(str(appt.id), start)
    except Exception:
        pass  # booking is committed; reminder failure must not undo it
    return _appt(appt, doctor, service, tenant)

def _appt(a, doctor, service, tenant, already=False):
    tz = ZoneInfo(tenant.timezone or "Asia/Tehran")
    return {"booked": True, "already_booked": already, "appointment_id": str(a.id), "status": a.status,
            "doctor": doctor.full_name, "service": service.name, "start_at": a.start_at.isoformat(),
            "label": fa_label(a.start_at.astimezone(tz))}

async def _scoped_appts(db, tid, conv):
    return (await db.scalars(select(Appointment).where(Appointment.tenant_id == tid,
        Appointment.idempotency_key.like(f"conv:{conv.id}:%")).order_by(Appointment.start_at))).all()

async def _my(db, tid, conv, a):
    tenant = await _tenant(db, tid); tz = ZoneInfo(tenant.timezone or "Asia/Tehran")
    out = []
    for ap in await _scoped_appts(db, tid, conv):
        d = await db.get(Doctor, ap.doctor_id)
        out.append({"appointment_id": str(ap.id), "doctor": d.full_name if d else "", "status": ap.status,
                    "label": fa_label(ap.start_at.astimezone(tz))})
    return {"appointments": out, "note": "Only appointments booked in this chat are visible; for others hand off to staff."}

async def _cancel(db, tid, conv, a):
    ap = next((x for x in await _scoped_appts(db, tid, conv) if str(x.id) == a.get("appointment_id")), None)
    if not ap: return {"error": "appointment not found in this conversation"}
    ap.status = "cancelled"; await db.commit()
    try:
        from app.services.workflow_client import cancel_reminder
        await cancel_reminder(str(ap.id))
    except Exception:
        pass
    return {"cancelled": True, "appointment_id": str(ap.id)}

async def _external(db, tid, conv, a):
    return await search_external(a.get("query", ""), a.get("city", ""))

async def _handoff(db, tid, conv, a):
    conv.assigned_to_human = True
    db.add(AgentTask(tenant_id=tid, conversation_id=conv.id, title="Agent requested human review",
                     description=(a.get("reason") or "")[:500], status="pending", priority="normal"))
    await db.commit()
    return {"handoff": True}

_IMPL = {"search_doctors": _search_doctors, "list_services": _list_services, "find_available_slots": _find_slots,
         "book_appointment": _book, "my_appointments": _my, "cancel_appointment": _cancel,
         "search_external_directory": _external, "request_human_handoff": _handoff}
