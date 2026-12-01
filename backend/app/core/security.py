"""Hash credentials and validate signed, expiring bearer tokens."""

import datetime
import uuid
from typing import Annotated

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Create a salted bcrypt password hash."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Reject invalid or oversized passwords without exposing hash errors."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, UnicodeError):
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    """Sign a token bound to an operator and a fixed expiry."""
    settings = get_settings()
    expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=settings.TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, settings.JWT_SECRET, algorithm="HS256")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Resolve an unexpired bearer token to an existing operator or fail closed."""
    error = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise error
    try:
        payload = jwt.decode(credentials.credentials, get_settings().JWT_SECRET, algorithms=["HS256"], options={"require_exp": True, "require_sub": True})
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, ValueError, KeyError, TypeError):
        raise error from None
    user = await db.get(User, user_id)
    if user is None:
        raise error
    return user
