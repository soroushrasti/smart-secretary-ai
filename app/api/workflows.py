
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client

from app.core.config import settings
from app.db.session import get_db
from app.deps import staff_user
from app.models.entities import Appointment, Conversation


router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("")
async def list_workflows(
    db: AsyncSession = Depends(get_db),
    user=Depends(staff_user),
):
    client = await Client.connect(
        settings.TEMPORAL_ADDRESS,
        namespace=settings.TEMPORAL_NAMESPACE,
    )

    executions = []

    workflow_types = [
        "AppointmentReminderWorkflow",
        "AgentTurnWorkflow",
    ]

    for workflow_type in workflow_types:
        async for execution in client.list_workflows(
            query=f"WorkflowType = '{workflow_type}'",
            limit=100,
        ):
            if workflow_type == "AppointmentReminderWorkflow":
                prefix = "appointment-reminder-"
            else:
                prefix = "agent-turn-"

            if not execution.id.startswith(prefix):
                continue

            raw_id = execution.id[len(prefix):]

            try:
                related_id = (
                    UUID(raw_id)
                    if workflow_type == "AppointmentReminderWorkflow"
                    else UUID(raw_id.rsplit("-", 1)[0])
                )
            except (ValueError, IndexError):
                continue

            executions.append((execution, workflow_type, related_id))

    appointment_ids = [
        related_id
        for _, workflow_type, related_id in executions
        if workflow_type == "AppointmentReminderWorkflow"
    ]

    conversation_ids = [
        related_id
        for _, workflow_type, related_id in executions
        if workflow_type == "AgentTurnWorkflow"
    ]

    appointments = (
        await db.scalars(
            select(Appointment).where(
                Appointment.id.in_(appointment_ids),
                Appointment.tenant_id == user.tenant_id,
            )
        )
    ).all() if appointment_ids else []

    conversations = (
        await db.scalars(
            select(Conversation).where(
                Conversation.id.in_(conversation_ids),
                Conversation.tenant_id == user.tenant_id,
            )
        )
    ).all() if conversation_ids else []

    allowed_appointments = {item.id for item in appointments}
    allowed_conversations = {item.id for item in conversations}

    items = []

    for execution, workflow_type, related_id in executions:
        allowed = (
            related_id in allowed_appointments
            if workflow_type == "AppointmentReminderWorkflow"
            else related_id in allowed_conversations
        )

        if not allowed:
            continue

        items.append({
            "workflow_id": execution.id,
            "run_id": execution.run_id,
            "workflow_type": workflow_type,
            "status": (
                execution.status.name
                if execution.status
                else "UNKNOWN"
            ),
            "start_time": execution.start_time.isoformat(),
            "close_time": (
                execution.close_time.isoformat()
                if execution.close_time
                else None
            ),
            "related_id": str(related_id),
        })

    items.sort(
        key=lambda item: item["start_time"],
        reverse=True,
    )

    return {
        "items": items,
        "total": len(items),
    }
