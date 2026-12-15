import uuid, re
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.deps import current_user, staff_user
from app.core.config import settings
from app.models.entities import Document, Patient
from app.services.storage import s3_client
from app.services.audit import record_audit
router=APIRouter(prefix="/documents",tags=["documents"])
MAX_BYTES=10*1024*1024
ALLOWED={"application/pdf","image/jpeg","image/png"}
@router.post("")
async def upload_document(file:UploadFile=File(...),patient_id:str|None=Form(default=None),
                          db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    if file.content_type not in ALLOWED: raise HTTPException(415,"Only PDF, JPEG and PNG files are accepted")
    content=await file.read(MAX_BYTES+1)
    if not content or len(content)>MAX_BYTES: raise HTTPException(413,"File is empty or exceeds 10 MB")
    signatures={"application/pdf":content.startswith(b"%PDF-"),
                "image/jpeg":content.startswith(b"\xff\xd8\xff"),
                "image/png":content.startswith(b"\x89PNG\r\n\x1a\n")}
    if not signatures.get(file.content_type,False): raise HTTPException(415,"File content does not match declared type")
    patient=None
    if patient_id:
        patient=await db.scalar(select(Patient).where(Patient.id==patient_id,Patient.tenant_id==user.tenant_id))
        if not patient: raise HTTPException(404,"Patient not found")
    safe_name=re.sub(r"[^A-Za-z0-9._-]","_",(file.filename or "upload")[:180])
    doc_id=uuid.uuid4(); key=f"{user.tenant_id}/{doc_id}/{safe_name}"
    try:
        import asyncio
        await asyncio.to_thread(s3_client().put_object,Bucket=settings.MINIO_BUCKET,Key=key,Body=content,ContentType=file.content_type,
                               Metadata={"tenant_id":str(user.tenant_id),"document_id":str(doc_id)})
    except Exception:
        raise HTTPException(503,"Private document storage is unavailable")
    obj=Document(id=doc_id,tenant_id=user.tenant_id,patient_id=patient.id if patient else None,
                 uploaded_by=user.id,original_filename=file.filename or safe_name,object_key=key,
                 content_type=file.content_type,size_bytes=len(content))
    db.add(obj); await record_audit(db,user,"document.uploaded","document",str(doc_id),{"size_bytes":len(content)})
    await db.commit()
    return {"id":str(doc_id),"filename":obj.original_filename,"content_type":obj.content_type,"size_bytes":obj.size_bytes}
@router.get("")
async def list_documents(patient_id:str|None=None,db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    q=select(Document).where(Document.tenant_id==user.tenant_id)
    if patient_id: q=q.where(Document.patient_id==patient_id)
    rows=await db.scalars(q.order_by(Document.created_at.desc()).limit(200))
    return [{"id":str(x.id),"patient_id":str(x.patient_id) if x.patient_id else None,
             "filename":x.original_filename,"content_type":x.content_type,"size_bytes":x.size_bytes,"created_at":x.created_at}
            for x in rows.all()]
@router.get("/{document_id}/download")
async def download_document(document_id:str,db:AsyncSession=Depends(get_db),user=Depends(staff_user)):
    obj=await db.scalar(select(Document).where(Document.id==document_id,Document.tenant_id==user.tenant_id))
    if not obj: raise HTTPException(404,"Document not found")
    try:
        import asyncio
        def fetch():
            result=s3_client().get_object(Bucket=settings.MINIO_BUCKET,Key=obj.object_key)
            return result["Body"].read()
        content=await asyncio.to_thread(fetch)
    except Exception: raise HTTPException(503,"Document storage is unavailable")
    filename=re.sub(r"[^A-Za-z0-9._-]","_",obj.original_filename[:180])
    return Response(content=content,media_type=obj.content_type,
        headers={"Content-Disposition":f'attachment; filename="{filename}"',"X-Content-Type-Options":"nosniff"})
