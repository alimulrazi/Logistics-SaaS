import hashlib
import hmac
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_session
from .models import Role, User

bearer = HTTPBearer(auto_error=False)
ISSUER = "logistics-api"


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(candidate.hex(), digest)


def create_token(user: User) -> str:
    claims = {
        "sub": str(user.id),
        "tid": str(user.tenant_id),
        "iss": ISSUER,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=settings.token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


@dataclass
class Context:
    """Who is calling, plus a database session already locked to their tenant."""

    db: Session
    user: User

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.user.tenant_id


def get_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_session),
) -> Context:
    unauthorised = HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorised
    try:
        claims = jwt.decode(
            credentials.credentials, settings.jwt_secret, algorithms=["HS256"],
            issuer=ISSUER, options={"require": ["exp", "iat", "iss", "sub", "tid"]},
        )
    except jwt.PyJWTError:
        raise unauthorised from None
    # The tenant comes ONLY from the signed token, never from a header, URL or body.
    db.info["tenant_id"] = uuid.UUID(claims["tid"])
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise unauthorised
    return Context(db=db, user=user)


def require_writer(ctx: Context = Depends(get_context)) -> Context:
    if ctx.user.role not in (Role.ADMIN, Role.DISPATCHER):
        raise HTTPException(403, "Your role is read-only")
    return ctx
