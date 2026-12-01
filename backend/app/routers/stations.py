"""Expose authenticated and role-restricted station operations."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.incident import Confirmation
from app.schemas.station import StationCreate, StationList, StationOut, StationUpdate
from app.services import stations as service
from app.services.incidents import require_role

router = APIRouter(prefix="/api/v1/stations", tags=["stations"])
DB = Annotated[AsyncSession, Depends(get_db)]
Operator = Annotated[User, Depends(get_current_user)]


@router.get("", response_model=StationList)
async def listing(db: DB, user: Operator, limit: Annotated[int, Query(ge=1, le=100)] = 50, offset: Annotated[int, Query(ge=0)] = 0) -> StationList:
    """List registered stations for any authenticated operator."""
    items, total = await service.listing(db, limit, offset)
    return StationList(items=[StationOut.model_validate(item) for item in items], total=total)


@router.post("", response_model=StationOut, status_code=201)
async def create(body: StationCreate, db: DB, user: Operator) -> StationOut:
    """Register a station as an engineer or director."""
    return StationOut.model_validate(await service.create(db, body, user))


@router.patch("/{station_id}", response_model=StationOut)
async def update(station_id: uuid.UUID, body: StationUpdate, db: DB, user: Operator) -> StationOut:
    """Update an active station's threshold or status."""
    require_role(user, *service.MAINTAINERS)
    return StationOut.model_validate(await service.update(db, await service.get_station(db, station_id), body, user))


@router.post("/{station_id}/decommission", response_model=StationOut)
async def decommission(station_id: uuid.UUID, body: Confirmation, db: DB, user: Operator) -> StationOut:
    """Decommission only with director authority and confirmation."""
    require_role(user, "flight_director")
    return StationOut.model_validate(await service.decommission(db, await service.get_station(db, station_id), user))
