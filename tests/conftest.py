import os

# Tests wipe their database, so they only ever use one whose name ends in _test.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres@localhost:55432/sellops_test"
)
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-test"
os.environ["SUPERADMIN_EMAIL"] = "root@example.com"
os.environ["SUPERADMIN_PASSWORD"] = "root-password"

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
