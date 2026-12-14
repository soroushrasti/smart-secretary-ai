from app.models.extended import AuditLog
async def record_audit(db, user, action: str, resource_type: str, resource_id: str = "", metadata: dict | None = None):
    db.add(AuditLog(tenant_id=user.tenant_id, actor_user_id=user.id, action=action,
                    entity_type=resource_type, entity_id=resource_id, details=metadata or {}))
