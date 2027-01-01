from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.bootstrap import bootstrap
from app.api.auth import router as auth_router
from app.api.resources import router as resources_router
from app.api.agent import router as agent_router
from app.api.webhooks import router as webhook_router
from app.api.admin import router as admin_router
from app.api.operations import router as operations_router
from app.api.documents import router as documents_router
from app.api.registration import router as registration_router
from app.api.portal import router as portal_router
from app.services.storage import ensure_bucket
from app.api.workflows import router as workflows_router
@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENVIRONMENT.lower() == "production":
        if settings.SECRET_KEY == "unsafe-dev-secret-change-me" or len(settings.SECRET_KEY) < 40:
            raise RuntimeError("Set a unique SECRET_KEY of at least 40 characters before production")
        if len(settings.POSTGRES_PASSWORD) < 24 or "REPLACE" in settings.POSTGRES_PASSWORD:
            raise RuntimeError("Generate a strong POSTGRES_PASSWORD before production")
        if len(settings.MINIO_SECRET_KEY) < 24 or "change_" in settings.MINIO_SECRET_KEY:
            raise RuntimeError("Generate a strong MINIO_SECRET_KEY before production")
    await bootstrap()
    import asyncio
    for _ in range(15):
        try:
            await asyncio.to_thread(ensure_bucket)
            break
        except Exception:
            await asyncio.sleep(2)
    yield
app=FastAPI(title=settings.APP_NAME,version="0.1.0",lifespan=lifespan)
origins=[x.strip() for x in settings.CORS_ORIGINS.split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_credentials=True,
                   allow_methods=["*"],allow_headers=["*"])
@app.get("/health")
async def health(): return {"status":"ok","service":"smart-secretary-api"}
app.include_router(auth_router,prefix=settings.API_V1_PREFIX)
app.include_router(resources_router,prefix=settings.API_V1_PREFIX)
app.include_router(agent_router,prefix=settings.API_V1_PREFIX)
app.include_router(webhook_router,prefix=settings.API_V1_PREFIX)
app.include_router(admin_router,prefix=settings.API_V1_PREFIX)
app.include_router(operations_router,prefix=settings.API_V1_PREFIX)
app.include_router(documents_router,prefix=settings.API_V1_PREFIX)
app.include_router(registration_router,prefix=settings.API_V1_PREFIX)
app.include_router(portal_router,prefix=settings.API_V1_PREFIX)
from app.api.public import router as public_router
app.include_router(public_router,prefix=settings.API_V1_PREFIX)
app.include_router(workflows_router, prefix=settings.API_V1_PREFIX)
