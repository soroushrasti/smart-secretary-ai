from datetime import timedelta
from temporalio.client import Client
from app.core.config import settings
from app.workflows.appointment import AppointmentReminderWorkflow
async def schedule_reminder(appointment_id: str, appointment_start):
    client=await Client.connect(settings.TEMPORAL_ADDRESS,namespace=settings.TEMPORAL_NAMESPACE)
    workflow_id=f"appointment-reminder-{appointment_id}"
    try:
        handle=client.get_workflow_handle(workflow_id)
        try: await handle.cancel()
        except Exception: pass
    except Exception: pass
    reminder_at=appointment_start-timedelta(hours=24)
    await client.start_workflow(AppointmentReminderWorkflow.run,appointment_id,reminder_at.isoformat(),
        id=workflow_id,task_queue=settings.TEMPORAL_TASK_QUEUE)
    return workflow_id
async def cancel_reminder(appointment_id: str):
    client=await Client.connect(settings.TEMPORAL_ADDRESS,namespace=settings.TEMPORAL_NAMESPACE)
    try: await client.get_workflow_handle(f"appointment-reminder-{appointment_id}").cancel()
    except Exception: pass
