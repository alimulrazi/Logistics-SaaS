# Demo script (about 5 minutes)

1. Sign in as `dispatcher@acme.test`. Show the four figures and driver availability.
2. Assign AC-1001 a driver and vehicle; show the allocation table update.
3. Upload `samples/delivery-note.txt`. Point out the signature warning, try Approve,
   then accept the warning and complete the job.
4. Sign in to company `bolt`: none of Acme's data is visible.
5. Open `tests/test_tenant_isolation.py` and run `pytest`.

Tip: run `python -m app.init_db --reset` before presenting, and set the
date in the sample note to today (an older date adds a second warning).

# Likely questions

**Why shared tables?** Cheapest to run and migrate; isolation is enforced in four layers.
An enterprise tenant could move to its own database.

**What if a developer forgets the tenant filter?** RLS still hides other rows, and a test
proves it.

**Why composite foreign keys when RLS exists?** Foreign key checks bypass RLS.

**Two dispatchers assign the same driver at once?** Row locks serialise them; a partial
unique index is the backstop; one gets 409.

**Why `def` endpoints, not `async def`?** Database and LLM calls here are synchronous, so
FastAPI runs them in a thread pool instead of blocking the event loop.

**Why is extraction synchronous?** Exercise scope. In production: return 202, queue it, poll.

**Where are the tokens stored?** Access token in memory; refresh token in an HttpOnly,
SameSite=Strict cookie, with an Origin check against CSRF.

**Why rotate refresh tokens?** A stolen, already used token is detected on replay and the
whole sign-in is revoked.

**Can you revoke a JWT?** Not this one before it expires, so it is short-lived. Disabling a
user takes effect at once because each request reads the user row.

**How would you scale?** Stateless API copies, connection pooler (transaction mode is safe
with transaction-local settings), keyset pagination, read replicas, workers for documents.

**What would you do next?** Alembic, CI, structured logging, audit table, rate limiting,
idempotency keys, frontend tests.
