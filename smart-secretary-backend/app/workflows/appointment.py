from datetime import datetime, timedelta
from temporalio import workflow
@workflow.defn
class AppointmentReminderWorkflow:
    @workflow.run
    async def run(self, appointment_id: str, scheduled_at: str):
        target=datetime.fromisoformat(scheduled_at)
        seconds=max(0,(target-workflow.now()).total_seconds())
        await workflow.sleep(timedelta(seconds=seconds))
        await workflow.execute_activity("send_appointment_reminder",appointment_id,
            start_to_close_timeout=timedelta(seconds=45),retry_policy=None)
