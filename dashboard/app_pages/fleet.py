"""Fleet page — autonomous vehicles, corridors, and emission factors (Q5, I5)."""

from __future__ import annotations

import html

import db_client as db
import pandas as pd
import pydeck as pdk
import streamlit as st
import style

filters: db.GlobalFilters = st.session_state["ns_active_filters"]
districts_df: pd.DataFrame = st.session_state["ns_districts_df"]
prov_df: pd.DataFrame = st.session_state["ns_prov_df"]

vehicles_df = db.get_latest_vehicle_positions()
stations_df = db.get_urban_stations(filters.district_ids)
fleet_kpis_df = db.get_fleet_kpis(filters.district_ids, filters.start_ts, filters.ref_ts)
corridors_df = db.get_q5_corridors_with_coords(filters.district_ids)
factors_df = db.get_emission_factors()
i5_df = db.get_i5_corridor_prioritization(filters.district_names)

fleet_total = int(len(vehicles_df)) if not vehicles_df.empty else 0
in_service = int((vehicles_df["status"] == "in_service").sum()) if not vehicles_df.empty else 0
total_trips = int(fleet_kpis_df.iloc[0]["total_trips"]) if not fleet_kpis_df.empty else 0
total_co2 = (
    float(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["total_co2_saved_kg"])
    else 0.0
)
weighted_eff = (
    float(fleet_kpis_df.iloc[0]["weighted_co2_saved_g_km"])
    if not fleet_kpis_df.empty and pd.notna(fleet_kpis_df.iloc[0]["weighted_co2_saved_g_km"])
    else None
)

style.render_kpi_row(
    [
        {
            "label": "Fleet in service",
            "value": f"{in_service} / {fleet_total}",
            "note": "Citywide fleet",
            "tone": "good" if in_service > 0 else "warn",
        },
        {
            "label": f"Trips ({filters.window_label})",
            "value": f"{total_trips:,}",
            "note": "Selected scope",
        },
        {
            "label": "CO2 saved (Q5)",
            "value": style.fmt_num(total_co2, 1, " kg"),
            "note": "vs thermal baseline",
            "tone": "good" if total_co2 > 0 else "muted",
        },
        {
            "label": "Weighted efficiency",
            "value": style.fmt_num(weighted_eff, 1, " g/km"),
            "note": "Distance-weighted",
            "tone": "good" if (weighted_eff or 0) > 0 else "muted",
        },
    ]
)

st.space("small")

with st.container(border=True):
    m_l, m_r = st.columns([1.4, 1.0], vertical_alignment="center")
    with m_l:
        current_mode = st.session_state.get("fleet_map_mode", "Top corridors")
        style.render_card_header(
            "Corridors and vehicle GPS",
            right_text=(
                "Top 15 corridors" if current_mode == "Top corridors" else "Latest vehicle ping"
            ),
        )
    with m_r:
        map_mode = st.segmented_control(
            "Fleet map mode",
            options=["Top corridors", "Live GPS"],
            default="Top corridors",
            required=True,
            key="fleet_map_mode",
            label_visibility="collapsed",
            width="stretch",
        )

    layers: list[pdk.Layer] = []
    filtered_d = (
        districts_df[districts_df["district_id"].isin(filters.district_ids)]
        if not districts_df.empty
        else pd.DataFrame()
    )
    poly_rows = [
        {
            "title_safe": html.escape(str(row["name"])),
            "detail_line": "District boundary",
            "polygon": ring,
            "fill_color": [15, 23, 42, 12],
            "line_color": [71, 85, 105, 125],
        }
        for row in filtered_d.to_dict("records")
        for ring in db.extract_polygon_rings(row.get("boundary_geojson"))
    ]
    if poly_rows:
        layers.append(
            pdk.Layer(
                "PolygonLayer",
                data=poly_rows,
                get_polygon="polygon",
                get_fill_color="fill_color",
                get_line_color="line_color",
                line_width_min_pixels=1.0,
            )
        )

    show_arcs = map_mode == "Top corridors"
    if show_arcs:
        if not corridors_df.empty:
            arc_df = corridors_df.head(15).copy()
            max_arc = max(float(arc_df["total_co2_saved_kg"].max()), 1e-6)
            arc_df["width"] = (arc_df["total_co2_saved_kg"] / max_arc * 5.0).clip(1.4, 5.5)
            arc_df["title_safe"] = arc_df["corridor_label"].apply(lambda s: html.escape(str(s)))
            arc_df["detail_line"] = arc_df.apply(
                lambda r: (
                    f"Trips: {int(r['trip_count'])} · "
                    f"CO2 saved: {float(r['total_co2_saved_kg']):.1f} kg"
                ),
                axis=1,
            )
            layers.append(
                pdk.Layer(
                    "ArcLayer",
                    data=arc_df,
                    get_source_position="[orig_lon, orig_lat]",
                    get_target_position="[dest_lon, dest_lat]",
                    get_source_color=style.rgb_tuple(style.PALETTE["primary"], 200),
                    get_target_color=style.rgb_tuple(style.PALETTE["blue"], 215),
                    get_width="width",
                    pickable=True,
                    auto_highlight=True,
                )
            )
        if not stations_df.empty:
            st_pts = stations_df.copy()
            st_pts["title_safe"] = st_pts["name"].apply(lambda s: html.escape(str(s)))
            st_pts["detail_line"] = st_pts["district_name"].apply(
                lambda s: f"Station · {html.escape(str(s))}"
            )
            layers.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    data=st_pts,
                    get_position="[longitude, latitude]",
                    get_radius=130,
                    radius_min_pixels=5,
                    get_fill_color=style.rgb_tuple(style.PALETTE["sidebar"], 220),
                    get_line_color="[255, 255, 255, 240]",
                    stroked=True,
                    line_width_min_pixels=1.2,
                    pickable=True,
                )
            )
        tooltip_html = "<b>{title_safe}</b><br/>{detail_line}"
        legend_items = [
            ("Origin", style.PALETTE["primary"]),
            ("Destination", style.PALETTE["blue"]),
            ("Station", style.PALETTE["sidebar"]),
        ]
    else:
        if not vehicles_df.empty:
            gps_df = vehicles_df.dropna(subset=["latitude", "longitude"]).copy()
            if not gps_df.empty:
                gps_df["color"] = gps_df["status"].apply(
                    lambda s: style.rgb_tuple(style.STATUS_HEX.get(str(s), "#64748B"), 230)
                )
                gps_df["plate_safe"] = gps_df["license_plate"].apply(lambda s: html.escape(str(s)))
                gps_df["status_label"] = gps_df["status"].apply(
                    lambda s: style.STATUS_MAP.get(str(s), (str(s),))[0]
                )
                layers.append(
                    pdk.Layer(
                        "ScatterplotLayer",
                        data=gps_df,
                        get_position="[longitude, latitude]",
                        get_radius=190,
                        radius_min_pixels=7,
                        get_fill_color="color",
                        get_line_color="[255, 255, 255, 245]",
                        stroked=True,
                        line_width_min_pixels=2,
                        pickable=True,
                        auto_highlight=True,
                    )
                )
        tooltip_html = (
            "<b>{plate_safe}</b> ({status_label})<br/>"
            "Energy: {energy_level_pct}% ({energy_type_label}) · Speed: {speed_kmh} km/h"
        )
        legend_items = [
            ("Active", style.PALETTE["primary"]),
            ("Charging", style.PALETTE["blue"]),
            ("Maintenance", style.PALETTE["amber"]),
            ("Offline", style.PALETTE["red"]),
        ]

    if layers:
        deck = pdk.Deck(
            map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
            initial_view_state=pdk.ViewState(
                latitude=35.845, longitude=10.60, zoom=10.45, pitch=35 if show_arcs else 0
            ),
            layers=layers,
            tooltip={
                "html": tooltip_html,
                "style": {"backgroundColor": "#112232", "color": "#FFFFFF", "fontSize": "12px"},
            },
        )
        st.pydeck_chart(
            deck,
            height=320,
            width="stretch",
            alt="Autonomous fleet map showing corridor CO2 arcs or live vehicle positions",
        )
        style.render_status_legend(legend_items)
    else:
        style.render_empty_state("No corridor coordinates or vehicle GPS pings available.")

st.space("small")

tab_kg, tab_eff, tab_cor, tab_i5 = st.tabs(
    ["Top trips (kg)", "Efficiency (g/km)", "Corridors", "I5 priority and factors"],
    on_change="rerun",
)

with tab_kg:
    with st.container(border=True):
        trips_kg = db.get_q5_top_trips(
            limit=50,
            order_by="total",
            district_ids=filters.district_ids,
            start_ts=filters.start_ts,
            end_ts=filters.ref_ts,
        )
        if trips_kg.empty:
            style.render_empty_state("No trips match the selected districts and window.")
        else:
            st.caption(f"Top {len(trips_kg)} trips by CO2 saved ({filters.window_label}).")
            st.dataframe(
                trips_kg,
                hide_index=True,
                width="stretch",
                height=340,
                alt="Top autonomous vehicle trips ranked by total CO2 saved in kilograms",
                column_config={
                    "departed_at": st.column_config.DatetimeColumn(
                        "Departed (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "arrived_at": st.column_config.DatetimeColumn(
                        "Arrived (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "co2_saved_kg": st.column_config.NumberColumn("CO2 saved (kg)", format="%.3f"),
                },
            )
            st.download_button(
                "Export CSV",
                data=trips_kg.to_csv(index=False).encode("utf-8"),
                file_name="q5_top_trips_kg.csv",
                mime="text/csv",
                size="small",
                key="dl_trips_kg",
            )

with tab_eff:
    with st.container(border=True):
        trips_eff = db.get_q5_top_trips(
            limit=50,
            order_by="efficiency",
            district_ids=filters.district_ids,
            start_ts=filters.start_ts,
            end_ts=filters.ref_ts,
        )
        if trips_eff.empty:
            style.render_empty_state("No trips match the selected districts and window.")
        else:
            st.caption(f"Top {len(trips_eff)} trips by g CO2 saved/km ({filters.window_label}).")
            st.dataframe(
                trips_eff,
                hide_index=True,
                width="stretch",
                height=340,
                alt="Top autonomous vehicle trips ranked by CO2 efficiency in grams per kilometer",
                column_config={
                    "departed_at": st.column_config.DatetimeColumn(
                        "Departed (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "arrived_at": st.column_config.DatetimeColumn(
                        "Arrived (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                    ),
                    "co2_saved_g_per_km": st.column_config.NumberColumn(
                        "Saved g/km", format="%.1f"
                    ),
                },
            )

with tab_cor:
    with st.container(border=True):
        if corridors_df.empty:
            style.render_empty_state("No corridor aggregates match the selected districts.")
        else:
            top_c = corridors_df.head(12).sort_values("total_co2_saved_kg", ascending=True)
            spec_c = style.echarts_bar(
                top_c[["corridor_label", "total_co2_saved_kg"]],
                x_col="corridor_label",
                y_series=[("total_co2_saved_kg", "CO2 saved (kg)", style.PALETTE["primary"])],
                horizontal=True,
                y_name="kg CO2",
                show_legend=False,
            )
            st.echarts_chart(
                spec_c,
                height=320,
                alt="Horizontal bar chart of top 12 corridors by total CO2 saved",
            )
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
                hide_index=True,
                width="stretch",
                height=290,
                alt="All-time Q5 corridor CO2 savings aggregates filtered by district",
            )

with tab_i5:
    with st.container(border=True):
        if i5_df.empty:
            style.render_empty_state("No I5 corridor prioritization rows match the districts.")
        else:
            top_i5 = i5_df.head(12).sort_values("priority_score", ascending=True)
            spec_i5 = style.echarts_bar(
                top_i5[["corridor_code", "priority_score"]],
                x_col="corridor_code",
                y_series=[("priority_score", "Priority score", style.PALETTE["blue"])],
                horizontal=True,
                y_name="Score (0–100)",
                y_max=100,
                show_legend=False,
            )
            st.echarts_chart(
                spec_i5,
                height=290,
                alt="Top 12 eco-mobility corridors ranked by I5 composite priority score",
            )
            st.caption(f"Top {min(30, len(i5_df))} of {len(i5_df)} matching corridors.")
            st.dataframe(
                i5_df.head(30),
                hide_index=True,
                width="stretch",
                height=260,
                alt="I5 eco-mobility corridor prioritization scores",
            )
    if not factors_df.empty:
        with st.expander("Cited emission factors (g CO2 / km)", on_change="rerun") as exp_ef:
            if exp_ef.open:
                st.dataframe(
                    factors_df,
                    hide_index=True,
                    width="stretch",
                    alt="Cited Ember and ADEME emission factors in grams CO2 per kilometer",
                )

style.render_provenance_caption(prov_df)
