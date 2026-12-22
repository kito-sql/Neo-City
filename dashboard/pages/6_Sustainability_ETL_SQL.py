"""Page 6 — Sustainability Index, Lag Correlation, Anomalies, ETL & Live SQL."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Sustainability, ETL & SQL | Neo-Sousse 2030",
    page_icon="📊",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Sustainability, Anomalies, ETL & SQL (I1, I4, I6)",
    "Composite district index, traffic-pollution lag heatmap, rolling anomaly detection, "
    "ETL quarantine audit, and live pg_views definitions.",
    meta=(
        "Views: v_i1_traffic_pollution_lag · v_i4_sensor_anomalies · "
        "v_i6_district_sustainability_index"
    ),
)
style.render_provenance_strip(db.get_data_provenance_summary())

tab_i6, tab_i1, tab_i4, tab_etl, tab_sql = st.tabs(
    [
        "I6 Sustainability",
        "I1 Lag Correlation",
        "I4 Anomalies",
        "ETL & Quarantine",
        "SQL Definitions",
    ]
)

# ---------------------------------------------------------------------------
# I6: 1 clean horizontal pillar chart + 1 concise ranking table
# ---------------------------------------------------------------------------
with tab_i6:
    style.render_section("District Sustainability Index (I6)")
    i6_df = db.get_i6_sustainability_index(filters.district_ids)
    if i6_df.empty:
        style.render_empty_state("No I6 sustainability index records found.")
    else:
        pillars = [
            "air_quality_score",
            "sensor_uptime_score",
            "predictive_maintenance_score",
            "fleet_co2_score",
            "citizen_engagement_score",
        ]
        labels_map = {
            "air_quality_score": "Air Quality",
            "sensor_uptime_score": "Sensor Uptime",
            "predictive_maintenance_score": "Predictive Maint.",
            "fleet_co2_score": "Fleet CO2",
            "citizen_engagement_score": "Citizen Engagement",
        }
        melted = i6_df.melt(
            id_vars=["district_name", "sustainability_index"],
            value_vars=pillars,
            var_name="pillar",
            value_name="score",
        )
        melted["pillar"] = melted["pillar"].map(labels_map)
        melted["weighted"] = melted["score"] * 0.20

        fig_bar = px.bar(
            melted,
            x="weighted",
            y="district_name",
            color="pillar",
            orientation="h",
            barmode="stack",
            color_discrete_sequence=style.SERIES_COLORS,
            labels={
                "weighted": "Composite Contribution (pts / 100)",
                "district_name": "",
                "pillar": "Pillar",
            },
        )
        style.apply_plotly_theme(
            fig_bar, height=310, xaxis_title="Score (0-100, equal 20% weights)"
        )
        fig_bar.update_xaxes(range=[0, 105])
        st.plotly_chart(fig_bar, width="stretch")

        st.dataframe(i6_df, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# I1: 1 clean lag correlation heatmap + 1 concise table
# ---------------------------------------------------------------------------
with tab_i1:
    style.render_section("Traffic -> Pollution Hourly Lag Correlation (I1)")
    i1_df = db.get_i1_traffic_pollution_lag(filters.district_ids)
    if i1_df.empty:
        style.render_empty_state("No I1 lag correlation data available.")
    else:
        poll_choice = st.radio(
            "Target Pollutant",
            options=["pm25", "no2"],
            format_func=lambda c: "PM2.5" if c == "pm25" else "NO2",
            horizontal=True,
        )
        y_col = "corr_flow_pm25" if poll_choice == "pm25" else "corr_flow_no2"
        piv = i1_df.pivot(index="district_name", columns="lag_hours", values=y_col)
        fig_hm = px.imshow(
            piv,
            text_auto=".3f",
            aspect="auto",
            color_continuous_scale=["#3B6B8C", "#F8FAFC", "#B91C1C"],
            zmin=-1,
            zmax=1,
            labels={"x": "Lag (hours)", "y": "District", "color": "r"},
        )
        style.apply_plotly_theme(
            fig_hm,
            height=300,
            title=f"Pearson r(Traffic Flow at t-lag, {poll_choice.upper()} at t)",
            show_legend=False,
        )
        st.plotly_chart(fig_hm, width="stretch")
        st.caption(
            "Real Copernicus CAMS air quality data reflects regional atmospheric dispersion "
            "(~11–40 km grid), so correlation with synthetic local traffic may differ from "
            "street-level monitors."
        )
        st.dataframe(i1_df, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# I4: 3 KPIs + 1 concise anomalies table
# ---------------------------------------------------------------------------
with tab_i4:
    style.render_section("Rolling Z-Score Anomalies & Frozen Sensors (I4)")
    cnt_df = db.get_i4_anomaly_counts(filters.district_ids)
    anom_df = db.get_i4_sensor_anomalies(filters.district_ids, limit=400)

    frozen_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "frozen_sensor", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    high_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "high_spike", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    low_cnt = (
        int(cnt_df.loc[cnt_df["anomaly_type"] == "low_spike", "anomaly_count"].sum())
        if not cnt_df.empty
        else 0
    )
    style.render_kpi_row(
        [
            {
                "label": "Frozen Sensor Alerts",
                "value": f"{frozen_cnt:,}",
                "delta": "STDDEV = 0 flatline check",
                "delta_tone": "bad" if frozen_cnt > 0 else "good",
            },
            {
                "label": "High Spikes (z > +3)",
                "value": f"{high_cnt:,}",
                "delta": "7-day rolling window",
                "delta_tone": "warn" if high_cnt > 0 else "good",
            },
            {
                "label": "Low Spikes (z < -3)",
                "value": f"{low_cnt:,}",
                "delta": "7-day rolling window",
            },
        ]
    )
    if anom_df.empty:
        style.render_empty_state("No anomalies detected for the selected districts.")
    else:
        type_filter = st.multiselect(
            "Anomaly Type",
            options=sorted(anom_df["anomaly_type"].unique().tolist()),
            default=sorted(anom_df["anomaly_type"].unique().tolist()),
        )
        sub_a = anom_df[anom_df["anomaly_type"].isin(type_filter)] if type_filter else anom_df
        st.dataframe(sub_a, width="stretch", hide_index=True, height=370)

# ---------------------------------------------------------------------------
# ETL Runs & Quarantine Rejects
# ---------------------------------------------------------------------------
with tab_etl:
    style.render_section("ETL Runs & Reconciliation (ops.etl_run)")
    runs_df = db.get_etl_runs()
    rej_sum = db.get_etl_reject_summary()
    if runs_df.empty:
        style.render_empty_state("No ETL runs recorded.")
    else:
        st.dataframe(runs_df, width="stretch", hide_index=True, height=280)

    style.render_section("Quarantined Rejects Summary (ops.etl_reject)")
    if rej_sum.empty:
        style.render_empty_state("No quarantined rejects recorded.")
    else:
        fig_rej = px.bar(
            rej_sum,
            x="rule_code",
            y="reject_count",
            color="source_file",
            color_discrete_sequence=style.SERIES_COLORS,
            barmode="stack",
            labels={"rule_code": "Rule Code", "reject_count": "Rows", "source_file": "File"},
        )
        style.apply_plotly_theme(fig_rej, height=290, yaxis_title="Rejected Rows")
        st.plotly_chart(fig_rej, width="stretch")

        with st.expander("Sample Quarantined Payloads (JSONB)", expanded=False):
            st.dataframe(
                db.get_etl_rejects(limit=200), width="stretch", hide_index=True, height=260
            )

# ---------------------------------------------------------------------------
# Read-Only Live SQL View & Function Explorer
# ---------------------------------------------------------------------------
with tab_sql:
    style.render_section("Live PostgreSQL Definitions (pg_views / pg_matviews / pg_proc)")
    defs_df = db.get_sql_view_definitions()
    if defs_df.empty:
        style.render_empty_state("No views or functions returned.")
    else:
        defs_df["label"] = (
            defs_df["schema_name"]
            + "."
            + defs_df["object_name"]
            + " ["
            + defs_df["object_type"]
            + "]"
        )
        chosen = st.selectbox("Database Object", options=defs_df["label"].tolist())
        row = defs_df[defs_df["label"] == chosen].iloc[0]
        st.code(str(row["definition"]), language="sql")
