"""Verify migrated PostgreSQL constraints directly, within rolled-back transactions."""

import datetime
import uuid

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import get_settings


@pytest.fixture
async def connection():
    url = make_url(get_settings().database_url).set(drivername='postgresql').render_as_string(hide_password=False)
    conn = await asyncpg.connect(url)
    transaction = conn.transaction()
    await transaction.start()
    try:
        yield conn
    finally:
        await transaction.rollback()
        await conn.close()


async def insert_incident(conn):
    return await conn.fetchval(
        "INSERT INTO incidents (station_code, subsystem, severity, summary, state, escalation, measured_value, threshold, unit, pass_start, pass_end) "
        "VALUES ($1, 'RF Downlink', 'Advisory', 'constraint test', 'Detected', 'Normal', 1, 2, '%', $2, $3) RETURNING id",
        str(uuid.uuid4()), datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc),
        datetime.datetime(2025, 1, 2, tzinfo=datetime.timezone.utc),
    )


async def test_incident_owner_foreign_key_rejects_unknown_user(connection):
    incident_id = await insert_incident(connection)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        async with connection.transaction():
            await connection.execute('UPDATE incidents SET owner_id=$1 WHERE id=$2', uuid.uuid4(), incident_id)
    assert await connection.fetchval('SELECT owner_id FROM incidents WHERE id=$1', incident_id) is None


async def test_note_not_null_and_incident_foreign_key(connection):
    user_id = uuid.uuid4()
    await connection.execute("INSERT INTO users (id,email,name,role,password_hash) VALUES ($1,$2,'Constraint User','watch_officer','hash')", user_id, f'{user_id}@example.com')
    incident_id = await insert_incident(connection)
    with pytest.raises(asyncpg.NotNullViolationError):
        async with connection.transaction():
            await connection.execute("INSERT INTO incident_notes (id,incident_id,operator_id,operator_name,text) VALUES ($1,$2,$3,'Operator',NULL)", uuid.uuid4(), incident_id, user_id)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        async with connection.transaction():
            await connection.execute("INSERT INTO incident_notes (id,incident_id,operator_id,operator_name,text) VALUES ($1,$2,$3,'Operator','text')", uuid.uuid4(), 2147483647, user_id)
    assert await connection.fetchval('SELECT count(*) FROM incident_notes WHERE incident_id=$1', incident_id) == 0


async def test_incident_delete_cascades_notes(connection):
    user_id = uuid.uuid4()
    await connection.execute("INSERT INTO users (id,email,name,role,password_hash) VALUES ($1,$2,'Constraint User','watch_officer','hash')", user_id, f'{user_id}@example.com')
    incident_id = await insert_incident(connection)
    note_id = uuid.uuid4()
    await connection.execute("INSERT INTO incident_notes (id,incident_id,operator_id,operator_name,text) VALUES ($1,$2,$3,'Operator','text')", note_id, incident_id, user_id)
    assert await connection.fetchval('SELECT count(*) FROM incident_notes WHERE id=$1', note_id) == 1
    await connection.execute('DELETE FROM incidents WHERE id=$1', incident_id)
    assert await connection.fetchval('SELECT count(*) FROM incident_notes WHERE id=$1', note_id) == 0


async def test_station_unique_code_and_not_null(connection):
    code = str(uuid.uuid4())
    sql = "INSERT INTO stations (id,code,region,latitude,longitude,status,uplink_band,threshold) VALUES ($1,$2,$3,0,0,'Nominal','X',5)"
    await connection.execute(sql, uuid.uuid4(), code, 'Polar')
    with pytest.raises(asyncpg.UniqueViolationError):
        async with connection.transaction():
            await connection.execute(sql, uuid.uuid4(), code, 'Polar')
    with pytest.raises(asyncpg.NotNullViolationError):
        async with connection.transaction():
            await connection.execute(sql, uuid.uuid4(), str(uuid.uuid4()), None)
    assert await connection.fetchval('SELECT count(*) FROM stations WHERE code=$1', code) == 1
