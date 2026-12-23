"""Sensors page — time-weighted SLA availability vs snapshot and status history (Q2)."""

from __future__ import annotations

import db_client as db
import pandas as pd
import streamlit as st
import style

filters: db.GlobalFilters = st.session_state["ns_active_filters"]
prov_df: pd.DataFrame = st.session_state["ns_prov_df"]

q2_df = db.get_q2_sensor_availability(filters.start_ts, filters.ref_ts)
if not q2_df.empty:
    q2_df = q2_df[q2_df["district_id"].isin(filters.district_ids)]

sensors_df = db.get_sensors_current(filters.district_ids)

open_df = (
    sensors_df[sensors_df["current_status"] != "retired"]
    if not sensors_df.empty
    else pd.DataFrame()
)
retired_cnt = int((sensors_df["current_status"] == "retired").sum()) if not sensors_df.empty else 0
open_total = int(len(open_df))
active_now = int((open_df["current_status"] == "active").sum()) if not open_df.empty else 0
maint_now = int((open_df["current_status"] == "maintenance").sum()) if not open_df.empty else 0
oos_now = int((open_df["current_status"] == "out_of_service").sum()) if not open_df.empty else 0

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
muni_cnt = int((sensors_df["owner_type"] == "municipality").sum()) if not sensors_df.empty else 0
priv_cnt = int((sensors_df["owner_type"] == "private").sum()) if not sensors_df.empty else 0

style.render_kpi_row(
    [
        {
            "label": "Time-weighted SLA",
            "value": style.fmt_pct(sla_weighted, 2),
            "note": filters.window_label,
            "tone": "good" if (sla_weighted or 0) >= 85 else "warn",
        },
        {
            "label": "Window snapshot",
            "value": style.fmt_pct(snap_weighted, 2),
            "note": f"{active_now} / {open_total} open active",
        },
        {
            "label": "Maintenance / offline",
            "value": f"{maint_now} / {oos_now}",
            "note": f"{retired_cnt} retired excluded",
            "tone": "warn" if (maint_now + oos_now) > 0 else "good",
        },
        {
            "label": "Municipal / private",
            "value": f"{muni_cnt} / {priv_cnt}",
            "note": f"{len(sensors_df)} total sensors",
        },
    ]
)

st.space("small")

c_left, c_right = st.columns([1.22, 1.0], gap="medium")

with c_left:
    with st.container(border=True, height="stretch"):
        style.render_card_header("SLA uptime vs snapshot", right_text=filters.window_label)
        if q2_df.empty:
            style.render_empty_state("No sensor availability metrics returned.")
        else:
            q2_plot = q2_df[
                ["district_name", "sla_availability_pct", "snapshot_availability_pct"]
            ].copy()
            q2_plot["district_short"] = q2_plot["district_name"].str.replace(
                "Sousse ", "", regex=False
            )
            spec = style.echarts_bar(
                q2_plot,
                x_col="district_short",
                y_series=[
                    ("sla_availability_pct", "SLA uptime (%)", style.PALETTE["primary"]),
                    ("snapshot_availability_pct", "Snapshot (%)", style.PALETTE["blue"]),
                ],
                y_name="%",
                y_max=105,
            )
            st.echarts_chart(
                spec,
                height=315,
                alt="Grouped bar chart comparing SLA uptime and snapshot availability by district",
            )

with c_right:
    with st.container(border=True, height="stretch"):
        h_l, h_r = st.columns([1.15, 1.0], vertical_alignment="center")
        with h_l:
            style.render_card_header("Status breakdown")
        with h_r:
            group_dim = st.segmented_control(
                "Group sensors by",
                options=["Type", "Owner"],
                default="Type",
                required=True,
                key="sensors_group_dim",
                label_visibility="collapsed",
                width="stretch",
            )
        if sensors_df.empty:
            style.render_empty_state("No sensors match the selected districts.")
        else:
            col_key = "sensor_type_label" if group_dim == "Type" else "owner_name"
            s_work = sensors_df.copy()
            short_type = {
                "Air Quality Station": "Air quality",
                "Traffic Loop & Radar": "Traffic",
                "Smart Grid Meter": "Energy",
                "Smart Waste Bin Sensor": "Waste",
                "Smart Streetlight Node": "Lighting",
            }
            if group_dim == "Type":
                s_work[col_key] = s_work[col_key].map(lambda x: short_type.get(str(x), str(x)))
            piv = s_work.pivot_table(
                index=col_key,
                columns="current_status",
                values="sensor_id",
                aggfunc="count",
                fill_value=0,
            ).reset_index()
            status_defs = [
                (col, lbl, colr)
                for col, lbl, colr in [
                    ("active", "Active", style.PALETTE["primary"]),
                    ("maintenance", "Maintenance", style.PALETTE["amber"]),
                    ("out_of_service", "Offline", style.PALETTE["red"]),
                    ("retired", "Retired", "#94A3B8"),
                ]
                if col in piv.columns
            ]
            spec_grp = style.echarts_bar(
                piv,
                x_col=col_key,
                y_series=status_defs,
                stacked=True,
                y_name="Sensors",
            )
            st.echarts_chart(
                spec_grp,
                height=315,
                alt=f"Stacked bar chart of sensor status grouped by {group_dim.lower()}",
            )

st.space("small")

with st.container(border=True):
    t_l, t_r = st.columns([3.0, 1.0], vertical_alignment="center")
    with t_l:
        style.render_card_header("Status history intervals (latest 250)", right_text="Africa/Tunis")
    hist_df = db.get_sensor_status_history(
        filters.start_ts, filters.ref_ts, filters.district_ids, limit=250
    )
    if hist_df.empty:
        style.render_empty_state("No status history intervals overlap this window.")
    else:
        hist_disp = hist_df[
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
        ].copy()
        with t_r:
            st.download_button(
                "Export CSV",
                data=hist_disp.to_csv(index=False).encode("utf-8"),
                file_name="sensor_status_history.csv",
                mime="text/csv",
                size="small",
                width="stretch",
                key="dl_sensors_hist_csv",
            )
        st.dataframe(
            hist_disp,
            hide_index=True,
            width="stretch",
            height=300,
            alt="Sensor status history intervals overlapping the selected analysis window",
            column_config={
                "sensor_short": st.column_config.TextColumn("Sensor"),
                "district_name": st.column_config.TextColumn("District"),
                "sensor_type_label": st.column_config.TextColumn("Type"),
                "owner_type": st.column_config.TextColumn("Owner"),
                "status": st.column_config.TextColumn("Status"),
                "started_at": st.column_config.DatetimeColumn(
                    "Started (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                ),
                "ended_at": st.column_config.DatetimeColumn(
                    "Ended (Tunis)", format="YYYY-MM-DD HH:mm", timezone="Africa/Tunis"
                ),
                "overlap_hours": st.column_config.NumberColumn("Overlap (h)", format="%.1f"),
                "reason": st.column_config.TextColumn("Reason"),
            },
        )

with st.expander("Outage timeline and Q2 district hours", on_change="rerun") as exp_tl:
    if exp_tl.open:
        if not hist_df.empty:
            outages = (
                hist_df[hist_df["status"].isin(["maintenance", "out_of_service"])].head(24).copy()
            )
            if not outages.empty:
                outages["lane"] = outages["sensor_short"] + " (" + outages["district_name"] + ")"
                lanes = sorted(outages["lane"].unique().tolist())
                t_min = pd.to_datetime(outages["started_at"], utc=True).min().isoformat()
                t_max = pd.to_datetime(outages["effective_end"], utc=True).max().isoformat()
                lines_data = [
                    {
                        "name": f"{r['lane']} — {r['status']} ({r['overlap_hours']} h)",
                        "coords": [
                            [pd.to_datetime(r["started_at"], utc=True).isoformat(), r["lane"]],
                            [pd.to_datetime(r["effective_end"], utc=True).isoformat(), r["lane"]],
                        ],
                        "lineStyle": {
                            "color": (
                                style.PALETTE["red"]
                                if r["status"] == "out_of_service"
                                else style.PALETTE["amber"]
                            ),
                            "width": 12,
                            "opacity": 0.9,
                        },
                    }
                    for r in outages.to_dict("records")
                ]
                spec_tl = {
                    "tooltip": {"formatter": "{b}"},
                    "grid": {
                        "top": 12,
                        "bottom": 34,
                        "left": 18,
                        "right": 18,
                        "containLabel": True,
                    },
                    "xAxis": {
                        "type": "time",
                        "min": t_min,
                        "max": t_max,
                        "axisLabel": {"fontSize": 11, "color": style.PALETTE["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": lanes,
                        "axisLabel": {"fontSize": 11, "color": style.PALETTE["body"]},
                    },
                    "series": [
                        {"type": "lines", "coordinateSystem": "cartesian2d", "data": lines_data}
                    ],
                }
                st.echarts_chart(
                    spec_tl,
                    height=max(260, 26 * len(lanes)),
                    alt="Timeline of maintenance and offline intervals for up to 24 sensors",
                )
        if not q2_df.empty:
            st.dataframe(
                q2_df,
                hide_index=True,
                width="stretch",
                alt="Q2 sensor availability hours breakdown by district",
            )

style.render_provenance_caption(prov_df)
