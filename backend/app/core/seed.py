"""Provision the development watch roster without overwriting accounts."""

import uuid
import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.user import User
from app.models.incident import Incident, IncidentNote
from app.models.audit import AuditEvent
from app.models.station import Station

ROSTER = (
    ("Cmdr. Nadia Okafor", "nadia.okafor@sectorwatch.local", "flight_director"),
    ("Tomas Novak", "tomas.novak@sectorwatch.local", "ground_systems_engineer"),
    ("Rohan Mehta", "rohan.mehta@sectorwatch.local", "watch_officer"),
)


async def seed_database(db: AsyncSession) -> None:
    """Insert missing demo identities atomically, preserving existing credentials."""
    password_hash = await run_in_threadpool(hash_password, get_settings().DEMO_PASSWORD)
    for name, email, role in ROSTER:
        statement = insert(User).values(id=uuid.uuid4(), name=name, email=email, role=role, password_hash=password_hash)
        await db.execute(statement.on_conflict_do_nothing(index_elements=[User.email]))
    # Fixed identifiers make seed insertion safe under concurrent startup and prevent
    # previously deleted examples from reappearing on subsequent starts.
    operator = (await db.execute(select(User).where(User.email == "rohan.mehta@sectorwatch.local"))).scalar_one()
    stations = (
        ("GS-NORTH-01", "Northern Europe", 69.65, 18.96, "Nominal", "X-band", 5.0),
        ("GS-WEST-02", "North America West", 35.43, -116.89, "Maintenance", "S-band", 3.0),
        ("GS-SOUTH-03", "Southern Australia", -35.4, 148.98, "Nominal", "Ka-band", 4.0),
    )
    for code, region, latitude, longitude, status, band, threshold in stations:
        await db.execute(insert(Station).values(id=uuid.uuid4(), code=code, region=region, latitude=latitude, longitude=longitude, status=status, uplink_band=band, threshold=threshold, active=True).on_conflict_do_nothing(index_elements=[Station.code]))
    examples = (
        (4082, "GS-NORTH-01", "RF Downlink", "Critical", "Downlink packet loss above pass limit", "Investigating", 18.2, 5.0, "%", "Receiver noise increased during the morning pass."),
        (4091, "GS-WEST-02", "Tracking Gimbal", "Degraded", "Azimuth tracking lag during acquisition", "Acknowledged", 2.8, 1.0, "deg", "Antenna drive team notified for inspection."),
        (4104, "GS-SOUTH-03", "Timing Sync", "Advisory", "Clock offset drift following receiver reset", "Detected", 14.0, 10.0, "ms", "Monitoring the next scheduled pass."),
    )
    now = datetime.datetime.now(datetime.timezone.utc)
    for number, station, subsystem, severity, summary, state, measured, threshold, unit, note in examples:
        inserted = await db.execute(insert(Incident).values(id=number, station_code=station, subsystem=subsystem, severity=severity, summary=summary, state=state, owner_id=operator.id, escalation="Normal", measured_value=measured, threshold=threshold, unit=unit, pass_start=now - datetime.timedelta(hours=4), pass_end=now - datetime.timedelta(hours=3), created_at=now - datetime.timedelta(hours=number % 7 + 2)).on_conflict_do_nothing(index_elements=[Incident.id]).returning(Incident.id))
        if inserted.scalar_one_or_none() is not None:
            db.add(IncidentNote(incident_id=number, operator_id=operator.id, operator_name=operator.name, text=note))
            db.add(AuditEvent(subject_type="incident", subject_id=f"INC-{number}", action="created", operator_id=str(operator.id), operator_name=operator.name, new_value=summary, created_at=now - datetime.timedelta(hours=number % 7 + 2)))
            if state in ("Acknowledged", "Investigating"):
                db.add(AuditEvent(subject_type="incident", subject_id=f"INC-{number}", action="state", operator_id=str(operator.id), operator_name=operator.name, previous_value="Detected", new_value="Acknowledged", created_at=now - datetime.timedelta(hours=2)))
            if state == "Investigating":
                db.add(AuditEvent(subject_type="incident", subject_id=f"INC-{number}", action="state", operator_id=str(operator.id), operator_name=operator.name, previous_value="Acknowledged", new_value="Investigating", created_at=now - datetime.timedelta(hours=1)))
    await db.commit()
