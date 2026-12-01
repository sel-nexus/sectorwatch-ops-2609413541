"""Configure a separate PostgreSQL database before test modules import the app."""

import os
import re

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


def pytest_configure() -> None:
    """Fail closed unless the test database differs from the configured application database."""
    from app.core.config import Settings, get_settings

    # Resolve the same environment and .env precedence as the application before
    # changing DB_NAME; a missing or invalid app configuration is not safe.
    application = Settings()
    test_db = os.environ.get("TEST_DB_NAME")
    if not test_db or not re.fullmatch(r"[a-z][a-z0-9_]*_test", test_db) or len(test_db) > 63:
        raise RuntimeError("TEST_DB_NAME must explicitly name a disposable *_test database")
    if test_db == application.DB_NAME:
        raise RuntimeError("TEST_DB_NAME must differ from the effective application DB_NAME")
    os.environ["DB_NAME"] = test_db
    os.environ["SEED_ON_STARTUP"] = "true"
    get_settings.cache_clear()


@pytest.fixture
async def service_sessions():
    """Isolate service commits inside a disposable outer transaction."""
    from app.core.config import get_settings

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                yield async_sessionmaker(connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
