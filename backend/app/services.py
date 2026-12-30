"""Business rules for jobs. Routers stay thin; rules live here."""
from datetime import UTC, datetime

from fastapi import HTTPException

from .models import AllocationStatus, Driver, DriverStatus, Job, JobAllocation, JobStatus, Vehicle
from .repository import get_or_404, scoped
from .security import Context

# ASSIGNED is deliberately unreachable here: only assign_job() can create it,
# so a job can never be "assigned" without a driver.
TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.PENDING: {JobStatus.CANCELLED},
    JobStatus.ASSIGNED: {JobStatus.IN_TRANSIT, JobStatus.PENDING, JobStatus.CANCELLED},
    JobStatus.IN_TRANSIT: {JobStatus.COMPLETED, JobStatus.CANCELLED},
    JobStatus.COMPLETED: set(),
    JobStatus.CANCELLED: set(),
}


def change_status(ctx: Context, job: Job, new: JobStatus) -> None:
    """`job` must already be row-locked by the caller."""
    if new not in TRANSITIONS[job.status]:
        raise HTTPException(409, f"Cannot move a job from {job.status} to {new}")
    job.status = new
    if new in (JobStatus.COMPLETED, JobStatus.CANCELLED, JobStatus.PENDING):
        _end_allocation(ctx, job, AllocationStatus.COMPLETED if new == JobStatus.COMPLETED else AllocationStatus.RELEASED)


def _end_allocation(ctx: Context, job: Job, outcome: AllocationStatus) -> None:
    allocation = ctx.db.scalar(
        scoped(ctx, JobAllocation)
        .where(JobAllocation.job_id == job.id, JobAllocation.status == AllocationStatus.ACTIVE)
        .with_for_update()
    )
    if allocation is None:
        return
    allocation.status = outcome
    allocation.ended_at = datetime.now(UTC)
    driver = get_or_404(ctx, Driver, allocation.driver_id, lock=True)
    driver.status = DriverStatus.AVAILABLE


def assign_job(ctx: Context, job_id, driver_id, vehicle_id) -> Job:
    # Row locks make two concurrent dispatchers queue up instead of double booking.
    job = get_or_404(ctx, Job, job_id, lock=True)
    if job.status != JobStatus.PENDING:
        raise HTTPException(409, f"Only PENDING jobs can be assigned (job is {job.status})")
    driver = get_or_404(ctx, Driver, driver_id, lock=True)
    if driver.status != DriverStatus.AVAILABLE:
        raise HTTPException(409, "Driver is not available")
    vehicle = get_or_404(ctx, Vehicle, vehicle_id)
    if vehicle.capacity_kg < job.weight_kg:
        raise HTTPException(409, "Load exceeds vehicle capacity")
    ctx.db.add(JobAllocation(
        tenant_id=ctx.tenant_id, job_id=job.id, driver_id=driver.id,
        vehicle_id=vehicle.id, allocated_by=ctx.user.id,
    ))
    driver.status = DriverStatus.ON_JOB
    job.status = JobStatus.ASSIGNED
    return job
