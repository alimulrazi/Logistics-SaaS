"""Create the schema and demo data:  python -m app.init_db [--reset]

Runs as the OWNER role. The app_user role must already exist (see db/roles.sql).
"""
import sys
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from .config import settings
from .models import (AllocationStatus, Customer, Driver, DriverStatus, Job, JobAllocation,
                     JobStatus, Role, Tenant, User, Vehicle)
from .security import hash_password

SCHEMA = Path(__file__).resolve().parent.parent / "schema.sql"
PASSWORD = "Password123!"  # demo data only


def create_schema(engine, reset: bool = False) -> bool:
    """Returns False if the schema already exists."""
    with engine.begin() as conn:
        if reset:
            # Drop our own objects, not the schema, so the pgcrypto extension survives.
            tables = ("documents", "job_allocations", "jobs", "vehicles", "drivers",
                      "customers", "refresh_tokens", "users", "tenants")
            types = ("document_status", "allocation_status", "job_status", "driver_status", "user_role")
            conn.execute(text(f"DROP TABLE IF EXISTS {', '.join(tables)} CASCADE"))
            conn.execute(text(f"DROP TYPE IF EXISTS {', '.join(types)}"))
        if conn.execute(text("SELECT to_regclass('public.tenants')")).scalar():
            return False
        conn.exec_driver_sql(SCHEMA.read_text().replace("%", "%%"))
    return True


def seed_tenant(engine, slug: str, name: str, prefix: str) -> dict:
    with Session(engine, expire_on_commit=False) as db:
        tenant = Tenant(slug=slug, name=name)
        db.add(tenant)
        db.flush()
        tid = tenant.id
        # RLS is FORCEd, so even the owner must say which tenant it is writing for.
        db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tid)})

        users = {r: User(tenant_id=tid, email=f"{r.value.lower()}@{slug}.test", role=r,
                         password_hash=hash_password(PASSWORD)) for r in Role}
        customers = [Customer(tenant_id=tid, name=n) for n in ("Medway Foods Ltd", "Kent Building Supplies")]
        drivers = [Driver(tenant_id=tid, full_name=f"{prefix} {n}") for n in
                   ("Sam Carter", "Priya Shah", "Tom Evans", "Aisha Khan")]
        drivers[3].status = DriverStatus.OFF_DUTY
        vehicles = [Vehicle(tenant_id=tid, registration=f"{prefix}{i} KNT", capacity_kg=c)
                    for i, c in enumerate((3500, 7500, 18000), start=1)]
        db.add_all([*users.values(), *customers, *drivers, *vehicles])
        db.flush()

        today = date.today()
        plan = [JobStatus.PENDING, JobStatus.PENDING, JobStatus.IN_TRANSIT, JobStatus.ASSIGNED, JobStatus.COMPLETED]
        jobs = [Job(tenant_id=tid, customer_id=customers[i % 2].id, reference=f"{prefix}-{1001 + i}",
                    pickup_address="Unit 4, Courteney Road, Gillingham ME8 0RT",
                    delivery_address=f"{12 + i} High Street, Maidstone ME14 1JL",
                    weight_kg=1200 + 300 * i, scheduled_date=today - timedelta(days=1), status=s,
                    created_by=users[Role.ADMIN].id) for i, s in enumerate(plan)]
        db.add_all(jobs)
        db.flush()

        for job, driver, vehicle in ((jobs[2], drivers[0], vehicles[0]), (jobs[3], drivers[1], vehicles[1]),
                                     (jobs[4], drivers[2], vehicles[2])):
            done = job.status == JobStatus.COMPLETED
            db.add(JobAllocation(
                tenant_id=tid, job_id=job.id, driver_id=driver.id, vehicle_id=vehicle.id,
                allocated_by=users[Role.DISPATCHER].id,
                status=AllocationStatus.COMPLETED if done else AllocationStatus.ACTIVE))
            if not done:
                driver.status = DriverStatus.ON_JOB
        db.commit()
        return {"tenant": tenant, "users": users, "customers": customers,
                "drivers": drivers, "vehicles": vehicles, "jobs": jobs}


def seed(engine) -> dict:
    return {
        "acme": seed_tenant(engine, "acme", "Acme Haulage", "AC"),
        "bolt": seed_tenant(engine, "bolt", "Bolt Logistics", "BL"),
    }


if __name__ == "__main__":
    owner = create_engine(settings.owner_database_url)
    if create_schema(owner, reset="--reset" in sys.argv):
        seed(owner)
        print(f"Created. Log in as dispatcher@acme.test (company 'acme'), password {PASSWORD}")
    else:
        print("Schema already exists; nothing to do (use --reset to rebuild).")
