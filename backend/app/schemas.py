import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .models import AllocationStatus, DocumentStatus, DriverStatus, JobStatus, Role

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # e.g. a client-supplied tenant_id is rejected


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(Strict):
    tenant: Text
    email: Text
    password: Annotated[str, Field(min_length=1, max_length=200)]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    tenant_name: str
    role: Role


class MeOut(BaseModel):
    email: str
    role: Role
    tenant_name: str


class JobCreate(Strict):
    customer_id: uuid.UUID
    reference: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9-]{3,30}$")]
    pickup_address: Text
    delivery_address: Text
    weight_kg: Annotated[int, Field(gt=0, le=44_000)]
    scheduled_date: date


class JobOut(Out):
    id: uuid.UUID
    customer_id: uuid.UUID
    reference: str
    pickup_address: str
    delivery_address: str
    weight_kg: int
    scheduled_date: date
    status: JobStatus
    created_at: datetime
    updated_at: datetime


class JobPage(BaseModel):
    items: list[JobOut]
    total: int


class StatusUpdate(Strict):
    status: JobStatus


class AssignIn(Strict):
    driver_id: uuid.UUID
    vehicle_id: uuid.UUID


class AllocationOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_reference: str
    job_status: JobStatus
    customer_name: str
    driver_name: str
    vehicle_registration: str
    status: AllocationStatus
    allocated_at: datetime


class CustomerOut(Out):
    id: uuid.UUID
    name: str


class DriverOut(Out):
    id: uuid.UUID
    full_name: str
    status: DriverStatus


class VehicleOut(Out):
    id: uuid.UUID
    registration: str
    capacity_kg: int


class Summary(BaseModel):
    total_jobs: int
    pending_jobs: int
    completed_jobs: int
    jobs_by_status: dict[JobStatus, int]
    drivers_by_status: dict[DriverStatus, int]


class DocumentOut(Out):
    id: uuid.UUID
    filename: str
    status: DocumentStatus
    extractor: str
    extracted: dict | None
    final: dict | None
    issues: list[dict]
    job_id: uuid.UUID | None
    review_note: str | None
    created_at: datetime
    reviewed_at: datetime | None
