"""FastAPI dependency providers for shared service clients."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.mysql_client import mysql_client
from app.services.redis_client import redis_client


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session for request-scoped DB operations."""

    async with mysql_client.get_session() as session:
        yield session


def get_redis_client():
    """Return the initialized Redis client wrapper."""

    return redis_client
