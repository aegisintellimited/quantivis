"""
Auth flow smoke test. Runs against an in-memory SQLite DB (not Postgres) —
good enough to prove the register -> login -> /me flow works end to end
without requiring Docker. Full integration tests against Postgres belong
in a later milestone once there's more to integration-test.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        f"sqlite:///file:{uuid.uuid4()}?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_register_login_and_me(client):
    register_payload = {
        "email": "oluleke@example.com",
        "password": "correct-horse-battery-staple",
        "full_name": "Oluleke Olatunji",
        "organisation_name": "Gateway Bank",
    }
    r = client.post("/api/auth/register", json=register_payload)
    assert r.status_code == 201
    token = r.json()["access_token"]
    assert token

    r = client.post(
        "/api/auth/login",
        data={"username": register_payload["email"], "password": register_payload["password"]},
    )
    assert r.status_code == 200
    login_token = r.json()["access_token"]

    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {login_token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == register_payload["email"]
    assert body["memberships"][0]["role"] == "administrator"
    assert body["memberships"][0]["organisation"]["name"] == "Gateway Bank"


def test_duplicate_registration_rejected(client):
    payload = {
        "email": "dup@example.com",
        "password": "correct-horse-battery-staple",
        "organisation_name": "AegisIntel",
    }
    assert client.post("/api/auth/register", json=payload).status_code == 201
    assert client.post("/api/auth/register", json=payload).status_code == 400


def test_wrong_password_rejected(client):
    payload = {
        "email": "wrongpass@example.com",
        "password": "correct-horse-battery-staple",
        "organisation_name": "AegisIntel",
    }
    client.post("/api/auth/register", json=payload)
    r = client.post(
        "/api/auth/login",
        data={"username": payload["email"], "password": "not-the-right-password"},
    )
    assert r.status_code == 401
