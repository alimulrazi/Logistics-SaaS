"""First line of tenant isolation: every lookup filters by tenant_id explicitly."""
import uuid

from fastapi import HTTPException
from sqlalchemy import select

from .security import Context


def scoped(ctx: Context, model):
    return select(model).where(model.tenant_id == ctx.tenant_id)


def get_or_404(ctx: Context, model, row_id: uuid.UUID, *, lock: bool = False):
    query = scoped(ctx, model).where(model.id == row_id)
    if lock:
        # populate_existing: re-read the row, not a copy cached earlier in the session
        query = query.with_for_update().execution_options(populate_existing=True)
    row = ctx.db.scalar(query)
    if row is None:
        # Same answer for "does not exist" and "belongs to another tenant".
        raise HTTPException(404, f"{model.__name__} not found")
    return row
