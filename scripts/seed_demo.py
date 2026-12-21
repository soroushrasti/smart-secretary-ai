"""Seed demo doctors/services/schedules for the bootstrap clinic (idempotent-ish).
Run inside the api container:  docker compose exec -T api python - < scripts/seed_demo.py"""
import os, re, httpx
base = "http://127.0.0.1:8000/api/v1"
slug = re.sub(r"[^a-z0-9]+", "-", os.environ.get("BOOTSTRAP_TENANT_NAME", "Demo Clinic").lower()).strip("-")
c = httpx.Client(timeout=30)
tok = c.post(f"{base}/auth/login", json={"email": os.environ["BOOTSTRAP_ADMIN_EMAIL"],
             "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"], "tenant_slug": slug}).json()["access_token"]
h = {"Authorization": f"Bearer {tok}"}
have = {d["full_name"] for d in c.get(f"{base}/doctors", headers=h).json()}
for name, spec in [("دکتر سارا احمدی", "پوست و مو"), ("دکتر علی کریمی", "دندان‌پزشکی"), ("دکتر مریم رضایی", "زنان و زایمان")]:
    if name in have: continue
    d = c.post(f"{base}/doctors", headers=h, json={"full_name": name, "specialty": spec}).json()
    for wd in (5, 6, 0, 1, 2):  # Sat-Wed (Python weekday: Mon=0)
        c.post(f"{base}/schedules", headers=h, json={"doctor_id": d["id"], "weekday": wd, "start_time": "09:00", "end_time": "13:00", "slot_minutes": 30})
if not c.get(f"{base}/services", headers=h).json():
    c.post(f"{base}/services", headers=h, json={"name": "ویزیت عمومی", "duration_minutes": 30, "price": 500000})
print("seeded clinic:", slug)
