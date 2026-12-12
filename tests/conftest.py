import os

# Tests wipe their database, so they only ever use one whose name ends in _test.
# By default: the Postgres server from .env, database sellops_test.
os.environ["POSTGRES_DB"] = "sellops_test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-test"
os.environ["SUPERADMIN_EMAIL"] = "root@example.com"
os.environ["SUPERADMIN_PASSWORD"] = "root-password"
os.environ["ENV"] = "dev"
for name in ("R2_ACCOUNT_ID", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "REPLICATE_API_TOKEN"):
    os.environ[name] = ""

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from app import app
from core.config import settings
from core.database import engine
from scripts.create_db import create_database
from scripts.seed import seed

assert engine.url.database.endswith("_test"), "Refusing to wipe a non-test database"


@pytest.fixture
def client():
    create_database(settings.database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    with Session(engine) as session:
        seed(session)
    with TestClient(app) as test_client:
        yield test_client


def login(client, identifier, password):
    response = client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def superadmin(client):
    return bearer(login(client, "root@example.com", "root-password"))


def make_org(client, superadmin, slug):
    """Creates an organization and returns (organization, owner auth headers)."""
    email = f"owner@{slug}.com"
    response = client.post(
        "/api/v1/organizations",
        headers=superadmin,
        json={"name": slug, "owner": {"name": "Owner", "email": email, "password": "owner-password"}},
    )
    assert response.status_code == 201, response.text
    return response.json(), bearer(login(client, email, "owner-password"))


def role_uuid(client, headers, name):
    roles = client.get("/api/v1/roles", headers=headers).json()
    return next(r["uuid"] for r in roles if r["name"] == name)


def make_user(client, owner, role, phone):
    """Creates a user with the named role and returns (user, auth headers)."""
    response = client.post(
        "/api/v1/users",
        headers=owner,
        json={
            "name": role,
            "phone": phone,
            "password": "user-password",
            "role_uuid": role_uuid(client, owner, role),
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), bearer(login(client, phone, "user-password"))
