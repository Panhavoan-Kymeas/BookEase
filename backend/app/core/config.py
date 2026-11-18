"""Application settings, loaded from environment variables (and `.env` in development)."""

from enum import StrEnum
from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_SECRETS = {"", "change-me", "changeme", "secret"}
_MIN_SECRET_LENGTH = 32


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Environment = Environment.DEVELOPMENT
    app_name: str = "BookEase API"
    log_level: str = "INFO"

    # Security
    secret_key: SecretStr
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_ttl_days: int = Field(default=14, ge=1, le=90)
    refresh_cookie_secure: bool = True

    # Infrastructure
    database_url: str
    test_database_url: str | None = None
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    redis_url: str
    redis_socket_timeout_seconds: float = 0.5
    celery_broker_url: str

    # Email
    email_backend: str = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "no-reply@bookease.local"
    # Links in emails point here (the SPA).
    frontend_url: str = "http://localhost:5173"
    # Hand notifications to Celery after commit; disabled in tests (they call deliver() directly).
    notifications_dispatch_enabled: bool = True

    # HTTP
    # Comma-separated in the environment, e.g. CORS_ORIGINS=http://a.test,http://b.test
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    trusted_proxies: Annotated[list[str], NoDecode] = Field(default_factory=list)
    rate_limit_enabled: bool = True
    cache_enabled: bool = True

    @field_validator("cors_origins", "trusted_proxies", mode="before")
    @classmethod
    def _split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @model_validator(mode="after")
    def _validate_secret_key(self) -> "Settings":
        secret = self.secret_key.get_secret_value()
        insecure = secret.lower() in _INSECURE_SECRETS or len(secret) < _MIN_SECRET_LENGTH
        if insecure and self.environment is not Environment.DEVELOPMENT:
            raise ValueError(
                f"SECRET_KEY must be a random value of at least {_MIN_SECRET_LENGTH} characters "
                f"outside development (environment={self.environment})."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
