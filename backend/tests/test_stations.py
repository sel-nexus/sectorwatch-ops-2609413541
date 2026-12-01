"""Exercise station and audit operations against migrated PostgreSQL."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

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


def audit_events(client, headers):
    """Read the complete audit trail through bounded API pages."""
    events, offset = [], 0
    while True:
        response = client.get('/api/v1/audit', headers=headers, params={'limit': 100, 'offset': offset})
        assert response.status_code == 200
        page = response.json()
        events.extend(page['items'])
        offset += len(page['items'])
        if offset >= page['total']:
            return events
        assert page['items']


def station_by_id(client, headers, station_id):
    """Find a station across bounded listing pages."""
    offset = 0
    while True:
        response = client.get('/api/v1/stations', headers=headers, params={'limit': 100, 'offset': offset})
        assert response.status_code == 200
        page = response.json()
        for station in page['items']:
            if station['id'] == station_id:
                return station
        offset += len(page['items'])
        assert page['items'] and offset < page['total'], 'Station not found'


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
    response = client.get('/api/v1/stations?limit=1', headers=watch)
    assert response.status_code == 200
    seeded = response.json()
    assert seeded['total'] >= 3 and len(seeded['items']) == 1
    audit = client.get('/api/v1/audit?limit=1', headers=watch)
    assert audit.status_code == 200 and audit.json()['total'] >= 1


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
        response = client.get('/api/v1/stations', headers=watch, params={'limit': 100, 'offset': offset})
        assert response.status_code == 200
        page = response.json()
        found.extend(page['items'])
        offset += len(page['items'])
        if offset >= page['total'] or not page['items']:
            break
    persisted = next(row for row in found if row['id'] == station['id'])
    assert persisted['active'] is False and persisted['status'] == 'Offline' and persisted['threshold'] == 8.5
    created_incident = client.post('/api/v1/incidents', headers=watch, json={'station_code': body['code'], 'subsystem': 'RF Downlink', 'severity': 'Advisory', 'summary': 'Audit test', 'measured_value': 10, 'threshold': 5, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'})
    assert created_incident.status_code == 201
    incident = created_incident.json()
    assert client.post(f"/api/v1/incidents/{incident['id']}/transition", headers=watch, json={'state': 'Acknowledged'}).status_code == 200
    events = audit_events(client, watch)
    times = [row['created_at'] for row in events]
    assert times == sorted(times, reverse=True)
    own = [row for row in events if row['subject_id'] == body['code']]
    assert sum(row['action'] == 'created' for row in own) == 1
    assert any(row['action'] == 'threshold' and row['previous_value'] == '5.0' and row['new_value'] == '8.5' and row['operator_name'] == 'Tomas Novak' for row in own)
    assert any(row['action'] == 'status' and row['previous_value'] == 'Maintenance' and row['new_value'] == 'Offline' and row['operator_name'] == 'Cmdr. Nadia Okafor' for row in own)
    assert any(row['subject_id'] == incident['code'] and row['action'] == 'state' and row['previous_value'] == 'Detected' and row['new_value'] == 'Acknowledged' for row in events)


@pytest.mark.asyncio
async def test_service_commands_against_postgresql(service_sessions):
    """Exercise service changes and rejection without mocking database state."""
    from fastapi import HTTPException
    from app.models.user import User
    from app.schemas.station import StationCreate, StationUpdate
    from app.services import stations as service

    sessions = service_sessions
    async with sessions() as db:
        engineer = User(email=f'{uuid.uuid4()}@example.com', name='Engineer', role='ground_systems_engineer', password_hash='unused')
        watch = User(email=f'{uuid.uuid4()}@example.com', name='Watch', role='watch_officer', password_hash='unused')
        director = User(email=f'{uuid.uuid4()}@example.com', name='Director', role='flight_director', password_hash='unused')
        db.add_all([engineer, watch, director])
        await db.commit()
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

@pytest.mark.asyncio
async def test_station_non_unique_integrity_error_rolls_back_and_propagates(service_sessions):
    """Preserve a database check violation and roll back both station and audit."""
    from sqlalchemy import func, select
    from sqlalchemy.exc import IntegrityError
    from app.models.audit import AuditEvent
    from app.models.station import Station
    from app.models.user import User
    from app.schemas.station import StationCreate
    from app.services import stations as service

    async with service_sessions() as db:
        engineer = User(email=f'{uuid.uuid4()}@example.com', name='Engineer', role='ground_systems_engineer', password_hash='unused')
        db.add(engineer)
        await db.commit()
        values = station_body()
        values['latitude'] = 91  # Bypass request validation to exercise the database constraint.
        invalid = StationCreate.model_construct(**values)
        with pytest.raises(IntegrityError) as failure:
            await service.create(db, invalid, engineer)
        assert failure.value.orig.sqlstate == '23514'
        assert (await db.execute(select(func.count()).select_from(Station).where(Station.code == values['code']))).scalar_one() == 0
        assert (await db.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.subject_id == values['code']))).scalar_one() == 0
        # The same session must remain usable after the service's rollback.
        values['latitude'] = 45
        await db.refresh(engineer)
        created = await service.create(db, StationCreate(**values), engineer)
        assert created.code == values['code']
        assert (await db.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.subject_id == values['code']))).scalar_one() == 1


@pytest.mark.parametrize('field', ['code', 'region', 'latitude', 'longitude', 'status', 'uplink_band', 'threshold'])
def test_station_missing_each_required_field(client, field):
    body = station_body()
    del body[field]
    assert client.post('/api/v1/stations', headers=auth(client, 'tomas.novak'), json=body).status_code == 422


@pytest.mark.parametrize('field,value', [
    ('code', 'x' * 81), ('region', 'x' * 121), ('uplink_band', 'x' * 41),
    ('latitude', 'invalid'), ('longitude', {}), ('threshold', None),
    ('latitude', -90.01), ('longitude', 180.01),
])
def test_station_invalid_type_length_and_range(client, field, value):
    body = station_body()
    body[field] = value
    assert client.post('/api/v1/stations', headers=auth(client, 'tomas.novak'), json=body).status_code == 422


@pytest.mark.parametrize('latitude,longitude,threshold', [(-90, -180, 0), (90, 180, 100)])
def test_station_accepts_geographic_and_threshold_boundaries(client, latitude, longitude, threshold):
    body = station_body()
    body.update(latitude=latitude, longitude=longitude, threshold=threshold)
    response = client.post('/api/v1/stations', headers=auth(client, 'tomas.novak'), json=body)
    assert response.status_code == 201
    assert response.json()['latitude'] == latitude and response.json()['longitude'] == longitude
    assert response.json()['threshold'] == threshold


def test_missing_station_decommission_returns_404(client):
    response = client.post(f'/api/v1/stations/{uuid.uuid4()}/decommission', headers=auth(client, 'nadia.okafor'), json={'confirmed': True})
    assert response.status_code == 404


@pytest.mark.parametrize('body', [
    pytest.param({}, id='missing'),
    pytest.param({'confirmed': False}, id='false'),
    pytest.param({'confirmed': 'yes'}, id='wrong-type'),
    pytest.param({'confirmed': []}, id='array'),
    pytest.param({'confirmed': 'x' * 10000}, id='oversized-confirmation'),
    pytest.param(None, id='malformed-json'),
])
def test_rejected_decommission_preserves_station_and_audit(client, body):
    engineer, director = auth(client, 'tomas.novak'), auth(client, 'nadia.okafor')
    created = client.post('/api/v1/stations', headers=engineer, json=station_body())
    assert created.status_code == 201
    station = created.json()
    path = f"/api/v1/stations/{station['id']}/decommission"
    before = station_by_id(client, director, station['id'])
    audit_before = [row for row in audit_events(client, director) if row['subject_id'] == station['code']]
    assert before == station and audit_before
    if body is None:
        response = client.post(path, headers={**director, 'Content-Type': 'application/json'}, content='{"confirmed":')
    else:
        response = client.post(path, headers=director, json=body)
    assert response.status_code == 422
    assert station_by_id(client, director, station['id']) == before
    assert [row for row in audit_events(client, director) if row['subject_id'] == station['code']] == audit_before


def test_noop_update_and_offline_decommission_audit(client):
    engineer, director = auth(client, 'tomas.novak'), auth(client, 'nadia.okafor')
    body = station_body()
    body['status'] = 'Offline'
    created = client.post('/api/v1/stations', headers=engineer, json=body)
    assert created.status_code == 201
    path = f"/api/v1/stations/{created.json()['id']}"
    unchanged = client.patch(path, headers=engineer, json={'status': 'Offline', 'threshold': 5.0})
    assert unchanged.status_code == 200
    result = client.post(path + '/decommission', headers=director, json={'confirmed': True})
    assert result.status_code == 200 and result.json()['active'] is False
    own = [e for e in audit_events(client, director) if e['subject_id'] == body['code']]
    assert {e['action'] for e in own} == {'created', 'decommissioned'}


@pytest.mark.parametrize('field,text', [
    ('code', "'; DROP TABLE stations; --"), ('region', "' OR 1=1 --"),
    ('region', '<script>alert(1)</script>'), ('uplink_band', '<img src=x onerror=alert(1)>'),
])
def test_station_text_is_persisted_literally_without_sql_execution(client, field, text):
    engineer = auth(client, 'tomas.novak')
    body = station_body()
    if field == 'code':
        text = f"{text} {uuid.uuid4().hex[:12]}"
    body[field] = text
    created = client.post('/api/v1/stations', headers=engineer, json=body)
    assert created.status_code == 201 and created.json()[field] == text
    rows = []
    offset = 0
    while True:
        page = client.get('/api/v1/stations', headers=engineer, params={'limit': 100, 'offset': offset})
        assert page.status_code == 200 and page.headers['content-type'].startswith('application/json')
        rows.extend(page.json()['items'])
        offset += len(page.json()['items'])
        if offset >= page.json()['total']:
            break
        assert page.json()['items']
    assert next(row for row in rows if row['id'] == created.json()['id'])[field] == text


@pytest.mark.parametrize('body', [{}, {'status': []}, {'threshold': 'invalid'}, {'threshold': None}, {'status': 'x' * 1000}, {'region': 'forbidden'}])
def test_invalid_station_updates_preserve_state(client, body):
    engineer = auth(client, 'tomas.novak')
    created = client.post('/api/v1/stations', headers=engineer, json=station_body())
    assert created.status_code == 201
    path = f"/api/v1/stations/{created.json()['id']}"
    assert client.patch(path, headers=engineer, json=body).status_code == 422
    rows = []
    offset = 0
    while True:
        page = client.get('/api/v1/stations', headers=engineer, params={'limit': 100, 'offset': offset})
        assert page.status_code == 200
        rows.extend(page.json()['items'])
        offset += len(page.json()['items'])
        if offset >= page.json()['total']:
            break
        assert page.json()['items']
    assert next(row for row in rows if row['id'] == created.json()['id']) == created.json()


@pytest.mark.parametrize('endpoint', ['/api/v1/stations', '/api/v1/audit'])
def test_station_and_audit_nonzero_pagination(client, endpoint):
    engineer = auth(client, 'tomas.novak')
    for _ in range(3):
        assert client.post('/api/v1/stations', headers=engineer, json=station_body()).status_code == 201
    first = client.get(endpoint, headers=engineer, params={'limit': 2, 'offset': 0})
    second = client.get(endpoint, headers=engineer, params={'limit': 2, 'offset': 2})
    whole = client.get(endpoint, headers=engineer, params={'limit': 4, 'offset': 0})
    assert first.status_code == second.status_code == whole.status_code == 200
    assert first.json()['total'] == second.json()['total'] == whole.json()['total'] >= 4
    ids1 = [item['id'] for item in first.json()['items']]
    ids2 = [item['id'] for item in second.json()['items']]
    assert len(ids1) == len(ids2) == 2 and not set(ids1) & set(ids2)
    assert ids1 + ids2 == [item['id'] for item in whole.json()['items']]


@pytest.mark.parametrize('endpoint', ['/api/v1/stations', '/api/v1/audit'])
@pytest.mark.parametrize('params', [
    {'limit': '0'}, {'limit': '101'}, {'limit': 'abc'}, {'limit': '1.5'},
    {'offset': '-1'}, {'offset': 'abc'}, {'offset': '1.5'},
])
def test_invalid_list_pagination(client, endpoint, params):
    response = client.get(endpoint, headers=auth(client, 'rohan.mehta'), params=params)
    assert response.status_code == 422
