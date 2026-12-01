"""Apply station changes and audit events in the same transaction."""

import uuid

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent
from app.models.station import Station
from app.models.user import User
from app.schemas.station import StationCreate, StationUpdate
from app.services.incidents import require_role

MAINTAINERS = ("ground_systems_engineer", "flight_director")


def audit(db: AsyncSession, station: Station, user: User, action: str, before: str | None, after: str | None) -> None:
    """Stage an attributed event alongside its station change."""
    db.add(AuditEvent(subject_type="station", subject_id=station.code, action=action, operator_id=str(user.id), operator_name=user.name, previous_value=before, new_value=after))


async def listing(db: AsyncSession, limit: int, offset: int) -> tuple[list[Station], int]:
    """Return stations in stable code order and their total count."""
    total = (await db.execute(select(func.count()).select_from(Station))).scalar_one()
    rows = (await db.execute(select(Station).order_by(Station.code, Station.id).limit(limit).offset(offset))).scalars().all()
    return list(rows), total


async def get_station(db: AsyncSession, station_id: uuid.UUID) -> Station:
    """Lock a station for a serialized mutation or report it missing."""
    station = (await db.execute(select(Station).where(Station.id == station_id).with_for_update())).scalar_one_or_none()
    if station is None:
        raise HTTPException(404, "Station not found")
    return station


async def create(db: AsyncSession, body: StationCreate, user: User) -> Station:
    """Register a station and its creation event atomically."""
    require_role(user, *MAINTAINERS)
    station = Station(**body.model_dump(), active=True)
    db.add(station)
    audit(db, station, user, "created", None, station.code)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Station code already registered") from exc
        raise
    await db.refresh(station)
    return station


async def update(db: AsyncSession, station: Station, body: StationUpdate, user: User) -> Station:
    """Update active station settings and record only actual changes."""
    require_role(user, *MAINTAINERS)
    if not station.active:
        raise HTTPException(409, "Decommissioned stations cannot be updated")
    for field, value in body.model_dump(exclude_unset=True).items():
        before = getattr(station, field)
        if before != value:
            setattr(station, field, value)
            audit(db, station, user, field, str(before), str(value))
    await db.commit()
    await db.refresh(station)
    return station


async def decommission(db: AsyncSession, station: Station, user: User) -> Station:
    """Take a station offline and inactive without deleting its history."""
    require_role(user, "flight_director")
    if not station.active:
        raise HTTPException(409, "Station already decommissioned")
    if station.status != "Offline":
        audit(db, station, user, "status", station.status, "Offline")
        station.status = "Offline"
    station.active = False
    audit(db, station, user, "decommissioned", "active", "inactive")
    await db.commit()
    await db.refresh(station)
    return station
