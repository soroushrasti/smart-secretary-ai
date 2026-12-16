"""Tool-calling chat gateway. Internal message format:
  {"role":"system|user|assistant|tool","content":str|None,
   "tool_calls":[{"id","name","arguments":dict}]   # assistant only
   "tool_call_id","name"                            # tool only}
Providers: OpenAI-compatible HTTP (covers local Ollama/vLLM/LM Studio and hosted OpenAI/OpenRouter/...) or a deterministic mock."""
import json, re, uuid
import httpx
from app.core.config import settings

def _to_wire(m):
    if m["role"] == "assistant" and m.get("tool_calls"):
        return {"role": "assistant", "content": m.get("content") or None,
                "tool_calls": [{"id": c["id"], "type": "function",
                                "function": {"name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)}} for c in m["tool_calls"]]}
    if m["role"] == "tool":
        return {"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]}
    return {"role": m["role"], "content": m.get("content") or ""}

class OpenAIChat:
    async def chat(self, messages, tools):
        headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"} if settings.LLM_API_KEY else {}
        body = {"model": settings.LLM_MODEL, "messages": [_to_wire(m) for m in messages], "tools": tools,
                "temperature": settings.LLM_TEMPERATURE}
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            r = await c.post(settings.LLM_BASE_URL.rstrip("/") + "/chat/completions", headers=headers, json=body)
            r.raise_for_status()
        msg = r.json()["choices"][0]["message"]
        calls = []
        for tc in msg.get("tool_calls") or []:
            raw = tc["function"].get("arguments") or "{}"
            try: args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except ValueError: args = {}
            calls.append({"id": tc.get("id") or "call_" + uuid.uuid4().hex[:8], "name": tc["function"]["name"], "arguments": args})
        return {"content": msg.get("content") or "", "tool_calls": calls}

def _last_result(messages, name):
    for m in reversed(messages):
        if m["role"] == "tool" and m.get("name") == name:
            try: return json.loads(m["content"])
            except ValueError: return None
    return None

def _call(name, **args):
    return {"content": "", "tool_calls": [{"id": "call_" + uuid.uuid4().hex[:8], "name": name, "arguments": args}]}

class MockChat:
    """Deterministic rule-based agent so the whole stack works without any LLM."""
    HELP = ("سلام! من منشی هوشمند کلینیک هستم. برای گرفتن نوبت، نام پزشک یا تخصص موردنظر را بنویسید "
            "(مثلاً «وقت دکتر پوست می‌خواهم»).")
    async def chat(self, messages, tools):
        last = messages[-1]
        if last["role"] == "tool":
            return self._after_tool(last, messages)
        from app.agent.tools import normalize_text, normalize_phone
        text = normalize_text(last["content"])
        slots = _last_result(messages, "find_available_slots")
        phone_m = re.search(r"(\+?\d[\d\s-]{7,}\d)", text)
        pick = re.search(r"(?:رزرو|انتخاب|شماره|slot)?\s*(\d{1,2})\b", text)
        if slots and slots.get("slots") and phone_m and pick and normalize_phone(phone_m.group(1)):
            idx = int(pick.group(1)); chosen = next((s for s in slots["slots"] if s["index"] == idx), None)
            name = re.sub(r"[\d+\-()]+|رزرو|انتخاب|شماره|نام|تلفن|شماره تماس|موبایل", " ", text.replace(phone_m.group(1), " "))
            name = " ".join(name.split())
            if chosen and len(name) >= 3:
                return _call("book_appointment", doctor_id=slots["doctor"]["id"], service_id=slots["service"]["id"],
                             start_at=chosen["start_at"], patient_name=name, patient_phone=phone_m.group(1))
            return {"content": "برای نهایی کردن رزرو، شماره زمان، نام و نام خانوادگی و شماره موبایل را بنویسید. مثال: «رزرو 2 علی رضایی 09121234567».", "tool_calls": []}
        if slots and slots.get("slots") and pick and re.fullmatch(r"\s*رزرو\s*\d{1,2}\s*", text):
            return {"content": "عالی! لطفاً نام و نام خانوادگی و شماره موبایل خود را هم بنویسید. مثال: «رزرو %s علی رضایی 09121234567»." % pick.group(1), "tool_calls": []}
        if re.search(r"نوبت(?:[\s‌]*ها)?(?:ی)?[\s‌]*(?:های)?[\s‌]*من|my appointments", text) and not re.search(r"لغو|کنسل", text):
            return _call("my_appointments")
        if re.search(r"لغو|کنسل|cancel", text):
            mine = _last_result(messages, "my_appointments")
            n = re.search(r"(\d+)", text)
            if mine and n and 1 <= int(n.group(1)) <= len(mine["appointments"]):
                return _call("cancel_appointment", appointment_id=mine["appointments"][int(n.group(1)) - 1]["appointment_id"])
            return _call("my_appointments")
        if re.search(r"پذیرش ?24|paziresh|خارج از کلینیک", text):
            return _call("search_external_directory", query=text)
        if re.search(r"نوبت|وقت|رزرو|دکتر|پزشک|متخصص|doctor|appointment", text):
            return _call("search_doctors", query=text)
        return {"content": self.HELP, "tool_calls": []}
    def _after_tool(self, last, messages):
        try: res = json.loads(last["content"])
        except ValueError: res = {}
        name = last.get("name")
        if res.get("error") == "slot_taken":
            return {"content": "این زمان همین حالا رزرو شد. زمان‌های جدید:\n" + "\n".join(f"{s['index']}) {s['label']}" for s in res.get("fresh_slots", [])), "tool_calls": []}
        if res.get("error"):
            return {"content": f"متأسفانه انجام نشد: {res['error']}", "tool_calls": []}
        if name == "search_doctors":
            docs = res.get("doctors", [])
            if not docs:
                return {"content": "پزشکی با این مشخصات در کلینیک پیدا نشد. نام یا تخصص دیگری بنویسید.", "tool_calls": []}
            if not res.get("matched_query") and len(docs) > 1:
                return {"content": "پزشکان کلینیک:\n" + "\n".join(f"• {d['name']} — {d['specialty']}" for d in docs) + "\nنام یا تخصص موردنظر را بنویسید.", "tool_calls": []}
            return _call("find_available_slots", doctor_id=docs[0]["id"])
        if name == "find_available_slots":
            if not res.get("slots"):
                return {"content": f"برای {res['doctor']['name']} در ۷ روز آینده زمان خالی نیست.", "tool_calls": []}
            d = res["doctor"]
            return {"content": f"زمان‌های خالی {d['name']} ({d['specialty']}) برای «{res['service']['name']}»:\n" +
                    "\n".join(f"{s['index']}) {s['label']}" for s in res["slots"]) +
                    "\nبرای رزرو بنویسید: «رزرو <شماره> <نام و نام خانوادگی> <موبایل>».", "tool_calls": []}
        if name == "book_appointment":
            return {"content": f"✅ نوبت شما با {res['doctor']} برای {res['label']} ثبت شد. یادآوری پیش از نوبت ارسال می‌شود.", "tool_calls": []}
        if name == "my_appointments":
            a = res.get("appointments", [])
            if not a: return {"content": "نوبتی در این گفتگو ثبت نشده است.", "tool_calls": []}
            return {"content": "نوبت‌های شما:\n" + "\n".join(f"{i}) {x['doctor']} — {x['label']} ({x['status']})" for i, x in enumerate(a, 1)) + "\nبرای لغو بنویسید: «لغو <شماره>».", "tool_calls": []}
        if name == "cancel_appointment":
            return {"content": "نوبت لغو شد.", "tool_calls": []}
        if name == "search_external_directory":
            r = res.get("results", [])
            if not res.get("enabled"): return {"content": "جستجوی بیرونی فعال نیست.", "tool_calls": []}
            return {"content": "نتایج:\n" + "\n".join(f"• {x['name']} {x['specialty']} {x['url']}" for x in r) if r else "نتیجه‌ای پیدا نشد.", "tool_calls": []}
        return {"content": "انجام شد.", "tool_calls": []}

def get_chat_llm():
    if settings.LLM_MODE in ("openai_compatible", "ollama") and settings.LLM_BASE_URL and settings.LLM_MODEL:
        return OpenAIChat()
    return MockChat()
