"""Live map page — spatial air quality, hourly pollutant series, and Q1 ranking."""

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

metrics_df = db.get_air_metric_catalog()
metric_options = (
    metrics_df["code"].tolist()
    if not metrics_df.empty
    else ["aqi", "pm25", "pm10", "no2", "o3", "co"]
)
metric_meta = {r["code"]: r for r in metrics_df.to_dict("records")} if not metrics_df.empty else {}

with st.container(horizontal=True, vertical_alignment="center"):
    selected_metric = st.selectbox(
        "Pollutant or index",
        options=metric_options,
        index=0,
        key="map_selected_metric",
        format_func=lambda c: (
            f"{metric_meta[c]['label']} ({c.upper()}, {metric_meta[c]['unit']})"
            if c in metric_meta
            else c.upper()
        ),
        label_visibility="collapsed",
        width=280,
    )
    map_mode = st.segmented_control(
        "Map layer mode",
        options=["Points", "Heatmap", "Choropleth", "3D columns"],
        default="Points",
        required=True,
        key="map_layer_mode",
        label_visibility="collapsed",
    )

active_meta = metric_meta.get(
    selected_metric, {"unit": "", "warn_threshold": None, "crit_threshold": None}
)
active_unit = str(active_meta.get("unit") or "")

q1_df = db.get_q1_polluted_zones(filters.ref_ts, filters.window_hours)
if not q1_df.empty:
    q1_df = q1_df[q1_df["district_id"].isin(filters.district_ids)]

sensor_df = db.get_air_sensor_window_stats(
    filters.ref_ts, filters.window_hours, selected_metric, filters.district_ids
)
filtered_districts = (
    districts_df[districts_df["district_id"].isin(filters.district_ids)]
    if not districts_df.empty
    else pd.DataFrame()
)

if not q1_df.empty:
    top_rank = int(q1_df["pollution_rank"].min())
    tied = q1_df[q1_df["pollution_rank"] == top_rank]["district_name"].tolist()
    short_first = tied[0].replace("Sousse ", "")
    worst_label = short_first if len(tied) == 1 else f"{short_first} (+{len(tied) - 1})"
    tied_note = ", ".join(t.replace("Sousse ", "") for t in tied)
    worst_aqi = float(q1_df.iloc[0]["avg_aqi"]) if pd.notna(q1_df.iloc[0]["avg_aqi"]) else None
else:
    worst_label = "—"
    tied_note = ""
    worst_aqi = None

avg_metric = float(sensor_df["avg_value"].mean()) if not sensor_df.empty else None
total_warn = int(sensor_df["warn_hours"].sum()) if not sensor_df.empty else 0
total_crit = int(sensor_df["crit_hours"].sum()) if not sensor_df.empty else 0
warn_thr = active_meta.get("warn_threshold")
crit_thr = active_meta.get("crit_threshold")

decimals = 2 if selected_metric == "co" else 1
_aqi_lbl, aqi_tone = style.aqi_category(worst_aqi)

style.render_kpi_row(
    [
        {
            "label": "Highest ranked district",
            "value": worst_label,
            "note": f"{tied_note} · AQI {style.fmt_num(worst_aqi, 1)}",
            "tone": aqi_tone,
        },
        {
            "label": f"Mean {selected_metric.upper()}",
            "value": style.fmt_num(avg_metric, decimals, f" {active_unit}"),
            "note": filters.window_label,
        },
        {
            "label": "Warning sensor-hours",
            "value": style.fmt_num(total_warn),
            "note": f"≥ {warn_thr} {active_unit}" if warn_thr is not None else "No threshold",
            "tone": "warn" if total_warn > 0 else "good",
        },
        {
            "label": "Critical sensor-hours",
            "value": style.fmt_num(total_crit),
            "note": f"≥ {crit_thr} {active_unit}" if crit_thr is not None else "No threshold",
            "tone": "bad" if total_crit > 0 else "good",
        },
    ]
)

st.space("small")

c_map, c_curve = st.columns([1.2, 1.0], gap="medium")

with c_map:
    with st.container(border=True, height="stretch"):
        style.render_card_header(
            f"{selected_metric.upper()} distribution ({map_mode})",
            right_text=filters.window_label,
        )
        layers: list[pdk.Layer] = []
        sensor_district_avg = (
            sensor_df.groupby("district_id")["avg_value"].mean().to_dict()
            if not sensor_df.empty
            else {}
        )
        vals = [float(v) for v in sensor_district_avg.values() if pd.notna(v)]
        vmin, vmax = (min(vals), max(vals)) if vals else (0.0, 1.0)
        span = max(vmax - vmin, 1e-6)

        poly_rows = []
        for row in filtered_districts.to_dict("records"):
            has_val = row["district_id"] in sensor_district_avg
            dval = float(sensor_district_avg[row["district_id"]]) if has_val else None
            if map_mode == "Choropleth":
                if dval is None:
                    fill_rgba = [203, 213, 225, 110]
                else:
                    norm = max(0.0, min(1.0, (dval - vmin) / span))
                    fill_rgba = [
                        int(11 + norm * (220 - 11)),
                        int(125 + norm * (38 - 125)),
                        int(103 + norm * (38 - 103)),
                        135,
                    ]
            else:
                fill_rgba = [15, 23, 42, 12]
            for ring in db.extract_polygon_rings(row.get("boundary_geojson")):
                disp = f"{dval:.2f} {active_unit}" if dval is not None else "No data"
                poly_rows.append(
                    {
                        "district_name": html.escape(str(row["name"])),
                        "display_value": disp,
                        "polygon": ring,
                        "fill_color": fill_rgba,
                        "line_color": [71, 85, 105, 135],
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
                    line_width_min_pixels=1.1,
                    pickable=(map_mode == "Choropleth"),
                    auto_highlight=(map_mode == "Choropleth"),
                )
            )

        if not sensor_df.empty:
            mdf = sensor_df.copy()
            max_val = max(float(mdf["avg_value"].max()), 1e-6)
            mdf["weight"] = (mdf["avg_value"].fillna(0) / max_val).clip(0.05, 1.0)
            mdf["elevation"] = mdf["weight"] * 1000.0
            mdf["district_safe"] = mdf["district_name"].apply(lambda s: html.escape(str(s)))
            mdf["display_value"] = mdf["avg_value"].apply(
                lambda v: f"{float(v):.{decimals}f} {active_unit}"
            )

            def _pt_color(v: float) -> list[int]:
                if crit_thr is not None and v >= float(crit_thr):
                    return style.rgb_tuple(style.PALETTE["red"], 230)
                if warn_thr is not None and v >= float(warn_thr):
                    return style.rgb_tuple(style.PALETTE["amber"], 230)
                return style.rgb_tuple(style.PALETTE["primary"], 230)

            mdf["fill_color"] = mdf["avg_value"].apply(lambda v: _pt_color(float(v or 0)))

            if map_mode == "Points":
                layers.append(
                    pdk.Layer(
                        "ScatterplotLayer",
                        data=mdf,
                        get_position="[longitude, latitude]",
                        get_radius=250,
                        radius_min_pixels=8,
                        radius_max_pixels=13,
                        get_fill_color="fill_color",
                        get_line_color="[255, 255, 255, 245]",
                        stroked=True,
                        line_width_min_pixels=2,
                        pickable=True,
                        auto_highlight=True,
                    )
                )
            elif map_mode == "Heatmap":
                layers.append(
                    pdk.Layer(
                        "HeatmapLayer",
                        data=mdf,
                        get_position="[longitude, latitude]",
                        get_weight="weight",
                        radiusPixels=65,
                        intensity=1.25,
                        threshold=0.05,
                        opacity=0.72,
                    )
                )
            elif map_mode == "3D columns":
                layers.append(
                    pdk.Layer(
                        "ColumnLayer",
                        data=mdf,
                        get_position="[longitude, latitude]",
                        get_elevation="elevation",
                        radius=140,
                        get_fill_color="fill_color",
                        pickable=True,
                        auto_highlight=True,
                    )
                )

        if layers:
            m_upper = html.escape(selected_metric.upper())
            tooltip_html = (
                f"<b>{{district_name}}</b><br/>Avg {m_upper}: {{display_value}}"
                if map_mode == "Choropleth"
                else f"<b>{{district_safe}}</b><br/>Avg {m_upper}: {{display_value}}"
            )
            deck = pdk.Deck(
                map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
                initial_view_state=pdk.ViewState(
                    latitude=35.838,
                    longitude=10.608,
                    zoom=10.35,
                    pitch=40 if map_mode == "3D columns" else 0,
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
                alt=f"Map of {selected_metric.upper()} levels across Neo-Sousse districts",
            )
            if map_mode == "Choropleth":
                style.render_status_legend(
                    [
                        (f"Low ({vmin:.1f})", style.PALETTE["primary"]),
                        (f"High ({vmax:.1f})", style.PALETTE["red"]),
                        ("No data", "#CBD5E1"),
                    ]
                )
            else:
                style.render_status_legend(
                    [
                        ("Normal", style.PALETTE["primary"]),
                        ("Warning", style.PALETTE["amber"]),
                        ("Critical", style.PALETTE["red"]),
                    ]
                )
            st.caption(
                "CAMS data uses a regional ~11–40 km atmospheric grid (4 distinct series across "
                "6 centroids). Choropleth and heatmap scales normalize to the selected window."
            )
        else:
            style.render_empty_state("No air quality readings found for the selected filters.")

with c_curve:
    with st.container(border=True, height="stretch"):
        style.render_card_header(f"Hourly {selected_metric.upper()} trend", right_text=active_unit)
        series_df = db.get_air_quality_hourly_series(
            filters.ref_ts, filters.window_hours, selected_metric, filters.district_ids
        )
        if series_df.empty:
            style.render_empty_state("No hourly time series available for this pollutant.")
        else:
            sdf = series_df.copy()
            sdf["local_ts"] = pd.to_datetime(sdf["bucket"]).dt.tz_convert(db.TUNIS_TZ)
            fmt_str = "%H:%M" if filters.window_hours <= 24 else "%m-%d %H:%M"
            sdf["time_label"] = sdf["local_ts"].dt.strftime(fmt_str)
            wide = (
                sdf.pivot_table(
                    index=["local_ts", "time_label"],
                    columns="district_name",
                    values="avg_value",
                    aggfunc="mean",
                )
                .reset_index()
                .sort_values("local_ts")
            )
            district_cols = [c for c in wide.columns if c not in ("local_ts", "time_label")]
            y_defs = [
                (
                    col,
                    col.replace("Sousse ", ""),
                    style.DISTRICT_COLORS.get(
                        col, style.SERIES_COLORS[i % len(style.SERIES_COLORS)]
                    ),
                )
                for i, col in enumerate(district_cols)
            ]
            mark_lines: list[tuple[float, str, str]] = []
            if warn_thr is not None:
                mark_lines.append((float(warn_thr), f"Warn {warn_thr}", style.PALETTE["amber"]))
            if crit_thr is not None:
                mark_lines.append((float(crit_thr), f"Crit {crit_thr}", style.PALETTE["red"]))
            spec = style.echarts_line(
                wide[["time_label"] + district_cols],
                x_col="time_label",
                y_cols=y_defs,
                y_unit=active_unit,
                area=False,
                smooth=True,
                mark_lines=mark_lines or None,
            )
            st.echarts_chart(
                spec,
                height=345,
                alt=f"Hourly {selected_metric.upper()} series by district with threshold lines",
            )

st.space("small")

with st.container(border=True):
    r_hdr, r_dl = st.columns([3.0, 1.0], vertical_alignment="center")
    with r_hdr:
        style.render_card_header("District pollution ranking (Q1)")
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
        q1_disp = q1_df[display_cols].copy()
        with r_dl:
            st.download_button(
                "Export CSV",
                data=q1_disp.to_csv(index=False).encode("utf-8"),
                file_name="q1_polluted_zones.csv",
                mime="text/csv",
                size="small",
                width="stretch",
                key="dl_q1_csv",
            )
        st.dataframe(
            q1_disp,
            hide_index=True,
            width="stretch",
            alt="Q1 district air pollution ranking table",
            column_config={
                "pollution_rank": st.column_config.NumberColumn("Rank", format="%d"),
                "district_name": st.column_config.TextColumn("District"),
                "avg_aqi": st.column_config.NumberColumn("Avg AQI", format="%.1f"),
                "max_aqi": st.column_config.NumberColumn("Max AQI", format="%.1f"),
                "avg_pm25": st.column_config.NumberColumn("PM2.5", format="%.1f"),
                "avg_pm10": st.column_config.NumberColumn("PM10", format="%.1f"),
                "avg_no2": st.column_config.NumberColumn("NO2", format="%.1f"),
                "avg_o3": st.column_config.NumberColumn("O3", format="%.1f"),
                "avg_co": st.column_config.NumberColumn("CO", format="%.3f"),
                "exceedance_hours": st.column_config.NumberColumn("Exceed. tuples", format="%d"),
                "reading_count": st.column_config.NumberColumn("Readings", format="%d"),
            },
        )
    else:
        style.render_empty_state("No Q1 ranking rows found for the selected filters.")

with st.expander(
    "Threshold exceedance breakdown by district and pollutant",
    on_change="rerun",
) as exc_exp:
    if exc_exp.open:
        exc_summary = db.get_air_exceedance_summary(
            filters.ref_ts, filters.window_hours, filters.district_ids
        )
        if exc_summary.empty:
            style.render_empty_state("No threshold exceedance records found.")
        else:
            st.dataframe(
                exc_summary,
                hide_index=True,
                width="stretch",
                alt="Warning and critical threshold exceedance counts by district and pollutant",
            )

style.render_provenance_caption(prov_df)
