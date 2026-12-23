"""Neo-Sousse 2030 — multipage Streamlit entrypoint (st.navigation)."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

_DASH_DIR = Path(__file__).resolve().parent
if str(_DASH_DIR) not in sys.path:
    sys.path.insert(0, str(_DASH_DIR))

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(layout="wide", initial_sidebar_state="expanded")

_LOGO_PATH = _DASH_DIR / "assets" / "logo.svg"
_ICON_PATH = _DASH_DIR / "assets" / "logo_icon.svg"
st.logo(str(_LOGO_PATH), size="large", icon_image=str(_ICON_PATH))

style.inject_global_css()

PAGE_META: dict[str, tuple[str, str, bool]] = {
    # url_path -> (heading, subtitle, uses_global_filters)
    "": (
        "City overview",
        "Air quality, sensor uptime, recent events, and fleet status across Sousse.",
        True,
    ),
    "overview": (
        "City overview",
        "Air quality, sensor uptime, recent events, and fleet status across Sousse.",
        True,
    ),
    "live-map": (
        "Air quality map",
        "Spatial pollutant distribution, hourly trends, and district rankings (Q1).",
        True,
    ),
    "sensors": (
        "Sensor network",
        "Time-weighted SLA availability compared with point-in-time snapshots (Q2).",
        True,
    ),
    "maintenance": (
        "Maintenance and AI",
        "Predictive savings, reliability metrics, and AI validation audit (Q4, I2, I3).",
        True,
    ),
    "fleet": (
        "Autonomous fleet",
        "Corridor CO2 savings, vehicle positions, and route prioritization (Q5, I5).",
        True,
    ),
    "citizens": (
        "Citizens and mobility",
        "Pseudonymized, consented eco-engagement and consultation trends (Q3).",
        True,
    ),
    "analytics": (
        "Analytics and ETL",
        "Sustainability index (I6), lag correlation (I1), anomalies (I4), ETL, and SQL.",
        True,
    ),
    "reports": (
        "Reports and compliance",
        "Data provenance, RBAC privilege audit, EN 13306 terms, and daily air reports.",
        False,
    ),
}

pages = {
    "": [
        st.Page(
            str(_DASH_DIR / "app_pages" / "overview.py"),
            title="Overview",
            icon=":material/home:",
            url_path="overview",
            default=True,
            help="City overview: core metrics, air quality map, trend chart, and status tables.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "live_map.py"),
            title="Live map",
            icon=":material/location_on:",
            url_path="live-map",
            help="Q1 spatial air quality map, hourly pollutant curves, and district ranking.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "sensors.py"),
            title="Sensors",
            icon=":material/sensors:",
            url_path="sensors",
            help="Q2 time-weighted SLA availability, breakdown, and status history.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "maintenance.py"),
            title="Maintenance",
            icon=":material/build:",
            url_path="maintenance",
            help="Q4 predictive savings, I2 reliability ROI, and I3 AI validation audit.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "fleet.py"),
            title="Fleet",
            icon=":material/directions_car:",
            url_path="fleet",
            help="Q5 corridor CO2 savings, live GPS positions, and I5 route prioritization.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "citizens.py"),
            title="Citizens",
            icon=":material/groups:",
            url_path="citizens",
            help="Q3 pseudonymized eco-citizens, mobility preferences, and consultations.",
        ),
        st.Page(
            str(_DASH_DIR / "app_pages" / "analytics.py"),
            title="Analytics",
            icon=":material/bar_chart:",
            url_path="analytics",
            help="I6 index, I1 lag heatmap, I4 anomalies, ETL quarantine, and SQL explorer.",
        ),
    ],
    "System": [
        st.Page(
            str(_DASH_DIR / "app_pages" / "reports.py"),
            title="Reports",
            icon=":material/description:",
            url_path="reports",
            help="Data provenance, Law 2004-63 RBAC audit, EN 13306 terms, and daily reports.",
        ),
    ],
}

current_page = st.navigation(pages, position="sidebar")

# ---------------------------------------------------------------------------
# Global DB guard (covers all 8 pages)
# ---------------------------------------------------------------------------
try:
    identity = db.get_db_identity()
    districts_df = db.get_districts()
    min_ts, max_ts = db.get_reference_time_bounds()
except Exception as exc:
    st.error(
        f"Database connection failed: {exc}",
        title="Unable to connect to Neo-Sousse database",
        icon=":material/database:",
    )
    st.caption(
        "Ensure Docker container `neosousse-db` is running and `DASHBOARD_DATABASE_URL` "
        "is set in `.env`."
    )
    st.stop()

all_district_names = districts_df["name"].tolist() if not districts_df.empty else []
min_date = min_ts.date()
max_date_bound = max(max_ts.date(), datetime.now(db.TUNIS_TZ).date())

if "ns_window_label" not in st.session_state:
    st.session_state["ns_window_label"] = "Last 24 hours"
elif st.session_state["ns_window_label"] not in db.WINDOW_OPTIONS:
    st.session_state["ns_window_label"] = "Last 24 hours"

if "ns_selected_districts" not in st.session_state:
    st.session_state["ns_selected_districts"] = all_district_names
else:
    valid_d = [n for n in st.session_state["ns_selected_districts"] if n in all_district_names]
    st.session_state["ns_selected_districts"] = valid_d or all_district_names

if "ns_ref_date" not in st.session_state:
    st.session_state["ns_ref_date"] = max_ts.date()
else:
    cur_d = st.session_state["ns_ref_date"]
    if cur_d < min_date:
        st.session_state["ns_ref_date"] = min_date
    elif cur_d > max_date_bound:
        st.session_state["ns_ref_date"] = max_date_bound


def _reset_filters() -> None:
    st.session_state["ns_selected_districts"] = all_district_names
    st.session_state["ns_ref_date"] = max_ts.date()
    st.session_state["ns_window_label"] = "Last 24 hours"


def _refresh_data() -> None:
    db.clear_all_caches()


heading_title, heading_sub, uses_filters = PAGE_META.get(
    current_page.url_path, (current_page.title, "", True)
)

# ---------------------------------------------------------------------------
# Minimal header bar: show filters ONLY on pages that actually consume them
# ---------------------------------------------------------------------------
if uses_filters:
    hdr_left, hdr_right = st.columns([1.65, 1.0], vertical_alignment="center")
    with hdr_left:
        style.render_page_heading(heading_title, heading_sub)
    with hdr_right:
        with st.container(
            horizontal=True, horizontal_alignment="right", vertical_alignment="center"
        ):
            window_label = st.selectbox(
                "Time window",
                options=list(db.WINDOW_OPTIONS.keys()),
                key="ns_window_label",
                label_visibility="collapsed",
                bind="query-params",
                width=152,
            )
            with st.popover(
                "Filters",
                icon=":material/tune:",
                help="Filter districts, adjust reference date, or refresh cached queries.",
            ):
                st.multiselect(
                    "Districts",
                    options=all_district_names,
                    key="ns_selected_districts",
                    placeholder="All districts",
                    help="Leave empty or select all to include every district.",
                )
                st.date_input(
                    "Reference date (Africa/Tunis)",
                    min_value=min_date,
                    max_value=max_date_bound,
                    key="ns_ref_date",
                    help="Anchor date for rolling lookback windows.",
                )
                b1, b2 = st.columns(2)
                with b1:
                    st.button(
                        "Refresh",
                        icon=":material/refresh:",
                        on_click=_refresh_data,
                        width="stretch",
                        key="btn_refresh_cache",
                    )
                with b2:
                    st.button(
                        "Reset",
                        icon=":material/restart_alt:",
                        on_click=_reset_filters,
                        width="stretch",
                        key="btn_reset_filters",
                    )
else:
    style.render_page_heading(heading_title, heading_sub)
    window_label = st.session_state["ns_window_label"]

filters = db.resolve_global_filters(
    selected_names=st.session_state.get("ns_selected_districts"),
    ref_date=st.session_state.get("ns_ref_date"),
    window_label=window_label,
    districts_df=districts_df,
    max_ts=max_ts,
)

if uses_filters and (
    not filters.is_all_districts or st.session_state["ns_ref_date"] != max_ts.date()
):
    d_lbl = "All districts" if filters.is_all_districts else ", ".join(filters.district_names)
    end_str = filters.ref_ts.astimezone(db.TUNIS_TZ).strftime("%Y-%m-%d %H:%M")
    st.caption(f"Scope: {d_lbl}, ending {end_str} (Africa/Tunis)")

prov_df = db.get_data_provenance_summary()
st.session_state["ns_active_filters"] = filters
st.session_state["ns_db_identity"] = identity
st.session_state["ns_districts_df"] = districts_df
st.session_state["ns_prov_df"] = prov_df
st.session_state["ns_max_ts"] = max_ts

style.render_sidebar_footer(identity.get("db_user"), max_ts.strftime("%Y-%m-%d %H:%M"))

current_page.run()
