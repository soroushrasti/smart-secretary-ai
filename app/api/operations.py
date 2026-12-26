from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.deps import current_user, staff_user
from app.models.entities import Doctor, Service, Appointment, Tenant, ClinicHoliday, AgentTask
from app.models.extended import DoctorSchedule, AuditLog, Notification
from app.services.notifications import send_sms_kavenegar, send_telegram, send_email
from app.services.scheduling import validate_slot
from app.services.workflow_client import schedule_reminder

router = APIRouter(tags=["operations"])

class ScheduleIn(BaseModel):
    doctor_id: UUID
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    slot_minutes: int = Field(default=30, ge=5, le=240)


class ScheduleStatusIn(BaseModel):
    is_active: bool
class RescheduleIn(BaseModel):
    start_at: datetime

class NotificationIn(BaseModel):
    channel: str = "sms"
    recipient: str
    message: str
    appointment_id: UUID | None = None

async def audit(db, user, action, entity_type, entity_id="", details=None):
    db.add(AuditLog(tenant_id=user.tenant_id, actor_user_id=user.id,
                    action=action, entity_type=entity_type, entity_id=str(entity_id),
                    details=details or {}))

@router.get("/schedules")
async def list_schedules(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    rows=await db.scalars(select(DoctorSchedule).where(DoctorSchedule.tenant_id==user.tenant_id)
                          .order_by(DoctorSchedule.doctor_id,DoctorSchedule.weekday,DoctorSchedule.start_time))
    return list(rows.all())

@router.post("/schedules")
async def create_schedule(data: ScheduleIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    doctor=await db.scalar(select(Doctor).where(Doctor.id==data.doctor_id,
                         Doctor.tenant_id==user.tenant_id,Doctor.is_active.is_(True)))
    if not doctor: raise HTTPException(404,"Doctor not found")
    if data.end_time<=data.start_time: raise HTTPException(422,"End time must be after start time")
    overlap=await db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.tenant_id==user.tenant_id,DoctorSchedule.doctor_id==data.doctor_id,
        DoctorSchedule.weekday==data.weekday,DoctorSchedule.is_active.is_(True),
        DoctorSchedule.start_time<data.end_time,DoctorSchedule.end_time>data.start_time))
    if overlap: raise HTTPException(409,"Schedule overlaps an existing schedule")
    obj=DoctorSchedule(tenant_id=user.tenant_id,**data.model_dump())
    db.add(obj); await audit(db,user,"schedule.created","doctor_schedule",details=data.model_dump(mode="json"))
    await db.commit(); await db.refresh(obj); return obj

@router.delete("/schedules/{schedule_id}")
async def delete_schedule(schedule_id: UUID, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=await db.scalar(select(DoctorSchedule).where(DoctorSchedule.id==schedule_id,
                                                    DoctorSchedule.tenant_id==user.tenant_id))
    if not obj: raise HTTPException(404,"Schedule not found")
    obj.is_active=False
    await audit(db,user,"schedule.disabled","doctor_schedule",schedule_id)
    await db.commit(); return {"status":"disabled"}


@router.patch("/schedules/{schedule_id}/status")
async def update_schedule_status(
    schedule_id: UUID,
    data: ScheduleStatusIn,
    db: AsyncSession = Depends(get_db),
    user=Depends(staff_user)
):
    obj = await db.scalar(
        select(DoctorSchedule).where(
            DoctorSchedule.id == schedule_id,
            DoctorSchedule.tenant_id == user.tenant_id
        )
    )
    if not obj:
        raise HTTPException(404, "Schedule not found")

    if data.is_active and not obj.is_active:
        overlap = await db.scalar(
            select(DoctorSchedule).where(
                DoctorSchedule.tenant_id == user.tenant_id,
                DoctorSchedule.doctor_id == obj.doctor_id,
                DoctorSchedule.weekday == obj.weekday,
                DoctorSchedule.is_active.is_(True),
                DoctorSchedule.id != obj.id,
                DoctorSchedule.start_time < obj.end_time,
                DoctorSchedule.end_time > obj.start_time
            )
        )
        if overlap:
            raise HTTPException(409, "Schedule overlaps an existing active schedule")

    obj.is_active = data.is_active
    action = "schedule.enabled" if data.is_active else "schedule.disabled"
    await audit(db, user, action, "doctor_schedule", schedule_id)
    await db.commit()
    await db.refresh(obj)
    return obj
@router.get("/availability")
async def availability(doctor_id: UUID, service_id: UUID, day: date,
                       db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    doctor=await db.scalar(select(Doctor).where(Doctor.id==doctor_id,Doctor.tenant_id==user.tenant_id,
                                               Doctor.is_active.is_(True)))
    service=await db.scalar(select(Service).where(Service.id==service_id,Service.tenant_id==user.tenant_id,
                                                   Service.is_active.is_(True)))
    if not doctor or not service: raise HTTPException(404,"Doctor or service not found")
    from app.models.entities import Tenant
    tenant=await db.scalar(select(Tenant).where(Tenant.id==user.tenant_id))
    tz=ZoneInfo(tenant.timezone if tenant else "Asia/Tehran")
    weekday=day.weekday()
    holiday=await db.scalar(select(ClinicHoliday).where(ClinicHoliday.tenant_id==user.tenant_id,
                                                       ClinicHoliday.holiday_date==day.isoformat()))
    if holiday:
        return {"date":day.isoformat(),"timezone":str(tz),"slots":[],"reason":"clinic_holiday"}
    schedules=await db.scalars(select(DoctorSchedule).where(
        DoctorSchedule.tenant_id==user.tenant_id,DoctorSchedule.doctor_id==doctor_id,
        DoctorSchedule.weekday==weekday,DoctorSchedule.is_active.is_(True)))
    existing=await db.scalars(select(Appointment).where(
        Appointment.tenant_id==user.tenant_id,Appointment.doctor_id==doctor_id,
        Appointment.status.in_(["confirmed","pending"]),
        Appointment.start_at < datetime.combine(day+timedelta(days=1),time.min,tzinfo=tz),
        Appointment.end_at > datetime.combine(day,time.min,tzinfo=tz)))
    busy=list(existing.all()); slots=[]
    for schedule in schedules.all():
        cursor=datetime.combine(day,schedule.start_time,tzinfo=tz)
        finish=datetime.combine(day,schedule.end_time,tzinfo=tz)
        duration=timedelta(minutes=service.duration_minutes)
        step=timedelta(minutes=schedule.slot_minutes)
        while cursor+duration<=finish:
            end=cursor+duration
            if cursor>datetime.now(tz) and not any(a.start_at<end and a.end_at>cursor for a in busy):
                slots.append({"start_at":cursor.isoformat(),"end_at":end.isoformat()})
            cursor+=step
    return {"date":day.isoformat(),"timezone":str(tz),"slots":slots}

@router.post("/appointments/{appointment_id}/confirm")
async def confirm_appointment(appointment_id: UUID, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=await db.scalar(select(Appointment).where(Appointment.id==appointment_id,
                                                  Appointment.tenant_id==user.tenant_id))
    if not obj: raise HTTPException(404,"Appointment not found")
    if obj.status=="cancelled": raise HTTPException(409,"Cancelled appointment cannot be confirmed")
    obj.status="confirmed"; await audit(db,user,"appointment.confirmed","appointment",obj.id)
    await db.commit(); return {"status":"confirmed"}

@router.post("/appointments/{appointment_id}/reschedule")
async def reschedule_appointment(appointment_id: UUID, data: RescheduleIn,
                                 db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    obj=await db.scalar(select(Appointment).where(Appointment.id==appointment_id,
                                                  Appointment.tenant_id==user.tenant_id))
    if not obj: raise HTTPException(404,"Appointment not found")
    if obj.status=="cancelled": raise HTTPException(409,"Cancelled appointment cannot be rescheduled")
    if data.start_at.tzinfo is None: raise HTTPException(422,"start_at must include timezone offset")
    duration=obj.end_at-obj.start_at; new_end=data.start_at+duration
    from sqlalchemy import text
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:doctor_id))"),{"doctor_id":str(obj.doctor_id)})
    valid, reason = await validate_slot(db,user.tenant_id,obj.doctor_id,data.start_at,int(duration.total_seconds()//60))
    if not valid: raise HTTPException(409,reason)
    clash=await db.scalar(select(Appointment).where(
        Appointment.tenant_id==user.tenant_id,Appointment.doctor_id==obj.doctor_id,
        Appointment.id!=obj.id,Appointment.status.in_(["confirmed","pending"]),
        Appointment.start_at<new_end,Appointment.end_at>data.start_at))
    if clash: raise HTTPException(409,"Requested time conflicts with another appointment")
    old=obj.start_at.isoformat(); obj.start_at=data.start_at; obj.end_at=new_end
    await audit(db,user,"appointment.rescheduled","appointment",obj.id,
                {"old_start_at":old,"new_start_at":data.start_at.isoformat()})
    await db.commit()
    try: await schedule_reminder(str(obj.id),obj.start_at)
    except Exception:
        db.add(AgentTask(tenant_id=user.tenant_id,title="Reschedule appointment reminder",
            description=f"Reminder workflow could not be updated for appointment {obj.id}",status="pending",priority="high"))
        await db.commit()
    return {"status":"rescheduled","start_at":obj.start_at,"end_at":obj.end_at}

@router.get("/audit-logs")
async def audit_logs(limit: int=Query(default=100,ge=1,le=500),
                     db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    rows=await db.scalars(select(AuditLog).where(AuditLog.tenant_id==user.tenant_id)
                          .order_by(AuditLog.created_at.desc()).limit(limit))
    return list(rows.all())

@router.get("/notifications")
async def notifications(limit: int=Query(default=100,ge=1,le=500),
                        db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    rows=await db.scalars(select(Notification).where(Notification.tenant_id==user.tenant_id)
                          .order_by(Notification.created_at.desc()).limit(limit))
    return list(rows.all())

@router.post("/notifications")
async def queue_notification(data: NotificationIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    if data.channel not in {"sms","telegram","email"}: raise HTTPException(422,"Unsupported channel")
    if data.appointment_id:
        appt=await db.scalar(select(Appointment).where(Appointment.id==data.appointment_id,Appointment.tenant_id==user.tenant_id))
        if not appt: raise HTTPException(404,"Appointment not found")
    obj=Notification(tenant_id=user.tenant_id,**data.model_dump(),status="queued")
    db.add(obj); await db.flush()
    if data.channel == "sms":
        result=await send_sms_kavenegar(data.recipient,data.message)
    elif data.channel == "telegram":
        result=await send_telegram(data.recipient,data.message)
    else:
        result=await send_email(data.recipient,"پیام از کلینیک",data.message)
    obj.status="sent" if result.ok else "failed"
    obj.provider_message_id=result.provider_id
    obj.error=result.error
    await audit(db,user,"notification.sent" if result.ok else "notification.failed","notification",obj.id,details={"channel":data.channel})
    await db.commit(); await db.refresh(obj)
    return {"notification":obj,"delivery":obj.status}

class HolidayIn(BaseModel):
    holiday_date: date
    title: str = ""

@router.get("/holidays")
async def list_holidays(db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    rows=await db.scalars(select(ClinicHoliday).where(ClinicHoliday.tenant_id==user.tenant_id).order_by(ClinicHoliday.holiday_date))
    return list(rows.all())

@router.post("/holidays")
async def create_holiday(data: HolidayIn, db: AsyncSession=Depends(get_db), user=Depends(staff_user)):
    exists=await db.scalar(select(ClinicHoliday).where(ClinicHoliday.tenant_id==user.tenant_id,ClinicHoliday.holiday_date==data.holiday_date.isoformat()))
    if exists: raise HTTPException(409,"Holiday already exists")
    obj=ClinicHoliday(tenant_id=user.tenant_id,holiday_date=data.holiday_date.isoformat(),title=data.title)
    db.add(obj); await audit(db,user,"holiday.created","clinic_holiday",details={"date":data.holiday_date.isoformat()})
    await db.commit(); await db.refresh(obj); return obj

