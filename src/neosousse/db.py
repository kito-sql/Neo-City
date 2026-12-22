"""Database connection helpers and SQL migration utilities."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from neosousse.config import SQL_DIR, get_settings

logger = logging.getLogger(__name__)


def get_dsn(role: str = "etl") -> str:
    """Resolve the connection DSN for a logical role (`superuser`, `admin`, `etl`, etc.)."""
    settings = get_settings()
    mapping = {
        "superuser": settings.superuser_dsn,
        "admin": settings.admin_dsn,
        "etl": settings.etl_dsn,
        "analyst": settings.analyst_dsn,
        "dashboard": settings.dashboard_dsn,
    }
    if role not in mapping:
        raise ValueError(f"Unknown DB role alias: {role!r}")
    return mapping[role]


def create_pool(role: str = "etl", min_size: int = 1, max_size: int = 4) -> ConnectionPool:
    """Create a psycopg connection pool for the requested role."""
    return ConnectionPool(conninfo=get_dsn(role), min_size=min_size, max_size=max_size, open=True)


@contextmanager
def get_connection(
    role: str = "etl",
    *,
    autocommit: bool = False,
    dict_rows: bool = False,
) -> Iterator[psycopg.Connection[Any]]:
    """Open a single psycopg connection with context-managed cleanup."""
    kwargs: dict[str, Any] = {"autocommit": autocommit}
    if dict_rows:
        kwargs["row_factory"] = dict_row
    conn = psycopg.connect(get_dsn(role), **kwargs)
    try:
        yield conn
    finally:
        conn.close()


def list_sql_migrations(sql_dir: Path = SQL_DIR) -> list[Path]:
    """Return ordered SQL migration files (`00_*.sql` .. `06_*.sql`)."""
    files = sorted(p for p in sql_dir.glob("*.sql") if p.name[:2].isdigit())
    if not files:
        raise FileNotFoundError(f"No numbered SQL files found in {sql_dir}")
    return files


def run_sql_file(conn: psycopg.Connection[Any], sql_path: Path) -> None:
    """Execute a SQL script file against the provided connection."""
    sql_text = sql_path.read_text(encoding="utf-8")
    logger.info("Applying SQL file %s (%d bytes)", sql_path.name, len(sql_text))
    conn.execute(sql_text)


def reset_schemas(conn: psycopg.Connection[Any]) -> None:
    """Drop project schemas cleanly for a fresh bootstrap (`--reset`)."""
    logger.warning("Dropping schemas smartcity and ops CASCADE")
    conn.execute("DROP SCHEMA IF EXISTS smartcity CASCADE;")
    conn.execute("DROP SCHEMA IF EXISTS ops CASCADE;")


def apply_migrations(sql_dir: Path = SQL_DIR, *, reset: bool = False) -> list[str]:
    """Apply numbered SQL migrations in order using the superuser role."""
    applied: list[str] = []
    files = list_sql_migrations(sql_dir)
    with get_connection("superuser", autocommit=True) as conn:
        if reset:
            reset_schemas(conn)
        for path in files:
            run_sql_file(conn, path)
            applied.append(path.name)
    return applied


def fetch_all_dicts(
    conn: psycopg.Connection[Any],
    query: str,
    params: tuple[Any, ...] | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run a query and return all rows as plain dictionaries."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        return list(cur.fetchall())


def fetch_scalar(
    conn: psycopg.Connection[Any],
    query: str,
    params: tuple[Any, ...] | dict[str, Any] | None = None,
) -> Any:
    """Run a query and return the first column of the first row."""
    with conn.cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return row[0] if row else None
