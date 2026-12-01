"""Exercise incident commands through HTTP against migrated PostgreSQL."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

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


def subject_audit(client, headers, subject):
    """Collect all audit events for a subject across bounded pages."""
    events, offset = [], 0
    while True:
        response = client.get('/api/v1/audit', headers=headers, params={'limit': 100, 'offset': offset})
        assert response.status_code == 200
        page = response.json()
        events.extend(row for row in page['items'] if row['subject_id'] == subject)
        offset += len(page['items'])
        if offset >= page['total']:
            return events
        assert page['items']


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
    no_closed = client.get('/api/v1/incidents', headers=watch, params={'search': body['summary'], 'state': 'Closed'})
    assert no_closed.status_code == 200 and no_closed.json()['total'] == 0
    injection = client.get('/api/v1/incidents', headers=watch, params={'search': "%_injection' OR 1=1--"})
    assert injection.status_code == 200 and injection.json()['total'] == 0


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
        detail = client.get(path, headers=watch)
        assert detail.status_code == 200 and detail.json()['state'] == state
    assert client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': ' '}).status_code == 422
    assert client.post(path + '/transition', headers=engineer, json={'state': 'Closed', 'resolution': 'Receiver reset and verified'}).status_code == 200
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200 and detail.json()['resolution'] == 'Receiver reset and verified'
    assert client.post(path + '/transition', headers=watch, json={'state': 'Detected'}).status_code == 409
    assert client.post(path + '/purge', headers=director, json={'confirmed': True}).status_code == 200
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200 and detail.json()['notes'] == []
    assert client.post(path + '/delete', headers=director, json={'confirmed': True}).status_code == 200
    assert client.get(path, headers=watch).status_code == 404
    detail = client.get(path, headers=director)
    assert detail.status_code == 200 and detail.json()['deleted'] is True
    audit_before = subject_audit(client, director, response.json()['code'])
    assert sum(row['action'] == 'deleted' for row in audit_before) == 1
    assert client.post(path + '/delete', headers=director, json={'confirmed': True}).status_code == 404
    assert client.get(path, headers=director).json() == detail.json()
    assert subject_audit(client, director, response.json()['code']) == audit_before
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


@pytest.mark.parametrize('field', ['station_code', 'subsystem', 'severity', 'summary', 'measured_value', 'threshold', 'unit', 'pass_start', 'pass_end'])
def test_create_missing_each_required_field(client, field):
    body = payload()
    del body[field]
    assert client.post('/api/v1/incidents', headers=auth(client, 'rohan.mehta'), json=body).status_code == 422


@pytest.mark.parametrize('field,value', [
    ('station_code', 'x' * 81), ('summary', 'x' * 501), ('unit', 'x' * 41),
    ('summary', []), ('threshold', {}), ('pass_start', '2025-01-01T09:00:00'),
    ('pass_end', '2025-01-01T09:00:00Z'),
])
def test_create_rejects_invalid_types_lengths_and_windows(client, field, value):
    body = payload()
    body[field] = value
    assert client.post('/api/v1/incidents', headers=auth(client, 'rohan.mehta'), json=body).status_code == 422


@pytest.mark.parametrize('suffix,body,role', [
    ('transition', {'state': 'Acknowledged'}, 'rohan.mehta'),
    ('assignment', {'owner_id': None}, 'tomas.novak'),
    ('notes', {'text': 'note'}, 'rohan.mehta'),
    ('escalation', {'escalation': 'High'}, 'nadia.okafor'),
    ('delete', {'confirmed': True}, 'nadia.okafor'),
    ('purge', {'confirmed': True}, 'nadia.okafor'),
])
def test_missing_incident_mutations_return_404(client, suffix, body, role):
    response = client.post(f'/api/v1/incidents/999999999/{suffix}', headers=auth(client, role), json=body)
    assert response.status_code == 404


def test_assignment_clear_and_escalation_are_persisted_with_audit(client):
    watch, engineer, director = (auth(client, n) for n in ('rohan.mehta', 'tomas.novak', 'nadia.okafor'))
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    item = created.json()
    path = f"/api/v1/incidents/{item['id']}"
    roster = client.get('/api/v1/incidents/roster', headers=watch)
    assert roster.status_code == 200
    owner = next(row['id'] for row in roster.json() if row['email'].startswith('tomas'))
    assert client.post(path + '/assignment', headers=engineer, json={'owner_id': owner}).status_code == 200
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200 and detail.json()['owner_id'] == owner
    assert client.post(path + '/assignment', headers=engineer, json={'owner_id': None}).status_code == 200
    assert client.post(path + '/escalation', headers=director, json={'escalation': 'High'}).status_code == 200
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200
    assert detail.json()['owner_id'] is None and detail.json()['escalation'] == 'High'
    own = subject_audit(client, watch, item['code'])
    changes = {(event['action'], event['previous_value'], event['new_value']) for event in own}
    assert ('assignment', None, owner) in changes
    assert ('assignment', owner, None) in changes
    assert ('escalation', 'Normal', 'High') in changes


@pytest.mark.parametrize('suffix', ['delete', 'purge'])
@pytest.mark.parametrize('body', [
    pytest.param({}, id='missing'),
    pytest.param({'confirmed': False}, id='false'),
    pytest.param({'confirmed': 'yes'}, id='wrong-type'),
    pytest.param({'confirmed': []}, id='array'),
    pytest.param({'confirmed': 'x' * 10000}, id='oversized-confirmation'),
    pytest.param(None, id='malformed-json'),
])
def test_rejected_exceptional_actions_preserve_incident_and_audit(client, suffix, body):
    watch, director = auth(client, 'rohan.mehta'), auth(client, 'nadia.okafor')
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    assert client.post(path + '/notes', headers=watch, json={'text': 'Retain this note'}).status_code == 201
    if suffix == 'purge':
        for state in ('Acknowledged', 'Investigating', 'Mitigated'):
            assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
        assert client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': 'Resolved'}).status_code == 200
    before = client.get(path, headers=director)
    assert before.status_code == 200 and len(before.json()['notes']) == 1
    audit_before = subject_audit(client, director, created.json()['code'])
    assert audit_before
    if body is None:
        result = client.post(path + '/' + suffix, headers={**director, 'Content-Type': 'application/json'}, content='{"confirmed":')
    else:
        result = client.post(path + '/' + suffix, headers=director, json=body)
    assert result.status_code == 422
    after = client.get(path, headers=director)
    assert after.status_code == 200 and after.json() == before.json()
    assert subject_audit(client, director, created.json()['code']) == audit_before


def test_sql_injection_is_literal_in_create_note_and_search(client):
    watch = auth(client, 'rohan.mehta')
    injection = "'; DROP TABLE incidents; --"
    body = payload()
    body['summary'] = injection
    created = client.post('/api/v1/incidents', headers=watch, json=body)
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    note = client.post(path + '/notes', headers=watch, json={'text': injection})
    assert note.status_code == 201
    assert note.json()['notes'][-1]['text'] == injection
    listing = client.get('/api/v1/incidents', headers=watch, params={'search': injection})
    assert listing.status_code == 200
    assert created.json()['id'] in [row['id'] for row in listing.json()['items']]
    attack = client.get('/api/v1/incidents', headers=watch, params={'search': "' OR 1=1 --"})
    assert attack.status_code == 200 and attack.json()['total'] == 0
    assert client.get(path, headers=watch).status_code == 200


def test_script_search_is_not_executed_or_reflected(client):
    watch = auth(client, 'rohan.mehta')
    script = f'<script>alert("{uuid.uuid4()}")</script>'
    response = client.get('/api/v1/incidents', headers=watch, params={'search': script})
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/json')
    assert response.json()['total'] == 0


@pytest.mark.parametrize('field', ['summary', 'note'])
@pytest.mark.parametrize('script', ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>'])
def test_markup_is_persisted_as_literal_json_data(client, field, script):
    watch = auth(client, 'rohan.mehta')
    body = payload()
    if field == 'summary':
        body['summary'] = script
    created = client.post('/api/v1/incidents', headers=watch, json=body)
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    if field == 'note':
        response = client.post(path + '/notes', headers=watch, json={'text': script})
        assert response.status_code == 201
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200
    assert detail.headers['content-type'].startswith('application/json')
    assert (detail.json()['summary'] if field == 'summary' else detail.json()['notes'][-1]['text']) == script


def test_incident_angle_brackets_are_preserved_in_all_free_text_fields(client):
    watch = auth(client, 'rohan.mehta')
    body = payload()
    body.update(station_code='GS<test>', summary='Pressure < 2 > 1', unit='<dB>')
    response = client.post('/api/v1/incidents', headers=watch, json=body)
    assert response.status_code == 201
    detail = client.get(f"/api/v1/incidents/{response.json()['id']}", headers=watch)
    assert detail.status_code == 200
    assert all(detail.json()[key] == body[key] for key in ('station_code', 'summary', 'unit'))


def test_search_length_boundary(client):
    watch = auth(client, 'rohan.mehta')
    body = payload()
    body['summary'] = 'x' * 200
    created = client.post('/api/v1/incidents', headers=watch, json=body)
    assert created.status_code == 201
    response = client.get('/api/v1/incidents', headers=watch, params={'search': body['summary']})
    assert response.status_code == 200
    assert created.json()['id'] in [item['id'] for item in response.json()['items']]
    assert client.get('/api/v1/incidents', headers=watch, params={'search': 'x' * 201}).status_code == 422


@pytest.mark.parametrize('params', [
    {'severity': 'invalid'}, {'subsystem': 'invalid'}, {'state': 'invalid'},
    {'owner_id': 'not-a-uuid'}, {'limit': 'abc'}, {'limit': '1.5'},
    {'limit': '0'}, {'limit': '101'}, {'offset': '-1'}, {'offset': 'abc'}, {'offset': '1.5'},
])
def test_invalid_incident_query_types_and_pagination(client, params):
    response = client.get('/api/v1/incidents', headers=auth(client, 'rohan.mehta'), params=params)
    assert response.status_code == 422


@pytest.mark.parametrize('suffix,body,role', [
    ('transition', {}, 'rohan.mehta'), ('transition', {'state': 123}, 'rohan.mehta'),
    ('assignment', {}, 'tomas.novak'), ('assignment', {'owner_id': []}, 'tomas.novak'),
    ('notes', {}, 'rohan.mehta'), ('notes', {'text': None}, 'rohan.mehta'),
    ('notes', {'text': 'x' * 5001}, 'rohan.mehta'), ('escalation', {}, 'nadia.okafor'),
    ('escalation', {'escalation': []}, 'nadia.okafor'), ('delete', {}, 'nadia.okafor'),
    ('purge', {'confirmed': 'yes'}, 'nadia.okafor'),
])
def test_invalid_mutations_leave_incident_unchanged(client, suffix, body, role):
    watch = auth(client, 'rohan.mehta')
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    before = client.get(path, headers=watch)
    assert before.status_code == 200
    response = client.post(path + '/' + suffix, headers=auth(client, role), json=body)
    assert response.status_code == 422
    after = client.get(path, headers=watch)
    assert after.status_code == 200 and after.json() == before.json()


@pytest.mark.parametrize('resolution', [None, '', '  ', [], 123, 'x' * 5001])
def test_closure_requires_valid_bounded_resolution_without_mutation(client, resolution):
    watch = auth(client, 'rohan.mehta')
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
    response = client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': resolution})
    assert response.status_code == 422
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200
    assert detail.json()['state'] == 'Mitigated' and detail.json()['resolution'] is None


def test_closure_without_resolution_is_rejected(client):
    watch = auth(client, 'rohan.mehta')
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
    assert client.post(path + '/transition', headers=watch, json={'state': 'Closed'}).status_code == 422
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200 and detail.json()['state'] == 'Mitigated'


@pytest.mark.parametrize('resolution', ["'; DROP TABLE incidents; --", '<img src=x onerror=alert(1)>'])
def test_resolution_is_literal_data_not_sql_or_html_execution(client, resolution):
    watch = auth(client, 'rohan.mehta')
    created = client.post('/api/v1/incidents', headers=watch, json=payload())
    assert created.status_code == 201
    path = f"/api/v1/incidents/{created.json()['id']}"
    for state in ('Acknowledged', 'Investigating', 'Mitigated'):
        assert client.post(path + '/transition', headers=watch, json={'state': state}).status_code == 200
    closed = client.post(path + '/transition', headers=watch, json={'state': 'Closed', 'resolution': resolution})
    assert closed.status_code == 200
    detail = client.get(path, headers=watch)
    assert detail.status_code == 200 and detail.headers['content-type'].startswith('application/json')
    assert detail.json()['resolution'] == resolution
    assert client.get('/api/v1/incidents', headers=watch).status_code == 200


def test_incident_nonzero_offset_returns_disjoint_stable_page(client):
    watch = auth(client, 'rohan.mehta')
    marker = f'pagination-{uuid.uuid4()}'
    ids = set()
    for _ in range(3):
        body = payload()
        body['summary'] = marker
        response = client.post('/api/v1/incidents', headers=watch, json=body)
        assert response.status_code == 201
        ids.add(response.json()['id'])
    pages = [client.get('/api/v1/incidents', headers=watch, params={'search': marker, 'limit': 1, 'offset': i}) for i in range(3)]
    assert all(page.status_code == 200 and page.json()['total'] == 3 for page in pages)
    assert {page.json()['items'][0]['id'] for page in pages} == ids
