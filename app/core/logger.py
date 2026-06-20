"""Loguru-based structured logger setup for API and worker processes."""

import sys
from pathlib import Path

from loguru import logger

from app.core.config import get_settings


def configure_logger() -> None:
    """Configure console and file log sinks with environment-aware levels."""

    settings = get_settings()
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)

    logger.remove()

    # In development, default to debug-level console output for easier tracing.
    console_level = "DEBUG" if settings.app_env.lower() == "development" else settings.log_level
    file_level = settings.log_level if settings.app_env.lower() == "production" else "DEBUG"

    common_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{file}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )

    logger.add(sys.stderr, level=console_level, format=common_format, backtrace=True, diagnose=False)
    logger.add(
        log_dir / "app.log",
        level=file_level,
        format=common_format,
        rotation="10 MB",
        retention="14 days",
        compression="zip",
        enqueue=True,
        backtrace=True,
        diagnose=False,
    )


def get_logger():
    """Return the configured loguru logger instance."""

    return logger
