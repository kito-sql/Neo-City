"""Page 1 — Air Quality Spatial Map & Hourly Pollutant Curves (Q1)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st

_DASH_DIR = str(Path(__file__).resolve().parent.parent)
if _DASH_DIR not in sys.path:
    sys.path.insert(0, _DASH_DIR)

import db_client as db  # noqa: E402
import style  # noqa: E402

st.set_page_config(
    page_title="Air Quality Map | Neo-Sousse 2030",
    page_icon="🌫️",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
filters = db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Air Quality Map (Q1)",
    "Single-mode spatial visualization of district air quality, hourly pollutant series, "
    "and Q1 pollution ranking.",
    meta="Source view: smartcity.fn_q1_polluted_zones  ·  smartcity.ca_air_quality_hourly",
)
style.render_provenance_strip(db.get_data_provenance_summary())

metrics_df = db.get_air_metric_catalog()
metric_options = (
    metrics_df["code"].tolist()
    if not metrics_df.empty
    else ["aqi", "pm25", "pm10", "no2", "o3", "co"]
)
metric_meta = {r["code"]: r for r in metrics_df.to_dict("records")} if not metrics_df.empty else {}

c_metric, c_mode = st.columns([1.4, 1.6])
with c_metric:
    selected_metric = st.selectbox(
        "Pollutant / Index",
        options=metric_options,
        index=0,
        format_func=lambda c: (
            f"{metric_meta[c]['label']} ({c.upper()}, {metric_meta[c]['unit']})"
            if c in metric_meta
            else c.upper()
        ),
    )
with c_mode:
    map_mode = st.radio(
        "Map Layer Mode",
        options=["Heatmap", "3D Columns", "Zone Choropleth"],
        horizontal=True,
    )

active_meta = metric_meta.get(
    selected_metric, {"unit": "", "warn_threshold": None, "crit_threshold": None}
)
active_unit = active_meta.get("unit") or ""

q1_df = db.get_q1_polluted_zones(filters.ref_ts, filters.window_hours)
if not q1_df.empty and filters.district_ids:
    q1_df = q1_df[q1_df["district_id"].isin(filters.district_ids)]

sensor_df = db.get_air_sensor_window_stats(
    filters.ref_ts, filters.window_hours, selected_metric, filters.district_ids
)
districts_df = db.get_districts()
if not districts_df.empty and filters.district_ids:
    districts_df = districts_df[districts_df["district_id"].isin(filters.district_ids)]

worst_district = str(q1_df.iloc[0]["district_name"]) if not q1_df.empty else "—"
worst_aqi = (
    float(q1_df.iloc[0]["avg_aqi"])
    if not q1_df.empty and pd.notna(q1_df.iloc[0]["avg_aqi"])
    else None
)
avg_metric = float(sensor_df["avg_value"].mean()) if not sensor_df.empty else None
total_warn = int(sensor_df["warn_hours"].sum()) if not sensor_df.empty else 0
total_crit = int(sensor_df["crit_hours"].sum()) if not sensor_df.empty else 0

style.render_kpi_row(
    [
        {
            "label": "Most Polluted District",
            "value": worst_district,
            "delta": f"Avg AQI {style.fmt_num(worst_aqi, 1)}",
            "delta_tone": style.aqi_category(worst_aqi)[1],
        },
        {
            "label": f"Mean {selected_metric.upper()}",
            "value": style.fmt_num(
                avg_metric, 2 if selected_metric == "co" else 1, f" {active_unit}"
            ),
            "delta": filters.window_label,
        },
        {
            "label": "Warning Hours",
            "value": style.fmt_num(total_warn),
            "delta": (
                f">= {active_meta['warn_threshold']} {active_unit}"
                if active_meta.get("warn_threshold") is not None
                else "No threshold"
            ),
            "delta_tone": "warn" if total_warn > 0 else "good",
        },
        {
            "label": "Critical Hours",
            "value": style.fmt_num(total_crit),
            "delta": (
                f">= {active_meta['crit_threshold']} {active_unit}"
                if active_meta.get("crit_threshold") is not None
                else "No threshold"
            ),
            "delta_tone": "bad" if total_crit > 0 else "good",
        },
    ]
)

# ---------------------------------------------------------------------------
# Primary Spatial Visual (single clean mode + subtle district outlines)
# ---------------------------------------------------------------------------
style.render_section(f"Spatial Distribution — {map_mode}")
layers: list[pdk.Layer] = []

poly_rows = []
if not districts_df.empty:
    sensor_district_avg = (
        sensor_df.groupby("district_id")["avg_value"].mean().to_dict()
        if not sensor_df.empty
        else {}
    )
    vals = [float(v) for v in sensor_district_avg.values() if pd.notna(v)]
    vmin, vmax = (min(vals), max(vals)) if vals else (0.0, 1.0)
    span = max(vmax - vmin, 1e-6)

    for row in districts_df.to_dict("records"):
        rings = db.extract_polygon_rings(row.get("boundary_geojson"))
        dval = float(sensor_district_avg.get(row["district_id"], 0.0))
        norm = max(0.0, min(1.0, (dval - vmin) / span))
        if map_mode == "Zone Choropleth":
            # Muted teal -> amber -> alert red ramp
            r = int(15 + norm * (185 - 15))
            g = int(118 + norm * (28 - 118))
            b = int(110 + norm * (28 - 110))
            fill_rgba = [r, g, b, 130]
        else:
            fill_rgba = [15, 23, 42, 14]
        for ring in rings:
            poly_rows.append(
                {
                    "district_name": row["name"],
                    "metric_value": round(dval, 2),
                    "polygon": ring,
                    "fill_color": fill_rgba,
                    "line_color": [51, 65, 85, 165],
                }
            )
    if poly_rows:
        layers.append(
            pdk.Layer(
                "PolygonLayer",
                data=poly_rows,
                get_polygon="polygon",
                get_fill_color="fill_color",
                get_line_color="line_color",
                get_line_width=25,
                line_width_min_pixels=1.2,
                pickable=(map_mode == "Zone Choropleth"),
                auto_highlight=(map_mode == "Zone Choropleth"),
            )
        )

if not sensor_df.empty:
    map_df = sensor_df.copy()
    max_val = max(float(map_df["avg_value"].max()), 1e-6)
    map_df["weight"] = (map_df["avg_value"].fillna(0) / max_val).clip(0.05, 1.0)
    map_df["elevation"] = map_df["weight"] * 1000.0
    warn_thr = active_meta.get("warn_threshold")
    crit_thr = active_meta.get("crit_threshold")

    def _color_for_val(v: float) -> list[int]:
        if crit_thr is not None and v >= float(crit_thr):
            return [185, 28, 28, 220]
        if warn_thr is not None and v >= float(warn_thr):
            return [180, 83, 9, 210]
        return [15, 118, 110, 200]

    map_df["fill_color"] = map_df["avg_value"].apply(lambda v: _color_for_val(float(v or 0)))

    if map_mode == "Heatmap":
        layers.append(
            pdk.Layer(
                "HeatmapLayer",
                data=map_df,
                get_position="[longitude, latitude]",
                get_weight="weight",
                radiusPixels=65,
                intensity=1.3,
                threshold=0.05,
                opacity=0.7,
            )
        )
    elif map_mode == "3D Columns":
        layers.append(
            pdk.Layer(
                "ColumnLayer",
                data=map_df,
                get_position="[longitude, latitude]",
                get_elevation="elevation",
                elevation_scale=1,
                radius=110,
                get_fill_color="fill_color",
                pickable=True,
                auto_highlight=True,
            )
        )

if layers:
    m_upper = selected_metric.upper()
    tooltip_html = (
        f"<b>{{district_name}}</b><br/>Avg {m_upper}: {{metric_value}} {active_unit}"
        if map_mode == "Zone Choropleth"
        else f"<b>{{district_name}}</b><br/>Avg {m_upper}: {{avg_value}} {active_unit}"
    )
    deck = pdk.Deck(
        map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
        initial_view_state=pdk.ViewState(
            latitude=35.8256,
            longitude=10.6369,
            zoom=11.3,
            pitch=40 if map_mode == "3D Columns" else 0,
            bearing=0,
        ),
        layers=layers,
        tooltip={
            "html": tooltip_html,
            "style": {"backgroundColor": "#0F172A", "color": "#FFFFFF", "fontSize": "12px"},
        },
    )
    st.pydeck_chart(deck, width="stretch")
    st.caption(
        "Spatial-resolution note: Open-Meteo Copernicus CAMS air quality data comes from an "
        "~11–40 km atmospheric model grid rather than street-level ground sensors; district values "
        "reflect regional background levels."
    )
else:
    style.render_empty_state("No air quality readings found for the selected filters.")

# ---------------------------------------------------------------------------
# Hourly Pollutant Curve & Q1 District Table
# ---------------------------------------------------------------------------
style.render_section(f"Hourly {selected_metric.upper()} Curve")
series_df = db.get_air_quality_hourly_series(
    filters.ref_ts, filters.window_hours, selected_metric, filters.district_ids
)
if series_df.empty:
    style.render_empty_state("No hourly time series available for this pollutant.")
else:
    series_df["local_time"] = pd.to_datetime(series_df["bucket"]).dt.tz_convert(db.TUNIS_TZ)
    fig_ts = px.line(
        series_df,
        x="local_time",
        y="avg_value",
        color="district_name",
        color_discrete_map=style.DISTRICT_COLORS,
        labels={
            "local_time": "Time (Africa/Tunis)",
            "avg_value": f"{selected_metric.upper()} ({active_unit})",
            "district_name": "District",
        },
    )
    if active_meta.get("warn_threshold") is not None:
        fig_ts.add_hline(
            y=float(active_meta["warn_threshold"]),
            line_dash="dot",
            line_color=style.PALETTE["amber"],
            annotation_text=f"Warn ({active_meta['warn_threshold']})",
        )
    if active_meta.get("crit_threshold") is not None:
        fig_ts.add_hline(
            y=float(active_meta["crit_threshold"]),
            line_dash="dash",
            line_color=style.PALETTE["alert"],
            annotation_text=f"Crit ({active_meta['crit_threshold']})",
        )
    style.apply_plotly_theme(
        fig_ts, height=320, yaxis_title=f"{selected_metric.upper()} ({active_unit})"
    )
    st.plotly_chart(fig_ts, width="stretch")

style.render_section("Q1 Polluted Zones Ranking Table")
if not q1_df.empty:
    display_cols = [
        "pollution_rank",
        "district_name",
        "avg_aqi",
        "max_aqi",
        "avg_pm25",
        "avg_pm10",
        "avg_no2",
        "avg_o3",
        "avg_co",
        "exceedance_hours",
        "reading_count",
    ]
    st.dataframe(q1_df[display_cols], width="stretch", hide_index=True)

with st.expander("Threshold Exceedance Breakdown by District & Pollutant", expanded=False):
    exc_summary = db.get_air_exceedance_summary(
        filters.ref_ts, filters.window_hours, filters.district_ids
    )
    if exc_summary.empty:
        style.render_empty_state("No threshold exceedance records found.")
    else:
        st.dataframe(exc_summary, width="stretch", hide_index=True)
