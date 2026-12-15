from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.deps import current_user, staff_user
from app.models.entities import Integration, Tenant
from app.services.audit import record_audit
router=APIRouter(prefix="/admin",tags=["admin"])
class IntegrationIn(BaseModel):
    provider: str
    is_active: bool = False
    public_config: dict = Field(default_factory=dict)
@router.get("/tenant")
async def tenant_info(db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    tenant=await db.scalar(select(Tenant).where(Tenant.id==user.tenant_id))
    return {"id":str(tenant.id),"name":tenant.name,"slug":tenant.slug,"timezone":tenant.timezone}
@router.get("/integrations")
async def integrations(db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    rows=list((await db.scalars(select(Integration).where(Integration.tenant_id==user.tenant_id))).all())
    return [{"id":str(x.id),"provider":x.provider,"is_active":x.is_active,
             "configured":bool(x.config),"config":{k:v for k,v in x.config.items() if not any(w in k.lower() for w in ["token","secret","key","password"])}} for x in rows]
@router.post("/integrations")
async def upsert_integration(data:IntegrationIn,db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    allowed={"telegram","sms","email"}
    if data.provider not in allowed: raise HTTPException(422,"Unsupported provider")
    obj=await db.scalar(select(Integration).where(Integration.tenant_id==user.tenant_id,Integration.provider==data.provider))
    if not obj:
        obj=Integration(tenant_id=user.tenant_id,provider=data.provider,config={})
        db.add(obj)
    obj.is_active=data.is_active
    # Public/non-secret config only. Secrets are environment-managed in this release.
    obj.config=data.public_config
    await record_audit(db,user,"integration.updated","integration",str(obj.id),{"provider":data.provider,"active":data.is_active})
    await db.commit();await db.refresh(obj)
    return {"id":str(obj.id),"provider":obj.provider,"is_active":obj.is_active}
