import re
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models.entities import Tenant, User
from app.core.config import settings
from app.core.security import hash_password
async def bootstrap():
    if not settings.BOOTSTRAP_ADMIN_EMAIL or not settings.BOOTSTRAP_ADMIN_PASSWORD:
        return
    if len(settings.BOOTSTRAP_ADMIN_PASSWORD) < 14:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be at least 14 characters")
    slug = re.sub(r"[^a-z0-9]+", "-", settings.BOOTSTRAP_TENANT_NAME.lower()).strip("-") or "clinic"
    async with SessionLocal() as db:
        tenant = await db.scalar(select(Tenant).where(Tenant.slug == slug))
        if not tenant:
            tenant = Tenant(name=settings.BOOTSTRAP_TENANT_NAME, slug=slug)
            db.add(tenant); await db.flush()
        user = await db.scalar(select(User).where(User.tenant_id == tenant.id,
                                                   User.email == settings.BOOTSTRAP_ADMIN_EMAIL))
        if not user:
            db.add(User(tenant_id=tenant.id, email=settings.BOOTSTRAP_ADMIN_EMAIL,
                        full_name="Clinic Administrator",
                        password_hash=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                        role="admin"))
        await db.commit()
