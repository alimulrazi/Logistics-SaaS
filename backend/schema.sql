-- Source of truth for the database. Run as the OWNER role (see app/init_db.py).
-- The API connects as app_user: not an owner, not a superuser, so RLS always applies.

CREATE TYPE user_role         AS ENUM ('ADMIN', 'DISPATCHER', 'VIEWER');
CREATE TYPE driver_status     AS ENUM ('AVAILABLE', 'ON_JOB', 'OFF_DUTY');
CREATE TYPE job_status        AS ENUM ('PENDING', 'ASSIGNED', 'IN_TRANSIT', 'COMPLETED', 'CANCELLED');
CREATE TYPE allocation_status AS ENUM ('ACTIVE', 'COMPLETED', 'RELEASED');
CREATE TYPE document_status   AS ENUM ('NEEDS_REVIEW', 'FAILED', 'APPROVED', 'REJECTED');

-- A tenant is a logistics company that subscribes to the SaaS.
CREATE TABLE tenants (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug        text NOT NULL UNIQUE,
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- Every tenant-owned table has tenant_id and UNIQUE (tenant_id, id), so that
-- child tables can use composite foreign keys that cannot cross tenants.
CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id     uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email         text NOT NULL,
    password_hash text NOT NULL,
    role          user_role NOT NULL DEFAULT 'VIEWER',
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, email)
);

-- Refresh tokens: only a SHA-256 hash is stored. A "family" is one sign-in.
CREATE TABLE refresh_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id     uuid NOT NULL,
    family_id   uuid NOT NULL,
    token_hash  text NOT NULL UNIQUE,
    expires_at  timestamptz NOT NULL,
    revoked_at  timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, user_id) REFERENCES users (tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX ix_refresh_tokens_family ON refresh_tokens (tenant_id, family_id);

-- A customer is a client of a logistics company.
CREATE TABLE customers (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name        text NOT NULL,
    email       text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, name)
);

CREATE TABLE drivers (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    full_name   text NOT NULL,
    phone       text,
    status      driver_status NOT NULL DEFAULT 'AVAILABLE',
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);
CREATE INDEX ix_drivers_tenant_status ON drivers (tenant_id, status);

CREATE TABLE vehicles (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    registration text NOT NULL,
    capacity_kg  integer NOT NULL CHECK (capacity_kg > 0),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, registration)
);

CREATE TABLE jobs (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    customer_id      uuid NOT NULL,
    reference        text NOT NULL,
    pickup_address   text NOT NULL,
    delivery_address text NOT NULL,
    weight_kg        integer NOT NULL CHECK (weight_kg > 0),
    scheduled_date   date NOT NULL,
    status           job_status NOT NULL DEFAULT 'PENDING',
    created_by       uuid NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, reference),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by)  REFERENCES users (tenant_id, id)
);
CREATE INDEX ix_jobs_tenant_status_created ON jobs (tenant_id, status, created_at DESC);
CREATE INDEX ix_jobs_tenant_created        ON jobs (tenant_id, created_at DESC);
CREATE INDEX ix_jobs_tenant_customer       ON jobs (tenant_id, customer_id);

CREATE TABLE job_allocations (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    job_id       uuid NOT NULL,
    driver_id    uuid NOT NULL,
    vehicle_id   uuid NOT NULL,
    status       allocation_status NOT NULL DEFAULT 'ACTIVE',
    allocated_by uuid NOT NULL,
    allocated_at timestamptz NOT NULL DEFAULT now(),
    ended_at     timestamptz,
    FOREIGN KEY (tenant_id, job_id)       REFERENCES jobs (tenant_id, id),
    FOREIGN KEY (tenant_id, driver_id)    REFERENCES drivers (tenant_id, id),
    FOREIGN KEY (tenant_id, vehicle_id)   REFERENCES vehicles (tenant_id, id),
    FOREIGN KEY (tenant_id, allocated_by) REFERENCES users (tenant_id, id)
);
-- Partial unique indexes: history is unlimited, but only one ACTIVE row each.
-- These stop double booking even if two requests race.
CREATE UNIQUE INDEX ux_alloc_active_job     ON job_allocations (job_id)     WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX ux_alloc_active_driver  ON job_allocations (driver_id)  WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX ux_alloc_active_vehicle ON job_allocations (vehicle_id) WHERE status = 'ACTIVE';
CREATE INDEX ix_alloc_tenant_time ON job_allocations (tenant_id, allocated_at DESC);
CREATE INDEX ix_alloc_tenant_job  ON job_allocations (tenant_id, job_id);

CREATE TABLE documents (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id     uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    filename      text NOT NULL,
    content_type  text NOT NULL,
    sha256        text NOT NULL,
    content       bytea NOT NULL,          -- demo only; use object storage in production
    status        document_status NOT NULL,
    extractor     text NOT NULL,
    extracted     jsonb,                   -- what the model said (never edited)
    final         jsonb,                   -- what the human approved
    issues        jsonb NOT NULL DEFAULT '[]',
    job_id        uuid,
    uploaded_by   uuid NOT NULL,
    reviewed_by   uuid,
    review_note   text,
    reviewed_at   timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, sha256),
    FOREIGN KEY (tenant_id, job_id)      REFERENCES jobs (tenant_id, id),
    FOREIGN KEY (tenant_id, uploaded_by) REFERENCES users (tenant_id, id),
    FOREIGN KEY (tenant_id, reviewed_by) REFERENCES users (tenant_id, id)
);
CREATE INDEX ix_documents_tenant_status ON documents (tenant_id, status, created_at DESC);

-- A delivery note can only be approved once per tenant, even if two reviewers race.
CREATE UNIQUE INDEX ux_documents_approved_note
    ON documents (tenant_id, upper(btrim(final->>'delivery_note_number'))) WHERE status = 'APPROVED';

-- ---------- Row-Level Security: the second line of tenant isolation ----------
-- current_setting(..., true) returns NULL/'' when unset, so no tenant => no rows.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['users','refresh_tokens','customers','drivers','vehicles','jobs','job_allocations','documents'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format($p$CREATE POLICY tenant_isolation ON %I
        USING      (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)$p$, t);
  END LOOP;
END $$;

-- ---------- Least-privilege grants ----------
GRANT USAGE ON SCHEMA public TO app_user;
GRANT SELECT ON tenants, users, customers, vehicles TO app_user;
GRANT SELECT, UPDATE ON drivers TO app_user;
GRANT SELECT, INSERT, UPDATE ON jobs, job_allocations, documents, refresh_tokens TO app_user;
