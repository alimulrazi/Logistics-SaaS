import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..models import Customer, Job, JobStatus
from ..repository import get_or_404, scoped
from ..schemas import AssignIn, JobCreate, JobOut, JobPage, StatusUpdate
from ..security import Context, get_context, require_writer
from ..services import assign_job, change_status

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=201)
def create_job(body: JobCreate, ctx: Context = Depends(require_writer)):
    get_or_404(ctx, Customer, body.customer_id)
    job = Job(tenant_id=ctx.tenant_id, created_by=ctx.user.id, **body.model_dump())
    ctx.db.add(job)
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "A job with this reference already exists") from None
    ctx.db.refresh(job)
    return job


@router.get("", response_model=JobPage)
def list_jobs(
    status: JobStatus | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    ctx: Context = Depends(get_context),
):
    """List jobs; search with ?status=PENDING and/or ?q=reference-or-address."""
    query = scoped(ctx, Job)
    if status:
        query = query.where(Job.status == status)
    if q:
        query = query.where(or_(
            Job.reference.icontains(q, autoescape=True),
            Job.delivery_address.icontains(q, autoescape=True),
        ))
    total = ctx.db.scalar(select(func.count()).select_from(query.subquery()))
    items = ctx.db.scalars(query.order_by(Job.created_at.desc(), Job.id).limit(limit).offset(offset)).all()
    return {"items": items, "total": total}


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, ctx: Context = Depends(get_context)):
    return get_or_404(ctx, Job, job_id)


@router.patch("/{job_id}/status", response_model=JobOut)
def update_status(job_id: uuid.UUID, body: StatusUpdate, ctx: Context = Depends(require_writer)):
    job = get_or_404(ctx, Job, job_id, lock=True)
    change_status(ctx, job, body.status)
    ctx.db.commit()
    ctx.db.refresh(job)
    return job


@router.post("/{job_id}/assign", response_model=JobOut)
def assign(job_id: uuid.UUID, body: AssignIn, ctx: Context = Depends(require_writer)):
    try:
        job = assign_job(ctx, job_id, body.driver_id, body.vehicle_id)
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Job, driver or vehicle is already allocated") from None
    ctx.db.refresh(job)
    return job
