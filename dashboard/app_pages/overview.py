"""Overview page — concise executive view of air quality, sensors, events, and fleet."""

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

q1_df = db.get_q1_polluted_zones(filters.ref_ts, filters.window_hours)
if not q1_df.empty:
    q1_df = q1_df[q1_df["district_id"].isin(filters.district_ids)]

q2_df = db.get_q2_sensor_availability(filters.start_ts, filters.ref_ts)
if not q2_df.empty:
    q2_df = q2_df[q2_df["district_id"].isin(filters.district_ids)]

i6_df = db.get_i6_sustainability_index(filters.district_ids)
sensors_df = db.get_sensors_current(filters.district_ids)
vehicles_df = db.get_latest_vehicle_positions()

health_score = (
    float(i6_df["sustainability_index"].dropna().mean())
    if not i6_df.empty and i6_df["sustainability_index"].notna().any()
    else None
)

open_sensors_df = (
    sensors_df[sensors_df["current_status"] != "retired"]
    if not sensors_df.empty
    else pd.DataFrame()
)
active_cnt = (
    int((open_sensors_df["current_status"] == "active").sum()) if not open_sensors_df.empty else 0
)
open_total = int(len(open_sensors_df))
sla_pct = (
    float(q2_df["active_hours"].sum() / q2_df["total_monitored_hours"].sum() * 100.0)
    if not q2_df.empty and q2_df["total_monitored_hours"].sum() > 0
    else None
)

avg_aqi = (
    float(q1_df["avg_aqi"].dropna().mean())
    if not q1_df.empty and q1_df["avg_aqi"].notna().any()
    else None
)
aqi_label, aqi_tone = style.aqi_category(avg_aqi)

fleet_total = int(len(vehicles_df)) if not vehicles_df.empty else 0
fleet_active = int((vehicles_df["status"] == "in_service").sum()) if not vehicles_df.empty else 0
fleet_pct = (100.0 * fleet_active / fleet_total) if fleet_total > 0 else 0.0

# ---------------------------------------------------------------------------
# Row 1 — 4 clean typographic KPI cards
# ---------------------------------------------------------------------------
style.render_kpi_row(
    [
        {
            "label": "Sustainability index (I6)",
            "value": style.fmt_num(health_score, 1, " / 100") if health_score is not None else "—",
            "note": f"Mean across {len(i6_df)} districts",
            "tone": "good" if (health_score or 0) >= 50 else "warn",
        },
        {
            "label": "Active sensors",
            "value": f"{active_cnt} / {open_total}",
            "note": (
                f"{style.fmt_pct(sla_pct, 1)} SLA uptime"
                if sla_pct is not None
                else "No SLA window"
            ),
            "tone": "good" if (sla_pct or 0) >= 85 else "warn",
        },
        {
            "label": "Air quality (EAQI)",
            "value": aqi_label,
            "note": f"Mean index {style.fmt_num(avg_aqi, 1)}" if avg_aqi is not None else "No data",
            "tone": aqi_tone,
        },
        {
            "label": "Fleet in service",
            "value": f"{fleet_active} / {fleet_total}",
            "note": f"{fleet_pct:.0f}% available",
            "tone": "good" if fleet_pct >= 60 else "warn",
        },
    ]
)

st.space("small")

# ---------------------------------------------------------------------------
# Row 2 — Focused district air-quality map + hourly trend chart
# ---------------------------------------------------------------------------
col_map, col_chart = st.columns([1.15, 1.0], gap="medium")

with col_map:
    with st.container(border=True, height="stretch"):
        style.render_card_header("Air quality by district", right_text=filters.window_label)
        layers: list[pdk.Layer] = []
        filtered_districts = (
            districts_df[districts_df["district_id"].isin(filters.district_ids)]
            if not districts_df.empty
            else pd.DataFrame()
        )
        poly_rows = [
            {
                "name": row["name"],
                "polygon": ring,
                "fill_color": [15, 23, 42, 12],
                "line_color": [71, 85, 105, 125],
            }
            for row in filtered_districts.to_dict("records")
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

        aq_pts = db.get_air_sensor_window_stats(
            filters.ref_ts, filters.window_hours, "aqi", filters.district_ids
        )
        if not aq_pts.empty:

            def _aq_dot_color(val: float) -> list[int]:
                if val >= 150:
                    return style.rgb_tuple(style.PALETTE["red"], 230)
                if val >= 50:
                    return style.rgb_tuple(style.PALETTE["amber"], 230)
                return style.rgb_tuple(style.PALETTE["primary"], 230)

            pts = aq_pts.copy()
            pts["fill_color"] = pts["avg_value"].apply(lambda v: _aq_dot_color(float(v or 0)))
            pts["label_title"] = pts["district_name"].apply(lambda s: html.escape(str(s)))
            pts["status_text"] = pts["avg_value"].apply(lambda v: style.aqi_category(float(v))[0])
            pts["aqi_str"] = pts["avg_value"].apply(lambda v: f"{float(v):.1f}")
            layers.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    data=pts,
                    get_position="[longitude, latitude]",
                    get_radius=240,
                    radius_min_pixels=7,
                    radius_max_pixels=12,
                    get_fill_color="fill_color",
                    get_line_color="[255, 255, 255, 245]",
                    stroked=True,
                    line_width_min_pixels=2,
                    pickable=True,
                    auto_highlight=True,
                )
            )

        if layers:
            deck = pdk.Deck(
                map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
                initial_view_state=pdk.ViewState(
                    latitude=35.838, longitude=10.608, zoom=10.35, pitch=0
                ),
                layers=layers,
                tooltip={
                    "html": "<b>{label_title}</b><br/>EAQI: {aqi_str} ({status_text})",
                    "style": {"backgroundColor": "#112232", "color": "#FFFFFF", "fontSize": "12px"},
                },
            )
            st.pydeck_chart(
                deck,
                height=265,
                width="stretch",
                alt="District map of Sousse colored by average air quality index",
            )
            style.render_status_legend(
                [
                    ("Good (<50)", style.PALETTE["primary"]),
                    ("Moderate (50–149)", style.PALETTE["amber"]),
                    ("Critical (≥150)", style.PALETTE["red"]),
                ]
            )
        else:
            style.render_empty_state("No air quality stations found for the selected districts.")

with col_chart:
    with st.container(border=True, height="stretch"):
        style.render_card_header("Environmental trend", right_text="EAQI, PM2.5, NO2")
        env_df = db.get_environment_multi_series(
            filters.ref_ts, filters.window_hours, filters.district_ids
        )
        if env_df.empty:
            style.render_empty_state("No hourly environmental readings in this window.")
        else:
            env_df = env_df.copy()
            env_df["local_ts"] = pd.to_datetime(env_df["bucket"]).dt.tz_convert(db.TUNIS_TZ)
            fmt_str = "%H:%M" if filters.window_hours <= 24 else "%m-%d %H:%M"
            env_df["time_label"] = env_df["local_ts"].dt.strftime(fmt_str)
            wide = (
                env_df.pivot_table(
                    index=["local_ts", "time_label"],
                    columns="metric_code",
                    values="avg_value",
                    aggfunc="mean",
                )
                .reset_index()
                .sort_values("local_ts")
            )
            series_defs = [
                (col, label, color)
                for col, label, color in [
                    ("aqi", "EAQI (index)", style.PALETTE["primary"]),
                    ("pm25", "PM2.5 (µg/m³)", style.PALETTE["blue"]),
                    ("no2", "NO2 (µg/m³)", style.PALETTE["amber"]),
                ]
                if col in wide.columns
            ]
            if series_defs:
                spec = style.echarts_line(
                    wide[["time_label"] + [s[0] for s in series_defs]],
                    x_col="time_label",
                    y_cols=series_defs,
                    y_unit="idx / µg/m³",
                    area=True,
                    smooth=True,
                )
                st.echarts_chart(
                    spec,
                    height=296,
                    alt="Hourly EAQI, PM2.5, and NO2 trend over the selected window",
                )
            else:
                style.render_empty_state("No environmental series available.")

st.space("small")

# ---------------------------------------------------------------------------
# Row 3 — Sensor uptime (0–100% real bars) | Recent events | Fleet snapshot
# ---------------------------------------------------------------------------
c_net, c_act, c_flt = st.columns([0.95, 1.0, 1.15], gap="medium")

with c_net:
    with st.container(border=True, height="stretch"):
        style.render_card_header("Sensor uptime", right_text=filters.window_label)
        net_df = db.get_sensor_network_status(
            filters.start_ts, filters.ref_ts, filters.district_ids
        )
        short_labels = {
            "air_quality": "Air quality",
            "traffic": "Traffic",
            "energy": "Energy",
            "waste": "Waste",
            "lighting": "Lighting",
        }
        if net_df.empty:
            style.render_empty_state("No sensor uptime records for this window.")
        else:
            style.render_progress_rows(
                [
                    {
                        "label": short_labels.get(
                            str(r["sensor_type_code"]), str(r["sensor_type_label"])
                        ),
                        "pct": float(r["uptime_pct"] or 0.0),
                    }
                    for r in net_df.to_dict("records")
                ]
            )

with c_act:
    with st.container(border=True, height="stretch"):
        style.render_card_header("Recent events", right_text="Cross-domain")
        act_df = db.get_recent_activity(filters.ref_ts, filters.district_ids, limit=4)
        if act_df.empty:
            style.render_empty_state("No recent events in the selected scope.")
        else:
            style.render_activity_feed(
                [
                    {
                        "tone": str(r["tone"]),
                        "title": str(r["title"]).replace("ug/m3", "µg/m³"),
                        "detail": str(r["detail"]).replace("ug/m3", "µg/m³"),
                        "time_label": style.relative_time_label(r["event_ts"], filters.ref_ts),
                    }
                    for r in act_df.to_dict("records")
                ]
            )

with c_flt:
    with st.container(border=True, height="stretch"):
        f_hdr, f_lnk = st.columns([1.8, 1.0], vertical_alignment="center")
        with f_hdr:
            style.render_card_header("Fleet snapshot")
        with f_lnk:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.page_link("app_pages/fleet.py", label="Open fleet")
        fp_df = db.get_fleet_operations_preview(filters.district_ids, limit=4)
        if fp_df.empty:
            style.render_empty_state("No autonomous vehicles match this district scope.")
        else:
            style.render_fleet_table(
                [
                    {
                        "vehicle": str(r["license_plate"]),
                        "status": str(r["status"]),
                        "route": str(r["route_label"]).replace("ST-", ""),
                    }
                    for r in fp_df.to_dict("records")
                ]
            )

style.render_provenance_caption(prov_df)
