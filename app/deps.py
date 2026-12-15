from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.session import get_db
from app.core.security import decode_token
from app.models.entities import User
bearer = HTTPBearer(auto_error=False)
async def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer),
                       db: AsyncSession = Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(401, "Invalid or expired token")
    user = await db.scalar(select(User).where(User.id == payload.get("sub"),
                                               User.tenant_id == payload.get("tenant_id"),
                                               User.is_active.is_(True)))
    if not user:
        raise HTTPException(401, "User not found or inactive")
    return user
STAFF_ROLES = ("admin", "secretary")
async def staff_user(user=Depends(current_user)):
    """Clinic staff only. Doctors and patients (self-registered) must use /portal endpoints."""
    if user.role not in STAFF_ROLES:
        raise HTTPException(403, "Staff access required")
    return user
