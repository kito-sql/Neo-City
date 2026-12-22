"""RBAC least-privilege and citizen PII privacy isolation tests (Law 2004-63 / INPDP)."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

import psycopg
import pytest
from psycopg import errors as pg_errors

PII_COLUMNS = ("first_name", "last_name", "address", "phone", "email")
EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_REGEX = re.compile(r"(?:\+216[\s.-]?\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|\b[24579]\d{7}\b)")


@pytest.mark.parametrize("role_fixture", ["analyst_conn", "dashboard_conn"])
@pytest.mark.parametrize("pii_col", PII_COLUMNS)
def test_direct_select_citizen_pii_denied(
    request: pytest.FixtureRequest,
    role_fixture: str,
    pii_col: str,
) -> None:
    """Direct SELECT of any citizen PII column must raise InsufficientPrivilege."""
    conn: psycopg.Connection[dict[str, Any]] = request.getfixturevalue(role_fixture)
    with pytest.raises(pg_errors.InsufficientPrivilege):
        with conn.cursor() as cur:
            cur.execute(f"SELECT {pii_col} FROM smartcity.citizen LIMIT 1")


@pytest.mark.parametrize("role_fixture", ["analyst_conn", "dashboard_conn"])
def test_direct_select_star_citizen_denied(
    request: pytest.FixtureRequest,
    role_fixture: str,
) -> None:
    """SELECT * FROM smartcity.citizen must raise InsufficientPrivilege."""
    conn: psycopg.Connection[dict[str, Any]] = request.getfixturevalue(role_fixture)
    with pytest.raises(pg_errors.InsufficientPrivilege):
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM smartcity.citizen LIMIT 1")


@pytest.mark.parametrize("role_fixture", ["analyst_conn", "dashboard_conn"])
def test_write_privileges_denied(
    request: pytest.FixtureRequest,
    role_fixture: str,
) -> None:
    """Read-only analytical/dashboard roles cannot mutate core tables."""
    conn: psycopg.Connection[dict[str, Any]] = request.getfixturevalue(role_fixture)
    with pytest.raises(pg_errors.InsufficientPrivilege):
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM smartcity.sensor "
                "WHERE sensor_id = '00000000-0000-0000-0000-000000000000'::uuid"
            )


@pytest.mark.parametrize("role_fixture", ["analyst_conn", "dashboard_conn"])
@pytest.mark.parametrize(
    "view_name",
    [
        "smartcity.v_citizen_public_profile",
        "smartcity.v_q3_top_eco_citizens",
        "smartcity.v_citizen_engagement_score",
    ],
)
def test_pseudonymized_views_succeed_without_pii(
    request: pytest.FixtureRequest,
    role_fixture: str,
    view_name: str,
) -> None:
    """Pseudonymized citizen views must be readable and free of email/phone PII patterns."""
    conn: psycopg.Connection[dict[str, Any]] = request.getfixturevalue(role_fixture)
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {view_name} LIMIT 100")
        rows = cur.fetchall()

    assert rows, f"{view_name} returned no rows for {role_fixture}"
    col_names_lower = {k.lower() for k in rows[0].keys()}
    leaked_cols = col_names_lower.intersection(PII_COLUMNS)
    assert not leaked_cols, f"PII columns exposed in {view_name}: {leaked_cols}"

    for row in rows:
        for col, val in row.items():
            if val is None:
                continue
            text = str(val)
            assert not EMAIL_REGEX.search(text), (
                f"Email-like PII pattern leaked in {view_name}.{col}: {text!r}"
            )
            if isinstance(val, UUID):
                continue
            assert not PHONE_REGEX.search(text), (
                f"Phone-like PII pattern leaked in {view_name}.{col}: {text!r}"
            )


@pytest.mark.parametrize("role_fixture", ["analyst_conn", "dashboard_conn"])
def test_provenance_view_accessible_without_pii(
    request: pytest.FixtureRequest,
    role_fixture: str,
) -> None:
    """ops.v_data_provenance_summary and ops.etl_run are readable with zero PII."""
    conn: psycopg.Connection[dict[str, Any]] = request.getfixturevalue(role_fixture)
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM ops.v_data_provenance_summary")
        rows = cur.fetchall()
        cur.execute("SELECT source_kind, source_url, source_note FROM ops.etl_run LIMIT 5")
        run_rows = cur.fetchall()

    assert len(rows) >= 5, f"Expected >= 5 provenance rows, got {len(rows)}"
    assert run_rows
    col_names_lower = {k.lower() for k in rows[0].keys()}
    assert not col_names_lower.intersection(PII_COLUMNS)
