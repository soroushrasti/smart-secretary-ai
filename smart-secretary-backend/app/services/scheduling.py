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
