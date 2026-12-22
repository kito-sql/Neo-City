"""Shared pytest fixtures and helpers for Neo-Sousse 2030 verification tests."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import errors as pg_errors
from psycopg.rows import dict_row

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env", override=False)

# Constraint / trigger exceptions acceptable when asserting PostgreSQL rejects invalid data.
DATA_REJECTION_ERRORS: tuple[type[BaseException], ...] = (
    pg_errors.CheckViolation,
    pg_errors.UniqueViolation,
    pg_errors.ExclusionViolation,
    pg_errors.ForeignKeyViolation,
    pg_errors.NotNullViolation,
    pg_errors.RaiseException,
    pg_errors.IntegrityError,
)


def _resolve_dsn(*env_names: str) -> str | None:
    """Return the first non-empty DSN found among the candidate env var names."""
    for name in env_names:
        value = os.getenv(name)
        if value:
            return value
    return None


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def admin_dsn() -> str:
    dsn = _resolve_dsn("ADMIN_DATABASE_URL", "DATABASE_URL", "NEOSOUSSE_ADMIN_DSN")
    if not dsn:
        pytest.skip("Admin database DSN env var not set (check .env).")
    return dsn


@pytest.fixture(scope="session")
def etl_dsn() -> str:
    dsn = _resolve_dsn("ETL_DATABASE_URL", "NEOSOUSSE_ETL_DSN")
    if not dsn:
        pytest.skip("ETL database DSN env var not set (check .env).")
    return dsn


@pytest.fixture(scope="session")
def analyst_dsn() -> str:
    dsn = _resolve_dsn("ANALYST_DATABASE_URL", "NEOSOUSSE_ANALYST_DSN")
    if not dsn:
        pytest.skip("Analyst database DSN env var not set (check .env).")
    return dsn


@pytest.fixture(scope="session")
def dashboard_dsn() -> str:
    dsn = _resolve_dsn("DASHBOARD_DATABASE_URL", "NEOSOUSSE_DASHBOARD_DSN")
    if not dsn:
        pytest.skip("Dashboard database DSN env var not set (check .env).")
    return dsn


@pytest.fixture()
def admin_conn(admin_dsn: str) -> Iterator[psycopg.Connection[Any]]:
    """Admin connection wrapped in an explicit transaction that is ALWAYS rolled back.

    Starting BEGIN up front ensures nested ``with conn.transaction():`` blocks
    in tests always create SAVEPOINTs rather than top-level transactions that
    would auto-COMMIT on exit.
    """
    conn = psycopg.connect(admin_dsn, autocommit=False)
    conn.execute("BEGIN")
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture()
def admin_dict_conn(admin_dsn: str) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Read-only style dict_row admin connection, always rolled back."""
    conn = psycopg.connect(admin_dsn, autocommit=False, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture()
def analyst_conn(analyst_dsn: str) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Connection authenticated as role_analyst (ns_analyst)."""
    conn = psycopg.connect(analyst_dsn, autocommit=True, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def dashboard_conn(dashboard_dsn: str) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Connection authenticated as role_dashboard (ns_dashboard)."""
    conn = psycopg.connect(dashboard_dsn, autocommit=True, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def assert_pg_rejects(
    conn: psycopg.Connection[Any],
    expected: type[BaseException] | tuple[type[BaseException], ...] = DATA_REJECTION_ERRORS,
    *,
    check_deferred: bool = False,
) -> Iterator[None]:
    """Execute SQL inside a SAVEPOINT and assert PostgreSQL rejects it.

    When check_deferred=True, runs ``SET CONSTRAINTS ALL IMMEDIATE`` before
    exiting the savepoint so DEFERRABLE INITIALLY DEFERRED constraint triggers
    are enforced immediately without committing to the live database.
    """
    with pytest.raises(expected):
        with conn.transaction():
            yield
            if check_deferred:
                with conn.cursor() as cur:
                    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def run_in_savepoint(
    conn: psycopg.Connection[Any],
    fn: Callable[[psycopg.Cursor[Any]], Any],
    *,
    check_deferred: bool = False,
) -> Any:
    """Execute a positive test inside a savepoint and flush deferred checks."""
    with conn.transaction():
        with conn.cursor() as cur:
            result = fn(cur)
            if check_deferred:
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            return result
