from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from app.db.session import get_db
from app.deps import current_user
from app.models.entities import Doctor, Service, Patient, Appointment
from app.schemas import AppointmentIn, AppointmentOut, DoctorOut, ServiceOut
from app.api.resources import add_appointment
from app.api.operations import availability
from app.services.audit import record_audit
from app.services.workflow_client import cancel_reminder
router = APIRouter(prefix="/portal", tags=["portal"])

async def _patient_user(user=Depends(current_user)):
    if user.role != "patient": raise HTTPException(403, "Patient access required")
    return user
async def _portal_user(user=Depends(current_user)):
    if user.role not in ("patient", "doctor"): raise HTTPException(403, "Portal access required")
    return user
async def _my_patient(db, user):
    p = await db.scalar(select(Patient).where(Patient.user_id == user.id, Patient.tenant_id == user.tenant_id))
    if not p: raise HTTPException(404, "Patient profile not found")
    return p

class PortalBooking(BaseModel):
    doctor_id: UUID
    service_id: UUID
    start_at: datetime
    notes: str = ""

@router.get("/me")
async def portal_me(db: AsyncSession = Depends(get_db), user=Depends(_portal_user)):
    out = {"id": str(user.id), "role": user.role, "full_name": user.full_name, "email": user.email}
    if user.role == "doctor":
        d = await db.scalar(select(Doctor).where(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id))
        out["profile"] = {"specialty": d.specialty, "approved": d.is_active} if d else None
    else:
        p = await db.scalar(select(Patient).where(Patient.user_id == user.id, Patient.tenant_id == user.tenant_id))
        out["profile"] = {"phone": p.phone} if p else None
    return out

@router.get("/doctors", response_model=list[DoctorOut])
async def portal_doctors(db: AsyncSession = Depends(get_db), user=Depends(_patient_user)):
    return list((await db.scalars(select(Doctor).where(Doctor.tenant_id == user.tenant_id, Doctor.is_active.is_(True)))).all())

@router.get("/services", response_model=list[ServiceOut])
async def portal_services(db: AsyncSession = Depends(get_db), user=Depends(_patient_user)):
    return list((await db.scalars(select(Service).where(Service.tenant_id == user.tenant_id, Service.is_active.is_(True)))).all())

@router.get("/availability")
async def portal_availability(doctor_id: UUID, service_id: UUID, day: date,
                              db: AsyncSession = Depends(get_db), user=Depends(_patient_user)):
    return await availability(doctor_id, service_id, day, db, user)

@router.get("/appointments", response_model=list[AppointmentOut])
async def portal_appointments(db: AsyncSession = Depends(get_db), user=Depends(_portal_user)):
    q = select(Appointment).where(Appointment.tenant_id == user.tenant_id)
    if user.role == "patient":
        q = q.where(Appointment.patient_id == (await _my_patient(db, user)).id)
    else:
        d = await db.scalar(select(Doctor).where(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id))
        if not d: return []
        q = q.where(Appointment.doctor_id == d.id)
    return list((await db.scalars(q.order_by(Appointment.start_at.desc()).limit(200))).all())

@router.post("/appointments", response_model=AppointmentOut)
async def portal_book(data: PortalBooking, db: AsyncSession = Depends(get_db), user=Depends(_patient_user)):
    patient = await _my_patient(db, user)
    return await add_appointment(AppointmentIn(patient_id=patient.id, **data.model_dump()), "", db, user)

@router.patch("/appointments/{appointment_id}/cancel")
async def portal_cancel(appointment_id: UUID, db: AsyncSession = Depends(get_db), user=Depends(_patient_user)):
    patient = await _my_patient(db, user)
    obj = await db.scalar(select(Appointment).where(Appointment.id == appointment_id,
                          Appointment.tenant_id == user.tenant_id, Appointment.patient_id == patient.id))
    if not obj: raise HTTPException(404, "Appointment not found")
    obj.status = "cancelled"
    try: await cancel_reminder(str(obj.id))
    except Exception: pass
    await record_audit(db, user, "appointment.cancelled", "appointment", str(obj.id))
    await db.commit(); return {"status": "cancelled"}
