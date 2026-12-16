"""End-to-end smoke test of the public AI chat (run in the api container).
docker compose exec -T api python - < scripts/chat_smoke.py"""
import httpx
base = "http://127.0.0.1:8000/api/v1/public"
c = httpx.Client(timeout=180)
state = {}
def say(t):
    r = c.post(f"{base}/chat", json={"clinic_slug": "demo-clinic", "message": t, **state})
    r.raise_for_status(); j = r.json()
    state.update(conversation_id=j["conversation_id"], session_token=j["session_token"])
    print(f"\n> {t}\n{j['reply']}\n[intent={j['intent']} slots={len((j['slots'] or {}).get('items', []))} booked={bool(j['appointment'])}]")
    return j
say("سلام")
say("وقت دکتر پوست می‌خواهم")
say("رزرو 2")
say("رزرو 2 علی رضایی ۰۹۱۲۳۴۵۶۷۸۹")
say("نوبت‌های من")
say("لغو 1")
say("درد شدید قفسه سینه دارم")
