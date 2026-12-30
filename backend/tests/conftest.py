import os

# Tests DROP and rebuild this database, so it is separate from the dev one.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg://app_user:app_password@localhost:5432/logistics_test")
os.environ["OWNER_DATABASE_URL"] = os.getenv(
    "TEST_OWNER_DATABASE_URL", "postgresql+psycopg://owner:owner_password@localhost:5432/logistics_test")
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["EXTRACTOR"] = "mock"
os.environ["COOKIE_SECURE"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.config import settings
from app.init_db import PASSWORD, create_schema, seed
from app.main import app


@pytest.fixture
def data():
    owner = create_engine(settings.owner_database_url)
    create_schema(owner, reset=True)
    seeded = seed(owner)
    owner.dispose()
    return seeded


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def login(client, data):
    def _login(tenant="acme", role="dispatcher"):
        r = client.post("/auth/login", json={"tenant": tenant, "email": f"{role}@{tenant}.test", "password": PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _login
