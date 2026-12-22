"""Streamlit smoke tests using streamlit.testing.v1.AppTest for app.py and all 7 pages."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_ENTRYPOINTS = [
    "dashboard/app.py",
    "dashboard/pages/1_Air_Quality_Map.py",
    "dashboard/pages/2_Sensors_Availability.py",
    "dashboard/pages/3_Maintenance_AI.py",
    "dashboard/pages/4_Citizens_Mobility.py",
    "dashboard/pages/5_Autonomous_Vehicles.py",
    "dashboard/pages/6_Sustainability_ETL_SQL.py",
    "dashboard/pages/7_Compliance_Reports.py",
]


def _has_rendered_content(at: AppTest) -> bool:
    """Return True if the page rendered any visible Streamlit elements."""
    return any(
        [
            len(at.title) > 0,
            len(at.header) > 0,
            len(at.subheader) > 0,
            len(at.markdown) > 0,
            len(at.metric) > 0,
            len(at.dataframe) > 0,
            len(at.table) > 0,
            len(at.caption) > 0,
            len(at.text) > 0,
        ]
    )


@pytest.mark.parametrize("rel_path", DASHBOARD_ENTRYPOINTS)
def test_dashboard_page_renders_without_errors(
    dashboard_dsn: str,  # noqa: ARG001 - ensures DSN exists before running page
    rel_path: str,
) -> None:
    """Execute each dashboard entrypoint via AppTest and assert zero exceptions."""
    script_path = REPO_ROOT / rel_path
    assert script_path.is_file(), f"Missing dashboard file: {script_path}"

    at = AppTest.from_file(str(script_path), default_timeout=60)
    at.run()

    assert not at.exception, f"Unhandled exception(s) in {rel_path}: " + "; ".join(
        f"{e.type}: {e.value}" for e in at.exception
    )
    assert not at.error, f"st.error rendered in {rel_path}: " + "; ".join(
        str(e.value) for e in at.error
    )
    assert _has_rendered_content(at), f"{rel_path} rendered empty content"
