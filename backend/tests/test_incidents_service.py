"""Exercise lifecycle business rules separately from the HTTP interface."""

import uuid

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
async def test_transition_writes_state_and_audit_or_rejects_skip(service_sessions):
    """Persist the next state and leave invalid transitions unchanged."""
    from sqlalchemy import select
    from app.core.security import hash_password
    from app.models.audit import AuditEvent
    from app.models.incident import Incident
    from app.models.user import User
    from app.schemas.incident import IncidentCreate
    from app.services.incidents import create_incident

    sessions = service_sessions
    async with sessions() as db:
        user = User(email=f'{uuid.uuid4()}@example.com', name='Operator', role='watch_officer', password_hash=hash_password('password'))
        db.add(user)
        await db.commit()
        body = IncidentCreate(station_code='GS-SERVICE', subsystem='RF Downlink', severity='Advisory', summary=str(uuid.uuid4()), measured_value=1, threshold=2, unit='%', pass_start='2025-01-01T09:00:00Z', pass_end='2025-01-01T10:00:00Z')
        incident = await create_incident(db, body, user)
        identifier, code = incident.id, incident.code
        await transition(db, incident, user, 'Acknowledged', None)
        with pytest.raises(HTTPException) as invalid:
            await transition(db, incident, user, 'Closed', None)
        assert invalid.value.status_code == 409
    async with sessions() as db:
        assert (await db.get(Incident, identifier)).state == 'Acknowledged'
        events = (await db.execute(select(AuditEvent).where(AuditEvent.subject_id == code, AuditEvent.action == 'state'))).scalars().all()
        assert [(e.previous_value, e.new_value) for e in events] == [('Detected', 'Acknowledged')]


@pytest.mark.asyncio
async def test_assignment_role_and_missing_operator(service_sessions):
    """Reject unauthorized assignments and unknown roster identities."""
    from app.core.security import hash_password
    from app.models.incident import Incident
    from app.models.user import User
    from app.schemas.incident import IncidentCreate
    from app.services.incidents import create_incident

    sessions = service_sessions
    async with sessions() as db:
        watch = User(email=f'{uuid.uuid4()}@example.com', name='Watch', role='watch_officer', password_hash=hash_password('password'))
        engineer = User(email=f'{uuid.uuid4()}@example.com', name='Engineer', role='ground_systems_engineer', password_hash=hash_password('password'))
        db.add_all([watch, engineer])
        await db.commit()
        body = IncidentCreate(station_code='GS-SERVICE', subsystem='RF Downlink', severity='Advisory', summary=str(uuid.uuid4()), measured_value=1, threshold=2, unit='%', pass_start='2025-01-01T09:00:00Z', pass_end='2025-01-01T10:00:00Z')
        incident = await create_incident(db, body, watch)
        identifier = incident.id
        with pytest.raises(HTTPException) as forbidden:
            require_role(watch, 'flight_director')
        assert forbidden.value.status_code == 403
        with pytest.raises(HTTPException) as missing:
            await assign(db, incident, engineer, uuid.uuid4())
        assert missing.value.status_code == 404
    async with sessions() as db:
        assert (await db.get(Incident, identifier)).owner_id is None


@pytest.mark.asyncio
async def test_real_service_transitions_assignment_escalation_and_audit(service_sessions):
    """Re-read committed service changes and events in a new PostgreSQL session."""
    from sqlalchemy import select
    from app.models.audit import AuditEvent
    from app.models.incident import Incident
    from app.models.user import User
    from app.schemas.incident import IncidentCreate
    from app.services import incidents as service

    sessions = service_sessions
    async with sessions() as db:
        watch = User(email=f'{uuid.uuid4()}@example.com', name='Watch', role='watch_officer', password_hash='unused')
        engineer = User(email=f'{uuid.uuid4()}@example.com', name='Engineer', role='ground_systems_engineer', password_hash='unused')
        director = User(email=f'{uuid.uuid4()}@example.com', name='Director', role='flight_director', password_hash='unused')
        db.add_all([watch, engineer, director])
        await db.commit()
        body = IncidentCreate(station_code='GS-SERVICE', subsystem='RF Downlink', severity='Advisory', summary=str(uuid.uuid4()), measured_value=1, threshold=2, unit='%', pass_start='2025-01-01T09:00:00Z', pass_end='2025-01-01T10:00:00Z')
        incident = await service.create_incident(db, body, watch)
        identifier, code, owner = incident.id, incident.code, engineer.id
        await service.transition(db, incident, watch, 'Acknowledged', None)
        await service.assign(db, incident, engineer, owner)
        await service.escalate(db, incident, director, 'High')
        with pytest.raises(HTTPException) as invalid:
            await service.transition(db, incident, watch, 'Closed', None)
        assert invalid.value.status_code == 409
        with pytest.raises(HTTPException) as missing:
            await service.assign(db, incident, engineer, uuid.uuid4())
        assert missing.value.status_code == 404
    async with sessions() as db:
        persisted = (await db.execute(select(Incident).where(Incident.id == identifier))).scalar_one()
        assert (persisted.state, persisted.owner_id, persisted.escalation) == ('Acknowledged', owner, 'High')
        events = (await db.execute(select(AuditEvent).where(AuditEvent.subject_id == code))).scalars().all()
        changes = {(e.action, e.previous_value, e.new_value) for e in events}
        assert ('state', 'Detected', 'Acknowledged') in changes
        assert ('assignment', None, str(owner)) in changes
        assert ('escalation', 'Normal', 'High') in changes
        assert sum(e.action == 'state' for e in events) == 1
        assert sum(e.action == 'assignment' for e in events) == 1
