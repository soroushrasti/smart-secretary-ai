"""List recent AgentTurnWorkflow executions (run in the api container):
docker compose exec -T api python - < scripts/list_agent_workflows.py"""
import asyncio, os
from temporalio.client import Client

async def main():
    c = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "temporal:7233"))
    n = 0
    async for w in c.list_workflows("WorkflowType='AgentTurnWorkflow'"):
        n += 1
        if n <= 3: print(w.id, w.status.name)
    print("AgentTurnWorkflow executions:", n)

asyncio.run(main())
