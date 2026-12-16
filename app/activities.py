from temporalio import activity
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models.entities import Appointment, Patient, Tenant, NotificationLog
from app.services.notifications import send_sms_kavenegar
@activity.defn
async def send_appointment_reminder(appointment_id: str):
    async with SessionLocal() as db:
        appointment=await db.scalar(select(Appointment).where(Appointment.id==appointment_id))
        if not appointment or appointment.status=="cancelled": return {"status":"skipped"}
        patient=await db.scalar(select(Patient).where(Patient.id==appointment.patient_id,Patient.tenant_id==appointment.tenant_id))
        tenant=await db.scalar(select(Tenant).where(Tenant.id==appointment.tenant_id))
        if not patient or not patient.phone: return {"status":"no_recipient"}
        message=f"یادآوری نوبت شما در {tenant.name if tenant else 'کلینیک'}: {appointment.start_at.isoformat()}"
        result=await send_sms_kavenegar(patient.phone,message)
        db.add(NotificationLog(tenant_id=appointment.tenant_id,appointment_id=appointment.id,channel="sms",
            recipient=patient.phone,status="sent" if result.ok else "failed",
            provider_message_id=result.provider_id,error_message=result.error))
        await db.commit()
        return {"status":"sent" if result.ok else "failed","error":result.error}

from app.agent import engine

@activity.defn(name="agent_prepare")
async def agent_prepare(req: dict) -> dict: return await engine.prepare_turn(req)

@activity.defn(name="agent_llm_step")
async def agent_llm_step(messages: list) -> dict: return await engine.llm_step(messages)

@activity.defn(name="agent_run_tool")
async def agent_run_tool(req: dict) -> dict: return await engine.exec_tool(req)

@activity.defn(name="agent_persist")
async def agent_persist(req: dict) -> dict: return await engine.persist_turn(req)
