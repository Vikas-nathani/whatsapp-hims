"""Shared pytest fixtures for async API and service tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def infra_mocks(monkeypatch):
    """Mock app lifespan dependencies for API tests."""

    mysql = SimpleNamespace(connect=AsyncMock(), close=AsyncMock(), ping=AsyncMock(return_value=True))
    redis = SimpleNamespace(connect=AsyncMock(), close=AsyncMock(), ping=AsyncMock(return_value=True))
    start_scheduler = AsyncMock()
    stop_scheduler = MagicMock()

    monkeypatch.setattr("app.main.mysql_client", mysql)
    monkeypatch.setattr("app.main.redis_client", redis)
    monkeypatch.setattr("app.main.start_scheduler", start_scheduler)
    monkeypatch.setattr("app.main.stop_scheduler", stop_scheduler)

    return {
        "mysql": mysql,
        "redis": redis,
        "start_scheduler": start_scheduler,
        "stop_scheduler": stop_scheduler,
    }


@pytest.fixture
async def async_client(infra_mocks):
    """Provide an async HTTP client bound to the FastAPI app."""

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.fixture
def mock_db_and_redis():
    """Reusable DB/Redis mock fixture for flow-level unit tests."""

    mysql = SimpleNamespace()
    redis = SimpleNamespace()
    return {"mysql": mysql, "redis": redis}
