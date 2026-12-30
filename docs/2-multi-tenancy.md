# Exercise 4: multi-tenant SaaS architecture

## Choice of model

| Model | Isolation | Cost and operations | Use when |
|---|---|---|---|
| Shared tables with `tenant_id` | Logical | Cheapest, one migration | Many small or medium tenants (**chosen**) |
| Schema per tenant | Stronger | Migrations multiply | Tens of tenants |
| Database per tenant | Strongest | Highest | Regulated or large customers, data residency |

A hybrid is common: shared by default, a dedicated database for an enterprise tenant,
with a tenant directory deciding which connection to use (not built here).

## Layers of protection (built)

1. **Identity.** The tenant comes only from the signed token. Request bodies that
   include `tenant_id` are rejected.
2. **Application.** Every query filters by tenant (`repository.py`). Another tenant's
   ID returns 404, the same as a missing one.
3. **Database RLS.** Each transaction sets `app.tenant_id`; policies hide all other rows.
   If it is unset, nothing is visible.
4. **Constraints.** Composite foreign keys block cross-tenant links.
5. **Tests.** `tests/test_tenant_isolation.py`, including a deliberately unfiltered query.

### RLS traps

- Superusers and `BYPASSRLS` roles ignore RLS, and so do table owners unless you use
  `FORCE ROW LEVEL SECURITY`. The API therefore connects as `app_user`.
- With a connection pool, the setting must be transaction-local (`set_config(…, true)`),
  or the next request could inherit it.
- Foreign key and unique checks bypass RLS, hence the composite keys.
- RLS protects against a forgotten `WHERE`, not against SQL injection that can call
  `set_config`. Keep queries parameterised.
- `tenants` has no RLS because login looks up the slug; `app_user` can only read it.

## Beyond the database (proposed for production)

- **Files:** tenant-prefixed object keys, private bucket, short-lived signed URLs.
- **Cache and queues:** tenant ID in every cache key and message; workers set the tenant
  before touching the database.
- **LLM:** one tenant's document per request, no shared conversation or retrieval index.
- **Logs:** tag with tenant ID, never log document contents or tokens.
- **Noisy neighbours:** per-tenant rate limits, quotas and statement timeouts.
- **Support access:** time-limited, approved and audited. No standing bypass account.
- **Lifecycle:** per-tenant export, deletion and retention (UK GDPR).

## Deployment sketch

```mermaid
flowchart LR
  B[Browser] --> C[CDN / React app]
  B --> G[Load balancer + rate limits]
  G --> A[FastAPI, stateless, N copies]
  A --> P[(PostgreSQL + RLS)]
  A --> S[(Object storage)]
  A --> Q[Queue] --> W[Document workers] --> L[LLM API]
  W --> P
  W --> S
```
