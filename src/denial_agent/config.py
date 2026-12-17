"""Application settings.

Precedence (highest first): explicit init kwargs > environment variables > .env file >
config/<env>.yaml > config/base.yaml > field defaults.

The environment overlay is selected by DENIAL_AGENT_ENV (development | test | production).
Secrets (passwords, JWT secret) are read only from the environment / .env and held as SecretStr.
"""

from __future__ import annotations

import os
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)
from sqlalchemy.engine import URL

EnvironmentName = Literal["development", "test", "production"]
DbRole = Literal["admin", "app", "agent_ro", "eval"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_VAR = "DENIAL_AGENT_ENV"
_DEV_SECRET_MARKERS = ("dev-only", "change-me")

_env_override: ContextVar[str | None] = ContextVar("denial_agent_env_override", default=None)


def config_dir() -> Path:
    return Path(os.environ.get("DENIAL_AGENT_CONFIG_DIR", PROJECT_ROOT / "config"))


def selected_environment() -> str:
    override = _env_override.get()
    if override:
        return override
    if value := os.environ.get(ENV_VAR):
        return value
    dotenv_value = dotenv_values(PROJECT_ROOT / ".env").get(ENV_VAR)
    return dotenv_value or "development"


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"config file {path} must contain a mapping")
    return loaded


class LayeredYamlSource(PydanticBaseSettingsSource):
    """Loads config/base.yaml deep-merged with config/<env>.yaml."""

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False  # unused: __call__ returns the whole mapping

    def __call__(self) -> dict[str, Any]:
        directory = config_dir()
        env_name = selected_environment()
        if env_name not in ("development", "test", "production"):
            raise ValueError(f"{ENV_VAR} must be development|test|production, got {env_name!r}")
        merged = _deep_merge(
            _read_yaml(directory / "base.yaml"), _read_yaml(directory / f"{env_name}.yaml")
        )
        merged.setdefault("app", {})["environment"] = env_name
        return merged


class AppSettings(BaseModel):
    name: str = "denial-agent"
    environment: EnvironmentName = "development"
    debug: bool = False


class LoggingSettings(BaseModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    json_output: bool = Field(default=True, alias="json")

    model_config = {"populate_by_name": True}


class ApiSettings(BaseModel):
    cors_origins: list[str] = Field(default_factory=list)
    max_request_bytes: int = Field(default=1_048_576, gt=0)
    default_page_size: int = Field(default=50, ge=1)
    max_page_size: int = Field(default=200, ge=1)


class DatabaseSettings(BaseModel):
    host: str = "localhost"
    port: int = 5433
    name: str = "denial_agent"
    admin_user: str = "da_admin"
    admin_password: SecretStr | None = None
    app_user: str = "da_app"
    app_password: SecretStr | None = None
    agent_ro_user: str = "da_agent_ro"
    agent_ro_password: SecretStr | None = None
    eval_user: str = "da_eval"
    eval_password: SecretStr | None = None
    pool_size: int = Field(default=5, ge=1)
    max_overflow: int = Field(default=5, ge=0)
    pool_timeout_s: float = Field(default=10, gt=0)
    pool_recycle_s: int = Field(default=1800, gt=0)
    connect_timeout_s: int = Field(default=5, gt=0)
    statement_timeout_ms: int = Field(default=15_000, gt=0)

    def credentials(self, role: DbRole) -> tuple[str, SecretStr | None]:
        return {
            "admin": (self.admin_user, self.admin_password),
            "app": (self.app_user, self.app_password),
            "agent_ro": (self.agent_ro_user, self.agent_ro_password),
            "eval": (self.eval_user, self.eval_password),
        }[role]

    def url(self, role: DbRole, *, driver: str = "psycopg", database: str | None = None) -> URL:
        """SQLAlchemy URL for a DB role. `psycopg` works for both sync and async engines."""
        user, password = self.credentials(role)
        if password is None:
            env_key = f"DENIAL_AGENT__DATABASE__{role.upper()}_PASSWORD"
            raise ValueError(f"database password for role '{role}' is not configured ({env_key})")
        return URL.create(
            drivername=f"postgresql+{driver}",
            username=user,
            password=password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=database or self.name,
        )

    def libpq_kwargs(self, role: DbRole, *, database: str | None = None) -> dict[str, Any]:
        """Keyword arguments for psycopg.connect (no URL string assembly)."""
        user, password = self.credentials(role)
        if password is None:
            raise ValueError(f"database password for role '{role}' is not configured")
        return {
            "host": self.host,
            "port": self.port,
            "dbname": database or self.name,
            "user": user,
            "password": password.get_secret_value(),
            "connect_timeout": self.connect_timeout_s,
        }


class AuthSettings(BaseModel):
    jwt_secret: SecretStr | None = None
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "denial-agent-local"
    jwt_audience: str = "denial-agent-api"
    access_token_ttl_s: int = Field(default=3600, gt=0, le=86_400)
    dev_tokens_enabled: bool = False


class SyntheticSettings(BaseModel):
    output_dir: Path = Path("data/synthetic")
    policies_dir: Path = Path("data/policies/generated")
    default_seed: int = 42

    def resolve(self, path: Path) -> Path:
        return path if path.is_absolute() else PROJECT_ROOT / path


class Settings(BaseSettings):
    app: AppSettings = Field(default_factory=AppSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    synthetic: SyntheticSettings = Field(default_factory=SyntheticSettings)

    model_config = SettingsConfigDict(
        env_prefix="DENIAL_AGENT__",
        env_nested_delimiter="__",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            LayeredYamlSource(settings_cls),
            file_secret_settings,
        )

    @model_validator(mode="after")
    def _production_guardrails(self) -> Settings:
        if self.app.environment != "production":
            return self
        problems: list[str] = []
        if self.auth.dev_tokens_enabled:
            problems.append("auth.dev_tokens_enabled must be false in production")
        secret = self.auth.jwt_secret.get_secret_value() if self.auth.jwt_secret else ""
        if len(secret) < 32 or any(marker in secret for marker in _DEV_SECRET_MARKERS):
            problems.append("auth.jwt_secret must be a non-placeholder secret of >= 32 chars")
        if self.app.debug:
            problems.append("app.debug must be false in production")
        if "*" in self.api.cors_origins:
            problems.append("api.cors_origins must not contain '*' in production")
        for role in ("admin", "app"):
            _, password = self.database.credentials(role)  # type: ignore[arg-type]
            value = password.get_secret_value() if password else ""
            if not value or any(marker in value for marker in _DEV_SECRET_MARKERS):
                problems.append(f"database.{role}_password must be set to a non-placeholder value")
        if problems:
            raise ValueError("unsafe production configuration: " + "; ".join(problems))
        return self


def load_settings(environment: str | None = None, **overrides: Any) -> Settings:
    """Build Settings, optionally forcing the YAML overlay (used by tests and CLIs)."""
    token = _env_override.set(environment)
    try:
        return Settings(**overrides)
    finally:
        _env_override.reset(token)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
