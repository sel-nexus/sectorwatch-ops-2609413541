"""Authenticate operators against the persisted roster."""

from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.models.user import User


async def authenticate(db: AsyncSession, email: str, password: str) -> User | None:
    """Return the matching operator only when the password verifies."""
    result = await db.execute(select(User).where(User.email == email.strip().lower()))
    user = result.scalar_one_or_none()
    if user is None:
        return None
    if not await run_in_threadpool(verify_password, password, user.password_hash):
        return None
    return user
