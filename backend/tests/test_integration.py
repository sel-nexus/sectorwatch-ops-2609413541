"""Cross-feature authenticated workflows against the migrated test database.

Run only after the test critic loop is complete.
"""

import asyncio
import uuid

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as instance:
        yield instance


def login(client, name):
    response = client.post('/api/v1/auth/login', json={'email': f'{name}@sectorwatch.local', 'password': get_settings().DEMO_PASSWORD})
    assert response.status_code == 200
    return {'Authorization': f"Bearer {response.json()['access_token']}"}


def snapshot(station_code, incident_id, incident_code):
    async def read():
        url = make_url(get_settings().database_url).set(drivername='postgresql').render_as_string(hide_password=False)
        conn = await asyncpg.connect(url)
        try:
            station = await conn.fetchrow('SELECT code, status, active, threshold FROM stations WHERE code=$1', station_code)
            incident = await conn.fetchrow('SELECT station_code, owner_id, state, escalation FROM incidents WHERE id=$1', incident_id)
            events = await conn.fetch('SELECT subject_id, action, previous_value, new_value FROM audit_events WHERE subject_id = ANY($1::text[]) ORDER BY created_at,id', [station_code, incident_code])
            return dict(station) if station else None, dict(incident) if incident else None, [dict(e) for e in events]
        finally:
            await conn.close()
    return asyncio.run(read())


def test_station_incident_assignment_lifecycle_and_audit_persist(client):
    watch, engineer, director = (login(client, n) for n in ('rohan.mehta', 'tomas.novak', 'nadia.okafor'))
    code = 'GS-INT-' + uuid.uuid4().hex[:12]
    station = client.post('/api/v1/stations', headers=engineer, json={'code': code, 'region': 'Polar', 'latitude': 70, 'longitude': 10, 'status': 'Nominal', 'uplink_band': 'X', 'threshold': 5})
    assert station.status_code == 201
    body = {'station_code': code, 'subsystem': 'RF Downlink', 'severity': 'Critical', 'summary': 'Cross-feature flow', 'measured_value': 9, 'threshold': 5, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'}
    incident = client.post('/api/v1/incidents', headers=watch, json=body)
    assert incident.status_code == 201
    item = incident.json()
    path = f"/api/v1/incidents/{item['id']}"
    roster = client.get('/api/v1/incidents/roster', headers=engineer)
    assert roster.status_code == 200
    owner = next(row['id'] for row in roster.json() if row['email'].startswith('tomas'))
    assert client.post(path + '/assignment', headers=engineer, json={'owner_id': owner}).status_code == 200
    assert client.post(path + '/escalation', headers=director, json={'escalation': 'High'}).status_code == 200
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
    assert client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': 'Verified'}).status_code == 200
    assert client.patch(f"/api/v1/stations/{station.json()['id']}", headers=engineer, json={'threshold': 7}).status_code == 200
    assert client.post(f"/api/v1/stations/{station.json()['id']}/decommission", headers=director, json={'confirmed': True}).status_code == 200
    stored_station, stored_incident, events = snapshot(code, item['id'], item['code'])
    assert stored_station == {'code': code, 'status': 'Offline', 'active': False, 'threshold': 7.0}
    assert stored_incident == {'station_code': code, 'owner_id': uuid.UUID(owner), 'state': 'Closed', 'escalation': 'High'}
    assert ('assignment', None, owner) in {(e['action'], e['previous_value'], e['new_value']) for e in events}
    assert ('state', 'Mitigated', 'Closed') in {(e['action'], e['previous_value'], e['new_value']) for e in events}
    assert any(e['subject_id'] == code and e['action'] == 'decommissioned' for e in events)


def test_duplicate_station_and_invalid_owner_leave_records_and_audit_unchanged(client):
    watch, engineer = login(client, 'rohan.mehta'), login(client, 'tomas.novak')
    code = 'GS-INT-' + uuid.uuid4().hex[:12]
    body = {'code': code, 'region': 'Polar', 'latitude': 70, 'longitude': 10, 'status': 'Nominal', 'uplink_band': 'X', 'threshold': 5}
    created = client.post('/api/v1/stations', headers=engineer, json=body)
    assert created.status_code == 201
    incident = client.post('/api/v1/incidents', headers=watch, json={'station_code': code, 'subsystem': 'RF Downlink', 'severity': 'Advisory', 'summary': 'Failure flow', 'measured_value': 2, 'threshold': 1, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'})
    assert incident.status_code == 201
    item = incident.json()
    before = snapshot(code, item['id'], item['code'])
    assert client.post('/api/v1/stations', headers=engineer, json=body).status_code == 409
    assert client.post(f"/api/v1/incidents/{item['id']}/assignment", headers=engineer, json={'owner_id': str(uuid.uuid4())}).status_code == 404
    after = snapshot(code, item['id'], item['code'])
    assert after == before
    assert after[1]['owner_id'] is None
    assert sum(e['subject_id'] == code and e['action'] == 'created' for e in after[2]) == 1


def test_note_closure_purge_and_delete_flow_retains_audit(client):
    watch, director = login(client, 'rohan.mehta'), login(client, 'nadia.okafor')
    code = 'GS-INT-' + uuid.uuid4().hex[:12]
    engineer = login(client, 'tomas.novak')
    station = client.post('/api/v1/stations', headers=engineer, json={'code': code, 'region': 'Polar', 'latitude': 70, 'longitude': 10, 'status': 'Nominal', 'uplink_band': 'X', 'threshold': 5})
    assert station.status_code == 201
    created = client.post('/api/v1/incidents', headers=watch, json={'station_code': code, 'subsystem': 'RF Downlink', 'severity': 'Advisory', 'summary': 'Closure flow', 'measured_value': 2, 'threshold': 1, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'})
    assert created.status_code == 201
    item = created.json()
    path = f"/api/v1/incidents/{item['id']}"
    note = client.post(path + '/notes', headers=watch, json={'text': 'Investigation observation'})
    assert note.status_code == 201 and note.json()['notes'][-1]['text'] == 'Investigation observation'
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
    closed = client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': 'Confirmed repair'})
    assert closed.status_code == 200 and closed.json()['resolution'] == 'Confirmed repair'
    purged = client.post(path + '/purge', headers=director, json={'confirmed': True})
    assert purged.status_code == 200 and purged.json()['notes'] == []
    deleted = client.post(path + '/delete', headers=director, json={'confirmed': True})
    assert deleted.status_code == 200 and deleted.json()['deleted'] is True
    assert client.get(path, headers=watch).status_code == 404
    detail = client.get(path, headers=director)
    assert detail.status_code == 200 and detail.json()['resolution'] == 'Confirmed repair' and detail.json()['notes'] == []
    _, stored, events = snapshot(code, item['id'], item['code'])
    assert stored['state'] == 'Closed'
    own = [e for e in events if e['subject_id'] == item['code']]
    assert ('state', 'Mitigated', 'Closed') in {(e['action'], e['previous_value'], e['new_value']) for e in own}
    assert ('purged_notes', '1', '0') in {(e['action'], e['previous_value'], e['new_value']) for e in own}
    assert ('deleted', 'active', 'invalid') in {(e['action'], e['previous_value'], e['new_value']) for e in own}
    audit = client.get('/api/v1/audit', headers=director, params={'limit': 100})
    assert audit.status_code == 200
    assert {'purged_notes', 'deleted'} <= {e['action'] for e in audit.json()['items'] if e['subject_id'] == item['code']}


def test_audit_insert_failure_rolls_back_incident_transition(client, monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from app.services import incidents as service

    watch = login(client, 'rohan.mehta')
    code = 'GS-INT-' + uuid.uuid4().hex[:12]
    created = client.post('/api/v1/incidents', headers=watch, json={'station_code': code, 'subsystem': 'RF Downlink', 'severity': 'Advisory', 'summary': 'Atomic audit failure', 'measured_value': 2, 'threshold': 1, 'unit': '%', 'pass_start': '2025-01-01T09:00:00Z', 'pass_end': '2025-01-01T10:00:00Z'})
    assert created.status_code == 201
    item = created.json()
    before = snapshot(code, item['id'], item['code'])
    original = service.audit

    def invalid_audit(db, incident, user, action, before_value, after_value):
        original(db, incident, user, action, before_value, after_value)
        # Violate a real PostgreSQL NOT NULL constraint at commit time.
        next(event for event in db.new if getattr(event, 'action', None) == action).operator_name = None

    monkeypatch.setattr(service, 'audit', invalid_audit)
    with pytest.raises(IntegrityError):
        client.post(f"/api/v1/incidents/{item['id']}/transition", headers=watch, json={'state': 'Acknowledged'})
    assert snapshot(code, item['id'], item['code']) == before
    detail = client.get(f"/api/v1/incidents/{item['id']}", headers=watch)
    assert detail.status_code == 200 and detail.json()['state'] == 'Detected'
