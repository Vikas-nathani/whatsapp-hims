"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings object sourced from .env and process env vars."""

    # WATI configuration
    wati_api_endpoint: str = Field(..., alias="WATI_API_ENDPOINT")
    wati_access_token: str = Field(..., alias="WATI_ACCESS_TOKEN")
    webhook_verify_token: str = Field(..., alias="WEBHOOK_VERIFY_TOKEN")

    # Redis configuration
    redis_host: str = Field(..., alias="REDIS_HOST")
    redis_port: int = Field(..., alias="REDIS_PORT")
    redis_password: str = Field(default="", alias="REDIS_PASSWORD")

    # MySQL configuration
    mysql_host: str = Field(..., alias="MYSQL_HOST")
    mysql_port: int = Field(..., alias="MYSQL_PORT")
    mysql_user: str = Field(..., alias="MYSQL_USER")
    mysql_password: str = Field(..., alias="MYSQL_PASSWORD")
    mysql_db: str = Field(..., alias="MYSQL_DB")

    # App configuration
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    hospital_name: str = Field(default="BluAd Hospital", alias="HOSPITAL_NAME")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def mysql_async_dsn(self) -> str:
        """Return SQLAlchemy async DSN for aiomysql."""

        return (
            f"mysql+aiomysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance for dependency-safe reuse."""

    return Settings()
