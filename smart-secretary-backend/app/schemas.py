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
