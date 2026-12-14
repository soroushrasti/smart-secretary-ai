import asyncio
from temporalio.client import Client
from temporalio.worker import Worker
from app.core.config import settings
from app.workflows.appointment import AppointmentReminderWorkflow
from app.activities import send_appointment_reminder
async def main():
    client=await Client.connect(settings.TEMPORAL_ADDRESS,namespace=settings.TEMPORAL_NAMESPACE)
    worker=Worker(client,task_queue=settings.TEMPORAL_TASK_QUEUE,
                  workflows=[AppointmentReminderWorkflow],
                  activities=[send_appointment_reminder])
    await worker.run()
if __name__=="__main__":
    asyncio.run(main())
