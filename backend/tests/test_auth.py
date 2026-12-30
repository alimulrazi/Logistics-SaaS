from datetime import UTC, datetime, timedelta

import jwt

from app.config import settings
from app.init_db import PASSWORD


def sign_in(client):
    return client.post("/auth/login", json={"tenant": "acme", "email": "admin@acme.test", "password": PASSWORD})


def test_login_sets_httponly_cookie_and_me_works(client, data):
    r = sign_in(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/auth" in cookie
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me == {"email": "admin@acme.test", "role": "ADMIN", "tenant_name": "Acme Haulage"}


def test_refresh_rotates_and_reuse_revokes_the_sign_in(client, data):
    sign_in(client)
    old = client.cookies["refresh_token"]
    assert client.post("/auth/refresh").status_code == 200
    new = client.cookies["refresh_token"]
    assert new != old
    client.cookies.clear()
    assert client.post("/auth/refresh", headers={"Cookie": f"refresh_token={old}"}).status_code == 401
    assert client.post("/auth/refresh", headers={"Cookie": f"refresh_token={new}"}).status_code == 401


def test_logout_revokes(client, data):
    sign_in(client)
    value = client.cookies["refresh_token"]
    assert client.post("/auth/logout").status_code == 204
    assert client.post("/auth/refresh", headers={"Cookie": f"refresh_token={value}"}).status_code == 401


def test_bad_cookie_and_foreign_origin(client, data):
    assert client.post("/auth/refresh").status_code == 401
    assert client.post("/auth/refresh", headers={"Cookie": "refresh_token=junk"}).status_code == 401
    sign_in(client)
    assert client.post("/auth/refresh", headers={"Origin": "https://evil.example"}).status_code == 403


def test_expired_and_forged_access_tokens(client, data):
    claims = jwt.decode(sign_in(client).json()["access_token"], options={"verify_signature": False})
    expired = jwt.encode(claims | {"exp": datetime.now(UTC) - timedelta(minutes=1)}, settings.jwt_secret, "HS256")
    forged = jwt.encode(claims, "x" * 40, "HS256")
    unsigned = jwt.encode(claims, None, "none")
    for token in (expired, forged, unsigned):
        assert client.get("/jobs", headers={"Authorization": f"Bearer {token}"}).status_code == 401
