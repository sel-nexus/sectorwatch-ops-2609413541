"""Provision the development watch roster without overwriting accounts."""

import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.user import User

ROSTER = (
    ("Cmdr. Nadia Okafor", "nadia.okafor@sectorwatch.local", "flight_director"),
    ("Tomas Novak", "tomas.novak@sectorwatch.local", "ground_systems_engineer"),
    ("Rohan Mehta", "rohan.mehta@sectorwatch.local", "watch_officer"),
)


async def seed_database(db: AsyncSession) -> None:
    """Insert missing demo identities atomically, preserving existing credentials."""
    password_hash = await run_in_threadpool(hash_password, get_settings().DEMO_PASSWORD)
    for name, email, role in ROSTER:
        statement = insert(User).values(id=uuid.uuid4(), name=name, email=email, role=role, password_hash=password_hash)
        await db.execute(statement.on_conflict_do_nothing(index_elements=[User.email]))
    await db.commit()
