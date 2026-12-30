# Exercise 2: database design

```mermaid
erDiagram
  TENANTS ||--o{ USERS : employs
  USERS ||--o{ REFRESH_TOKENS : signs_in
  TENANTS ||--o{ CUSTOMERS : serves
  TENANTS ||--o{ DRIVERS : has
  TENANTS ||--o{ VEHICLES : owns
  CUSTOMERS ||--o{ JOBS : orders
  USERS ||--o{ JOBS : creates
  JOBS ||--o{ JOB_ALLOCATIONS : "allocation history"
  DRIVERS ||--o{ JOB_ALLOCATIONS : receives
  VEHICLES ||--o{ JOB_ALLOCATIONS : used_in
  JOBS |o--o{ DOCUMENTS : "proof of delivery"
```

**Words to get right.** A *tenant* is a logistics company paying for the software.
A *customer* is that company's client. A *user* signs in; a *driver* is a resource
(a real system might link a driver to a user for a mobile app).

## Relationships

- Tenant to everything: one-to-many. Every tenant-owned row carries `tenant_id`.
- Customer to jobs: one-to-many.
- Jobs to drivers and vehicles: many-to-many over time, through `job_allocations`.
  It is a table, not `jobs.driver_id`, so reassignment keeps history (who, when, by whom).

## Foreign keys

They are composite: `FOREIGN KEY (tenant_id, driver_id) REFERENCES drivers (tenant_id, id)`.
A plain `driver_id` key would accept another company's driver. This one cannot.
It needs `UNIQUE (tenant_id, id)` on the parent. No cascading deletes between business
rows, so history cannot vanish by accident (only removing a whole tenant cascades).

## Indexes

| Index | Why |
|---|---|
| `jobs (tenant_id, status, created_at DESC)` | Search by status, newest first |
| `jobs (tenant_id, created_at DESC)` | Unfiltered list |
| `jobs (tenant_id, customer_id)` | Customer's jobs; PostgreSQL does not index foreign keys itself |
| `UNIQUE (tenant_id, reference)` | References are unique per company, not globally |
| `UNIQUE job_allocations (driver_id) WHERE status='ACTIVE'` (same for job, vehicle) | No double booking, even under a race |
| `UNIQUE documents (tenant_id, note number) WHERE status='APPROVED'` | A delivery note is approved once |

`tenant_id` leads the list indexes because every query filters by it.
The `?q=` text search uses `ILIKE '%…%'`, which these indexes do not help; at scale
add a `pg_trgm` GIN index. Check with `EXPLAIN ANALYZE` on realistic volumes.

## Concurrency

Assignment locks the job and driver rows (`SELECT … FOR UPDATE`). The partial unique
indexes are the backstop; a violation becomes HTTP 409.

`drivers.status` duplicates something derivable from active allocations. It is kept
for `OFF_DUTY` and cheap dashboard reads, and is updated in the same transaction.
