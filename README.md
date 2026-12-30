# Logistics SaaS: installation on Ubuntu 20.04

FastAPI + PostgreSQL backend, React + TypeScript dashboard, JWT sign-in,
multi-tenancy and AI delivery-document processing. No Docker needed.

Ubuntu 20.04 ships Python 3.8, which is too old for this project (it needs 3.11+).
The steps below add Python 3.12 and Node 22 for your user only. **Do not replace or
remove the system `python3`**, because Ubuntu depends on it.

You need: a user with `sudo`, internet access and about 2 GB free disk.

## Step 1. System packages

    sudo apt update
    sudo apt install -y curl unzip python3-venv postgresql postgresql-contrib

This installs PostgreSQL 12 on a standard 20.04 system.

## Step 2. Unzip the project

    cd ~
    unzip ~/Downloads/logistics-saas.zip
    cd ~/logistics-saas

Adjust the path if you saved the zip elsewhere.

## Step 3. Start PostgreSQL

    sudo systemctl enable --now postgresql
    pg_lsclusters

`pg_lsclusters` should show a cluster that is `online`. Note its **Port** (normally
5432). If it is different, see Troubleshooting before continuing.

## Step 4. Create the database users and databases

Run this once, from the project folder:

    sudo -u postgres psql < db/setup.sql

It creates the roles `owner` (builds the tables) and `app_user` (used by the API),
and the databases `logistics` and `logistics_test`.

## Step 5. Install Python 3.12 and the backend packages

`uv` is a small tool that downloads Python without touching the system one.

    /usr/bin/python3 -m venv ~/.uv-tool
    ~/.uv-tool/bin/pip install uv

    cd ~/logistics-saas/backend
    ~/.uv-tool/bin/uv venv --python 3.12 .venv
    ~/.uv-tool/bin/uv pip install --python .venv/bin/python -r requirements.txt
    source .venv/bin/activate
    python --version        # should print Python 3.12.x

If you use Anaconda, run `conda deactivate` first.

## Step 6. Configure the backend

    cp .env.example .env
    sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(python -c 'import secrets; print(secrets.token_urlsafe(48))')/" .env

| Setting | Meaning |
|---|---|
| `JWT_SECRET` | Signs the sign-in tokens (the command above sets a random one) |
| `DATABASE_URL` | API connection, as `app_user` |
| `OWNER_DATABASE_URL` | Used only to create tables |
| `COOKIE_SECURE=false` | Needed for local `http`. Remove it on any HTTPS server |
| `EXTRACTOR` | `mock` (offline, not AI) or `claude` |
| `ANTHROPIC_API_KEY` | Needed only when `EXTRACTOR=claude` |

## Step 7. Create the tables and demo data

    python -m app.init_db

Expected: `Created. Log in as dispatcher@acme.test ...`

## Step 8. Run the tests

    pytest

Expected: `22 passed`. Tests erase and rebuild `logistics_test` only.

## Step 9. Start the API (terminal 1)

    cd ~/logistics-saas/backend
    source .venv/bin/activate
    uvicorn app.main:app --reload

Leave it running. Check http://localhost:8000/health shows `{"status":"ok"}`.
API documentation: http://localhost:8000/docs

## Step 10. Install Node 22 (terminal 2)

    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
    source ~/.nvm/nvm.sh
    nvm install 22
    node --version          # should print v22.x

## Step 11. Start the dashboard (terminal 2)

    cd ~/logistics-saas/frontend
    npm ci
    npm run dev

Open **http://localhost:5173** (use `localhost`, not `127.0.0.1`).

## Step 12. Sign in

| Company | Email | Password |
|---|---|---|
| `acme` | `dispatcher@acme.test` | `Password123!` |
| `bolt` | `dispatcher@bolt.test` | `Password123!` |

`admin@...` and `viewer@...` accounts also exist. Viewers are read-only.

## Step 13. Try the document feature

Set the sample note to today's date (terminal 3):

    cd ~/logistics-saas
    sed -i "s/^Delivery Date:.*/Delivery Date: $(date +%F)/" samples/delivery-note.txt

In the dashboard (company `acme`), upload `samples/delivery-note.txt`. Try
**Approve**, then tick the warning box and approve again. The same file cannot be
uploaded twice; reset the data to repeat the demo.

### Optional: use the real LLM

In `backend/.env` set `EXTRACTOR=claude` and `ANTHROPIC_API_KEY=your-key`, then
restart the API. This sends the uploaded document to Anthropic and is billed to
your key, so use test documents only.

## Everyday use

PostgreSQL starts with the computer. Terminal 1:

    cd ~/logistics-saas/backend && source .venv/bin/activate && uvicorn app.main:app --reload

Terminal 2:

    cd ~/logistics-saas/frontend && npm run dev

Stop either with `Ctrl+C`. Reset the demo data (erases your changes):

    cd ~/logistics-saas/backend && source .venv/bin/activate && python -m app.init_db --reset

## Troubleshooting

| Problem | Fix |
|---|---|
| `Connection refused` on 5432 | `sudo systemctl start postgresql`, then check `pg_lsclusters` |
| PostgreSQL uses another port | Change `5432` in both URLs in `backend/.env`, run step 4 with `psql -p PORT`, and run tests with `TEST_DATABASE_URL` and `TEST_OWNER_DATABASE_URL` set to that port |
| `role "owner" already exists` | You ran step 4 before. Carry on if step 7 works |
| `password authentication failed` | An older `owner` or `app_user` role has another password. See the line below the table |
| `function gen_random_uuid() does not exist` | `sudo -u postgres psql -d logistics -c "CREATE EXTENSION pgcrypto"` (same for `logistics_test`) |
| `jwt_secret Field required` | Run commands from `backend/`, where `.env` is |
| `cannot import name 'StrEnum'` | Wrong Python. Activate `.venv` (step 5) |
| `Schema already exists` | Use `python -m app.init_db --reset` |
| `address already in use` | Stop the other program: `ss -ltnp \| grep -E '8000\|5173'` |
| "Failed to fetch" on sign in | Check the API is running and the page is on `localhost:5173` exactly |

To reset the role passwords:

    sudo -u postgres psql -c "ALTER ROLE owner PASSWORD 'owner_password'" -c "ALTER ROLE app_user PASSWORD 'app_password'"

## Uninstall

    sudo -u postgres psql -c "DROP DATABASE logistics" -c "DROP DATABASE logistics_test"
    sudo -u postgres psql -c "DROP ROLE owner" -c "DROP ROLE app_user"
    rm -rf ~/logistics-saas

## Before any real deployment

The demo passwords are public. Ubuntu 20.04 and PostgreSQL 12 are past standard
support, so use current versions for anything beyond local practice.

---

# About the project

| Exercise | Where |
|---|---|
| 1. FastAPI REST API | `backend/app` |
| 2. PostgreSQL design | `backend/schema.sql`, `docs/1-database.md` |
| 3. React dashboard | `frontend/src` |
| 4. Multi-tenant architecture | `docs/2-multi-tenancy.md` |
| 5. AI document processing | `backend/app/ai`, `docs/3-ai-documents.md` |

Demo script and likely questions: `docs/4-interview-prep.md`.

## API

| Method and path | Purpose |
|---|---|
| `POST /auth/login` | Access token (JWT, 15 min) and refresh cookie |
| `POST /auth/refresh`, `/auth/logout` | Renew or end a sign-in |
| `GET /auth/me` | Current user |
| `POST /jobs` | Create a job |
| `GET /jobs?status=&q=&limit=&offset=` | List and search |
| `GET /jobs/{id}` | Retrieve one |
| `PATCH /jobs/{id}/status` | Move through the lifecycle |
| `POST /jobs/{id}/assign` | Assign driver and vehicle |
| `GET /dashboard/summary`, `/allocations`, `/drivers`, `/vehicles`, `/customers` | Dashboard data |
| `POST /documents`, `GET /documents` | Upload and list |
| `POST /documents/{id}/approve` or `/reject` | Human decision |

Job lifecycle: `PENDING → ASSIGNED → IN_TRANSIT → COMPLETED`. Unfinished jobs can
be `CANCELLED`; `ASSIGNED` can return to `PENDING`.

## Authentication

The access token is held in browser memory. The refresh token is an HttpOnly cookie,
stored as a hash and replaced on each use; replaying an old one ends that sign-in.
A sign-in lasts at most 7 days. After logout an issued access token still works
until it expires.

## Not included

Database migrations, SSO, password reset, rate limiting, user and fleet management
screens, background document processing, object storage, virus scanning,
pagination in the UI and frontend unit tests.
