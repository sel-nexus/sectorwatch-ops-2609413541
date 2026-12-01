"""Exercise authentication service behavior independently of HTTP."""

import uuid

import pytest
from app.core.security import hash_password
from app.models.user import User
from app.services.auth import authenticate


@pytest.mark.asyncio
async def test_authenticate_accepts_normalized_address_and_matching_password(service_sessions):
    """Return the selected operator when the password matches."""
    sessions = service_sessions
    email = f"officer-{uuid.uuid4().hex}@sectorwatch.local"
    async with sessions() as session:
        operator = User(email=email, name="Officer", role="watch_officer", password_hash=hash_password("correct-password"))
        session.add(operator)
        await session.commit()
        identifier = operator.id
    async with sessions() as session:
        found = await authenticate(session, f"  {email.upper()} ", "correct-password")
        assert found is not None and found.id == identifier
        assert (await session.get(User, identifier)).email == email


@pytest.mark.asyncio
async def test_authenticate_rejects_unknown_operator_and_bad_password(service_sessions):
    """Reject missing accounts and wrong passwords."""
    sessions = service_sessions
    email = f"officer-{uuid.uuid4().hex}@sectorwatch.local"
    async with sessions() as session:
        operator = User(email=email, name="Officer", role="watch_officer", password_hash=hash_password("correct-password"))
        session.add(operator)
        await session.commit()
        identifier = operator.id
    async with sessions() as session:
        assert await authenticate(session, f"{uuid.uuid4()}@sectorwatch.local", "wrong") is None
        assert await authenticate(session, email, "wrong") is None
        assert (await session.get(User, identifier)).email == email
