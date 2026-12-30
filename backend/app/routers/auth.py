"""Sign-in with a short-lived JWT access token and a rotating refresh token.

The access token goes in the Authorization header and lives in browser memory.
The refresh token is a random string in an HttpOnly cookie, so scripts cannot read
it. Each use replaces it; using an old one again revokes the whole sign-in.
"""
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_session
from ..models import RefreshToken, Tenant, User
from ..schemas import LoginIn, MeOut, TokenOut
from ..security import Context, create_token, get_context, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
DUMMY_HASH = hash_password("not-a-real-password")
COOKIE = "refresh_token"


def check_origin(request: Request) -> None:
    """CSRF defence for the cookie endpoints, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins.split(","):
        raise HTTPException(403, "Origin not allowed")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _issue(db: Session, response: Response, user: User, tenant: Tenant,
           family_id: uuid.UUID, expires_at: datetime) -> TokenOut:
    # The tenant prefix only says where to look (RLS needs it); the whole value must match.
    value = f"{tenant.id}.{secrets.token_urlsafe(32)}"
    db.add(RefreshToken(tenant_id=tenant.id, user_id=user.id, family_id=family_id,
                        token_hash=_hash(value), expires_at=expires_at))
    db.commit()
    response.set_cookie(
        COOKIE, value, max_age=int((expires_at - datetime.now(UTC)).total_seconds()),
        httponly=True, secure=settings.cookie_secure, samesite="strict", path="/auth",
    )
    return TokenOut(access_token=create_token(user), tenant_name=tenant.name, role=user.role)


def _find(db: Session, value: str | None) -> RefreshToken | None:
    """Look up the cookie's token and lock its row."""
    try:
        tenant_id = uuid.UUID((value or "").split(".")[0])
    except ValueError:
        return None
    db.info["tenant_id"] = tenant_id
    return db.scalar(select(RefreshToken).where(
        RefreshToken.tenant_id == tenant_id, RefreshToken.token_hash == _hash(value)).with_for_update())


def _revoke_family(db: Session, token: RefreshToken) -> None:
    db.execute(update(RefreshToken)
               .where(RefreshToken.tenant_id == token.tenant_id, RefreshToken.family_id == token.family_id,
                      RefreshToken.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC)))
    db.commit()


@router.post("/login", response_model=TokenOut, dependencies=[Depends(check_origin)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_session)):
    tenant = db.scalar(select(Tenant).where(Tenant.slug == body.tenant.lower()))
    user = None
    if tenant:
        db.commit()  # start a new transaction that carries the tenant setting
        db.info["tenant_id"] = tenant.id
        user = db.scalar(select(User).where(User.tenant_id == tenant.id, User.email == body.email.lower()))
    # Always run the hash, so timing does not reveal whether the account exists.
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not (valid and user and user.is_active):
        raise HTTPException(401, "Invalid company, email or password")
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_days)
    return _issue(db, response, user, tenant, uuid.uuid4(), expires_at)


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(check_origin)])
def refresh(request: Request, response: Response, db: Session = Depends(get_session)):
    expired = HTTPException(401, "Please sign in again")
    token = _find(db, request.cookies.get(COOKIE))
    if token is None:
        raise expired
    if token.revoked_at is not None:  # an old token was replayed: assume it was stolen
        _revoke_family(db, token)
        raise expired
    user = db.get(User, token.user_id)
    if token.expires_at <= datetime.now(UTC) or user is None or not user.is_active:
        raise expired
    token.revoked_at = datetime.now(UTC)
    # The new token keeps the old expiry, so a sign-in cannot be extended for ever.
    return _issue(db, response, user, db.get(Tenant, token.tenant_id), token.family_id, token.expires_at)


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(request: Request, response: Response, db: Session = Depends(get_session)):
    token = _find(db, request.cookies.get(COOKIE))
    if token:
        _revoke_family(db, token)
    response.delete_cookie(COOKIE, path="/auth", httponly=True, secure=settings.cookie_secure, samesite="strict")


@router.get("/me", response_model=MeOut)
def me(ctx: Context = Depends(get_context)):
    return MeOut(email=ctx.user.email, role=ctx.user.role, tenant_name=ctx.db.get(Tenant, ctx.tenant_id).name)
