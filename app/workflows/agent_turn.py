import json
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

MAX_STEPS = 6
DEGRADED = "در حال حاضر نمی‌توانم پیام شما را پردازش کنم. درخواست شما به پذیرش ارجاع شد و همکاران به‌زودی پاسخ می‌دهند."
RETRY = RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=1))

@workflow.defn
class AgentTurnWorkflow:
    """One durable user turn: prepare -> (LLM step -> tool activities)* -> persist. Each step is retried by Temporal."""
    @workflow.run
    async def run(self, req: dict) -> dict:
        base = {"tenant_id": req["tenant_id"], "conversation_id": req["conversation_id"], "text": req["text"]}
        prep = await workflow.execute_activity("agent_prepare", req, start_to_close_timeout=timedelta(seconds=30), retry_policy=RETRY)
        if prep.get("immediate_reply"):
            return await workflow.execute_activity("agent_persist", {**base, "reply": prep["immediate_reply"], "handoff": True},
                                                   start_to_close_timeout=timedelta(seconds=30), retry_policy=RETRY)
        msgs, new, final, degraded = prep["messages"], [], "", False
        try:
            for _ in range(MAX_STEPS):
                out = await workflow.execute_activity("agent_llm_step", msgs, start_to_close_timeout=timedelta(seconds=150), retry_policy=RETRY)
                if not out["tool_calls"]:
                    final = out["content"]; break
                a = {"role": "assistant", "content": out["content"], "tool_calls": out["tool_calls"]}
                msgs.append(a); new.append(a)
                for c in out["tool_calls"]:
                    res = await workflow.execute_activity("agent_run_tool", {**base, "name": c["name"], "arguments": c["arguments"]},
                                                          start_to_close_timeout=timedelta(seconds=60), retry_policy=RETRY)
                    t = {"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": json.dumps(res, ensure_ascii=False)}
                    msgs.append(t); new.append(t)
            else:
                degraded = True
        except ActivityError:
            degraded = True
        if degraded or not final.strip():
            final, degraded = DEGRADED, True
        return await workflow.execute_activity("agent_persist", {**base, "new_messages": new, "reply": final, "degraded": degraded},
                                               start_to_close_timeout=timedelta(seconds=30), retry_policy=RETRY)
