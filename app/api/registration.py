import re, secrets
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.entities import Tenant, User, Doctor, Patient
from app.schemas import (ClinicRegisterIn, DoctorRegisterIn, PatientRegisterIn, RegisterOut, ClinicPublic)
from app.core.security import hash_password, create_access_token
router = APIRouter(prefix="/auth", tags=["registration"])

def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

async def _tenant(db, slug: str) -> Tenant:
    t = await db.scalar(select(Tenant).where(Tenant.slug == slug, Tenant.is_active.is_(True)))
    if not t: raise HTTPException(404, "Clinic not found")
    return t

async def _ensure_email_free(db, tenant_id, email: str):
    if await db.scalar(select(User).where(User.tenant_id == tenant_id, User.email == email.lower())):
        raise HTTPException(409, "This email is already registered for this clinic")

def _token(user: User, slug: str) -> RegisterOut:
    return RegisterOut(access_token=create_access_token(str(user.id), str(user.tenant_id)), role=user.role, tenant_slug=slug)

@router.get("/clinics", response_model=list[ClinicPublic])
async def list_clinics(db: AsyncSession = Depends(get_db)):
    """Public: lets doctors/patients pick the clinic they register with."""
    return list((await db.scalars(select(Tenant).where(Tenant.is_active.is_(True)).order_by(Tenant.name).limit(500))).all())

@router.post("/register/clinic", response_model=RegisterOut, status_code=201)
async def register_clinic(data: ClinicRegisterIn, db: AsyncSession = Depends(get_db)):
    """Creates a new clinic (tenant) and its first admin user."""
    base = _slugify(data.clinic_name) or "clinic"
    slug = base
    if await db.scalar(select(Tenant).where(Tenant.slug == slug)):
        slug = f"{base}-{secrets.token_hex(2)}"
    tenant = Tenant(name=data.clinic_name.strip(), slug=slug)
    db.add(tenant)
    try:
        await db.flush()
        user = User(tenant_id=tenant.id, email=data.email.lower(), full_name=data.full_name.strip(),
                    password_hash=hash_password(data.password), role="admin")
        db.add(user); await db.commit()
    except IntegrityError:
        await db.rollback(); raise HTTPException(409, "Clinic could not be created, please try again")
    return _token(user, slug)

@router.post("/register/doctor", response_model=RegisterOut, status_code=201)
async def register_doctor(data: DoctorRegisterIn, db: AsyncSession = Depends(get_db)):
    """Doctor account. The doctor record stays inactive (not bookable) until clinic staff approve it."""
    tenant = await _tenant(db, data.tenant_slug)
    await _ensure_email_free(db, tenant.id, data.email)
    user = User(tenant_id=tenant.id, email=data.email.lower(), full_name=data.full_name.strip(),
                password_hash=hash_password(data.password), role="doctor")
    db.add(user)
    try:
        await db.flush()
        db.add(Doctor(tenant_id=tenant.id, full_name=user.full_name, specialty=data.specialty.strip(),
                      user_id=user.id, is_active=False))
        await db.commit()
    except IntegrityError:
        await db.rollback(); raise HTTPException(409, "This email is already registered for this clinic")
    return _token(user, tenant.slug)

@router.post("/register/patient", response_model=RegisterOut, status_code=201)
async def register_patient(data: PatientRegisterIn, db: AsyncSession = Depends(get_db)):
    """Patient account + patient record. A phone already on file is rejected (the clinic must link it)
    so nobody can claim someone else's existing record."""
    tenant = await _tenant(db, data.tenant_slug)
    await _ensure_email_free(db, tenant.id, data.email)
    phone = re.sub(r"[\s-]", "", data.phone)
    if await db.scalar(select(Patient).where(Patient.tenant_id == tenant.id, Patient.phone == phone)):
        raise HTTPException(409, "This phone number already has a record at this clinic. Please contact the clinic.")
    user = User(tenant_id=tenant.id, email=data.email.lower(), full_name=data.full_name.strip(),
                password_hash=hash_password(data.password), role="patient")
    db.add(user)
    try:
        await db.flush()
        db.add(Patient(tenant_id=tenant.id, full_name=user.full_name, phone=phone, email=user.email, user_id=user.id))
        await db.commit()
    except IntegrityError:
        await db.rollback(); raise HTTPException(409, "Email or phone is already registered for this clinic")
    return _token(user, tenant.slug)
