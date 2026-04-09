"""
Integration test configuration.

These tests run against a live docker-compose stack. Start the stack with:
    docker-compose up -d

Then run the tests:
    cd tests && pip install -r requirements.txt && pytest -v

Environment variables (with defaults matching docker-compose.yml):
    GATEWAY_URL      http://localhost:8000
    AI_WORKER_URL    http://localhost:8001
    DATABASE_URL     postgresql+asyncpg://heartstamp:heartstamp@localhost:5432/heartstamp
"""

import asyncio
import os
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import AsyncClient

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://localhost:8000")
AI_WORKER_URL = os.getenv("AI_WORKER_URL", "http://localhost:8001")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://heartstamp:heartstamp@localhost:5432/heartstamp",
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TEST_IMAGE = FIXTURES_DIR / "test_image.png"


@pytest.fixture(scope="session")
def event_loop():
    """Use a single event loop for the whole test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def gateway_client():
    async with AsyncClient(base_url=GATEWAY_URL, timeout=30.0) as client:
        yield client


@pytest_asyncio.fixture(scope="session")
async def ai_worker_client():
    async with AsyncClient(base_url=AI_WORKER_URL, timeout=30.0) as client:
        yield client


@pytest_asyncio.fixture(scope="session")
async def db_engine():
    """Async SQLAlchemy engine pointing directly at the test database."""
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(DATABASE_URL, echo=False)
    yield engine
    await engine.dispose()
