"""Exercise authentication service behavior independently of HTTP."""

from unittest.mock import AsyncMock, Mock

import pytest

from app.core.security import hash_password
from app.models.user import User
from app.services.auth import authenticate


@pytest.mark.asyncio
async def test_authenticate_accepts_normalized_address_and_matching_password():
    """Return the selected operator when the password matches."""
    operator = User(email="officer@sectorwatch.local", name="Officer", role="watch_officer", password_hash=hash_password("correct-password"))
    session = AsyncMock()
    session.execute.return_value = Mock(scalar_one_or_none=Mock(return_value=operator))
    assert await authenticate(session, "  OFFICER@sectorwatch.local ", "correct-password") is operator


@pytest.mark.asyncio
async def test_authenticate_rejects_unknown_operator_and_bad_password():
    """Reject missing accounts and wrong passwords."""
    session = AsyncMock()
    session.execute.return_value = Mock(scalar_one_or_none=Mock(return_value=None))
    assert await authenticate(session, "missing@sectorwatch.local", "wrong") is None
    operator = User(email="officer@sectorwatch.local", name="Officer", role="watch_officer", password_hash=hash_password("correct-password"))
    session.execute.return_value = Mock(scalar_one_or_none=Mock(return_value=operator))
    assert await authenticate(session, operator.email, "wrong") is None
