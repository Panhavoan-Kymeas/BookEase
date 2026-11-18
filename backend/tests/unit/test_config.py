import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings

REQUIRED = {
    "database_url": "postgresql+psycopg://u:p@localhost/db",
    "redis_url": "redis://localhost:6379/0",
    "celery_broker_url": "redis://localhost:6379/1",
}
STRONG_SECRET = "x" * 48


def make_settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **{**REQUIRED, **overrides})  # type: ignore[arg-type]


@pytest.mark.parametrize("environment", [Environment.TEST, Environment.PRODUCTION])
@pytest.mark.parametrize("secret", ["change-me", "short-secret"])
def test_insecure_secret_rejected_outside_development(environment: Environment, secret: str):
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(environment=environment, secret_key=secret)


def test_insecure_secret_allowed_in_development():
    settings = make_settings(environment=Environment.DEVELOPMENT, secret_key="change-me")
    assert settings.environment is Environment.DEVELOPMENT


def test_strong_secret_accepted_in_production():
    settings = make_settings(environment=Environment.PRODUCTION, secret_key=STRONG_SECRET)
    assert settings.is_production


def test_secret_is_not_exposed_in_repr():
    settings = make_settings(secret_key=STRONG_SECRET)
    assert STRONG_SECRET not in repr(settings)


def test_list_settings_accept_comma_separated_values():
    settings = make_settings(cors_origins="http://a.test, http://b.test", trusted_proxies="")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]
    assert settings.trusted_proxies == []
