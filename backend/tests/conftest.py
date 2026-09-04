"""
Pytest configuration for backend tests.

Explicitly overrides DATABASE_URL to target `aeg8_test`, ensuring that test
runners never connect to the development database (`aeg8`), whether pytest is
invoked in a container or in a local environment.
"""
from __future__ import annotations

import os
import urllib.parse

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# 1. Force DATABASE_URL to target aeg8_test specifically
current_url = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://aeg8:aeg8_dev_password@db:5432/aeg8",
)
parsed = urllib.parse.urlparse(current_url)
test_db_url = urllib.parse.urlunparse(parsed._replace(path="/aeg8_test"))
os.environ["DATABASE_URL"] = test_db_url

from app.config import settings
import app.database

# 2. Update settings and engine with explicit aeg8_test override
settings.database_url = test_db_url

if "aeg8_test" not in str(app.database.engine.url):
    app.database.engine.dispose()
    app.database.engine = create_engine(test_db_url, pool_pre_ping=True)
    app.database.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=app.database.engine
    )


@pytest.fixture(scope="session", autouse=True)
def enforce_test_database():
    """Safety guard: verify at test-session start that the engine is genuinely connected to aeg8_test."""
    with app.database.engine.connect() as conn:
        db_name = conn.execute(text("SELECT current_database()")).scalar()
        assert db_name == "aeg8_test", (
            f"CRITICAL SAFETY VIOLATION: Pytest connected to '{db_name}', NOT 'aeg8_test'! "
            "Aborting test execution to protect non-test database."
        )
