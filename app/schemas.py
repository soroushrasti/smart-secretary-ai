from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field
class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
class LoginIn(BaseModel):
    email: EmailStr
    password: str
    tenant_slug: str | None = None
class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
class UserOut(ORM):
    id: UUID
    email: str
    full_name: str
    role: str
class DoctorIn(BaseModel):
    full_name: str
    specialty: str = ""
class DoctorUpdate(BaseModel):
    full_name: str | None = None
    specialty: str | None = None
class DoctorOut(ORM):
    id: UUID
    full_name: str
    specialty: str
    is_active: bool
class ServiceIn(BaseModel):
    name: str
    duration_minutes: int = Field(default=30, ge=5, le=480)
    price: float = 0
    description: str = ""
class ServiceUpdate(BaseModel):
    name: str | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=480)
    price: float | None = None
    description: str | None = None
class ServiceOut(ORM):
    id: UUID
    name: str
    duration_minutes: int
    price: float
    description: str
    is_active: bool
class PatientIn(BaseModel):
    full_name: str
    phone: str
    email: str = ""
    notes: str = ""
class PatientUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None
class PatientOut(ORM):
    id: UUID
    full_name: str
    phone: str
    email: str
    notes: str
class AppointmentIn(BaseModel):
    patient_id: UUID
    doctor_id: UUID
    service_id: UUID
    start_at: datetime
    notes: str = ""
class AppointmentOut(ORM):
    id: UUID
    patient_id: UUID
    doctor_id: UUID
    service_id: UUID
    start_at: datetime
    end_at: datetime
    status: str
    notes: str
class ConversationIn(BaseModel):
    channel: str = "web"
    patient_id: UUID | None = None
    external_id: str = ""
class MessageIn(BaseModel):
    content: str
class TaskUpdate(BaseModel):
    status: str

class _Register(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
class ClinicRegisterIn(_Register):
    clinic_name: str = Field(min_length=2, max_length=180)
class DoctorRegisterIn(_Register):
    tenant_slug: str
    specialty: str = Field(default="", max_length=180)
class PatientRegisterIn(_Register):
    tenant_slug: str
    phone: str = Field(min_length=5, max_length=40)
class RegisterOut(TokenOut):
    role: str
    tenant_slug: str
class ClinicPublic(ORM):
    name: str
    slug: str

class ForgotPasswordIn(BaseModel):
    email: EmailStr
    tenant_slug: str = Field(min_length=1, max_length=100)


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=32, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)
