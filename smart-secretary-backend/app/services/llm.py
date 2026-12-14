import httpx
from app.core.config import settings
class MockLLM:
    async def classify_intent(self, message: str):
        text=message.lower()
        urgent_terms=["درد شدید","خونریزی","تنگی نفس","بیهوش","emergency","severe pain"]
        if any(x in text for x in urgent_terms):
            return {"intent":"human_handoff","confidence":0.99,"requires_human":True,
                    "reply":"پیام شما برای بررسی به پذیرش ارجاع شد. در وضعیت اورژانسی با خدمات اورژانس محلی تماس بگیرید."}
        if any(x in text for x in ["وقت","نوبت","appointment","رزرو"]):
            intent="appointment"
        elif any(x in text for x in ["لغو","کنسل","cancel"]):
            intent="cancel_appointment"
        elif any(x in text for x in ["جابجا","تغییر زمان","reschedule"]):
            intent="reschedule_appointment"
        else:
            intent="general_question"
        return {"intent":intent,"confidence":0.65,"requires_human":intent=="general_question",
                "reply":"درخواست شما دریافت شد. برای ادامه، اطلاعات تکمیلی را از پذیرش دریافت می‌کنیم."}
class CompatibleLLM:
    async def classify_intent(self, message: str):
        # Fail-safe routing for clinical or emergency language before any external LLM call.
        clinical_terms=["درد","خونریزی","تب","دارو","قرص","درمان","تشخیص","علائم","بیهوش",
                        "تنگی نفس","حساسیت","عفونت","bleeding","fever","medication","medicine",
                        "treatment","diagnosis","symptom","emergency","shortness of breath"]
        if any(term in message.lower() for term in clinical_terms):
            return {"intent":"human_handoff","confidence":1.0,"requires_human":True,
                    "reply":"درخواست شما برای بررسی به پذیرش یا کادر درمان ارجاع شد. این سامانه تشخیص یا توصیه درمانی ارائه نمی‌کند. در وضعیت اورژانسی با خدمات اورژانس محلی تماس بگیرید."}
        # Minimize direct identifiers before sending text to an external model.
        import re
        minimized=re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}","[EMAIL]",message,flags=re.I)
        minimized=re.sub(r"(?<!\w)(?:\+?\d[\d\s()-]{7,}\d)(?!\w)","[PHONE]",minimized)
        headers={"Authorization":f"Bearer {settings.LLM_API_KEY}"}
        body={"model":settings.LLM_MODEL,"messages":[
            {"role":"system","content":"Classify administrative messages only as appointment, cancel_appointment, reschedule_appointment, general_question, or human_handoff. Never diagnose or recommend treatment. Return JSON with intent, confidence, requires_human, reply. If uncertain, hand off to a human."},
            {"role":"user","content":minimized}],"response_format":{"type":"json_object"}}
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response=await client.post(settings.LLM_BASE_URL.rstrip("/")+"/chat/completions",
                                           headers=headers,json=body)
                response.raise_for_status()
                import json
                content=response.json()["choices"][0]["message"]["content"]
                result=json.loads(content)
                if result.get("intent") not in {"appointment","cancel_appointment","reschedule_appointment","general_question","human_handoff"}:
                    return await MockLLM().classify_intent(message)
                if result.get("intent") in {"general_question","human_handoff"}:
                    result["requires_human"]=True
                return result
        except Exception:
            # Provider outage must not break reception; deterministic fallback remains available.
            return await MockLLM().classify_intent(message)

def get_llm():
    if settings.LLM_MODE=="openai_compatible" and settings.LLM_BASE_URL and settings.LLM_API_KEY and settings.LLM_MODEL:
        return CompatibleLLM()
    return MockLLM()
