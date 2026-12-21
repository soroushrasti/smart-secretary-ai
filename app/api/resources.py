import uuid
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import timedelta
from app.db.session import get_db
from app.deps import current_user, staff_user
from app.models.entities import Doctor, Service, Patient, Appointment, Conversation, Message, AgentTask
from app.services.audit import record_audit
from app.services.workflow_client import schedule_reminder, cancel_reminder
from app.services.notifications import send_telegram
from app.services.scheduling import validate_slot
from app.schemas import *
router = APIRouter(tags=["clinic"])
def tenant_filter(model, user):
    return model.tenant_id == user.tenant_id

@router.get("/doctors", response_model=list[DoctorOut])
async def doctors(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(Doctor).where(tenant_filter(Doctor,user)).order_by(Doctor.full_name))).all())
@router.post("/doctors", response_model=DoctorOut)
async def add_doctor(data: DoctorIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=Doctor(tenant_id=user.tenant_id, **data.model_dump()); db.add(obj); await db.commit(); await db.refresh(obj); return obj
@router.patch("/doctors/{doctor_id}", response_model=DoctorOut)
async def update_doctor(
    doctor_id: uuid.UUID,
    data: DoctorUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(staff_user)
):
    doctor = await db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id,
            tenant_filter(Doctor, user)
        )
    )

    if not doctor:
        raise HTTPException(404, "Doctor not found")

    updates = data.model_dump(exclude_unset=True, exclude_none=True)

    for field, value in updates.items():
        setattr(doctor, field, value)

    await db.commit()
    await db.refresh(doctor)
    return doctor
@router.get("/services", response_model=list[ServiceOut])
async def services(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(Service).where(tenant_filter(Service,user)))).all())
@router.post("/services", response_model=ServiceOut)
async def add_service(data: ServiceIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=Service(tenant_id=user.tenant_id, **data.model_dump()); db.add(obj); await db.commit(); await db.refresh(obj); return obj
@router.patch("/services/{service_id}", response_model=ServiceOut)
async def update_service(
    service_id: uuid.UUID,
    data: ServiceUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(staff_user)
):
    service = await db.scalar(
        select(Service).where(
            Service.id == service_id,
            tenant_filter(Service, user)
        )
    )

    if not service:
        raise HTTPException(404, "Service not found")

    updates = data.model_dump(exclude_unset=True, exclude_none=True)

    for field, value in updates.items():
        setattr(service, field, value)

    await db.commit()
    await db.refresh(service)
    return service
@router.get("/patients", response_model=list[PatientOut])
async def patients(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(Patient).where(tenant_filter(Patient,user)).order_by(Patient.created_at.desc()).limit(500))).all())
@router.post("/patients", response_model=PatientOut)
async def add_patient(data: PatientIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=Patient(tenant_id=user.tenant_id, **data.model_dump()); db.add(obj)
    try: await db.commit()
    except Exception: await db.rollback(); raise HTTPException(409, "Patient phone already exists for this clinic")
    await db.refresh(obj); return obj
@router.patch("/patients/{patient_id}", response_model=PatientOut)
async def update_patient(
    patient_id: uuid.UUID,
    data: PatientUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(staff_user)
):
    patient = await db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            tenant_filter(Patient, user)
        )
    )

    if not patient:
        raise HTTPException(404, "Patient not found")

    updates = data.model_dump(exclude_unset=True, exclude_none=True)

    for field, value in updates.items():
        setattr(patient, field, value)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(409, "Patient phone already exists for this clinic")

    await db.refresh(patient)
    return patient
@router.get("/appointments", response_model=list[AppointmentOut])
async def appointments(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(Appointment).where(tenant_filter(Appointment,user)).order_by(Appointment.start_at.desc()).limit(500))).all())
@router.post("/appointments", response_model=AppointmentOut)
async def add_appointment(data: AppointmentIn, idempotency_key: str=Header(default=""),
                          db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    patient=await db.scalar(select(Patient).where(Patient.id==data.patient_id, tenant_filter(Patient,user)))
    doctor=await db.scalar(select(Doctor).where(Doctor.id==data.doctor_id, tenant_filter(Doctor,user), Doctor.is_active.is_(True)))
    service=await db.scalar(select(Service).where(Service.id==data.service_id, tenant_filter(Service,user), Service.is_active.is_(True)))
    if not all([patient,doctor,service]): raise HTTPException(404,"Patient, doctor or service not found")
    if idempotency_key:
        old=await db.scalar(select(Appointment).where(tenant_filter(Appointment,user), Appointment.idempotency_key==idempotency_key))
        if old: return old
    end_at=data.start_at + timedelta(minutes=service.duration_minutes)
    if data.start_at.tzinfo is None: raise HTTPException(422,"start_at must include timezone offset")
    from datetime import datetime, timezone
    if data.start_at <= datetime.now(timezone.utc): raise HTTPException(422,"Cannot book an appointment in the past")
    valid, reason = await validate_slot(db,user.tenant_id,data.doctor_id,data.start_at,service.duration_minutes)
    if not valid: raise HTTPException(409,reason)
    # Serialize booking attempts per doctor within PostgreSQL transaction to prevent races.
    await db.execute(__import__("sqlalchemy").text("SELECT pg_advisory_xact_lock(hashtext(:doctor_id))"),
                     {"doctor_id": str(data.doctor_id)})
    if idempotency_key:
        old=await db.scalar(select(Appointment).where(tenant_filter(Appointment,user), Appointment.idempotency_key==idempotency_key))
        if old: return old
    conflict=await db.scalar(select(Appointment).where(
        tenant_filter(Appointment,user), Appointment.doctor_id==data.doctor_id,
        Appointment.status.in_(["confirmed","pending"]),
        Appointment.start_at < end_at, Appointment.end_at > data.start_at))
    if conflict: raise HTTPException(409,"This doctor already has an appointment in the requested time range")
    obj=Appointment(tenant_id=user.tenant_id, **data.model_dump(), end_at=end_at,
                    idempotency_key=idempotency_key or None)
    db.add(obj)
    try: await db.commit()
    except Exception: await db.rollback(); raise HTTPException(409,"Appointment conflict or duplicate idempotency key")
    await db.refresh(obj)
    await record_audit(db,user,"appointment.created","appointment",str(obj.id))
    await db.commit()
    try:
        await schedule_reminder(str(obj.id), obj.start_at)
    except Exception:
        # Booking is durable even if Temporal is temporarily unavailable; create a visible follow-up task.
        db.add(AgentTask(tenant_id=user.tenant_id,title="Schedule appointment reminder",
                         description=f"Reminder workflow could not be scheduled for appointment {obj.id}",status="pending",priority="high"))
        await db.commit()
    return obj
@router.patch("/appointments/{appointment_id}/cancel")
async def cancel_appointment(appointment_id: str, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=await db.scalar(select(Appointment).where(Appointment.id==appointment_id,tenant_filter(Appointment,user)))
    if not obj: raise HTTPException(404,"Appointment not found")
    obj.status="cancelled"
    try: await cancel_reminder(str(obj.id))
    except Exception: pass
    await record_audit(db,user,"appointment.cancelled","appointment",str(obj.id))
    await db.commit(); return {"status":"cancelled"}

@router.get("/conversations")
async def conversations(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(Conversation).where(tenant_filter(Conversation,user)).order_by(Conversation.created_at.desc()).limit(200))).all())
@router.post("/conversations")
async def create_conversation(data: ConversationIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=Conversation(tenant_id=user.tenant_id,**data.model_dump()); db.add(obj); await db.commit(); await db.refresh(obj); return obj
@router.get("/conversations/{conversation_id}/messages")
async def get_messages(conversation_id: str, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    conv=await db.scalar(select(Conversation).where(Conversation.id==conversation_id,tenant_filter(Conversation,user)))
    if not conv: raise HTTPException(404,"Conversation not found")
    return list((await db.scalars(select(Message).where(Message.conversation_id==conv.id,Message.direction.in_(["inbound","outbound"]),tenant_filter(Message,user)).order_by(Message.created_at))).all())
@router.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: str, data: MessageIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    conv=await db.scalar(select(Conversation).where(Conversation.id==conversation_id,tenant_filter(Conversation,user)))
    if not conv: raise HTTPException(404,"Conversation not found")
    obj=Message(tenant_id=user.tenant_id,conversation_id=conv.id,direction="outbound",content=data.content)
    db.add(obj); await db.commit(); await db.refresh(obj)
    if conv.channel=="telegram" and conv.external_id:
        result=await send_telegram(conv.external_id,data.content)
        return {"message":obj,"delivery":"sent" if result.ok else "failed","error":result.error}
    return {"message":obj,"delivery":"stored"}
@router.post("/conversations/{conversation_id}/handoff")
async def handoff(conversation_id: str, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    conv=await db.scalar(select(Conversation).where(Conversation.id==conversation_id,tenant_filter(Conversation,user)))
    if not conv: raise HTTPException(404,"Conversation not found")
    conv.assigned_to_human=True; await db.commit(); return {"assigned_to_human":True}

@router.get("/tasks")
async def tasks(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    return list((await db.scalars(select(AgentTask).where(tenant_filter(AgentTask,user)).order_by(AgentTask.created_at.desc()))).all())
@router.patch("/tasks/{task_id}")
async def update_task(task_id: str, data: TaskUpdate, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    if data.status not in {"pending","in_progress","completed","rejected"}: raise HTTPException(422,"Invalid status")
    task=await db.scalar(select(AgentTask).where(AgentTask.id==task_id,tenant_filter(AgentTask,user)))
    if not task: raise HTTPException(404,"Task not found")
    task.status=data.status; await db.commit(); return {"status":task.status}
@router.post("/doctors/{doctor_id}/approve", response_model=DoctorOut)
async def approve_doctor(doctor_id: str, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=await db.scalar(select(Doctor).where(Doctor.id==doctor_id,tenant_filter(Doctor,user)))
    if not obj: raise HTTPException(404,"Doctor not found")
    obj.is_active=True
    await record_audit(db,user,"doctor.approved","doctor",str(obj.id))
    await db.commit(); await db.refresh(obj); return obj
