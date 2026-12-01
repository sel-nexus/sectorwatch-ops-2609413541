"""Persist incidents, telemetry snapshots, and operator notes."""

import datetime
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Incident(Base):
    """Represent a manually recorded ground-station anomaly."""

    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint("severity IN ('Advisory', 'Degraded', 'Critical')", name="ck_incident_severity"),
        CheckConstraint("state IN ('Detected', 'Acknowledged', 'Investigating', 'Mitigated', 'Closed')", name="ck_incident_state"),
        CheckConstraint("subsystem IN ('RF Downlink', 'Tracking Gimbal', 'Cryo Cooling', 'Timing Sync', 'Power Bus')", name="ck_incident_subsystem"),
        CheckConstraint("escalation IN ('Low', 'Normal', 'High')", name="ck_incident_escalation"),
        CheckConstraint("pass_end > pass_start", name="ck_incident_pass_window"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    station_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    subsystem: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="Detected", index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    escalation: Mapped[str] = mapped_column(String(20), nullable=False, default="Normal")
    measured_value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    pass_start: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pass_end: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolution: Mapped[str | None] = mapped_column(Text)
    deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false", index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    @property
    def code(self) -> str:
        """Derive a stable incident code from its database sequence."""
        return f"INC-{self.id:04d}"


class IncidentNote(Base):
    """Record an attributed note in an incident's chronological log."""

    __tablename__ = "incident_notes"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    operator_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    operator_name: Mapped[str] = mapped_column(String(120), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
