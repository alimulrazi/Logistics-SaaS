"""Deterministic checks on extracted data. The LLM does not get to mark its own work.

"error" blocks approval until a person corrects the value; "warning" needs a person's eye.
"""
from datetime import date

from sqlalchemy import func

from ..models import Customer, Document, DocumentStatus, Job, JobStatus
from ..repository import scoped
from ..security import Context
from .extraction import DeliveryNote


def validate(ctx: Context, note: DeliveryNote, document_id=None) -> tuple[list[dict], Job | None]:
    issues: list[dict] = []

    def add(severity: str, field: str, message: str) -> None:
        issues.append({"severity": severity, "field": field, "message": message})

    for field in ("delivery_note_number", "job_reference", "delivery_date"):
        if not getattr(note, field):
            add("error", field, "Required value is missing")

    delivered = None
    if note.delivery_date:
        try:
            delivered = date.fromisoformat(note.delivery_date)
        except ValueError:
            add("error", "delivery_date", "Not a valid YYYY-MM-DD date")
        else:
            if delivered > date.today():
                add("error", "delivery_date", "Delivery date is in the future")

    if note.total_weight_kg is not None and not 0 < note.total_weight_kg <= 44_000:
        add("error", "total_weight_kg", "Weight is outside 0 to 44,000 kg")

    job = None
    if note.job_reference:
        job = ctx.db.scalar(scoped(ctx, Job).where(Job.reference == note.job_reference.strip().upper()))
        if job is None:
            add("error", "job_reference", "No job with this reference")
        else:
            if job.status != JobStatus.IN_TRANSIT:
                add("warning", "job_reference", f"Job is {job.status}, not IN_TRANSIT")
            if note.total_weight_kg and abs(note.total_weight_kg - job.weight_kg) > 0.05 * job.weight_kg:
                add("warning", "total_weight_kg", f"Differs from the job weight ({job.weight_kg} kg) by over 5%")
            if delivered and delivered < job.scheduled_date:
                add("warning", "delivery_date", f"Earlier than the scheduled date ({job.scheduled_date})")
            customer = ctx.db.scalar(scoped(ctx, Customer).where(Customer.id == job.customer_id))
            if note.customer_name and note.customer_name.strip().casefold() != customer.name.casefold():
                add("warning", "customer_name", f"Job belongs to {customer.name}")

    if note.delivery_note_number:
        query = scoped(ctx, Document).where(
            Document.status == DocumentStatus.APPROVED,
            func.upper(Document.final["delivery_note_number"].astext) == note.delivery_note_number.strip().upper(),
        )
        if document_id:
            query = query.where(Document.id != document_id)
        if ctx.db.scalar(query.limit(1)):
            add("error", "delivery_note_number", "This delivery note was already approved")

    if not note.signature_present:
        add("warning", "signature_present", "No signature detected")
    if note.confidence != "high":
        add("warning", "confidence", f"Extraction confidence is {note.confidence}")
    return issues, job
