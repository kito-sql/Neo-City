"""Page 2 — Sensor Fleet Availability & SLA Uptime Analytics (Q2)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Sensors Availability | Neo-Sousse 2030",
    page_icon="📡",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Sensors Availability (Q2)",
    "True time-weighted SLA uptime from non-overlapping status intervals compared against "
    "point-in-time snapshots.",
    meta="Source function: smartcity.fn_q2_sensor_availability",
)
style.render_provenance_strip(db.get_data_provenance_summary())

q2_df = db.get_q2_sensor_availability(filters.start_ts, filters.ref_ts)
if not q2_df.empty and filters.district_ids:
    q2_df = q2_df[q2_df["district_id"].isin(filters.district_ids)]

sensors_df = db.get_sensors_current(filters.district_ids)

total_sensors = int(sensors_df.shape[0]) if not sensors_df.empty else 0
active_now = int((sensors_df["current_status"] == "active").sum()) if not sensors_df.empty else 0
maint_now = (
    int((sensors_df["current_status"] == "maintenance").sum()) if not sensors_df.empty else 0
)
oos_now = (
    int((sensors_df["current_status"] == "out_of_service").sum()) if not sensors_df.empty else 0
)

sla_weighted = (
    float(q2_df["active_hours"].sum() / q2_df["total_monitored_hours"].sum() * 100.0)
    if not q2_df.empty and q2_df["total_monitored_hours"].sum() > 0
    else None
)
snap_weighted = (
    float(q2_df["snapshot_active_sensors"].sum() / q2_df["total_sensors"].sum() * 100.0)
    if not q2_df.empty and q2_df["total_sensors"].sum() > 0
    else None
)
muni_count = int((sensors_df["owner_type"] == "municipality").sum()) if not sensors_df.empty else 0
priv_count = int((sensors_df["owner_type"] == "private").sum()) if not sensors_df.empty else 0

style.render_kpi_row(
    [
        {
            "label": "Time-Weighted SLA Uptime",
            "value": style.fmt_pct(sla_weighted, 2),
            "delta": filters.window_label,
            "delta_tone": "good" if (sla_weighted or 0) >= 85 else "warn",
        },
        {
            "label": "Snapshot Availability",
            "value": style.fmt_pct(snap_weighted, 2),
            "delta": f"{active_now}/{total_sensors} active now",
        },
        {
            "label": "Maint. / Out of Service",
            "value": f"{maint_now} / {oos_now}",
            "delta": "Open intervals now",
            "delta_tone": "warn" if (maint_now + oos_now) > 0 else "good",
        },
        {
            "label": "Municipal / Private",
            "value": f"{muni_count} / {priv_count}",
            "delta": "Sensor ownership split",
        },
    ]
)

# ---------------------------------------------------------------------------
# Primary Chart: SLA vs Snapshot + Single Toggle Breakdown
# ---------------------------------------------------------------------------
col_l, col_r = st.columns([1.25, 1.0])

with col_l:
    style.render_section("SLA Time-Weighted Uptime vs Snapshot")
    if q2_df.empty:
        style.render_empty_state("No sensor availability metrics returned.")
    else:
        fig_sla = go.Figure()
        fig_sla.add_trace(
            go.Bar(
                name="SLA Uptime (%)",
                x=q2_df["district_name"],
                y=q2_df["sla_availability_pct"],
                marker_color=style.PALETTE["teal"],
                text=q2_df["sla_availability_pct"].apply(
                    lambda v: f"{v:.1f}%" if pd.notna(v) else "—"
                ),
                textposition="outside",
            )
        )
        fig_sla.add_trace(
            go.Bar(
                name="Snapshot (%)",
                x=q2_df["district_name"],
                y=q2_df["snapshot_availability_pct"],
                marker_color=style.PALETTE["steel"],
                text=q2_df["snapshot_availability_pct"].apply(
                    lambda v: f"{v:.1f}%" if pd.notna(v) else "—"
                ),
                textposition="outside",
            )
        )
        fig_sla.update_layout(barmode="group")
        style.apply_plotly_theme(fig_sla, height=330, yaxis_title="Availability (%)")
        fig_sla.update_yaxes(range=[0, 114])
        st.plotly_chart(fig_sla, width="stretch")

with col_r:
    style.render_section("Status Breakdown")
    group_dim = st.radio(
        "Group by", options=["Sensor Type", "Owner"], horizontal=True, label_visibility="collapsed"
    )
    if sensors_df.empty:
        style.render_empty_state("No sensors found.")
    else:
        col_key = "sensor_type_label" if group_dim == "Sensor Type" else "owner_name"
        grouped = (
            sensors_df.groupby([col_key, "current_status"]).size().reset_index(name="sensor_count")
        )
        fig_grp = px.bar(
            grouped,
            x=col_key,
            y="sensor_count",
            color="current_status",
            color_discrete_map=style.STATUS_COLORS,
            barmode="stack",
            labels={col_key: group_dim, "sensor_count": "Sensors", "current_status": "Status"},
        )
        style.apply_plotly_theme(fig_grp, height=295, yaxis_title="Sensors")
        st.plotly_chart(fig_grp, width="stretch")

# ---------------------------------------------------------------------------
# Concise SLA & Status History Table
# ---------------------------------------------------------------------------
style.render_section("Status History Events")
hist_df = db.get_sensor_status_history(
    filters.start_ts, filters.ref_ts, filters.district_ids, limit=250
)
if hist_df.empty:
    style.render_empty_state("No status history intervals overlap this window.")
else:
    st.dataframe(
        hist_df[
            [
                "sensor_short",
                "district_name",
                "sensor_type_label",
                "owner_type",
                "status",
                "started_at",
                "ended_at",
                "overlap_hours",
                "reason",
            ]
        ],
        width="stretch",
        hide_index=True,
        height=310,
    )

    with st.expander("Optional Outage/Maintenance Timeline & Q2 Hours Table", expanded=False):
        outages = hist_df[hist_df["status"].isin(["maintenance", "out_of_service"])].head(40).copy()
        if not outages.empty:
            outages["sensor_label"] = (
                outages["sensor_short"] + " (" + outages["district_name"] + ")"
            )
            outages["start_plot"] = pd.to_datetime(outages["started_at"]).dt.tz_convert(db.TUNIS_TZ)
            outages["end_plot"] = pd.to_datetime(outages["effective_end"]).dt.tz_convert(
                db.TUNIS_TZ
            )
            fig_tl = px.timeline(
                outages,
                x_start="start_plot",
                x_end="end_plot",
                y="sensor_label",
                color="status",
                color_discrete_map=style.STATUS_COLORS,
                hover_data=["sensor_type_label", "overlap_hours", "reason"],
            )
            fig_tl.update_yaxes(autorange="reversed")
            style.apply_plotly_theme(fig_tl, height=340, xaxis_title="Africa/Tunis")
            st.plotly_chart(fig_tl, width="stretch")
        if not q2_df.empty:
            st.dataframe(q2_df, width="stretch", hide_index=True)
