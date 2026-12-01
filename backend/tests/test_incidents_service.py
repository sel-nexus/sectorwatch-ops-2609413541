"""Exercise lifecycle business rules separately from the HTTP interface."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.services.incidents import assign, require_role, transition, validate_transition


def test_forward_lifecycle_and_resolution_validation():
    """Accept each legal step and reject skips, reversals and blank closure."""
    for current, target in [('Detected', 'Acknowledged'), ('Acknowledged', 'Investigating'), ('Investigating', 'Mitigated'), ('Mitigated', 'Closed')]:
        validate_transition(current, target, 'resolved')
    for current, target, resolution in [('Detected', 'Closed', 'resolved'), ('Closed', 'Detected', None), ('Mitigated', 'Closed', '  ')]:
        with pytest.raises(HTTPException):
            validate_transition(current, target, resolution)


@pytest.mark.asyncio
async def test_transition_writes_state_and_audit_or_rejects_skip():
    """Persist the next state and leave invalid transitions unchanged."""
    db = MagicMock()
    db.commit = AsyncMock()
    incident = MagicMock(state='Detected', code='INC-1')
    user = MagicMock(name='Operator')
    await transition(db, incident, user, 'Acknowledged', None)
    assert incident.state == 'Acknowledged'
    assert db.add.call_args.args[0].previous_value == 'Detected'
    with pytest.raises(HTTPException):
        await transition(db, incident, user, 'Closed', None)
    assert incident.state == 'Acknowledged'


@pytest.mark.asyncio
async def test_assignment_role_and_missing_operator():
    """Reject unauthorized assignments and unknown roster identities."""
    user = MagicMock(role='watch_officer')
    with pytest.raises(HTTPException) as forbidden:
        require_role(user, 'flight_director')
    assert forbidden.value.status_code == 403
    user.role = 'ground_systems_engineer'
    db = MagicMock()
    db.get = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as missing:
        await assign(db, MagicMock(), user, __import__('uuid').uuid4())
    assert missing.value.status_code == 404
