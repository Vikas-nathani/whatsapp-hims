"""Utility script to initialize database tables for local/dev setups."""

import asyncio

from app.core.logger import configure_logger, get_logger
from app.services.mysql_client import mysql_client

configure_logger()
log = get_logger()


async def main() -> None:
    """Connect to database and create tables from metadata."""

    try:
        await mysql_client.connect()
        await mysql_client.create_tables()
        log.info("Database setup completed")
    except Exception as exc:  # pylint: disable=broad-except
        log.exception("Database setup failed: {}", exc)
        raise
    finally:
        await mysql_client.close()


if __name__ == "__main__":
    asyncio.run(main())
