from datetime import timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.models.entities import Tenant, ClinicHoliday
from app.models.extended import DoctorSchedule
async def validate_slot(db, tenant_id, doctor_id, start_at, duration_minutes):
    if start_at.tzinfo is None: return False, "start_at must include timezone offset"
    tenant=await db.scalar(select(Tenant).where(Tenant.id==tenant_id))
    tz=ZoneInfo(tenant.timezone if tenant else "Asia/Tehran")
    local_start=start_at.astimezone(tz)
    local_end=(start_at+timedelta(minutes=duration_minutes)).astimezone(tz)
    holiday=await db.scalar(select(ClinicHoliday).where(ClinicHoliday.tenant_id==tenant_id,
        ClinicHoliday.holiday_date==local_start.date().isoformat()))
    if holiday: return False, "Clinic is closed on this date"
    schedules=await db.scalars(select(DoctorSchedule).where(DoctorSchedule.tenant_id==tenant_id,
        DoctorSchedule.doctor_id==doctor_id,DoctorSchedule.weekday==local_start.weekday(),
        DoctorSchedule.is_active.is_(True)))
    rows=list(schedules.all())
    if not rows: return False, "Doctor working hours are not configured for this day"
    def aligned(schedule):
        start_minutes=schedule.start_time.hour*60+schedule.start_time.minute
        requested_minutes=local_start.hour*60+local_start.minute
        return (requested_minutes-start_minutes) % schedule.slot_minutes == 0 and local_start.second == 0
    if not any(x.start_time<=local_start.time() and x.end_time>=local_end.time() and aligned(x) for x in rows):
        return False, "Requested time is outside doctor working hours or not aligned to an available slot"
    return True, "ok"


async def compute_slots(db, tenant, doctor_id, duration_minutes, day):
    """Free (start, end) datetimes for one doctor on one local day. Single source of truth for the agent."""
    from datetime import datetime, time
    from app.models.entities import Appointment
    tz = ZoneInfo(tenant.timezone or "Asia/Tehran")
    if await db.scalar(select(ClinicHoliday).where(ClinicHoliday.tenant_id == tenant.id,
                                                   ClinicHoliday.holiday_date == day.isoformat())):
        return []
    schedules = (await db.scalars(select(DoctorSchedule).where(
        DoctorSchedule.tenant_id == tenant.id, DoctorSchedule.doctor_id == doctor_id,
        DoctorSchedule.weekday == day.weekday(), DoctorSchedule.is_active.is_(True)))).all()
    if not schedules:
        return []
    day_start = datetime.combine(day, time.min, tzinfo=tz)
    busy = (await db.scalars(select(Appointment).where(
        Appointment.tenant_id == tenant.id, Appointment.doctor_id == doctor_id,
        Appointment.status.in_(["confirmed", "pending"]),
        Appointment.start_at < day_start + timedelta(days=1), Appointment.end_at > day_start))).all()
    now_local = datetime.now(tz)
    out, duration = [], timedelta(minutes=duration_minutes)
    for s in schedules:
        cursor = datetime.combine(day, s.start_time, tzinfo=tz)
        finish = datetime.combine(day, s.end_time, tzinfo=tz)
        while cursor + duration <= finish:
            end = cursor + duration
            if cursor > now_local and not any(a.start_at < end and a.end_at > cursor for a in busy):
                out.append((cursor, end))
            cursor += timedelta(minutes=s.slot_minutes)
    return sorted(out)
