"""Exercise authentication against a separately migrated PostgreSQL database."""

import datetime
import os

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def client():
    """Seed the test roster and run the real application lifespan."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize("email,name,role", [
    ("nadia.okafor@sectorwatch.local", "Cmdr. Nadia Okafor", "flight_director"),
    ("tomas.novak@sectorwatch.local", "Tomas Novak", "ground_systems_engineer"),
    ("rohan.mehta@sectorwatch.local", "Rohan Mehta", "watch_officer"),
])
def test_roster_login_and_identity(client, email, name, role):
    """Every seeded role receives a usable token and matching identity."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": get_settings().DEMO_PASSWORD})
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["name"] == name and data["user"]["role"] == role
    assert "password_hash" not in data["user"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200 and me.json() == data["user"]


def test_invalid_login_and_validation(client):
    """Reject wrong credentials, unknown addresses and incomplete requests."""
    for email, password in [("nadia.okafor@sectorwatch.local", "wrong"), ("missing@sectorwatch.local", "wrong")]:
        assert client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "nadia.okafor@sectorwatch.local"}).status_code == 422


@pytest.mark.parametrize('email,password', [
    ("' OR 1=1 --", 'anything'),
    ('nadia.okafor@sectorwatch.local', "' OR '1'='1"),
    ("nadia.okafor@sectorwatch.local' OR 1=1 --", 'watch-demo-only'),
])
def test_login_sql_injection_never_authenticates(client, email, password):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': password})
    assert response.status_code == 401
    assert 'access_token' not in response.json()
    assert client.post('/api/v1/auth/login', json={'email': 'nadia.okafor@sectorwatch.local', 'password': get_settings().DEMO_PASSWORD}).status_code == 200


def test_me_rejects_missing_invalid_and_expired_tokens(client):
    """Fail closed for missing, malformed, expired and unknown identities."""
    secret = get_settings().JWT_SECRET
    expired = jwt.encode({"sub": "00000000-0000-0000-0000-000000000001", "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)}, secret, algorithm="HS256")
    unknown = jwt.encode({"sub": "00000000-0000-0000-0000-000000000001", "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=1)}, secret, algorithm="HS256")
    assert client.get("/api/v1/auth/me").status_code == 401
    for token in ("bad.token.value", expired, unknown):
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.get("/api/health").json() == {"status": "ok"}


@pytest.mark.parametrize("body", [
    {"password": "password"}, {"email": "operator@example.com"},
    {"email": None, "password": "password"},
    {"email": [], "password": "password"},
    {"email": "a" * 255, "password": "password"},
    {"email": "operator@example.com", "password": "x" * 73},
    {"email": "operator@example.com", "password": ""},
])
def test_login_invalid_fields_return_422(client, body):
    assert client.post('/api/v1/auth/login', json=body).status_code == 422


def test_health_status_and_roster_auth_boundary(client):
    health = client.get('/api/health')
    assert health.status_code == 200 and health.json() == {'status': 'ok'}
    assert client.get('/api/v1/incidents/roster').status_code == 401
