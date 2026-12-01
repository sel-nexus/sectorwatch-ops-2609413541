"""Exercise station and audit operations against migrated PostgreSQL."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

test_db = os.environ.get("TEST_DB_NAME")
if not test_db or test_db == os.environ.get("DB_NAME", "sectorwatch"):
    raise RuntimeError("Set TEST_DB_NAME to a separate, migrated PostgreSQL database")
os.environ["DB_NAME"] = test_db
os.environ["SEED_ON_STARTUP"] = "true"

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def client():
    """Start the app with real PostgreSQL sessions and seed data."""
    with TestClient(app) as instance:
        yield instance


def auth(client, name):
    """Authenticate a seeded operator."""
    response = client.post('/api/v1/auth/login', json={'email': f'{name}@sectorwatch.local', 'password': get_settings().DEMO_PASSWORD})
    assert response.status_code == 200
    return {'Authorization': f"Bearer {response.json()['access_token']}"}


def station_body():
    """Build a unique valid registration."""
    return {'code': f'GS-TEST-{uuid.uuid4().hex[:12]}', 'region': 'Polar', 'latitude': 69.0, 'longitude': -15.0, 'status': 'Nominal', 'uplink_band': 'X-band', 'threshold': 5.0}


def test_authorization_validation_and_pagination(client):
    """Enforce authenticated reads, role boundaries and validated inputs."""
    assert client.get('/api/v1/stations').status_code == 401
    assert client.get('/api/v1/audit').status_code == 401
    watch, engineer = auth(client, 'rohan.mehta'), auth(client, 'tomas.novak')
    assert client.get('/api/v1/stations?limit=101', headers=watch).status_code == 422
    assert client.get('/api/v1/audit?offset=-1', headers=watch).status_code == 422
    assert client.post('/api/v1/stations', headers=watch, json=station_body()).status_code == 403
    for field, invalid in [('code', ' '), ('region', ''), ('latitude', 91), ('longitude', -181), ('threshold', -1), ('threshold', 101), ('status', 'broken'), ('uplink_band', '')]:
        body = station_body()
        body[field] = invalid
        assert client.post('/api/v1/stations', headers=engineer, json=body).status_code == 422
    assert client.patch(f'/api/v1/stations/{uuid.uuid4()}', headers=engineer, json={'status': 'Offline'}).status_code == 404
    assert client.patch(f'/api/v1/stations/{uuid.uuid4()}', headers=engineer, json={}).status_code == 422
    assert client.patch(f'/api/v1/stations/{uuid.uuid4()}', headers=engineer, json={'threshold': None}).status_code == 422
    seeded = client.get('/api/v1/stations?limit=1', headers=watch).json()
    assert seeded['total'] >= 3 and len(seeded['items']) == 1
    assert client.get('/api/v1/audit?limit=1', headers=watch).json()['total'] >= 1


def test_station_changes_and_incident_audit_persist(client):
    """Persist updates, director decommission and incident transitions in one audit view."""
    watch, engineer, director = (auth(client, name) for name in ('rohan.mehta', 'tomas.novak', 'nadia.okafor'))
    body = station_body()
    response = client.post('/api/v1/stations', headers=engineer, json=body)
    assert response.status_code == 201
    station = response.json()
    path = f"/api/v1/stations/{station['id']}"
    assert client.post('/api/v1/stations', headers=engineer, json=body).status_code == 409
    assert client.patch(path, headers=watch, json={'threshold': 8}).status_code == 403
    assert client.patch(path, headers=engineer, json={'threshold': 101}).status_code == 422
    changed = client.patch(path, headers=engineer, json={'threshold': 8.5, 'status': 'Maintenance'})
    assert changed.status_code == 200 and changed.json()['threshold'] == 8.5
    for headers in (watch, engineer):
        assert client.post(path + '/decommission', headers=headers, json={'confirmed': True}).status_code == 403
    assert client.post(path + '/decommission', headers=director, json={'confirmed': False}).status_code == 422
    result = client.post(path + '/decommission', headers=director, json={'confirmed': True})
    assert result.status_code == 200 and result.json()['status'] == 'Offline' and not result.json()['active']
    assert client.patch(path, headers=director, json={'status': 'Nominal'}).status_code == 409
    assert client.post(path + '/decommission', headers=director, json={'confirmed': True}).status_code == 409
    found = []
    offset = 0
    while True:
        page = client.get('/api/v1/stations', headers=watch, params={'limit': 100, 'offset': offset}).json()
        found.extend(page['items'])
        offset += len(page['items'])
        if offset >= page['total'] or not page['items']:
            break
    persisted = next(row for row in found if row['id'] == station['id'])
    assert persisted['active'] is False and persisted['status'] == 'Offline' and persisted['threshold'] == 8.5
    incident = client.post('/api/v1/incidents', headers=watch, json={'station_code': body['code'], 'subsystem': 'RF Downlink', 'severity': 'Advisory', 'summary': 'Audit test', 'measured_value': 10, 'threshold': 5, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'}).json()
    assert client.post(f"/api/v1/incidents/{incident['id']}/transition", headers=watch, json={'state': 'Acknowledged'}).status_code == 200
    events = client.get('/api/v1/audit?limit=100', headers=watch).json()['items']
    times = [row['created_at'] for row in events]
    assert times == sorted(times, reverse=True)
    own = [row for row in events if row['subject_id'] == body['code']]
    assert sum(row['action'] == 'created' for row in own) == 1
    assert any(row['action'] == 'threshold' and row['previous_value'] == '5.0' and row['new_value'] == '8.5' and row['operator_name'] == 'Tomas Novak' for row in own)
    assert any(row['action'] == 'status' and row['previous_value'] == 'Maintenance' and row['new_value'] == 'Offline' and row['operator_name'] == 'Cmdr. Nadia Okafor' for row in own)
    assert any(row['subject_id'] == incident['code'] and row['action'] == 'state' and row['previous_value'] == 'Detected' and row['new_value'] == 'Acknowledged' for row in events)


@pytest.mark.asyncio
async def test_service_commands_against_postgresql():
    """Exercise service changes and rejection without mocking database state."""
    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    from app.models.user import User
    from app.schemas.station import StationCreate, StationUpdate
    from app.services import stations as service

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions() as db:
            engineer = (await db.execute(select(User).where(User.email == 'tomas.novak@sectorwatch.local'))).scalar_one()
            watch = (await db.execute(select(User).where(User.email == 'rohan.mehta@sectorwatch.local'))).scalar_one()
            director = (await db.execute(select(User).where(User.email == 'nadia.okafor@sectorwatch.local'))).scalar_one()
            body = StationCreate(**station_body())
            with pytest.raises(HTTPException) as forbidden:
                await service.create(db, body, watch)
            assert forbidden.value.status_code == 403
            station = await service.create(db, body, engineer)
            await service.update(db, station, StationUpdate(threshold=0, status='Maintenance'), engineer)
            assert station.threshold == 0 and station.status == 'Maintenance'
            with pytest.raises(HTTPException) as forbidden:
                await service.decommission(db, station, engineer)
            assert forbidden.value.status_code == 403 and station.active
            await service.decommission(db, station, director)
            with pytest.raises(HTTPException) as inactive:
                await service.update(db, station, StationUpdate(threshold=100), engineer)
            assert inactive.value.status_code == 409
            identifier = station.id
        async with sessions() as db:
            persisted = await service.get_station(db, identifier)
            assert persisted.active is False and persisted.status == 'Offline' and persisted.threshold == 0
    finally:
        await engine.dispose()
