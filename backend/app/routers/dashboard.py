from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from ..models import Customer, Driver, DriverStatus, Job, JobAllocation, JobStatus, Vehicle
from ..repository import scoped
from ..schemas import AllocationOut, CustomerOut, DriverOut, Summary, VehicleOut
from ..security import Context, get_context

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=Summary)
def summary(ctx: Context = Depends(get_context)):
    def counts(model, statuses):
        rows = ctx.db.execute(
            select(model.status, func.count()).where(model.tenant_id == ctx.tenant_id).group_by(model.status)
        )
        return {s: 0 for s in statuses} | dict(rows.all())

    jobs = counts(Job, JobStatus)
    return Summary(
        total_jobs=sum(jobs.values()),
        pending_jobs=jobs[JobStatus.PENDING],
        completed_jobs=jobs[JobStatus.COMPLETED],
        jobs_by_status=jobs,
        drivers_by_status=counts(Driver, DriverStatus),
    )


@router.get("/allocations", response_model=list[AllocationOut])
def allocations(limit: int = Query(100, ge=1, le=500), ctx: Context = Depends(get_context)):
    a = JobAllocation
    rows = ctx.db.execute(
        select(
            a.id, a.job_id, Job.reference.label("job_reference"), Job.status.label("job_status"),
            Customer.name.label("customer_name"), Driver.full_name.label("driver_name"),
            Vehicle.registration.label("vehicle_registration"), a.status, a.allocated_at,
        )
        .join(Job, (Job.id == a.job_id) & (Job.tenant_id == a.tenant_id))
        .join(Customer, (Customer.id == Job.customer_id) & (Customer.tenant_id == a.tenant_id))
        .join(Driver, (Driver.id == a.driver_id) & (Driver.tenant_id == a.tenant_id))
        .join(Vehicle, (Vehicle.id == a.vehicle_id) & (Vehicle.tenant_id == a.tenant_id))
        .where(a.tenant_id == ctx.tenant_id)
        .order_by(a.allocated_at.desc())
        .limit(limit)
    )
    return [AllocationOut(**row._mapping) for row in rows]


@router.get("/customers", response_model=list[CustomerOut])
def customers(ctx: Context = Depends(get_context)):
    return ctx.db.scalars(scoped(ctx, Customer).order_by(Customer.name)).all()


@router.get("/drivers", response_model=list[DriverOut])
def drivers(ctx: Context = Depends(get_context)):
    return ctx.db.scalars(scoped(ctx, Driver).order_by(Driver.full_name)).all()


@router.get("/vehicles", response_model=list[VehicleOut])
def vehicles(ctx: Context = Depends(get_context)):
    return ctx.db.scalars(scoped(ctx, Vehicle).order_by(Vehicle.registration)).all()
