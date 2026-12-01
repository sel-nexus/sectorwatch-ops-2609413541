"""Expose the shared chronological operational audit trail."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.audit import AuditEvent
from app.models.user import User
from app.schemas.station import AuditList, AuditOut

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get("", response_model=AuditList)
async def listing(db: Annotated[AsyncSession, Depends(get_db)], user: Annotated[User, Depends(get_current_user)], limit: Annotated[int, Query(ge=1, le=100)] = 50, offset: Annotated[int, Query(ge=0)] = 0) -> AuditList:
    """Return newest events first, including incident and station changes."""
    total = (await db.execute(select(func.count()).select_from(AuditEvent))).scalar_one()
    events = (await db.execute(select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(limit).offset(offset))).scalars().all()
    return AuditList(items=[AuditOut.model_validate(event) for event in events], total=total)
