from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.entities import User, Tenant
from app.schemas import LoginIn, TokenOut, UserOut
from app.core.security import verify_password, create_access_token
from app.deps import current_user
router = APIRouter(prefix="/auth", tags=["auth"])
@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).join(Tenant, Tenant.id == User.tenant_id).where(
        User.email == data.email.lower(), Tenant.slug == data.tenant_slug,
        User.is_active.is_(True), Tenant.is_active.is_(True)))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return TokenOut(access_token=create_access_token(str(user.id), str(user.tenant_id)))
@router.get("/me", response_model=UserOut)
async def me(user=Depends(current_user)):
    return user
