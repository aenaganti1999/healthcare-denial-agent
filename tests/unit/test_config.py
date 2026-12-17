"""Settings precedence: init kwargs > env vars > config/<env>.yaml > config/base.yaml."""

from __future__ import annotations

import os
from typing import Any

import pytest
from pydantic import ValidationError

from denial_agent.config import ENV_VAR, Settings, load_settings

pytestmark = pytest.mark.unit

STRONG_SECRET = "s" * 48  # no dev markers, >= 32 chars


@pytest.fixture(autouse=True)
def _hermetic_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop DENIAL_AGENT* variables so the developer's shell cannot influence results."""
    for name in [n for n in os.environ if n.startswith("DENIAL_AGENT")]:
        monkeypatch.delenv(name)


def _load(environment: str | None = "test", **overrides: Any) -> Settings:
    # `_env_file=None` keeps the developer's real .env out of the test.
    return load_settings(environment, _env_file=None, **overrides)


def test_environment_overlay_is_merged_over_base() -> None:
    settings = _load("test")

    assert settings.app.environment == "test"
    assert settings.database.name == "denial_agent_test"  # from test.yaml
    assert settings.database.pool_size == 3  # from test.yaml
    assert settings.database.port == 5433  # inherited from base.yaml
    assert settings.api.max_page_size == 200  # inherited from base.yaml


def test_env_var_overrides_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__PORT", "6543")
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__NAME", "override_test")
    monkeypatch.setenv("DENIAL_AGENT__LOGGING__LEVEL", "DEBUG")

    settings = _load("test")

    assert settings.database.port == 6543
    assert settings.database.name == "override_test"
    assert settings.logging.level == "DEBUG"
    assert settings.database.pool_size == 3  # untouched keys keep their YAML value


def test_init_kwargs_override_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__PORT", "6543")

    settings = _load("test", database={"port": 7000})

    assert settings.database.port == 7000


def test_env_var_selects_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_VAR, "test")

    assert _load(environment=None).database.name == "denial_agent_test"


def test_unknown_environment_is_rejected() -> None:
    with pytest.raises(ValueError, match="development\\|test\\|production"):
        _load("staging")


def test_secrets_come_from_env_and_are_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__APP_PASSWORD", "canary-pw-123")

    settings = _load("test")

    assert settings.database.app_password is not None
    assert settings.database.app_password.get_secret_value() == "canary-pw-123"
    assert "canary-pw-123" not in repr(settings)
    assert settings.database.url("app").password == "canary-pw-123"


def test_missing_role_password_fails_loudly() -> None:
    with pytest.raises(ValueError, match="DENIAL_AGENT__DATABASE__AGENT_RO_PASSWORD"):
        _load("test").database.url("agent_ro")


def test_production_rejects_placeholder_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENIAL_AGENT__AUTH__JWT_SECRET", "dev-only-insecure-secret-change-me-xxxxx")
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__ADMIN_PASSWORD", "dev-admin-change-me")
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__APP_PASSWORD", STRONG_SECRET)

    with pytest.raises(ValidationError, match="unsafe production configuration") as info:
        _load("production")

    message = str(info.value)
    assert "auth.jwt_secret" in message
    assert "database.admin_password" in message
    assert "database.app_password" not in message


def test_production_accepts_strong_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DENIAL_AGENT__AUTH__JWT_SECRET", STRONG_SECRET)
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__ADMIN_PASSWORD", STRONG_SECRET)
    monkeypatch.setenv("DENIAL_AGENT__DATABASE__APP_PASSWORD", STRONG_SECRET)

    settings = _load("production")

    assert settings.app.environment == "production"
    assert settings.auth.dev_tokens_enabled is False
