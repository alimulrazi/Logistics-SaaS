import hashlib
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.exc import IntegrityError

from ..ai.extraction import DeliveryNote, ExtractionError, Extractor, get_extractor
from ..ai.validation import validate
from ..config import settings
from ..models import Document, DocumentStatus, Job, JobStatus
from ..repository import get_or_404, scoped
from ..schemas import DocumentOut, Strict
from ..security import Context, get_context, require_writer
from ..services import change_status

router = APIRouter(prefix="/documents", tags=["documents"])


class ApproveIn(Strict):
    data: DeliveryNote  # the values the reviewer saw and, if needed, corrected
    accept_warnings: bool = False
    complete_job: bool = False
    note: str | None = None


class RejectIn(Strict):
    note: str


def sniff(content: bytes) -> str:
    """Decide the type from the bytes; never trust the filename or client header."""
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    try:
        if b"\x00" not in content:
            content.decode("utf-8")
            return "text/plain"
    except UnicodeDecodeError:
        pass
    raise HTTPException(415, "Upload a PDF, PNG, JPEG or UTF-8 text file")


@router.post("", response_model=DocumentOut, status_code=201)
def upload(file: UploadFile, ctx: Context = Depends(require_writer), extractor: Extractor = Depends(get_extractor)):
    content = file.file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(422, "The file is empty")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, "File is too large")
    content_type = sniff(content)
    digest = hashlib.sha256(content).hexdigest()
    if ctx.db.scalar(scoped(ctx, Document).where(Document.sha256 == digest)):
        raise HTTPException(409, "This exact file has already been uploaded")

    # Synchronous to keep the exercise small. In production: store, queue, return 202.
    document = Document(
        tenant_id=ctx.tenant_id, filename=(file.filename or "upload")[:200], content_type=content_type,
        sha256=digest, content=content, extractor=extractor.name, uploaded_by=ctx.user.id,
    )
    try:
        note = extractor.extract(content, content_type)
    except ExtractionError as exc:
        document.status = DocumentStatus.FAILED
        document.issues = [{"severity": "error", "field": "document", "message": str(exc)}]
    else:
        issues, job = validate(ctx, note)
        document.status = DocumentStatus.NEEDS_REVIEW  # never auto-approved
        document.extracted = note.model_dump()
        document.issues = issues
        document.job_id = job.id if job else None
    ctx.db.add(document)
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "This exact file has already been uploaded") from None
    ctx.db.refresh(document)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(ctx: Context = Depends(get_context)):
    return ctx.db.scalars(scoped(ctx, Document).order_by(Document.created_at.desc()).limit(100)).all()


def _pending(ctx: Context, document_id: uuid.UUID) -> Document:
    document = get_or_404(ctx, Document, document_id, lock=True)
    if document.status not in (DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED):
        raise HTTPException(409, f"Document is already {document.status}")
    return document


@router.post("/{document_id}/approve", response_model=DocumentOut)
def approve(document_id: uuid.UUID, body: ApproveIn, ctx: Context = Depends(require_writer)):
    document = _pending(ctx, document_id)
    issues, job = validate(ctx, body.data, document.id)  # re-check the corrected values
    errors = [i for i in issues if i["severity"] == "error"]
    if errors:
        raise HTTPException(422, {"message": "Fix the errors before approving", "issues": issues})
    if issues and not body.accept_warnings:
        raise HTTPException(409, {"message": "Review and accept the warnings", "issues": issues})
    if body.complete_job:
        locked = get_or_404(ctx, Job, job.id, lock=True)
        if locked.status != JobStatus.IN_TRANSIT:
            raise HTTPException(409, "Only an IN_TRANSIT job can be completed")
        change_status(ctx, locked, JobStatus.COMPLETED)
    document.status = DocumentStatus.APPROVED
    document.final = body.data.model_dump()
    document.issues = issues
    document.job_id = job.id
    document.reviewed_by, document.reviewed_at, document.review_note = ctx.user.id, datetime.now(UTC), body.note
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "This delivery note was already approved") from None
    ctx.db.refresh(document)
    return document


@router.post("/{document_id}/reject", response_model=DocumentOut)
def reject(document_id: uuid.UUID, body: RejectIn, ctx: Context = Depends(require_writer)):
    document = _pending(ctx, document_id)
    document.status = DocumentStatus.REJECTED
    document.reviewed_by, document.reviewed_at, document.review_note = ctx.user.id, datetime.now(UTC), body.note
    ctx.db.commit()
    ctx.db.refresh(document)
    return document
