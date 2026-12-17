"""Database bootstrap: create databases and least-privilege login roles.

Runs as the admin (superuser) role. Idempotent. Identifiers and password literals are composed
with psycopg.sql (never string formatting). Schema objects, grants and RLS are created by
Alembic migrations, not here.

    python -m denial_agent.persistence.bootstrap                 # dev database
    python -m denial_agent.persistence.bootstrap --env test --recreate   # disposable test DB
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

import psycopg
from psycopg import sql

from denial_agent.config import DatabaseSettings, DbRole, load_settings
from denial_agent.observability.logging import configure_logging, get_logger

log = get_logger("persistence.bootstrap")

LOGIN_ROLES: tuple[DbRole, ...] = ("app", "agent_ro", "eval")


class UnsafeDatabaseOperationError(RuntimeError):
    pass


def is_disposable_database(name: str) -> bool:
    """Only databases explicitly named as test databases may be dropped by tooling."""
    return name.endswith("_test") or "_test_" in name


def _admin_connection(settings: DatabaseSettings) -> psycopg.Connection[Any]:
    return psycopg.connect(**settings.libpq_kwargs("admin", database="postgres"), autocommit=True)


def ensure_login_roles(settings: DatabaseSettings) -> None:
    with _admin_connection(settings) as conn:
        for role in LOGIN_ROLES:
            user, password = settings.credentials(role)
            if password is None:
                raise ValueError(f"password for database role '{role}' is not configured")
            exists = conn.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (user,)
            ).fetchone()
            verb = sql.SQL("ALTER ROLE") if exists else sql.SQL("CREATE ROLE")
            conn.execute(
                sql.SQL(
                    "{} {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD {}"
                ).format(verb, sql.Identifier(user), sql.Literal(password.get_secret_value()))
            )
            log.info("db_role_ensured", role=user, created=not exists)


def ensure_database(settings: DatabaseSettings, name: str, *, recreate: bool = False) -> None:
    if recreate and not is_disposable_database(name):
        raise UnsafeDatabaseOperationError(f"refusing to drop non-test database {name!r}")
    with _admin_connection(settings) as conn:
        if recreate:
            conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (name,),
            )
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))
            log.info("db_dropped", database=name)
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if not exists:
            conn.execute(
                sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(name), sql.Identifier(settings.admin_user)
                )
            )
            log.info("db_created", database=name)
        conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
        for role in LOGIN_ROLES:
            user, _ = settings.credentials(role)
            conn.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(name), sql.Identifier(user)
                )
            )


def drop_database(settings: DatabaseSettings, name: str) -> None:
    if not is_disposable_database(name):
        raise UnsafeDatabaseOperationError(f"refusing to drop non-test database {name!r}")
    with _admin_connection(settings) as conn:
        conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))


def bootstrap(settings: DatabaseSettings, *, database: str | None = None,
              recreate: bool = False) -> str:
    name = database or settings.name
    ensure_login_roles(settings)
    ensure_database(settings, name, recreate=recreate)
    return name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--env", choices=["development", "test", "production"], default=None)
    parser.add_argument("--database", help="override database name")
    parser.add_argument("--recreate", action="store_true",
                        help="drop and recreate (only allowed for *_test databases)")
    args = parser.parse_args(argv)
    settings = load_settings(args.env)
    configure_logging(settings.logging.level, json_output=settings.logging.json_output)
    try:
        name = bootstrap(settings.database, database=args.database, recreate=args.recreate)
    except (UnsafeDatabaseOperationError, ValueError, psycopg.OperationalError) as exc:
        log.error("bootstrap_failed", error_category=type(exc).__name__, detail=str(exc))
        return 1
    log.info("bootstrap_complete", database=name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
