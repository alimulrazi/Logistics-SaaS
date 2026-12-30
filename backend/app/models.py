"""SQLAlchemy mappings. Constraints, indexes and RLS live in schema.sql."""
import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, deferred, mapped_column


class Role(StrEnum):
    ADMIN = "ADMIN"
    DISPATCHER = "DISPATCHER"
    VIEWER = "VIEWER"


class DriverStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    ON_JOB = "ON_JOB"
    OFF_DUTY = "OFF_DUTY"


class JobStatus(StrEnum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_TRANSIT = "IN_TRANSIT"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AllocationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    RELEASED = "RELEASED"


class DocumentStatus(StrEnum):
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


def pg_enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, create_type=False)


class Base(DeclarativeBase):
    pass


class TenantScoped:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id"))


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str]
    name: Mapped[str]


class User(TenantScoped, Base):
    __tablename__ = "users"
    email: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[Role] = mapped_column(pg_enum(Role, "user_role"))
    is_active: Mapped[bool] = mapped_column(default=True)


class RefreshToken(TenantScoped, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID]
    family_id: Mapped[uuid.UUID]
    token_hash: Mapped[str]
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class Customer(TenantScoped, Base):
    __tablename__ = "customers"
    name: Mapped[str]
    email: Mapped[str | None]


class Driver(TenantScoped, Base):
    __tablename__ = "drivers"
    full_name: Mapped[str]
    phone: Mapped[str | None]
    status: Mapped[DriverStatus] = mapped_column(pg_enum(DriverStatus, "driver_status"), default=DriverStatus.AVAILABLE)


class Vehicle(TenantScoped, Base):
    __tablename__ = "vehicles"
    registration: Mapped[str]
    capacity_kg: Mapped[int]


class Job(TenantScoped, Base):
    __tablename__ = "jobs"
    customer_id: Mapped[uuid.UUID]
    reference: Mapped[str]
    pickup_address: Mapped[str]
    delivery_address: Mapped[str]
    weight_kg: Mapped[int]
    scheduled_date: Mapped[date]
    status: Mapped[JobStatus] = mapped_column(pg_enum(JobStatus, "job_status"), default=JobStatus.PENDING)
    created_by: Mapped[uuid.UUID]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class JobAllocation(TenantScoped, Base):
    __tablename__ = "job_allocations"
    job_id: Mapped[uuid.UUID]
    driver_id: Mapped[uuid.UUID]
    vehicle_id: Mapped[uuid.UUID]
    status: Mapped[AllocationStatus] = mapped_column(
        pg_enum(AllocationStatus, "allocation_status"), default=AllocationStatus.ACTIVE
    )
    allocated_by: Mapped[uuid.UUID]
    allocated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]


class Document(TenantScoped, Base):
    __tablename__ = "documents"
    filename: Mapped[str]
    content_type: Mapped[str]
    sha256: Mapped[str]
    content: Mapped[bytes] = deferred(mapped_column())
    status: Mapped[DocumentStatus] = mapped_column(pg_enum(DocumentStatus, "document_status"))
    extractor: Mapped[str]
    extracted: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    final: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    issues: Mapped[list] = mapped_column(JSONB, default=list)
    job_id: Mapped[uuid.UUID | None]
    uploaded_by: Mapped[uuid.UUID]
    reviewed_by: Mapped[uuid.UUID | None]
    review_note: Mapped[str | None]
    reviewed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
