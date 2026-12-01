"""Validate station commands and expose station and audit pages."""

import datetime
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Status = Literal["Nominal", "Maintenance", "Offline"]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Region = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Band = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Threshold = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]


class StationCreate(BaseModel):
    """Require a complete, geographically valid station configuration."""
    model_config = ConfigDict(extra="forbid")
    code: Code
    region: Region
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
    status: Status
    uplink_band: Band
    threshold: Threshold


class StationUpdate(BaseModel):
    """Accept at least one non-null operational setting."""
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    threshold: Threshold | None = None

    @model_validator(mode="after")
    def require_change(self) -> "StationUpdate":
        """Reject empty or explicitly null updates."""
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Provide a non-null status or threshold")
        return self


class StationOut(BaseModel):
    """Expose persisted station settings."""
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    region: str
    latitude: float
    longitude: float
    status: Status
    uplink_band: str
    threshold: float
    active: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime


class StationList(BaseModel):
    """Return a bounded station page."""
    items: list[StationOut]
    total: int


class AuditOut(BaseModel):
    """Expose an attributed operational event."""
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    subject_type: str
    subject_id: str
    action: str
    operator_id: str
    operator_name: str
    previous_value: str | None
    new_value: str | None
    created_at: datetime.datetime


class AuditList(BaseModel):
    """Return a bounded chronological event page."""
    items: list[AuditOut]
    total: int
