"""Create the persistent station registry."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_stations"
down_revision = "0002_incidents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create station storage and enforce its operational invariants."""
    op.create_table(
        "stations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(80), nullable=False, unique=True),
        sa.Column("region", sa.String(120), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("uplink_band", sa.String(40), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_station_latitude"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_station_longitude"),
        sa.CheckConstraint("threshold BETWEEN 0 AND 100", name="ck_station_threshold"),
        sa.CheckConstraint("status IN ('Nominal', 'Maintenance', 'Offline')", name="ck_station_status"),
        sa.CheckConstraint("active OR status = 'Offline'", name="ck_station_inactive_offline"),
    )


def downgrade() -> None:
    """Remove station storage without deleting independent audit events."""
    op.drop_table("stations")
