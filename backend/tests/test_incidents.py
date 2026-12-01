"""Exercise incident commands through HTTP against migrated PostgreSQL."""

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
    """Run application startup and the real PostgreSQL session lifecycle."""
    with TestClient(app) as instance:
        yield instance


def auth(client, name):
    """Sign in as a seeded roster member."""
    response = client.post("/api/v1/auth/login", json={"email": f"{name}@sectorwatch.local", "password": get_settings().DEMO_PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def payload():
    """Provide a unique, valid manual snapshot."""
    return {"station_code": "GS-TEST-01", "subsystem": "RF Downlink", "severity": "Critical", "summary": f"Test anomaly {uuid.uuid4()}", "measured_value": 12.2, "threshold": 5.0, "unit": "%", "pass_start": "2025-01-01T09:00:00Z", "pass_end": "2025-01-01T10:00:00Z"}


def test_authentication_validation_and_missing_records(client):
    """Reject absent or malformed tokens, malformed payloads and missing IDs."""
    assert client.get('/api/v1/incidents').status_code == 401
    assert client.get('/api/v1/incidents', headers={'Authorization': 'Bearer invalid'}).status_code == 401
    watch = auth(client, 'rohan.mehta')
    assert client.get('/api/v1/incidents/999999999', headers=watch).status_code == 404
    assert client.post('/api/v1/incidents', headers=watch, json={}).status_code == 422
    for field, value in [('summary', ' '), ('severity', 'Unknown'), ('station_code', ''), ('measured_value', 'invalid'), ('pass_end', '2024-01-01T00:00:00Z')]:
        body = payload()
        body[field] = value
        assert client.post('/api/v1/incidents', headers=watch, json=body).status_code == 422
    assert client.get('/api/v1/incidents?limit=101', headers=watch).status_code == 422
    assert client.get('/api/v1/incidents?state=wrong', headers=watch).status_code == 422


def test_create_search_filters_assignment_notes_and_persistence(client):
    """Re-query snapshots, combined filters, ownership and chronological notes."""
    watch, engineer = auth(client, 'rohan.mehta'), auth(client, 'tomas.novak')
    body = payload()
    created = client.post('/api/v1/incidents', headers=watch, json=body)
    assert created.status_code == 201
    item = created.json()
    path = f"/api/v1/incidents/{item['id']}"
    assert item['state'] == 'Detected' and item['code'].startswith('INC-')
    roster = client.get('/api/v1/incidents/roster', headers=watch)
    assert roster.status_code == 200
    owner = next(person for person in roster.json() if person['email'].startswith('tomas'))
    assert client.post(path + '/assignment', headers=watch, json={'owner_id': owner['id']}).status_code == 403
    assert client.post(path + '/assignment', headers=engineer, json={'owner_id': str(uuid.uuid4())}).status_code == 404
    assert client.post(path + '/assignment', headers=engineer, json={'owner_id': owner['id']}).status_code == 200
    for text in ('Initial observation', 'Follow-up observation'):
        assert client.post(path + '/notes', headers=watch, json={'text': text}).status_code == 201
    assert client.post(path + '/notes', headers=watch, json={'text': ' '}).status_code == 422
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200
    assert detail.json()['owner_name'] == 'Tomas Novak'
    assert detail.json()['measured_value'] == 12.2
    assert [note['text'] for note in detail.json()['notes']] == ['Initial observation', 'Follow-up observation']
    for search in (item['code'], body['station_code'], body['summary']):
        result = client.get('/api/v1/incidents', headers=watch, params={'search': search, 'severity': 'Critical', 'subsystem': 'RF Downlink', 'state': 'Detected', 'owner_id': owner['id']})
        assert result.status_code == 200 and item['id'] in [row['id'] for row in result.json()['items']]
    assert client.get('/api/v1/incidents', headers=watch, params={'search': body['summary'], 'state': 'Closed'}).json()['total'] == 0
    assert client.get('/api/v1/incidents', headers=watch, params={'search': "%_injection' OR 1=1--"}).json()['total'] == 0


def test_lifecycle_and_director_exceptional_actions(client):
    """Enforce forward transitions, mandatory resolution, roles and confirmed purge."""
    watch, engineer, director = auth(client, 'rohan.mehta'), auth(client, 'tomas.novak'), auth(client, 'nadia.okafor')
    response = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert response.status_code == 201
    path = f"/api/v1/incidents/{response.json()['id']}"
    assert client.post(path + '/transition', headers=watch, json={'state': 'Investigating'}).status_code == 409
    for headers in (watch, engineer):
        assert client.post(path + '/escalation', headers=headers, json={'escalation': 'High'}).status_code == 403
        assert client.post(path + '/delete', headers=headers, json={'confirmed': True}).status_code == 403
        assert client.post(path + '/purge', headers=headers, json={'confirmed': True}).status_code == 403
    assert client.post(path + '/delete', headers=director, json={'confirmed': False}).status_code == 422
    assert client.post(path + '/purge', headers=director, json={'confirmed': False}).status_code == 422
    assert client.post(path + '/purge', headers=director, json={'confirmed': True}).status_code == 409
    assert client.post(path + '/escalation', headers=director, json={'escalation': 'High'}).status_code == 200
    assert client.post(path + '/notes', headers=watch, json={'text': 'To be purged'}).status_code == 201
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
        assert client.get(path, headers=watch).json()['state'] == state
    assert client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': ' '}).status_code == 422
    assert client.post(path + '/transition', headers=engineer, json={'state': 'Closed', 'resolution': 'Receiver reset and verified'}).status_code == 200
    assert client.get(path, headers=watch).json()['resolution'] == 'Receiver reset and verified'
    assert client.post(path + '/transition', headers=watch, json={'state': 'Detected'}).status_code == 409
    assert client.post(path + '/purge', headers=director, json={'confirmed': True}).status_code == 200
    assert client.get(path, headers=watch).json()['notes'] == []
    assert client.post(path + '/delete', headers=director, json={'confirmed': True}).status_code == 200
    assert client.get(path, headers=watch).status_code == 404
    assert client.get(path, headers=director).json()['deleted'] is True
    assert client.post(path + '/purge', headers=director, json={'confirmed': True}).status_code == 200

    # Inspect the independent audit table through a fresh PostgreSQL connection.
    import asyncio
    import asyncpg
    from sqlalchemy.engine import make_url

    async def audit_rows():
        url = make_url(get_settings().database_url).set(drivername='postgresql').render_as_string(hide_password=False)
        connection = await asyncpg.connect(url)
        try:
            return await connection.fetch('SELECT action, previous_value, new_value, operator_name FROM audit_events WHERE subject_id = $1 ORDER BY created_at, id', response.json()['code'])
        finally:
            await connection.close()

    rows = asyncio.run(audit_rows())
    transitions = {(row['previous_value'], row['new_value']) for row in rows if row['action'] == 'state'}
    assert transitions == {('Detected', 'Acknowledged'), ('Acknowledged', 'Investigating'), ('Investigating', 'Mitigated'), ('Mitigated', 'Closed')}
    assert {'created', 'escalation', 'purged_notes', 'deleted'} <= {row['action'] for row in rows}
    assert any(row['action'] == 'deleted' and row['operator_name'] == 'Cmdr. Nadia Okafor' for row in rows)
