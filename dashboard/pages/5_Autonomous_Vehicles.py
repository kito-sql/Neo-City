"""Page 5 — Autonomous Vehicles, CO2 Savings & Corridor Prioritization (Q5, I5)."""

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
    page_title="Autonomous Vehicles | Neo-Sousse 2030",
    page_icon="🚐",
    layout="wide",
)

style.inject_global_css()
identity = db.get_db_identity()
style.render_sidebar_brand(identity.get("db_user"))
db.render_global_filters()
style.render_sidebar_footer()

style.render_page_header(
    "Autonomous Fleet & Eco-Corridors (Q5, I5)",
    "Single-mode fleet map, CO2 savings rankings (absolute kg, efficiency g/km, corridors), "
    "and corridor prioritization matrix.",
    meta="Views: v_q5_top_co2_trips  ·  v_q5_top_co2_corridors  ·  v_i5_corridor_prioritization",
)
style.render_provenance_strip(db.get_data_provenance_summary())

vehicles_df = db.get_latest_vehicle_positions()
stations_df = db.get_urban_stations()
fleet_kpis_df = db.get_fleet_kpis()
corridors_df = db.get_q5_corridors_with_coords()
factors_df = db.get_emission_factors()
i5_df = db.get_i5_corridor_prioritization()

fleet_total = int(vehicles_df.shape[0]) if not vehicles_df.empty else 0
in_service = int((vehicles_df["status"] == "in_service").sum()) if not vehicles_df.empty else 0
total_trips = int(fleet_kpis_df.iloc[0]["total_trips"]) if not fleet_kpis_df.empty else 0
total_co2 = (
    float(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    else 0.0
)
avg_eff = (
    float(fleet_kpis_df.iloc[0]["avg_co2_saved_g_km"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["avg_co2_saved_g_km"])
    else None
)

style.render_kpi_row(
    [
        {
            "label": "Fleet Size (In Service)",
            "value": f"{fleet_total} ({in_service})",
            "delta": "Autonomous vehicles",
        },
        {
            "label": "Completed Trips",
            "value": f"{total_trips:,}",
            "delta": "vs thermal_reference",
        },
        {
            "label": "Total CO2 Saved (Q5)",
            "value": style.fmt_num(total_co2, 1, " kg"),
            "delta": "Cited emission factors",
            "delta_tone": "good",
        },
        {
            "label": "Avg Efficiency",
            "value": style.fmt_num(avg_eff, 1, " g/km"),
            "delta": "Saved per km",
            "delta_tone": "good",
        },
    ]
)

# ---------------------------------------------------------------------------
# Clean Single-Mode Map
# ---------------------------------------------------------------------------
style.render_section("Fleet & Corridor Map")
map_mode = st.radio(
    "Display Mode", options=["Top Corridor Arcs", "Live Vehicle GPS"], horizontal=True
)
layers: list[pdk.Layer] = []

if show_arcs := (map_mode == "Top Corridor Arcs"):
    if not corridors_df.empty:
        arc_df = corridors_df.head(15).copy()
        max_arc = max(float(arc_df["total_co2_saved_kg"].max()), 1e-6)
        arc_df["width"] = (arc_df["total_co2_saved_kg"] / max_arc * 5.0).clip(1.2, 5.5)
        layers.append(
            pdk.Layer(
                "ArcLayer",
                data=arc_df,
                get_source_position="[orig_lon, orig_lat]",
                get_target_position="[dest_lon, dest_lat]",
                get_source_color="[15, 118, 110, 195]",
                get_target_color="[59, 107, 140, 210]",
                get_width="width",
                pickable=True,
                auto_highlight=True,
            )
        )
    if not stations_df.empty:
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=stations_df,
                get_position="[longitude, latitude]",
                get_radius=120,
                get_fill_color="[15, 23, 42, 200]",
                pickable=True,
            )
        )
else:
    if not vehicles_df.empty:
        gps_df = vehicles_df.dropna(subset=["latitude", "longitude"]).copy()
        if not gps_df.empty:
            gps_df["color"] = gps_df["status"].apply(
                lambda s: style.rgb_tuple(style.STATUS_COLORS.get(str(s), "#0F766E"), alpha=220)
            )
            layers.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    data=gps_df,
                    get_position="[longitude, latitude]",
                    get_radius=190,
                    get_fill_color="color",
                    get_line_color="[255, 255, 255, 240]",
                    stroked=True,
                    line_width_min_pixels=1.8,
                    pickable=True,
                    auto_highlight=True,
                )
            )

if layers:
    tooltip_html = (
        "<b>{corridor_label}{name}</b><br/>Trips: {trip_count} | CO2 saved: {total_co2_saved_kg} kg"
        if show_arcs
        else (
            "<b>{license_plate}</b> ({status})<br/>"
            "Battery: {energy_level_pct}% | Speed: {speed_kmh} km/h"
        )
    )
    deck = pdk.Deck(
        map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
        initial_view_state=pdk.ViewState(
            latitude=35.8256, longitude=10.6369, zoom=11.3, pitch=35 if show_arcs else 0
        ),
        layers=layers,
        tooltip={
            "html": tooltip_html,
            "style": {"backgroundColor": "#0F172A", "color": "#FFFFFF", "fontSize": "12px"},
        },
    )
    st.pydeck_chart(deck, width="stretch")
    if not show_arcs:
        st.caption(
            "Teal = in_service · Steel blue = charging · "
            "Amber = maintenance · Red = out_of_service."
        )
else:
    style.render_empty_state("No vehicle positions or corridor coordinates available.")

# ---------------------------------------------------------------------------
# Q5 Rankings & I5 Prioritization
# ---------------------------------------------------------------------------
style.render_section("Rankings & Corridor Prioritization")
tab_kg, tab_eff, tab_cor, tab_i5 = st.tabs(
    ["Top Trips (kg)", "Efficiency (g/km)", "Corridors", "I5 Priority & Factors"]
)

with tab_kg:
    trips_kg = db.get_q5_top_trips(limit=30, order_by="total")
    if trips_kg.empty:
        style.render_empty_state("No trips available.")
    else:
        st.dataframe(trips_kg, width="stretch", hide_index=True, height=340)

with tab_eff:
    trips_eff = db.get_q5_top_trips(limit=30, order_by="efficiency")
    if trips_eff.empty:
        style.render_empty_state("No trips available.")
    else:
        st.dataframe(trips_eff, width="stretch", hide_index=True, height=340)

with tab_cor:
    if corridors_df.empty:
        style.render_empty_state("No corridor aggregates available.")
    else:
        fig_cor = px.bar(
            corridors_df.head(12).sort_values("total_co2_saved_kg", ascending=True),
            x="total_co2_saved_kg",
            y="corridor_label",
            orientation="h",
            color_discrete_sequence=[style.PALETTE["teal"]],
            labels={"total_co2_saved_kg": "Total CO2 Saved (kg)", "corridor_label": ""},
        )
        style.apply_plotly_theme(fig_cor, height=320, show_legend=False)
        st.plotly_chart(fig_cor, width="stretch")
        st.dataframe(
            corridors_df[
                [
                    "corridor_rank",
                    "corridor_code",
                    "corridor_label",
                    "trip_count",
                    "total_distance_km",
                    "total_passengers",
                    "total_co2_saved_kg",
                    "avg_co2_saved_g_per_km",
                ]
            ],
            width="stretch",
            hide_index=True,
            height=290,
        )

with tab_i5:
    if i5_df.empty:
        style.render_empty_state("No I5 corridor prioritization data.")
    else:
        st.dataframe(i5_df.head(30), width="stretch", hide_index=True, height=280)
    if not factors_df.empty:
        with st.expander("Cited Emission Factors Table (g CO2 / km)", expanded=False):
            st.dataframe(factors_df, width="stretch", hide_index=True)
