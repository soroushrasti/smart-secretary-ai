import uuid
from datetime import timedelta
from app.core.config import settings

async def run_agent_turn(tenant_id, conversation_id, text: str) -> dict:
    """Run one agent turn as a Temporal workflow; fall back to in-process execution if Temporal is unreachable."""
    req = {"tenant_id": str(tenant_id), "conversation_id": str(conversation_id), "text": text}
    if settings.AGENT_USE_TEMPORAL:
        try:
            from temporalio.client import Client
            from app.workflows.agent_turn import AgentTurnWorkflow
            client = await Client.connect(settings.TEMPORAL_ADDRESS, namespace=settings.TEMPORAL_NAMESPACE)
            return await client.execute_workflow(AgentTurnWorkflow.run, req, id=f"agent-turn-{conversation_id}-{uuid.uuid4().hex[:8]}",
                                                 task_queue=settings.TEMPORAL_TASK_QUEUE, execution_timeout=timedelta(minutes=5))
        except (ConnectionError, OSError, RuntimeError):
            pass  # Temporal down -> degrade to in-process
    from app.agent.engine import run_inprocess
    return await run_inprocess(req)

async def process_inbound(db, tenant_id, conversation, message_text):
    """Compat wrapper used by staff/Telegram/WhatsApp entry points."""
    await db.commit()
    return await run_agent_turn(tenant_id, conversation.id, message_text)
