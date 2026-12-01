"""Expose authenticated incident commands and roster lookup."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.auth import Identity
from app.schemas.incident import Assignment, Confirmation, EscalationChange, IncidentCreate, IncidentList, IncidentOut, NoteCreate, Severity, State, Subsystem, Transition
from app.services import incidents as service

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])
DB = Annotated[AsyncSession, Depends(get_db)]
Operator = Annotated[User, Depends(get_current_user)]


@router.get("/roster", response_model=list[Identity])
async def roster(db: DB, user: Operator) -> list[Identity]:
    """Return assignable operator identities to authenticated users."""
    users = (await db.execute(select(User).order_by(User.name))).scalars().all()
    return [Identity.model_validate(item) for item in users]


@router.get("", response_model=IncidentList)
async def listing(db: DB, user: Operator, search: Annotated[str | None, Query(max_length=200)] = None, severity: Severity | None = None, subsystem: Subsystem | None = None, state: State | None = None, owner_id: uuid.UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50, offset: Annotated[int, Query(ge=0)] = 0) -> IncidentList:
    """Return a filtered incident page."""
    items, total = await service.list_incidents(db, search, severity, subsystem, state, owner_id, limit, offset)
    return IncidentList(items=items, total=total)


@router.post("", response_model=IncidentOut, status_code=201)
async def create(body: IncidentCreate, db: DB, user: Operator) -> IncidentOut:
    """Create a manually recorded telemetry incident."""
    return await service.serialize(db, await service.create_incident(db, body, user))


@router.get("/{incident_id}", response_model=IncidentOut)
async def detail(incident_id: int, db: DB, user: Operator) -> IncidentOut:
    """Return snapshot and chronological operator notes."""
    return await service.serialize(db, await service.get_incident(db, incident_id, include_deleted=user.role == "flight_director"), notes=True)


@router.post("/{incident_id}/transition", response_model=IncidentOut)
async def transition(incident_id: int, body: Transition, db: DB, user: Operator) -> IncidentOut:
    """Advance a single lifecycle step."""
    incident = await service.get_incident(db, incident_id, lock=True)
    await service.transition(db, incident, user, body.state, body.resolution)
    return await service.serialize(db, incident, notes=True)


@router.post("/{incident_id}/assignment", response_model=IncidentOut)
async def assignment(incident_id: int, body: Assignment, db: DB, user: Operator) -> IncidentOut:
    """Change an incident's assigned operator."""
    service.require_role(user, "ground_systems_engineer", "flight_director")
    incident = await service.get_incident(db, incident_id, lock=True)
    await service.assign(db, incident, user, body.owner_id)
    return await service.serialize(db, incident, notes=True)


@router.post("/{incident_id}/notes", response_model=IncidentOut, status_code=201)
async def note(incident_id: int, body: NoteCreate, db: DB, user: Operator) -> IncidentOut:
    """Append an operator observation."""
    incident = await service.get_incident(db, incident_id, lock=True)
    await service.add_note(db, incident, user, body.text)
    return await service.serialize(db, incident, notes=True)


@router.post("/{incident_id}/escalation", response_model=IncidentOut)
async def escalation(incident_id: int, body: EscalationChange, db: DB, user: Operator) -> IncidentOut:
    """Override escalation as flight director."""
    service.require_role(user, "flight_director")
    incident = await service.get_incident(db, incident_id, lock=True)
    await service.escalate(db, incident, user, body.escalation)
    return await service.serialize(db, incident, notes=True)


@router.post("/{incident_id}/delete", response_model=IncidentOut)
async def delete_incident(incident_id: int, body: Confirmation, db: DB, user: Operator) -> IncidentOut:
    """Soft-delete a confirmed invalid or duplicate incident."""
    service.require_role(user, "flight_director")
    incident = await service.get_incident(db, incident_id, lock=True)
    await service.soft_delete(db, incident, user)
    return await service.serialize(db, incident, notes=True)


@router.post("/{incident_id}/purge", response_model=IncidentOut)
async def purge(incident_id: int, body: Confirmation, db: DB, user: Operator) -> IncidentOut:
    """Purge notes only after director confirmation and eligibility checks."""
    service.require_role(user, "flight_director")
    incident = await service.get_incident(db, incident_id, include_deleted=True, lock=True)
    await service.purge(db, incident, user)
    return await service.serialize(db, incident, notes=True)
