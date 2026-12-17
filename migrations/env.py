"""Alembic environment.

Connection resolution order:
1. `config.attributes["connection"]` (tests pass an open connection),
2. `-x database=<name>` / `-x env=<environment>` to target a specific database,
3. Settings admin URL for the selected DENIAL_AGENT_ENV.
Migrations always run as the admin (owner) role.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from denial_agent.config import load_settings
from denial_agent.persistence.models import ALL_SCHEMAS, Base

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    if type_ == "schema":
        return name in ALL_SCHEMAS
    return True


def _configure(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=_include_name,
        version_table_schema="public",
        compare_type=True,
        compare_server_default=True,
        transaction_per_migration=True,
    )


def run_migrations_offline() -> None:
    raise SystemExit("Offline (SQL script) migrations are not supported; run against a database.")


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()
        return

    x_args = context.get_x_argument(as_dictionary=True)
    settings = load_settings(x_args.get("env"))
    url = settings.database.url("admin", database=x_args.get("database"))
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as conn:
        _configure(conn)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
