"""Streamlit smoke and navigation tests for the redesigned Neo-Sousse 2030 dashboard."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_ENTRYPOINT = REPO_ROOT / "dashboard" / "app.py"
APP_PAGES = [
    ("overview", "app_pages/overview.py"),
    ("live-map", "app_pages/live_map.py"),
    ("sensors", "app_pages/sensors.py"),
    ("maintenance", "app_pages/maintenance.py"),
    ("fleet", "app_pages/fleet.py"),
    ("citizens", "app_pages/citizens.py"),
    ("analytics", "app_pages/analytics.py"),
    ("reports", "app_pages/reports.py"),
]


def _has_rendered_content(at: AppTest) -> bool:
    """Return True if the page rendered visible Streamlit elements."""
    return any(
        [
            len(at.html) > 0,
            len(at.markdown) > 0,
            len(at.dataframe) > 0,
            len(at.caption) > 0,
            len(at.title) > 0,
            len(at.header) > 0,
            len(at.subheader) > 0,
        ]
    )


def test_dashboard_overview_renders_cleanly(dashboard_dsn: str) -> None:  # noqa: ARG001
    """Main entrypoint renders Overview with zero exceptions or errors."""
    assert APP_ENTRYPOINT.is_file(), f"Missing entrypoint: {APP_ENTRYPOINT}"
    at = AppTest.from_file(str(APP_ENTRYPOINT), default_timeout=60)
    at.run()

    assert not at.exception, "Unhandled exception(s): " + "; ".join(
        f"{e.type}: {e.value}" for e in at.exception
    )
    assert not at.error, "st.error rendered: " + "; ".join(str(e.value) for e in at.error)
    assert _has_rendered_content(at), "Overview rendered empty content"


@pytest.mark.parametrize(("url_path", "rel_page"), APP_PAGES)
def test_dashboard_page_switches_without_errors(
    dashboard_dsn: str,  # noqa: ARG001
    url_path: str,
    rel_page: str,
) -> None:
    """Switching via st.navigation renders every page without exceptions or errors."""
    page_file = REPO_ROOT / "dashboard" / rel_page
    assert page_file.is_file(), f"Missing page file: {page_file}"

    at = AppTest.from_file(str(APP_ENTRYPOINT), default_timeout=60)
    at.run()
    at.switch_page(rel_page)
    at.run()

    assert not at.exception, f"Unhandled exception(s) in {url_path}: " + "; ".join(
        f"{e.type}: {e.value}" for e in at.exception
    )
    assert not at.error, f"st.error rendered in {url_path}: " + "; ".join(
        str(e.value) for e in at.error
    )
    assert _has_rendered_content(at), f"{url_path} rendered empty content"
