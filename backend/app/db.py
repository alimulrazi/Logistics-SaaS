"""Database sessions. A request's session is bound to exactly one tenant."""
from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


@event.listens_for(Session, "after_begin")
def _set_tenant(session: Session, transaction, connection) -> None:
    """Tell PostgreSQL which tenant this transaction is for (read by the RLS policies).

    The third argument `true` makes the setting transaction-local, so it can
    never leak to the next request that reuses the pooled connection.
    """
    tenant_id = session.info.get("tenant_id")
    if tenant_id:
        connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
