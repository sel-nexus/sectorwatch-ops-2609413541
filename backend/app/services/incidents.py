"""Implement transactional incident commands and bounded queue queries."""

import uuid

from fastapi import HTTPException
from sqlalchemy import String, cast, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent
from app.models.incident import Incident, IncidentNote
from app.models.user import User
from app.schemas.incident import IncidentCreate, IncidentOut, NoteOut

NEXT_STATE = {"Detected": "Acknowledged", "Acknowledged": "Investigating", "Investigating": "Mitigated", "Mitigated": "Closed"}


def require_role(user: User, *roles: str) -> None:
    """Reject operators lacking the authority for a command."""
    if user.role not in roles:
        raise HTTPException(403, "Insufficient role")


def validate_transition(current: str, target: str, resolution: str | None) -> None:
    """Enforce the forward sequence and a meaningful closure summary."""
    if NEXT_STATE.get(current) != target:
        raise HTTPException(409, "Only the next forward state is allowed")
    if target == "Closed" and not (resolution and resolution.strip()):
        raise HTTPException(422, "Resolution is required to close an incident")


def audit(db: AsyncSession, incident: Incident, user: User, action: str, before: str | None, after: str | None) -> None:
    """Stage an independent audit event in the caller's transaction."""
    db.add(AuditEvent(subject_type="incident", subject_id=incident.code, action=action, operator_id=str(user.id), operator_name=user.name, previous_value=before, new_value=after))


async def get_incident(db: AsyncSession, incident_id: int, *, include_deleted: bool = False, lock: bool = False) -> Incident:
    """Find an incident or return a not-found response."""
    statement = select(Incident).where(Incident.id == incident_id)
    if not include_deleted:
        statement = statement.where(Incident.deleted.is_(False))
    if lock:
        statement = statement.with_for_update()
    incident = (await db.execute(statement)).scalar_one_or_none()
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return incident


async def serialize(db: AsyncSession, incident: Incident, *, notes: bool = False) -> IncidentOut:
    """Load owner and, for detail, chronological attributed notes."""
    await db.refresh(incident)
    owner = await db.get(User, incident.owner_id) if incident.owner_id else None
    result = IncidentOut.model_validate(incident)
    result.owner_name = owner.name if owner else None
    if notes:
        rows = (await db.execute(select(IncidentNote).where(IncidentNote.incident_id == incident.id).order_by(IncidentNote.created_at, IncidentNote.id))).scalars().all()
        result.notes = [NoteOut.model_validate(row) for row in rows]
    return result


async def list_incidents(db: AsyncSession, search: str | None, severity: str | None, subsystem: str | None, state: str | None, owner_id: uuid.UUID | None, limit: int, offset: int) -> tuple[list[IncidentOut], int]:
    """Apply all filters together and return a stable page with its count."""
    conditions = [Incident.deleted.is_(False)]
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        conditions.append(or_(Incident.station_code.ilike(pattern), Incident.summary.ilike(pattern), ("INC-" + func.lpad(cast(Incident.id, String), func.greatest(4, func.length(cast(Incident.id, String))), "0")).ilike(pattern)))
    for column, value in ((Incident.severity, severity), (Incident.subsystem, subsystem), (Incident.state, state), (Incident.owner_id, owner_id)):
        if value is not None:
            conditions.append(column == value)
    total = (await db.execute(select(func.count()).select_from(Incident).where(*conditions))).scalar_one()
    rows = (await db.execute(select(Incident).where(*conditions).order_by(Incident.created_at.desc(), Incident.id.desc()).limit(limit).offset(offset))).scalars().all()
    return [await serialize(db, row) for row in rows], total


async def create_incident(db: AsyncSession, body: IncidentCreate, user: User) -> Incident:
    """Persist a new incident and its creation audit in one transaction."""
    incident = Incident(**body.model_dump(), state="Detected", escalation="Normal")
    db.add(incident)
    await db.flush()
    audit(db, incident, user, "created", None, incident.summary)
    await db.commit()
    await db.refresh(incident)
    return incident


async def transition(db: AsyncSession, incident: Incident, user: User, state: str, resolution: str | None) -> None:
    """Advance one state, retaining closure resolution and audit history."""
    validate_transition(incident.state, state, resolution)
    before = incident.state
    incident.state = state
    if state == "Closed":
        incident.resolution = resolution.strip() if resolution else None
    audit(db, incident, user, "state", before, state)
    await db.commit()


async def assign(db: AsyncSession, incident: Incident, user: User, owner_id: uuid.UUID | None) -> None:
    """Assign an existing operator or explicitly clear the owner."""
    require_role(user, "ground_systems_engineer", "flight_director")
    if owner_id is not None and await db.get(User, owner_id) is None:
        raise HTTPException(404, "Operator not found")
    before = str(incident.owner_id) if incident.owner_id else None
    incident.owner_id = owner_id
    audit(db, incident, user, "assignment", before, str(owner_id) if owner_id else None)
    await db.commit()


async def add_note(db: AsyncSession, incident: Incident, user: User, text: str) -> None:
    """Append a timestamped note attributed to the signed-in operator."""
    db.add(IncidentNote(incident_id=incident.id, operator_id=user.id, operator_name=user.name, text=text))
    await db.commit()


async def escalate(db: AsyncSession, incident: Incident, user: User, value: str) -> None:
    """Record a director's escalation override and previous value."""
    require_role(user, "flight_director")
    before = incident.escalation
    incident.escalation = value
    audit(db, incident, user, "escalation", before, value)
    await db.commit()


async def soft_delete(db: AsyncSession, incident: Incident, user: User) -> None:
    """Hide a director-confirmed invalid incident without destroying history."""
    require_role(user, "flight_director")
    incident.deleted = True
    audit(db, incident, user, "deleted", "active", "invalid")
    await db.commit()


async def purge(db: AsyncSession, incident: Incident, user: User) -> None:
    """Remove notes only on closed or deleted invalid incidents, retaining audit."""
    require_role(user, "flight_director")
    if not incident.deleted and incident.state != "Closed":
        raise HTTPException(409, "Only closed or invalid incidents can have logs purged")
    result = await db.execute(delete(IncidentNote).where(IncidentNote.incident_id == incident.id))
    audit(db, incident, user, "purged_notes", str(result.rowcount), "0")
    await db.commit()
