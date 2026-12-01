"""Validate incident commands and define public responses."""

import datetime
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Subsystem = Literal["RF Downlink", "Tracking Gimbal", "Cryo Cooling", "Timing Sync", "Power Bus"]
Severity = Literal["Advisory", "Degraded", "Critical"]
State = Literal["Detected", "Acknowledged", "Investigating", "Mitigated", "Closed"]
Escalation = Literal["Low", "Normal", "High"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class IncidentCreate(BaseModel):
    """Require a complete, bounded telemetry snapshot."""
    station_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    subsystem: Subsystem
    severity: Severity
    summary: ShortText
    measured_value: Annotated[float, Field(allow_inf_nan=False)]
    threshold: Annotated[float, Field(allow_inf_nan=False)]
    unit: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    pass_start: datetime.datetime
    pass_end: datetime.datetime

    @model_validator(mode="after")
    def validate_window(self) -> "IncidentCreate":
        """Require an ordered timezone-aware pass window."""
        if self.pass_start.utcoffset() is None or self.pass_end.utcoffset() is None or self.pass_end <= self.pass_start:
            raise ValueError("Pass window must contain ordered timezone-aware timestamps")
        return self


class Transition(BaseModel):
    """Describe a requested lifecycle step and optional resolution."""
    state: State
    resolution: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=5000)] = None


class Assignment(BaseModel):
    """Set or clear the assigned roster operator."""
    owner_id: uuid.UUID | None


class EscalationChange(BaseModel):
    """Describe a director's priority override."""
    escalation: Escalation


class Confirmation(BaseModel):
    """Require an explicit affirmative exceptional-action confirmation."""
    confirmed: Literal[True]


class NoteCreate(BaseModel):
    """Require a bounded, non-empty operator note."""
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class NoteOut(BaseModel):
    """Expose an attributed log entry."""
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    operator_id: uuid.UUID
    operator_name: str
    text: str
    created_at: datetime.datetime


class IncidentOut(BaseModel):
    """Expose the persisted incident and optional owner identity."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    station_code: str
    subsystem: Subsystem
    severity: Severity
    summary: str
    state: State
    owner_id: uuid.UUID | None
    owner_name: str | None = None
    escalation: Escalation
    measured_value: float
    threshold: float
    unit: str
    pass_start: datetime.datetime
    pass_end: datetime.datetime
    resolution: str | None
    deleted: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime
    notes: list[NoteOut] = Field(default_factory=list)


class IncidentList(BaseModel):
    """Return one bounded page and its total match count."""
    items: list[IncidentOut]
    total: int
