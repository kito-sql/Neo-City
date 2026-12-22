"""Neo-Sousse 2030 — Executive Smart City Analytics Dashboard (Overview)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Neo-Sousse 2030 | Smart City Analytics",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

style.inject_global_css()

try:
    identity = db.get_db_identity()
except Exception as exc:
    st.error(f"Database connection failed: {exc}")
    st.stop()

style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Neo-Sousse 2030 — Executive Overview",
    "Unified civic analytics across air quality, sensor SLA uptime, predictive maintenance, "
    "pseudonymized citizen engagement, and autonomous eco-mobility.",
    meta=f"PostgreSQL 16 + TimescaleDB  ·  Window: {filters.window_label}  ·  Africa/Tunis",
)
prov_df = db.get_data_provenance_summary()
style.render_provenance_strip(prov_df)

# ---------------------------------------------------------------------------
# KPI Summary
# ---------------------------------------------------------------------------
q1_df = db.get_q1_polluted_zones(filters.ref_ts, filters.window_hours)
if not q1_df.empty and filters.district_ids:
    q1_df = q1_df[q1_df["district_id"].isin(filters.district_ids)]

q2_df = db.get_q2_sensor_availability(filters.start_ts, filters.ref_ts)
if not q2_df.empty and filters.district_ids:
    q2_df = q2_df[q2_df["district_id"].isin(filters.district_ids)]

q4_df = db.get_q4_predictive_summary(filters.ref_ts)
fleet_kpis_df = db.get_fleet_kpis()
i6_df = db.get_i6_sustainability_index(filters.district_ids)

avg_aqi = (
    float(q1_df["avg_aqi"].dropna().mean())
    if not q1_df.empty and q1_df["avg_aqi"].notna().any()
    else None
)
aqi_label, aqi_tone = style.aqi_category(avg_aqi)

sla_pct = (
    float(q2_df["active_hours"].sum() / q2_df["total_monitored_hours"].sum() * 100.0)
    if not q2_df.empty and q2_df["total_monitored_hours"].sum() > 0
    else None
)
snap_pct = (
    float(q2_df["snapshot_active_sensors"].sum() / q2_df["total_sensors"].sum() * 100.0)
    if not q2_df.empty and q2_df["total_sensors"].sum() > 0
    else None
)

pred_count = int(q4_df.iloc[0]["predictive_count"]) if not q4_df.empty else 0
pred_savings = float(q4_df.iloc[0]["total_savings_tnd"]) if not q4_df.empty else 0.0
pred_month = (
    pd.Timestamp(q4_df.iloc[0]["month_start_tunis"]).strftime("%b %Y")
    if not q4_df.empty and pd.notna(q4_df.iloc[0]["month_start_tunis"])
    else "Current month"
)

fleet_co2 = (
    float(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    else 0.0
)
fleet_trips = (
    int(fleet_kpis_df.iloc[0]["total_trips"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["total_trips"])
    else 0
)
avg_sustain = (
    float(i6_df["sustainability_index"].dropna().mean())
    if not i6_df.empty and i6_df["sustainability_index"].notna().any()
    else None
)

style.render_kpi_row(
    [
        {
            "label": f"Avg AQI ({filters.window_label})",
            "value": style.fmt_num(avg_aqi, 1),
            "delta": aqi_label,
            "delta_tone": aqi_tone,
        },
        {
            "label": "Sensor SLA Availability",
            "value": style.fmt_pct(sla_pct, 1),
            "delta": (
                f"vs {style.fmt_pct(snap_pct, 1)} snapshot"
                if snap_pct is not None
                else "Time-weighted uptime"
            ),
            "delta_tone": "good" if (sla_pct or 0) >= 85 else "warn",
        },
        {
            "label": f"Predictive Maint. ({pred_month})",
            "value": f"{pred_count} ops",
            "delta": f"{style.fmt_tnd(pred_savings, 0)} avoided",
            "delta_tone": "good" if pred_savings >= 0 else "warn",
        },
        {
            "label": "Fleet CO2 Saved",
            "value": style.fmt_num(fleet_co2, 1, " kg"),
            "delta": f"{fleet_trips:,} trips vs thermal",
            "delta_tone": "good",
        },
        {
            "label": "Avg Sustainability Index",
            "value": style.fmt_num(avg_sustain, 1, " / 100"),
            "delta": f"{len(i6_df)} districts (I6)",
            "delta_tone": "good" if (avg_sustain or 0) >= 50 else "warn",
        },
    ]
)

# ---------------------------------------------------------------------------
# Primary Cross-Domain Trends (max 2 side-by-side charts)
# ---------------------------------------------------------------------------
style.render_section("Key Citywide Trends")
col_l, col_r = st.columns(2)

with col_l:
    aq_series = db.get_air_quality_hourly_series(
        filters.ref_ts, max(filters.window_hours, 24 * 7), "aqi", filters.district_ids
    )
    if aq_series.empty:
        style.render_empty_state("No hourly AQI readings for the selected filters.")
    else:
        aq_series["local_time"] = pd.to_datetime(aq_series["bucket"]).dt.tz_convert(db.TUNIS_TZ)
        fig_aq = px.line(
            aq_series,
            x="local_time",
            y="avg_value",
            color="district_name",
            color_discrete_map=style.DISTRICT_COLORS,
            labels={"local_time": "", "avg_value": "AQI", "district_name": "District"},
        )
        style.apply_plotly_theme(fig_aq, height=320, title="Hourly Air Quality Index (AQI)")
        st.plotly_chart(fig_aq, width="stretch")

with col_r:
    fleet_trend = db.get_fleet_daily_co2_trend(
        filters.ref_ts, max(filters.window_hours, 24 * 30), filters.district_ids
    )
    if fleet_trend.empty:
        style.render_empty_state("No autonomous fleet trips in the selected window.")
    else:
        fig_fleet = go.Figure(
            go.Bar(
                x=fleet_trend["trip_date"],
                y=fleet_trend["co2_saved_kg"],
                marker_color=style.PALETTE["teal"],
                name="CO2 Saved (kg)",
            )
        )
        style.apply_plotly_theme(
            fig_fleet,
            height=320,
            title="Daily Autonomous Fleet CO2 Saved (kg)",
            yaxis_title="kg CO2",
            show_legend=False,
        )
        st.plotly_chart(fig_fleet, width="stretch")

# ---------------------------------------------------------------------------
# Concise District Scorecard Table (joins Q1 + Q2 + I6)
# ---------------------------------------------------------------------------
style.render_section("District Scorecard (Air Quality, Sensor SLA & Sustainability)")
if not i6_df.empty:
    score = i6_df[
        [
            "sustainability_rank",
            "district_name",
            "is_metro_extension",
            "sustainability_index",
            "sla_availability_pct",
            "predictive_share_pct",
            "fleet_co2_saved_kg",
            "citizen_co2_saved_kg",
        ]
    ].copy()
    if not q1_df.empty:
        q1_join = q1_df[["district_name", "avg_aqi", "avg_pm25"]].copy()
        score = score.merge(q1_join, on="district_name", how="left")
    if not q2_df.empty:
        q2_join = q2_df[
            ["district_name", "sla_availability_pct", "snapshot_availability_pct"]
        ].rename(columns={"sla_availability_pct": "window_sla_pct"})
        score = score.merge(q2_join, on="district_name", how="left")
    st.dataframe(score, width="stretch", hide_index=True)
else:
    style.render_empty_state("District scorecard unavailable.")

# ---------------------------------------------------------------------------
# Quiet Navigation Links
# ---------------------------------------------------------------------------
style.render_section("Modules")
links = [
    ("pages/1_Air_Quality_Map.py", "1. Air Quality Map (Q1)"),
    ("pages/2_Sensors_Availability.py", "2. Sensors SLA (Q2)"),
    ("pages/3_Maintenance_AI.py", "3. Maintenance & AI (Q4/I2/I3)"),
    ("pages/4_Citizens_Mobility.py", "4. Citizens & Mobility (Q3)"),
    ("pages/5_Autonomous_Vehicles.py", "5. Autonomous Fleet (Q5/I5)"),
    ("pages/6_Sustainability_ETL_SQL.py", "6. Sustainability, ETL & SQL"),
    ("pages/7_Compliance_Reports.py", "7. Provenance & Reports"),
]
link_cols = st.columns(4)
for idx, (path, label) in enumerate(links):
    with link_cols[idx % 4]:
        st.page_link(path, label=label)
