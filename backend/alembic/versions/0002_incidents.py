"""Add incident snapshots, operator notes, and independent audit events."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_incidents"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create incident and audit storage with integrity constraints."""
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("station_code", sa.String(80), nullable=False),
        sa.Column("subsystem", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("escalation", sa.String(20), nullable=False),
        sa.Column("measured_value", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(40), nullable=False),
        sa.Column("pass_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pass_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("severity IN ('Advisory', 'Degraded', 'Critical')", name="ck_incident_severity"),
        sa.CheckConstraint("state IN ('Detected', 'Acknowledged', 'Investigating', 'Mitigated', 'Closed')", name="ck_incident_state"),
        sa.CheckConstraint("subsystem IN ('RF Downlink', 'Tracking Gimbal', 'Cryo Cooling', 'Timing Sync', 'Power Bus')", name="ck_incident_subsystem"),
        sa.CheckConstraint("escalation IN ('Low', 'Normal', 'High')", name="ck_incident_escalation"),
        sa.CheckConstraint("pass_end > pass_start", name="ck_incident_pass_window"),
    )
    # Reserve the fixed development-history identifiers without resetting a live sequence.
    op.execute("ALTER SEQUENCE incidents_id_seq RESTART WITH 4105")
    for column in ("station_code", "subsystem", "severity", "state", "owner_id", "deleted", "created_at"):
        op.create_index(f"ix_incidents_{column}", "incidents", [column])
    op.create_table(
        "incident_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("incident_id", sa.Integer(), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operator_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("operator_name", sa.String(120), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_incident_notes_incident_id", "incident_notes", ["incident_id"])
    op.create_index("ix_incident_notes_created_at", "incident_notes", ["created_at"])
    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("subject_type", sa.String(40), nullable=False),
        sa.Column("subject_id", sa.String(80), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("operator_id", sa.String(36), nullable=False),
        sa.Column("operator_name", sa.String(120), nullable=False),
        sa.Column("previous_value", sa.Text()),
        sa.Column("new_value", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for column in ("subject_type", "subject_id", "created_at"):
        op.create_index(f"ix_audit_events_{column}", "audit_events", [column])


def downgrade() -> None:
    """Remove the incident feature tables in dependency order."""
    op.drop_table("audit_events")
    op.drop_table("incident_notes")
    op.drop_table("incidents")
